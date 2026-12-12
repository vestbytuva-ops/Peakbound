"""Store peaks, upgrades, mountain records, and runs locally."""

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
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


SAVE_VERSION = 3
RECENT_RUNS = 5
TOTAL_LIMIT = 10 ** 18
UPGRADE_KINDS = ("engine", "tank", "grip")
UPGRADE_COSTS = (40, 80, 145, 230, 350)

# Translate IDs from older saves before grouping runs or restoring upgrades.
LEGACY_WORLD_IDS = {"fjellveien": START_WORLD}
LEGACY_VEHICLE_IDS = {"tinde": "summit", "formel": "formula"}
POST_MODES = ("post", "fjellpost", "delivery", "mail")


def format_currency(amount: int) -> str:
    unit = "peak" if amount == 1 else "peaks"
    return f"{amount} {unit}"


@dataclass(frozen=True)
class EffectPreferences:
    shake_strength: int = 75
    sound_enabled: bool = True


@dataclass(frozen=True)
class RunRecord:
    id: str
    world: str
    mode: str
    vehicle: str
    distance: float
    coins: int
    deliveries: int
    seconds: float
    reason: str
    frames: list
    created: str
    course_version: int = 1

    @property
    def pace_only(self) -> bool:
        """Runs before version 19 used a different road layout."""
        return self.course_version < 19


@dataclass(frozen=True)
class RunTotals:
    runs: int = 0
    distance: float = 0.0
    coins: int = 0
    partial_history: bool = False

    def with_run(self, record):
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


def _read_totals(raw):
    if not isinstance(raw, dict):
        return None
    runs, distance, coins = (raw.get(key) for key in ("runs", "distance", "coins"))
    partial = raw.get("partial_history", False)
    if (_valid_integer(runs, TOTAL_LIMIT) and _valid_number(distance, TOTAL_LIMIT)
            and _valid_integer(coins, TOTAL_LIMIT) and type(partial) is bool):
        return RunTotals(runs, distance, coins, partial)
    return None


def _read_record(raw):
    if not isinstance(raw, dict):
        return None
    for field, limit in (("id", 64), ("world", 64), ("mode", 64), ("vehicle", 64),
                         ("reason", 100), ("created", 32)):
        if not _valid_text(raw.get(field), limit):
            return None
    if not _valid_number(raw.get("distance")) or not _valid_number(raw.get("seconds")):
        return None
    if not _valid_integer(raw.get("coins"), 1_000_000_000):
        return None
    if not _valid_integer(raw.get("deliveries"), 1_000_000):
        return None
    course_version = raw.get("course_version", 1)
    if type(course_version) is not int or not 1 <= course_version <= CURRENT_COURSE_VERSION:
        return None
    frames = validate_frames(raw.get("frames"))
    if frames is None:
        return None
    if frames and frames[-1][0] > raw["seconds"] + 0.001:
        return None
    world = LEGACY_WORLD_IDS.get(raw["world"], raw["world"])
    vehicle = LEGACY_VEHICLE_IDS.get(raw["vehicle"], raw["vehicle"])
    mode = "post" if raw["mode"].casefold() in POST_MODES else raw["mode"]
    return RunRecord(
        raw["id"], world, mode, vehicle, raw["distance"],
        raw["coins"], raw["deliveries"], raw["seconds"], raw["reason"],
        frames, raw["created"], course_version,
    )


def _ranking(record):
    """Rank by distance and use deliveries to break ties in Mountain Mail."""
    deliveries = record.deliveries if record.mode == "post" else 0
    return record.distance, deliveries


def _best_run(records):
    # Runs are newest first. Check the oldest first to break ties.
    return max(reversed(records), key=_ranking, default=None)


def _retain_runs(records):
    """Keep recent runs and the best run for each mountain and mode."""
    groups = {}
    for record in records:
        groups.setdefault((record.world, record.mode), []).append(record)
    kept_ids = set()
    for group in groups.values():
        kept_ids.update(record.id for record in group[:RECENT_RUNS])
        kept_ids.add(_best_run(group).id)
    return [record for record in records if record.id in kept_ids]


@contextmanager
def _save_lock(path):
    # Lock a separate file because each save replaces the data file.
    # The OS releases the lock when the file closes, even after a crash.
    with path.with_name(path.name + ".lock").open("a+b") as handle:
        if os.name == "nt":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class ProgressStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else SAVE_PATH
        self.balance = 0
        self._vehicle_upgrades = {vehicle: dict.fromkeys(UPGRADE_KINDS, 0) for vehicle in VEHICLES}
        self._unlocked_worlds = {START_WORLD}
        self.effects = EffectPreferences()
        self.totals = RunTotals()
        self.error = None
        self._runs = []
        self._revision = None
        self._needs_backup = False
        self._blocked = None
        self._load()

    def _read_bytes(self):
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    @staticmethod
    def _digest(raw):
        return None if raw is None else hashlib.sha256(raw).digest()

    def _load(self):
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
        except (ValueError, RecursionError):
            self._needs_backup = True
            self.error = (
                "The save file is damaged. "
                "A backup will be kept when you save."
            )
            self.totals = RunTotals(partial_history=True)
            return
        if not isinstance(data, dict):
            self._needs_backup = True
            self.error = (
                "The save format is unknown. "
                "A backup will be kept when you save."
            )
            self.totals = RunTotals(partial_history=True)
            return
        version = data.get("version", 1)
        if type(version) is not int or not 1 <= version <= SAVE_VERSION:
            self._blocked = self.error = "This save uses another game version."
            return

        balance = data.get("balance", self.balance)
        if _valid_integer(balance, 1_000_000_000):
            self.balance = balance
        else:
            self._needs_backup = True
        effects = data.get("effects", {})
        if isinstance(effects, dict):
            shake = effects.get("shake_strength", self.effects.shake_strength)
            sound = effects.get("sound_enabled", self.effects.sound_enabled)
            if not _valid_integer(shake, 100):
                shake = self.effects.shake_strength
                self._needs_backup = True
            if type(sound) is not bool:
                sound = self.effects.sound_enabled
                self._needs_backup = True
            # Honor the reduced motion setting from older saves.
            if effects.get("reduced_motion") is True:
                shake = 0
            self.effects = EffectPreferences(shake, sound)
        else:
            self._needs_backup = True
        records = data.get("runs", [])
        if isinstance(records, list):
            seen = set()
            for entry in records:
                record = _read_record(entry)
                if record is None or record.id in seen:
                    self._needs_backup = True
                    continue
                self._runs.append(record)
                seen.add(record.id)
        else:
            self._needs_backup = True
        self._load_totals(data)
        self._runs = _retain_runs(self._runs)
        if version == 1:
            # Version 1 shared upgrades between the two original cars.
            levels = self._read_levels(data.get("upgrades", {}))
            for vehicle in ("ridge", "summit"):
                self._vehicle_upgrades[vehicle] = levels.copy()
            self._unlocked_worlds.update(r.world for r in self._runs if r.world in WORLD_PRICES)
        else:
            garages = data.get("vehicle_upgrades", {})
            if isinstance(garages, dict):
                for vehicle, values in garages.items():
                    vehicle = LEGACY_VEHICLE_IDS.get(vehicle, vehicle)
                    if vehicle in VEHICLES:
                        self._vehicle_upgrades[vehicle] = self._read_levels(values)
                    else:
                        self._needs_backup = True
            else:
                self._needs_backup = True
            worlds = data.get("unlocked_worlds", [])
            if isinstance(worlds, list):
                for world in worlds:
                    if not isinstance(world, str):
                        self._needs_backup = True
                        continue
                    world = LEGACY_WORLD_IDS.get(world, world)
                    if world in WORLD_PRICES:
                        self._unlocked_worlds.add(world)
                    else:
                        self._needs_backup = True
            else:
                self._needs_backup = True
        if self._needs_backup:
            self.error = (
                "Invalid save data was skipped. "
                "A backup will be kept when you save."
            )
        if version < SAVE_VERSION:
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
        levels = dict.fromkeys(UPGRADE_KINDS, 0)
        if not isinstance(values, dict):
            self._needs_backup = True
            return levels
        for kind in UPGRADE_KINDS:
            level = values.get(kind, 0)
            if _valid_integer(level, len(UPGRADE_COSTS)):
                levels[kind] = level
            else:
                self._needs_backup = True
        return levels

    def records(self, world, mode):
        return [record for record in self._runs if record.world == world and record.mode == mode]

    def best(self, world, mode):
        return _best_run(self.records(world, mode))

    @property
    def last_run(self):
        return next((record for record in self._runs if record.mode in MODES
                     and record.vehicle in VEHICLES and self.is_world_unlocked(record.world)), None)

    def upgrades_for(self, vehicle_id):
        return self._vehicle_upgrades[vehicle_id].copy()

    def upgrade_cost(self, vehicle_id, kind):
        level = self._vehicle_upgrades.get(vehicle_id, {}).get(kind)
        if level is None or level >= len(UPGRADE_COSTS):
            return None
        return UPGRADE_COSTS[level]

    def buy_upgrade(self, vehicle_id, kind):
        if vehicle_id not in VEHICLES or kind not in UPGRADE_KINDS:
            self.error = "Choose a car and a valid upgrade."
            return False
        cost = self.upgrade_cost(vehicle_id, kind)
        if cost is None:
            self.error = "This upgrade is already at its maximum level."
            return False
        if self.balance < cost:
            missing = format_currency(cost - self.balance)
            self.error = f"You are {missing} short of the upgrade price."
            return False
        levels = self.upgrades_for(vehicle_id)
        levels[kind] += 1
        return self._commit(balance=self.balance - cost,
                            vehicle_upgrades={**self._vehicle_upgrades, vehicle_id: levels})

    def is_world_unlocked(self, world_id):
        return world_id in self._unlocked_worlds

    def unlock_world(self, world_id):
        if world_id not in WORLD_PRICES:
            self.error = "Unknown mountain."
            return False
        if self.is_world_unlocked(world_id):
            self.error = "This mountain is already unlocked."
            return False
        cost = WORLD_PRICES[world_id]
        if self.balance < cost:
            missing = format_currency(cost - self.balance)
            self.error = f"You are {missing} short of the unlock price."
            return False
        return self._commit(balance=self.balance - cost, unlocked_worlds=self._unlocked_worlds | {world_id})

    def _save_effects(self, **changes):
        return self._commit(effects=replace(self.effects, **changes))

    def cycle_shake(self):
        next_strength = (self.effects.shake_strength // 25 + 1) * 25
        return self._save_effects(shake_strength=0 if next_strength > 100 else next_strength)

    def toggle_sound(self):
        return self._save_effects(sound_enabled=not self.effects.sound_enabled)

    def save_run(self, world, mode, vehicle, distance, coins, deliveries, seconds, reason, frames,
                 course_version=CURRENT_COURSE_VERSION):
        record = _read_record({
            "id": uuid4().hex,
            "world": world, "mode": mode, "vehicle": vehicle,
            "distance": distance, "coins": coins, "deliveries": deliveries,
            "seconds": seconds, "reason": reason, "frames": frames, "course_version": course_version,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        if record is None:
            self.error = "Could not save the run. The run data is invalid."
            return None
        runs = _retain_runs([record, *self._runs])
        balance = min(1_000_000_000, self.balance + record.coins)
        totals = self.totals.with_run(record)
        if self._commit(balance=balance, records=runs, totals=totals):
            return record
        return None

    def _commit(self, *, balance=None, vehicle_upgrades=None,
                records=None, effects=None, unlocked_worlds=None, totals=None):
        """Write changes to disk before updating the player profile."""
        if self._blocked:
            self.error = self._blocked
            return False

        balance = self.balance if balance is None else balance
        vehicle_upgrades = self._vehicle_upgrades if vehicle_upgrades is None else vehicle_upgrades
        records = self._runs if records is None else records
        effects = self.effects if effects is None else effects
        unlocked_worlds = self._unlocked_worlds if unlocked_worlds is None else unlocked_worlds
        totals = self.totals if totals is None else totals
        data = {
            "version": SAVE_VERSION,
            "balance": balance,
            "vehicle_upgrades": vehicle_upgrades,
            "unlocked_worlds": sorted(unlocked_worlds),
            "effects": vars(effects),
            "totals": vars(totals),
            "runs": [vars(record) for record in records],
        }
        serialized = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        payload = (serialized + "\n").encode("utf-8")
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with _save_lock(self.path):
                current = self._read_bytes()
                if self._digest(current) != self._revision:
                    self.error = (
                        "The save file changed. Restart before saving."
                    )
                    return False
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
                    self.error = (
                        "The save file changed. Restart before saving."
                    )
                    return False
                os.replace(temporary, self.path)
        except OSError:
            self.error = "Could not write the save file."
            return False
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

        self._revision = self._digest(payload)
        self.balance = balance
        self._vehicle_upgrades = vehicle_upgrades
        self._unlocked_worlds = unlocked_worlds
        self.effects = effects
        self.totals = totals
        self._runs = records
        self.error = None
        return True
