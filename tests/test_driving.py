import os
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game import CURRENT_COURSE_VERSION
from game.game import Game
from game.terrain import START_WORLD
from game.vehicle import Vehicle


class FlatRoad:
    def height_at(self, x):
        return 505

    def slope_at(self, x):
        return 0


class DrivingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((16, 16))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def test_airborne_pedals_only_change_pitch_in_the_new_rules(self):
        for version in (1, 2, 3):
            for key, direction in ((pg.K_RIGHT, -1), (pg.K_LEFT, 1)):
                with self.subTest(course=version, pedal=key):
                    car = Vehicle(150, 0, course_version=version)
                    keys = defaultdict(bool, {key: True})
                    road = FlatRoad()
                    for _ in range(48):
                        car.update(1 / 120, keys, road)
                    self.assertFalse(car.grounded)
                    self.assertAlmostEqual(car.x, 150)
                    if version == 3:
                        self.assertGreater(direction * car.angle, 0.1)
                    else:
                        self.assertEqual(car.angle, 0)

    def test_releasing_gas_keeps_the_car_rolling(self):
        car = Vehicle(150, 505)
        road = FlatRoad()
        car.snap_to_ground(road)
        for _ in range(180):
            car.update(1 / 120, defaultdict(bool, {pg.K_RIGHT: True}), road)
        initial_x, initial_speed = car.x, car.speed
        for _ in range(120):
            car.update(1 / 120, defaultdict(bool), road)
        self.assertGreater(car.x, initial_x + initial_speed * 0.8)
        self.assertLess(car.speed, initial_speed)

    def test_racing_a_saved_run_restores_its_rules(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            game = Game(1280, 720, path)
            for version in (1, 2, 3):
                with self.subTest(course=version):
                    run = game.progress.save_run(START_WORLD, "free", "ridge", 0, 0, 0, 1,
                                                 "Avsluttet", [[0, 150, 492, 0, 0]], course_version=version)
                    game = Game(1280, 720, path)
                    game.action("select:" + run.id)
                    game.start_run()
                    self.assertEqual(game.terrain.course_version, version)
                    self.assertIsNotNone(game.ghost)
            game.action("ghost_off")
            game.start_run()
            self.assertEqual(game.terrain.course_version, CURRENT_COURSE_VERSION)
            self.assertIsNone(game.ghost)
