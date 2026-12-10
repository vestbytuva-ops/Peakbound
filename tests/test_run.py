"""Tester for luftstyring, skjelettjakt og gavene i Fjellpost."""

import os
import unittest
from math import cos, pi

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game import CURRENT_COURSE_VERSION, speeds
from game.chase import Chase
from game.game import FIXED_STEP
from game.run import GIFT_CAPACITY, Run
from game.terrain import START_WORLD, Terrain


DRIVE_KEYS = (pg.K_LEFT, pg.K_RIGHT, pg.K_UP, pg.K_DOWN, pg.K_a, pg.K_d, pg.K_q, pg.K_e)


def drive(run, steps, key=None):
    keys = {button: button == key for button in DRIVE_KEYS}
    for _ in range(steps):
        run.step(FIXED_STEP, keys)


def drop_car(run):
    run.vehicle.y -= 120
    run.vehicle.grounded = False
    drive(run, 180)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((1, 1))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def test_air_turns_slow_down_when_the_key_is_released(self):
        terrain = Terrain(START_WORLD)
        for key, direction in ((pg.K_q, -1), (pg.K_e, 1)):
            with self.subTest(key=key):
                run = Run(terrain, START_WORLD, "free", "ridge", {})
                car = run.vehicle
                car.y -= 1500
                car.grounded = False
                drive(run, 120, key)
                rate = direction * car.angular_velocity
                self.assertGreater(rate, 0)
                self.assertLessEqual(rate, speeds.AIR_TURN_SPEED)
                drive(run, 30)
                self.assertLess(abs(car.angular_velocity), rate)

    def test_skeleton_speed_increases_to_its_limit(self):
        chase = Chase(150, max_engine_speed=600)
        self.assertEqual(chase.speed, speeds.SKELETON_START_SPEED)
        chase.update(FIXED_STEP, speeds.SKELETON_INTERVAL_SECONDS, 5000, 0)
        next_speed = speeds.SKELETON_START_SPEED + speeds.SKELETON_SPEED_INCREASE
        self.assertEqual(chase.speed, min(chase.max_speed, next_speed))
        chase.update(FIXED_STEP, 3600, 5000, 0)
        self.assertEqual(chase.speed, 600 * speeds.SKELETON_MAX_SPEED_RATIO)

    def test_reversing_into_skeletons_locks_all_controls(self):
        for version in range(1, CURRENT_COURSE_VERSION + 1):
            with self.subTest(version=version):
                terrain = Terrain(START_WORLD, version)
                run = Run(terrain, START_WORLD, "escape", "ridge", {})
                drive(run, 360, pg.K_LEFT)
                self.assertEqual(run.reason, "Skjelettene tok deg")
                car = run.vehicle
                self.assertEqual(car.velocity, (0, 0))
                self.assertEqual(car.angular_velocity, 0)
                self.assertEqual(car.wheel_speed, 0)
                self.assertFalse(run.pedal_down)
                stopped = car.pose(), run.elapsed
                for key in DRIVE_KEYS:
                    drive(run, 10, key)
                self.assertEqual((car.pose(), run.elapsed), stopped)

    def test_two_landings_and_a_delivery(self):
        for version in range(1, CURRENT_COURSE_VERSION + 1):
            with self.subTest(version=version):
                terrain = Terrain(START_WORLD, version)
                run = Run(terrain, START_WORLD, "post", "ridge", {})
                self.assertEqual(run.gifts_left, GIFT_CAPACITY)
                drop_car(run)
                self.assertEqual(run.gifts_left, GIFT_CAPACITY - 1)
                self.assertIsNone(run.reason)

                start_x = run.vehicle.x
                drive(run, 30, pg.K_RIGHT)
                self.assertGreater(run.vehicle.x, start_x)
                run.vehicle.x = next(run.nearby_posts(0, 4000))
                run.vehicle.snap_to_ground(terrain)
                drive(run, 4)
                self.assertEqual(run.deliveries, 1)
                self.assertEqual(run.gifts_left, GIFT_CAPACITY - 1)

                run.vehicle.x = start_x
                run.vehicle.snap_to_ground(terrain)
                drop_car(run)
                self.assertEqual(run.gifts_left, 0)
                self.assertEqual(run.reason, "Du mistet alle gavene")
                stopped = run.vehicle.pose()
                drive(run, 30, pg.K_LEFT)
                self.assertEqual(run.vehicle.pose(), stopped)

    def test_last_gift_lost_at_a_depot_cannot_count_as_a_delivery(self):
        terrain = Terrain(START_WORLD, 1)
        run = Run(terrain, START_WORLD, "post", "ridge", {})
        drop_car(run)
        run.vehicle.x = next(run.nearby_posts(0, 4000))
        run.vehicle.snap_to_ground(terrain)
        run._update_post(FIXED_STEP, hard_landing=True)
        self.assertEqual((run.gifts_left, run.deliveries), (0, 0))
        self.assertEqual(run.reason, "Du mistet alle gavene")

    def test_post_car_can_drive_after_rolling_onto_its_roof(self):
        for version in (1, CURRENT_COURSE_VERSION):
            with self.subTest(version=version):
                terrain = Terrain(START_WORLD, version)
                run = Run(terrain, START_WORLD, "post", "ridge", {})
                drop_car(run)
                car = run.vehicle
                car.angle += pi
                car.y = terrain.height_at(car.x) - 66
                car.grounded = False
                drive(run, 240)
                self.assertIsNone(run.reason)
                self.assertEqual(run.gifts_left, 1)
                self.assertGreater(cos(car.angle), 0)
                start_x = car.x
                drive(run, 30, pg.K_RIGHT)
                self.assertGreater(car.x, start_x)
