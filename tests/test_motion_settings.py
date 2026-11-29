import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from game.progress import ProgressStore


class EffectPreferenceTests(unittest.TestCase):
    def test_old_profile_keeps_its_progress_and_remembers_new_settings(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            path.write_text('{"version":1,"name":"Tuva","balance":90}', encoding="utf-8")
            profile = ProgressStore(path)
            self.assertIsNone(profile.error)
            self.assertTrue(profile.effects.sound_enabled)
            for strength in (100, 0, 25, 50, 75):
                self.assertTrue(profile.cycle_shake())
                self.assertEqual(profile.effects.shake_strength, strength)
            self.assertTrue(profile.toggle_motion())
            self.assertTrue(profile.toggle_sound())
            self.assertTrue(profile.buy_upgrade("ridge", "engine"))

            restored = ProgressStore(path)
            self.assertEqual((restored.name, restored.balance, restored.upgrades_for("ridge")["engine"]),
                             ("Tuva", 50, 1))
            self.assertEqual(restored.effects, profile.effects)
            self.assertTrue(restored.effects.reduced_motion)
            self.assertFalse(restored.effects.sound_enabled)
            self.assertTrue(restored.toggle_motion())
            self.assertFalse(restored.effects.reduced_motion)
            self.assertEqual(restored.effects.shake_strength, 75)

    def test_another_game_window_cannot_overwrite_recent_settings(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            first = ProgressStore(path)
            second = ProgressStore(path)
            self.assertTrue(first.toggle_sound())
            self.assertFalse(second.cycle_shake())
            self.assertEqual(second.effects.shake_strength, 75)
            self.assertFalse(ProgressStore(path).effects.sound_enabled)

    def test_invalid_setting_does_not_discard_valid_ones(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            data = {"effects": {"shake_strength": 110, "reduced_motion": True, "sound_enabled": "off"}}
            path.write_text(json.dumps(data), encoding="utf-8")
            restored = ProgressStore(path)
            self.assertEqual(restored.effects.shake_strength, 75)
            self.assertTrue(restored.effects.reduced_motion)
            self.assertTrue(restored.effects.sound_enabled)
            self.assertTrue(restored.toggle_sound())
            self.assertEqual(json.loads(next(path.parent.glob("*.bak")).read_text()), data)
