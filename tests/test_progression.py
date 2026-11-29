import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from game.progress import ProgressStore
from game.terrain import START_WORLD, WORLD_PRICES
from game.vehicle import VEHICLES


class ProgressionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "saves.json"
        self.profile = ProgressStore(self.path)

    def earn(self, coins):
        self.assertIsNotNone(self.profile.save_run(START_WORLD, "free", "ridge", 120, coins, 0, 1,
                                                   "Avsluttet", [[0, 150, 490, 0, 0]]))

    def test_unlock_costs_exact_balance_and_is_permanent(self):
        self.assertEqual([world for world in WORLD_PRICES if self.profile.is_world_unlocked(world)],
                         [START_WORLD])
        self.assertFalse(self.profile.unlock_world("kilimanjaro"))
        self.assertFalse(self.profile.unlock_world("ukjent"))
        self.assertFalse(self.path.exists())
        self.earn(100)
        self.assertTrue(self.profile.unlock_world("kilimanjaro"))
        self.assertEqual(self.profile.balance, 0)
        self.assertFalse(self.profile.unlock_world("kilimanjaro"))
        restored = ProgressStore(self.path)
        self.assertTrue(restored.is_world_unlocked("kilimanjaro"))
        self.assertFalse(restored.is_world_unlocked("everest"))
        self.assertFalse(restored.is_world_unlocked("k2"))
        self.assertEqual(restored.balance, 0)

    def test_purchases_and_prices_follow_the_vehicle(self):
        self.earn(145)
        self.assertFalse(self.profile.buy_upgrade("ukjent", "engine"))
        self.assertFalse(self.profile.buy_upgrade("ridge", "farge"))
        self.assertTrue(self.profile.buy_upgrade("tinde", "engine"))
        self.assertTrue(self.profile.buy_upgrade("ridge", "tank"))
        self.assertFalse(self.profile.buy_upgrade("tinde", "engine"))
        self.assertEqual(self.profile.balance, 65)
        restored = ProgressStore(self.path)
        self.assertEqual(restored.upgrade_cost("tinde", "engine"), 80)
        self.assertEqual(restored.upgrade_cost("ridge", "engine"), 40)
        self.assertEqual(restored.upgrades_for("ridge"), {"engine": 0, "tank": 1, "grip": 0})
        self.assertEqual(restored.upgrades_for("tinde"), {"engine": 1, "tank": 0, "grip": 0})

    def test_v1_migration_preserves_replays_and_previous_purchases(self):
        old_run = {"id": "gammel-tur", "vehicle": "tinde", "world": "everest", "mode": "free",
                   "distance": 30, "coins": 25, "deliveries": 0, "seconds": 1, "course_version": 2,
                   "reason": "Avsluttet", "created": "2026-11-15", "frames": [[0, 150, 490, 0, 0]]}
        levels = {"engine": 3, "tank": 2, "grip": 1}
        old_data = {"version": 1, "name": "Tuva", "balance": 300, "upgrades": levels,
                    "runs": [old_run], "effects": {"sound_enabled": False}}
        self.path.write_text(json.dumps(old_data), encoding="utf-8")
        profile = ProgressStore(self.path)
        self.assertIsNone(profile.error)
        self.assertEqual(profile.name, "Tuva")
        self.assertFalse(profile.effects.sound_enabled)
        self.assertEqual(profile.best("everest", "free").frames, old_run["frames"])
        self.assertTrue(profile.is_world_unlocked("everest"))
        self.assertFalse(profile.is_world_unlocked("k2"))
        for vehicle in VEHICLES:
            expected = levels if vehicle in ("ridge", "tinde") else dict.fromkeys(levels, 0)
            self.assertEqual(profile.upgrades_for(vehicle), expected)
        self.assertTrue(profile.buy_upgrade("ridge", "grip"))
        self.assertEqual(profile.balance, 220)
        restored = ProgressStore(self.path)
        self.assertEqual(restored.upgrades_for("tinde"), levels)
        self.assertEqual(restored.upgrades_for("ridge")["grip"], 2)
        self.assertTrue(restored.is_world_unlocked("everest"))
        self.assertEqual(restored.best("everest", "free").course_version, 2)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["version"], 2)
        self.assertEqual(json.loads(next(self.path.parent.glob("*.bak")).read_text()), old_data)

    def test_failed_world_purchase_is_retryable_and_carries_no_charge(self):
        self.earn(500)
        original = self.path.read_bytes()
        with patch("game.progress.os.replace", side_effect=OSError("disk full")):
            self.assertFalse(self.profile.unlock_world("k2"))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.profile.balance, 500)
        self.assertFalse(self.profile.is_world_unlocked("k2"))
        self.assertTrue(self.profile.unlock_world("k2"))
        self.assertEqual(ProgressStore(self.path).balance, 0)

    def test_two_windows_cannot_spend_the_same_balance(self):
        self.earn(100)
        second = ProgressStore(self.path)
        first_ready, release = Event(), Event()
        original_replace = os.replace

        def pause_before_replace(source, target):
            first_ready.set()
            if not release.wait(5):
                raise TimeoutError("Første vindu ble stående i lagring")
            original_replace(source, target)

        with ThreadPoolExecutor(max_workers=1) as pool, patch("game.progress.os.replace", pause_before_replace):
            first = pool.submit(self.profile.unlock_world, "kilimanjaro")
            try:
                self.assertTrue(first_ready.wait(5))
                self.assertFalse(second.buy_upgrade("ridge", "engine"))
            finally:
                release.set()
            self.assertTrue(first.result())
        self.assertFalse(second.buy_upgrade("ridge", "engine"))
        restored = ProgressStore(self.path)
        self.assertEqual(restored.balance, 0)
        self.assertTrue(restored.is_world_unlocked("kilimanjaro"))
        self.assertEqual(restored.upgrades_for("ridge")["engine"], 0)
