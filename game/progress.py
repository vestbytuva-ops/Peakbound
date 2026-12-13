"""Save peaks, upgrades, settings and previous runs on this computer."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from game import CURRENT_COURSE_VERSION, MODES
from game.paths import SAVE_PATH
from game.replay import validate_frames
from game.terrain import START_WORLD, WORLD_PRICES
from game.vehicle import VEHICLES

if TYPE_CHECKING:
    from game.run import Run

SAVE_VERSION = 3
RECENT_RUNS = 5
TOTAL_LIMIT = 10 ** 18
MAX_BALANCE = 1_000_000_000
UPGRADE_KINDS = ("engine", "tank", "grip")
UPGRADE_COSTS = (40, 80, 145, 230, 350)

# Older saves used different names for cars and mountains.
LEGACY_WORLD_IDS = {"fjellveien": START_WORLD}
LEGACY_VEHICLE_IDS = {"tinde": "summit", "formel": "formula"}
POST_MODES = ("post", "fjellpost", "delivery", "mail")


def format_currency(amount: int) -> str:
    """Use the singular form for one peak."""
    return f"{amount} peak" if amount == 1 else f"{amount} peaks"


@dataclass(frozen=True)
class EffectPreferences:
    """Store the player's sound and camera shake settings."""

    shake_strength: int = 75
    sound_enabled: bool = True


@dataclass(frozen=True)
class RunRecord:
    """Keep one result and the frames used to replay it."""

    id: str
    world: str
    mode: str
    vehicle: str
    distance: float
    coins: int
    deliveries: int
    seconds: float
    reason: str
    frames: list[list[float]]
    created: str
    course_version: int = 1

    @property
    def pace_only(self) -> bool:
        """Whether the ghost needs to follow the new road layout."""
        return self.course_version < 19


@dataclass(frozen=True)
class RunTotals:
    """Count all saved runs, even after older replays are removed."""

    runs: int = 0
    distance: float = 0.0
    coins: int = 0
    partial_history: bool = False

    def with_run(self, record: RunRecord) -> RunTotals:
        """Calculate new totals without changing the saved ones."""
        return RunTotals(
            min(TOTAL_LIMIT, self.runs + 1),
            min(TOTAL_LIMIT, self.distance + record.distance),
            min(TOTAL_LIMIT, self.coins + record.coins),
            self.partial_history,
        )


def _valid_text(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and value.isprintable()


def _valid_integer(value, limit):
    return type(value) is int and 0 <= value <= limit


def _valid_number(value, limit=100_000_000):
    return type(value) in (int, float) and 0 <= value <= limit


def _read_totals(raw: object) -> RunTotals | None:
    if not isinstance(raw, dict):
        return None
    runs, distance, coins = (raw.get(key, -1) for key in ("runs", "distance", "coins"))
    partial = raw.get("partial_history", False)
    if (_valid_integer(runs, TOTAL_LIMIT) and _valid_number(distance, TOTAL_LIMIT)
            and _valid_integer(coins, TOTAL_LIMIT) and type(partial) is bool):
        return RunTotals(runs, distance, coins, partial)
    return None


def _read_record(raw: object) -> RunRecord | None:
    if not isinstance(raw, dict):
        return None
    for field, limit in (("id", 64), ("world", 64), ("mode", 64), ("vehicle", 64),
                         ("reason", 100), ("created", 32)):
        if not _valid_text(raw.get(field), limit):
            return None
    if not _valid_number(raw.get("distance")) or not _valid_number(raw.get("seconds")):
        return None
    if not _valid_integer(raw.get("coins"), MAX_BALANCE):
        return None
    if not _valid_integer(raw.get("deliveries"), 1_000_000):
        return None
    course_version = raw.get("course_version", 1)
    if not _valid_integer(course_version, CURRENT_COURSE_VERSION) or course_version == 0:
        return None
    frames = validate_frames(raw.get("frames"))
    if frames is None or (frames and frames[-1][0] > raw["seconds"] + 0.001):
        return None
    world = LEGACY_WORLD_IDS.get(raw["world"], raw["world"])
    vehicle = LEGACY_VEHICLE_IDS.get(raw["vehicle"], raw["vehicle"])
    mode = "post" if raw["mode"].casefold() in POST_MODES else raw["mode"]
    return RunRecord(
        raw["id"], world, mode, vehicle, raw["distance"],
        raw["coins"], raw["deliveries"], raw["seconds"], raw["reason"],
        frames, raw["created"], course_version,
    )


def run_score(record: RunRecord | Run) -> tuple[float, int]:
    """Use distance first, then deliveries in Mountain Mail."""
    deliveries = record.deliveries if record.mode == "post" else 0
    return record.distance, deliveries


def _best_run(records: list[RunRecord]) -> RunRecord | None:
    # On a tie, keep the earlier record.
    return max(reversed(records), key=run_score, default=None)


def _retain_runs(records: list[RunRecord]) -> list[RunRecord]:
    """Keep recent runs and the best run on each mountain per mode."""
    groups = {}
    for record in records:
        groups.setdefault((record.world, record.mode), []).append(record)
    kept_ids = set()
    for group in groups.values():
        kept_ids.update(record.id for record in group[:RECENT_RUNS])
        best = _best_run(group)
        if best is not None:
            kept_ids.add(best.id)
    return [record for record in records if record.id in kept_ids]


@contextmanager
def _save_lock(path):
    # Lock a separate file because saving replaces the old file.
    # Closing the file releases the lock, even after a crash.
    with path.with_name(path.name + ".lock").open("a+b") as handle:
        if os.name == "nt":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class ProgressStore:
    """Read the player's profile and save each change."""

    def __init__(self, path: Path | None = None) -> None:
        """Start with default settings and load any saved progress."""
        self.path = Path(path) if path is not None else SAVE_PATH
        self.balance = 0
        self._vehicle_upgrades = {vehicle: dict.fromkeys(UPGRADE_KINDS, 0) for vehicle in VEHICLES}
        self._unlocked_worlds = {START_WORLD}
        self.effects = EffectPreferences()
        self.totals = RunTotals()
        self.error = None
        self._runs: list[RunRecord] = []
        self._revision = None
        self._needs_backup = False
        self._blocked = None
        self._load()

    def _read_bytes(self) -> bytes | None:
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    @staticmethod
    def _digest(raw: bytes | None) -> bytes | None:
        return None if raw is None else hashlib.sha256(raw).digest()

    def _field(self, data, key, default, maximum=None):
        """Keep a backup if a value is invalid."""
        value = data.get(key, default)
        # True and False must not count as upgrade levels.
        if type(value) is type(default) and (maximum is None or 0 <= value <= maximum):
            return value
        self._needs_backup = True
        return default

    def _load(self) -> None:
        try:
            raw = self._read_bytes()
        except OSError:
            self._blocked = self.error = "Could not open the save file."
            return
        self._revision = self._digest(raw)
        if raw is None or not raw.strip():
            return
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("Invalid profile")
        except (ValueError, RecursionError):
            self._needs_backup = True
            self.error = "Damaged save file. A backup will be kept when you save."
            self.totals = RunTotals(partial_history=True)
            return
        version = data.get("version", 1)
        if type(version) is not int or not 1 <= version <= SAVE_VERSION:
            self._blocked = self.error = "This save uses another game version."
            return

        self.balance = self._field(data, "balance", 0, MAX_BALANCE)
        effects = self._field(data, "effects", {})
        shake = self._field(effects, "shake_strength", self.effects.shake_strength, 100)
        sound = self._field(effects, "sound_enabled", self.effects.sound_enabled)
        if effects.get("reduced_motion") is True:
            shake = 0
        self.effects = EffectPreferences(shake, sound)
        self._load_runs(data)
        self._load_garage(data, version)
        if self._needs_backup:
            self.error = "Invalid data skipped. A backup will be kept when you save."
        if version < SAVE_VERSION:
            self._needs_backup = True

    def _load_runs(self, data):
        seen = set()
        for entry in self._field(data, "runs", []):
            record = _read_record(entry)
            if record is None or record.id in seen:
                self._needs_backup = True
                continue
            self._runs.append(record)
            seen.add(record.id)
        self._load_totals(data)
        self._runs = _retain_runs(self._runs)

    def _load_garage(self, data, version):
        if version == 1:
            # The first two cars used to share their upgrades.
            levels = self._read_levels(data.get("upgrades", {}))
            for vehicle in ("ridge", "summit"):
                self._vehicle_upgrades[vehicle] = levels.copy()
            self._unlocked_worlds.update(r.world for r in self._runs if r.world in WORLD_PRICES)
            return
        for vehicle, levels in self._field(data, "vehicle_upgrades", {}).items():
            vehicle = LEGACY_VEHICLE_IDS.get(vehicle, vehicle)
            if vehicle in VEHICLES:
                self._vehicle_upgrades[vehicle] = self._read_levels(levels)
            else:
                self._needs_backup = True
        for name in self._field(data, "unlocked_worlds", []):
            world = LEGACY_WORLD_IDS.get(name, name) if isinstance(name, str) else None
            if world in WORLD_PRICES:
                self._unlocked_worlds.add(world)
            else:
                self._needs_backup = True

    def _load_totals(self, data):
        totals = _read_totals(data.get("totals"))
        if totals is not None:
            self.totals = totals
            return
        if "totals" in data:
            self._needs_backup = True
        # Older saves kept only a few runs per course. Count every valid
        # run still on file before trimming the history.
        self.totals = RunTotals(
            len(self._runs),
            sum(record.distance for record in self._runs),
            sum(record.coins for record in self._runs),
            bool(self._runs or self.balance or self._needs_backup),
        )

    def _read_levels(self, values):
        if not isinstance(values, dict):
            self._needs_backup = True
            return dict.fromkeys(UPGRADE_KINDS, 0)
        return {kind: self._field(values, kind, 0, len(UPGRADE_COSTS)) for kind in UPGRADE_KINDS}

    def records(self, world: str, mode: str) -> list[RunRecord]:
        """List matching runs from newest to oldest."""
        return [record for record in self._runs if record.world == world and record.mode == mode]

    def best(self, world: str, mode: str) -> RunRecord | None:
        """Find the best run on this mountain in the chosen mode."""
        return _best_run(self.records(world, mode))

    @property
    def last_run(self) -> RunRecord | None:
        """Most recent run with a car and mountain still available."""
        for run in self._runs:
            if run.mode in MODES and run.vehicle in VEHICLES and self.is_world_unlocked(run.world):
                return run
        return None

    def upgrades_for(self, vehicle_id: str) -> dict[str, int]:
        """Copy the levels so a run cannot change saved upgrades."""
        return self._vehicle_upgrades[vehicle_id].copy()

    def upgrade_cost(self, vehicle_id: str, kind: str) -> int | None:
        """Return the next price or None if there is no next level."""
        level = self._vehicle_upgrades.get(vehicle_id, {}).get(kind)
        if level is None or level >= len(UPGRADE_COSTS):
            return None
        return UPGRADE_COSTS[level]

    def _reject(self, reason: str) -> bool:
        self.error = reason
        return False

    def _purchase(self, cost, item, **changes):
        if self.balance < cost:
            missing = format_currency(cost - self.balance)
            return self._reject(f"You are {missing} short of the {item} price.")
        return self._commit(balance=self.balance - cost, **changes)

    def buy_upgrade(self, vehicle_id: str, kind: str) -> bool:
        """Save the new level and its cost in one step."""
        if vehicle_id not in VEHICLES or kind not in UPGRADE_KINDS:
            return self._reject("Choose a car and a valid upgrade.")
        cost = self.upgrade_cost(vehicle_id, kind)
        if cost is None:
            return self._reject("This upgrade is already at its maximum level.")
        levels = self.upgrades_for(vehicle_id)
        levels[kind] += 1
        garage = {**self._vehicle_upgrades, vehicle_id: levels}
        return self._purchase(cost, "upgrade", vehicle_upgrades=garage)

    def is_world_unlocked(self, world_id: str) -> bool:
        """Check whether the player can start on this mountain."""
        return world_id in self._unlocked_worlds

    def unlock_world(self, world_id: str) -> bool:
        """Charge the player once for a new mountain."""
        if world_id not in WORLD_PRICES:
            return self._reject("Unknown mountain.")
        if self.is_world_unlocked(world_id):
            return self._reject("This mountain is already unlocked.")
        worlds = self._unlocked_worlds | {world_id}
        return self._purchase(WORLD_PRICES[world_id], "unlock", unlocked_worlds=worlds)

    def _save_effects(self, **changes):
        return self._commit(effects=replace(self.effects, **changes))

    def cycle_shake(self) -> bool:
        """Raise camera shake by 25 points or turn it off after 100."""
        next_strength = (self.effects.shake_strength // 25 + 1) * 25
        return self._save_effects(shake_strength=0 if next_strength > 100 else next_strength)

    def toggle_sound(self) -> bool:
        """Switch the sound on or off and save the setting."""
        return self._save_effects(sound_enabled=not self.effects.sound_enabled)

    def save_run(
        self, world: str, mode: str, vehicle: str, distance: float, coins: int,
        deliveries: int, seconds: float, reason: str, frames: list[list[float]],
    ) -> RunRecord | None:
        """Save the score and rewards or return None on failure."""
        record = _read_record({
            "id": uuid4().hex,
            "world": world, "mode": mode, "vehicle": vehicle,
            "distance": distance, "coins": coins, "deliveries": deliveries,
            "seconds": seconds, "reason": reason, "frames": frames,
            "course_version": CURRENT_COURSE_VERSION,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        if record is None:
            self.error = "Could not save the run. The run data is invalid."
            return None
        runs = _retain_runs([record, *self._runs])
        balance = min(MAX_BALANCE, self.balance + record.coins)
        totals = self.totals.with_run(record)
        saved = self._commit(balance=balance, runs=runs, totals=totals)
        return record if saved else None

    def _commit(self, **changes) -> bool:
        """Write the file before changing the profile in memory."""
        if self._blocked:
            return self._reject(self._blocked)
        data = {
            "version": SAVE_VERSION,
            "balance": self.balance,
            "vehicle_upgrades": self._vehicle_upgrades,
            "unlocked_worlds": self._unlocked_worlds,
            "effects": self.effects,
            "totals": self.totals,
            "runs": self._runs,
            **changes,
        }
        data["unlocked_worlds"] = sorted(data["unlocked_worlds"])
        # Use each object's fields to avoid copying long replays.
        text = json.dumps(data, default=vars, ensure_ascii=False, separators=(",", ":"),
                          allow_nan=False)
        payload = (text + "\n").encode("utf-8")
        if not self._write_save(payload):
            return False
        self._revision = self._digest(payload)
        self.balance = data["balance"]
        self._vehicle_upgrades = data["vehicle_upgrades"]
        self._unlocked_worlds = set(data["unlocked_worlds"])
        self.effects = data["effects"]
        self.totals = data["totals"]
        self._runs = data["runs"]
        self.error = None
        return True

    def _write_save(self, payload: bytes) -> bool:
        changed = "The save file changed. Restart before saving."
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with _save_lock(self.path):
                current = self._read_bytes()
                if self._digest(current) != self._revision:
                    return self._reject(changed)
                if self._needs_backup and current is not None:
                    backup = self.path.with_name(f"{self.path.name}.{uuid4().hex[:8]}.bak")
                    with backup.open("xb") as file:
                        file.write(current)
                    self._needs_backup = False
                # Keep the old save until the new file is complete.
                with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix=self.path.name + ".",
                                                 suffix=".tmp", delete=False) as file:
                    temporary = Path(file.name)
                    file.write(payload)
                    file.flush()
                    os.fsync(file.fileno())
                if self._digest(self._read_bytes()) != self._revision:
                    return self._reject(changed)
                os.replace(temporary, self.path)
                return True
        except OSError:
            return self._reject("Could not write the save file.")
        finally:
            if temporary is not None:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)
