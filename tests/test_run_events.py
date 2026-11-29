import os
import unittest
from collections import defaultdict

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game.run import Run
from game.terrain import Terrain


class RunFeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((16, 16))
        cls.terrain = Terrain("everest")

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def new_run(self, mode="free"):
        self.events = []
        return Run(self.terrain, "everest", mode, "ridge", {},
                   on_feedback=lambda *event: self.events.append(event))

    def advance(self, run, steps=1):
        keys = defaultdict(bool)
        for _ in range(steps):
            run.step(1 / 120, keys)

    def test_pickups_report_credited_amount_once_at_the_item(self):
        run = self.new_run()
        car = run.vehicle
        car.x = 490
        car.y = self.terrain.height_at(car.x) - 120
        self.advance(run)
        self.assertEqual(self.events, [])
        car.snap_to_ground(self.terrain)
        self.advance(run, 4)
        self.assertEqual(self.events, [("coin", 490, self.terrain.height_at(490) - 37, 5)])
        self.assertEqual(run.coins, 5)

        car.x = 1580
        car.snap_to_ground(self.terrain)
        run.fuel = run.capacity - 3
        self.advance(run)
        self.assertEqual(run.fuel, run.capacity)
        self.advance(run, 4)
        self.assertEqual(len(self.events), 2)
        kind, x, y, amount = self.events[1]
        self.assertEqual((kind, x, y), ("fuel", 1580, self.terrain.height_at(1580) - 27))
        self.assertAlmostEqual(amount, 3 + 0.8 / 120)

    def test_landing_fires_once_per_jump_and_preserves_package_damage(self):
        for mode in ("free", "post"):
            with self.subTest(mode=mode):
                run = self.new_run(mode)
                self.advance(run, 50)
                run.vehicle.velocity.y = -34
                self.advance(run, 100)
                self.assertEqual(self.events, [])
                for lift in (125, 310):
                    run.vehicle.velocity.y = -lift
                    self.advance(run, 180)
                self.assertEqual([event[0] for event in self.events], ["landing", "landing"])
                soft, hard = self.events
                self.assertGreater(soft[3], 0)
                self.assertLess(soft[3], hard[3])
                self.assertLessEqual(hard[3], 1)
                for _, x, y, _ in self.events:
                    self.assertEqual(y, self.terrain.height_at(x))
                self.assertEqual(run.package_health, 1 if mode == "post" else 0)
