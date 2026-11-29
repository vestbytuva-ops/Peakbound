import os
import unittest
from collections import defaultdict

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game.terrain import Terrain
from game.vehicle import Vehicle


class FleetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((16, 16))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def test_both_cars_can_drive_out_of_spawn_on_fjellveien(self):
        terrain = Terrain("fjellveien")
        for model in ("rally", "formel"):
            with self.subTest(model=model):
                car = Vehicle(150, terrain.height_at(150), model)
                car.snap_to_ground(terrain)
                self.assertTrue(car.grounded)
                for x, y in car.wheels:
                    self.assertAlmostEqual(y + car.wheel_radius, terrain.height_at(x), delta=1)
                keys = defaultdict(bool, {pg.K_RIGHT: True})
                for _ in range(240):
                    car.update(1 / 120, keys, terrain)
                self.assertGreater(car.x, 400)
                self.assertGreater(car.speed, 200)

    def test_replay_uses_the_same_body_and_hubs_but_draws_translucently(self):
        for model in ("rally", "formel"):
            with self.subTest(model=model):
                car = Vehicle(96, 90, model)
                player = pg.Surface((192, 150), pg.SRCALPHA)
                ghost = pg.Surface(player.get_size(), pg.SRCALPHA)
                pose = car.pose()
                car.draw_pose(player, 0, pose)
                car.draw_pose(ghost, 0, pose, ghost=True)
                self.assertEqual(player.get_bounding_rect(), ghost.get_bounding_rect())
                for x, y in car.wheels:
                    hub = (round(x), round(y))
                    self.assertEqual(player.get_at(hub).a, 255)
                    self.assertGreater(ghost.get_at(hub).a, 0)
                    self.assertLess(ghost.get_at(hub).a, 255)
