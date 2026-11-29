import os
import unittest
from collections import defaultdict
from math import pi

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game.run import HEAD_CRASH, Run
from game.terrain import Terrain
from game.vehicle import VEHICLES


class HeadContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((16, 16))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def drop(self, run, x, clearance, angle=pi):
        car = run.vehicle
        car.x = x
        car.y = run.terrain.height_at(x) - clearance
        car.angle = angle
        car.grounded = False
        car.velocity.update(0, 330)
        return car

    def test_head_first_landing_ends_the_run_in_every_course_version(self):
        keys = defaultdict(bool)
        for course_version in (1, 2, 3):
            for model in VEHICLES:
                with self.subTest(course_version=course_version, model=model):
                    terrain = Terrain("fjellveien", course_version)
                    run = Run(terrain, "fjellveien", "free", model, {})
                    car = self.drop(run, 150, 98)
                    run.step(1 / 120, keys)
                    self.assertIsNone(run.reason)
                    self.assertFalse(car.head_contact)
                    while run.reason is None and run.elapsed < 0.25:
                        run.step(1 / 120, keys)
                    self.assertTrue(car.head_contact)
                    self.assertEqual(run.reason, HEAD_CRASH)
                    self.assertLess(run.elapsed, 0.25)
                    end = run.elapsed, car.pose()
                    run.step(1 / 120, keys)
                    self.assertEqual((run.elapsed, car.pose()), end)

    def test_deck_counts_as_ground(self):
        terrain = Terrain("fjellveien")
        run = Run(terrain, "fjellveien", "post", "tinde", {})
        self.assertIsNotNone(terrain.bridge_at(2240))
        self.drop(run, 2240, 62, pi - 0.24)
        for _ in range(12):
            run.step(1 / 120, defaultdict(bool))
            if run.reason:
                break
        self.assertEqual(run.reason, HEAD_CRASH)

    def test_hard_wheel_contact_does_not_count_as_a_head_crash(self):
        terrain = Terrain("fjellveien")
        run = Run(terrain, "fjellveien", "free", "ridge", {})
        car = self.drop(run, 150, 28, 0)
        for _ in range(15):
            run.step(1 / 120, defaultdict(bool))
        self.assertTrue(car.grounded)
        self.assertFalse(car.head_contact)
        self.assertIsNone(run.reason)
