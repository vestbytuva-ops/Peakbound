import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from game.progress import ProgressStore, RunTotals
from game.terrain import START_WORLD


class ProfileHistoryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "profile.json"

    def save_run(self, profile, world=START_WORLD, mode="free", vehicle="ridge"):
        return profile.save_run(world, mode, vehicle, 12.5, 20, 0, 2, "Avsluttet", [])

    def test_totals_survive_replay_pruning_spending_and_reload(self):
        profile = ProgressStore(self.path)
        self.assertIsNone(profile.last_run)
        self.assertEqual(profile.totals, RunTotals())

        for _ in range(8):
            self.assertIsNotNone(self.save_run(profile))
        self.assertLess(len(profile.records(START_WORLD, "free")), 8)
        self.assertTrue(profile.buy_upgrade("ridge", "engine"))
        self.assertTrue(profile.unlock_world("kilimanjaro"))
        last_run = self.save_run(profile, "kilimanjaro", "post", "tinde")

        restored = ProgressStore(self.path)
        self.assertEqual(restored.totals, RunTotals(9, 112.5, 180))
        self.assertEqual(restored.balance, 40)
        self.assertEqual(restored.last_run, last_run)

    def test_legacy_backfill_counts_valid_records_before_retention(self):
        for version in (1, 2):
            with self.subTest(version=version):
                old_runs = [
                    {"id": f"tur-{i}", "vehicle": "ridge", "world": START_WORLD, "mode": "free",
                     "distance": 16.5, "coins": 5, "deliveries": 0, "seconds": 1,
                     "reason": "Avsluttet", "created": "2026-11-12", "frames": []}
                    for i in range(8)
                ]
                # A duplicate or malformed run contributes nothing to the totals.
                old_runs += [old_runs[2], {**old_runs[3], "id": "ugyldig", "distance": -20}]
                self.path.write_text(json.dumps({"version": version, "runs": old_runs}), encoding="utf-8")

                profile = ProgressStore(self.path)
                self.assertEqual(profile.totals, RunTotals(8, 132, 40, partial_history=True))
                self.assertLess(len(profile.records(START_WORLD, "free")), 8)
                self.assertEqual(profile.last_run.id, "tur-0")
                self.assertIsNotNone(self.save_run(profile))
                self.assertEqual(ProgressStore(self.path).totals,
                                 RunTotals(9, 144.5, 60, partial_history=True))

    def test_failed_run_save_preserves_old_totals_and_selection(self):
        profile = ProgressStore(self.path)
        first = self.save_run(profile)
        with patch("game.progress.os.replace", side_effect=OSError("simulert skrivefeil")):
            self.assertIsNone(self.save_run(profile, mode="post", vehicle="tinde"))
        self.assertEqual(profile.totals, RunTotals(1, 12.5, 20))
        self.assertEqual(profile.last_run, first)
        self.assertEqual(ProgressStore(self.path).last_run, first)

        latest = self.save_run(profile, mode="post", vehicle="tinde")
        restored = ProgressStore(self.path)
        self.assertEqual(restored.totals, RunTotals(2, 25, 40))
        self.assertEqual(restored.last_run, latest)

    def test_invalid_totals_and_unplayable_last_run_fall_back(self):
        profile = ProgressStore(self.path)
        first = self.save_run(profile)
        self.assertIsNotNone(self.save_run(profile, world="everest"))
        self.assertIsNotNone(self.save_run(profile, mode="ukjent"))
        self.assertIsNotNone(self.save_run(profile, vehicle="ukjent"))
        data = json.loads(self.path.read_bytes())
        data["totals"]["runs"] = True
        self.path.write_text(json.dumps(data), encoding="utf-8")

        restored = ProgressStore(self.path)
        self.assertEqual(restored.last_run.id, first.id)
        self.assertEqual(restored.totals, RunTotals(4, 50, 80, partial_history=True))
        self.assertIsNotNone(restored.error)
