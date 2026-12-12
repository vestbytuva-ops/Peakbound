"""Run temporary driving checks without changing the player's saved run."""

from copy import deepcopy
from math import sqrt

import pygame as pg

from game.chase import CATCH_DISTANCE, GUARD_SIZE, Chase, car_hitbox
from game.run import SECTOR_WIDTH
from game.terrain import PIXELS_PER_METRE, START_X


def nearest_can(run):
    """Find the closest uncollected fuel can, including cans behind the car."""
    x = run.vehicle.x
    radius = SECTOR_WIDTH
    # Every sector has a can, but the player may have already taken several.
    while True:
        items = run.nearby_pickups(x - radius, x + radius)
        cans = (item for item in items if item.kind == "fuel")
        nearest = min(cans, key=lambda item: abs(item.x - x), default=None)
        if nearest:
            return nearest
        radius *= 2


class TestDrive:
    def __init__(self, run, camera):
        self.original = run
        self.camera_position = camera.x, camera.y
        self.hitboxes = False
        self.waiting = True

    def copy_run(self):
        # Share immutable artwork and the road. All changing gameplay state
        # belongs to the copy, including collected items and the replay.
        run = self.original
        shared = [run.terrain, run.on_feedback]
        shared.extend(v for v in vars(run.vehicle).values() if isinstance(v, pg.Surface))
        self.waiting = True
        trial = deepcopy(run, {id(value): value for value in shared})
        if trial.mode == "free":
            trial.chase = Chase(START_X, trial.vehicle, trial.terrain)
            trial.chase.size = 0
        return trial

    @staticmethod
    def _move(run, camera, x, speed):
        car = run.vehicle
        car.x = x
        car.snap_to_ground(run.terrain)
        car.velocity = pg.Vector2(1, run.terrain.slope_at(x)).normalize() * speed
        run.reset_flips()
        run.airtime = run.stopped_time = run.rollover_time = 0.0
        if run.cargo:
            run.reset_cargo()
        run.distance = run.current_distance
        if run.chase and run.chase.size:
            run.chase = Chase(x, car, run.terrain)
        camera.x = max(0, x - camera.width * 0.34)
        camera.y = max(min(0, car.y - camera.height * 0.54), car.y - camera.height * 0.69)

    def handle(self, key, run, camera):
        chase = run.chase
        if key == pg.K_F4 and chase:
            self.hitboxes = not self.hitboxes
            return
        if run.reason:
            return
        if key == pg.K_F2 and chase:
            x = round(run.vehicle.x) + 6 * PIXELS_PER_METRE
            guard = pg.Rect((0, 0), GUARD_SIZE)
            guard.midbottom = x, round(run.terrain.height_at(x))
            chase.guards.append(guard)
        elif key == pg.K_F3 and chase:
            chase.guards.clear()
            chase.size = 0
        elif key in (pg.K_F5, pg.K_F6):
            run.fuel = 0.05 if key == pg.K_F5 else run.capacity
            run.stopped_time = run.refuel_until = 0.0
        elif key == pg.K_F7:
            target = nearest_can(run).x
            x = target - 6 * PIXELS_PER_METRE
            # Give the test car enough momentum to coast uphill without an engine.
            rise = max(0, run.terrain.height_at(x) - run.terrain.height_at(target))
            speed = sqrt(340 ** 2 + 2 * run.vehicle.GRAVITY * rise)
            self._move(run, camera, x, speed)
        elif key == pg.K_F8:
            self._move(run, camera, START_X, 0)
        elif key == pg.K_F9 and run.mode == "post":
            run.lose_gift()
        else:
            return
        self.waiting = False

    def _draw_hitboxes(self, screen, run, camera_x, camera_y):
        offset = -round(camera_x), -round(camera_y)
        danger = (255, 90, 80)
        pg.draw.rect(screen, (125, 255, 182), car_hitbox(run.vehicle).move(offset), 2)
        if run.chase.size:
            edge = round(run.chase.front_x + CATCH_DISTANCE - camera_x)
            pg.draw.line(screen, danger, (edge, 0), (edge, screen.get_height()), 2)
        for guard in run.chase.guards:
            pg.draw.rect(screen, danger, guard.move(offset), 2)

    def draw(self, screen, run, text, camera_x, camera_y):
        if self.hitboxes and run.chase:
            self._draw_hitboxes(screen, run, camera_x, camera_y)
        car = run.vehicle
        delta = (nearest_can(run).x - car.x) / PIXELS_PER_METRE
        speed = car.velocity.length() / PIXELS_PER_METRE * 3.6
        gold = (241, 197, 103)
        controls = []
        if run.chase:
            controls.extend([("F2", "Spawn guard"), ("F3", "Clear all"), ("F4", "Hitboxes")])
        controls.extend([("F5", "Low fuel"), ("F6", "Fill tank"),
                         ("F7", "Roll to can"), ("F8", "Start line")])
        if run.mode == "post":
            controls.append(("F9", "Lose one gift"))
        controls.append(("R", "Reset test"))
        bottom = 138 + 24 * (len(controls) // 2)
        height = bottom + 24 if run.reason or self.waiting else bottom
        pg.draw.rect(screen, (26, 29, 35), (16, 16, 328, height - 16))
        text(screen, "Test drive", (30, 24), 19, gold, True)
        text(screen, "F1  Resume run", (330, 26), 16, gold, True, "topright")
        text(screen, f"Speed: {speed:.1f} km/h", (30, 54), 17)
        text(screen, f"Fuel: {run.fuel:.2f}", (186, 54), 17)
        text(screen, f"Distance: {run.current_distance:.1f} m", (30, 76), 17)
        direction = "ahead" if delta >= 0 else "behind"
        text(screen, f"Nearest can: {abs(delta):.1f} m {direction}", (30, 98), 17)
        pg.draw.line(screen, (93, 105, 120), (30, 126), (330, 126))
        for index, (key, label) in enumerate(controls):
            x, y = 30 + 156 * (index % 2), 132 + 24 * (index // 2)
            text(screen, key, (x, y), 16, gold, True)
            text(screen, label, (x + 33, y), 17)
        if run.reason or self.waiting:
            message = run.reason or "Press a control to begin"
            color = (247, 126, 109) if run.reason else gold
            text(screen, message, (30, bottom - 5), 17, color, True)
