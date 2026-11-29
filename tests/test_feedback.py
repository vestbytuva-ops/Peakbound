import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game.feedback import DriveFeedback


class FeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((128, 128))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def test_motor_keeps_playing_when_the_car_coasts_slowly(self):
        effects = DriveFeedback()
        self.assertIsNotNone(effects.engine)
        self.addCleanup(effects.stop_engine)

        effects.update_engine(90, True)
        accelerating = effects.engine.get_volume()
        self.assertEqual(effects.engine.get_num_channels(), 1)
        effects.update_engine(6, False)
        coasting = effects.engine.get_volume()
        self.assertEqual(effects.engine.get_num_channels(), 1)
        self.assertGreater(coasting, accelerating / 2)

        effects.update_engine(-6, False)
        self.assertEqual(effects.engine.get_volume(), coasting)
        self.assertEqual(effects.engine.get_num_channels(), 1)
        effects.update_engine(0, False)
        self.assertEqual(effects.engine.get_num_channels(), 0)

        effects.update_engine(6, False)
        effects.sound_enabled = False
        effects.update_engine(6, False)
        self.assertEqual(effects.engine.get_num_channels(), 0)

    def test_overlapping_landings_settle_and_reset(self):
        effects = DriveFeedback()
        effects.emit("landing", 64, 64, 0.8)
        effects.update(0.03)
        effects.emit("landing", 70, 64, 1.0)
        self.assertNotEqual(effects.camera_offset(100), 0)
        self.assertEqual(effects.camera_offset(0), 0)
        image = pg.Surface((128, 128), pg.SRCALPHA)
        effects.draw(image, 0)
        self.assertGreater(image.get_bounding_rect().width, 0)
        for _ in range(60):
            effects.update(1 / 60)
        self.assertEqual(effects.camera_offset(100), 0)
        image.fill((0, 0, 0, 0))
        effects.draw(image, 0)
        self.assertEqual(image.get_bounding_rect().width, 0)
        effects.emit("landing", 60, 64, 1.0)
        effects.reset()
        effects.update(1 / 60)
        self.assertEqual(effects.camera_offset(100), 0)
        effects.draw(image, 0)
        self.assertEqual(image.get_bounding_rect().width, 0)

    def test_reduced_motion_keeps_pickup_cue_stationary(self):
        effects = DriveFeedback()
        effects.reduced_motion = True
        effects.sound_enabled = False
        effects.emit("landing", 50, 64, 1.0)
        effects.update(0.03)
        self.assertEqual(effects.camera_offset(100), 0)
        for kind in ("coin", "fuel"):
            with self.subTest(kind=kind):
                effects.reset()
                image = pg.Surface((128, 128), pg.SRCALPHA)
                effects.emit(kind, 60, 64, 5)
                effects.draw(image, 0)
                first = image.get_bounding_rect()
                self.assertGreater(first.width, 0)
                effects.update(0.1)
                image.fill((0, 0, 0, 0))
                effects.draw(image, 0)
                self.assertEqual(image.get_bounding_rect(), first)
