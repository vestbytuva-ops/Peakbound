import os
import unittest
from collections import defaultdict

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game.game import FIXED_STEP
from game.progress import UPGRADE_COSTS
from game.run import Run
from game.terrain import START_WORLD, Terrain


class MountainPassTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((1, 1))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def test_first_pass_rewards_a_garage_upgrade(self):
        terrain = Terrain(START_WORLD)
        gas = defaultdict(bool, {pg.K_d: True})
        # Ved 260 meter har bilen passert brua og begynt på utforkjøringen.
        for upgrade in (None, "engine", "grip"):
            with self.subTest(upgrade=upgrade):
                levels = {upgrade: 1} if upgrade else {}
                run = Run(terrain, START_WORLD, "free", "ridge", levels)
                for _ in range(round(22 / FIXED_STEP)):
                    run.step(FIXED_STEP, gas)
                    if run.reason or run.distance >= 260:
                        break
                self.assertIsNone(run.reason)
                if upgrade:
                    self.assertGreaterEqual(run.distance, 260)
                else:
                    self.assertLess(run.distance, 230)
                    self.assertGreaterEqual(run.coins, UPGRADE_COSTS[0])
