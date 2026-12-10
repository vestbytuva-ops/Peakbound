from dataclasses import dataclass
from math import cos, isfinite

import pygame as pg

from game.cargo import Cargo
from game.chase import Chase
from game.progress import UPGRADE_COSTS
from game.replay import ReplayRecorder
from game.vehicle import Vehicle
from game.road import TerrainConfig


START_X = 150
PIXELS_PER_METRE = TerrainConfig.pixels_per_metre
SECTOR_WIDTH = 2400
POST_SPACING = 2100
POST_BONUS = 10
GIFT_CAPACITY = 2
HARD_LANDING = 195
MIN_LANDING_AIRTIME = 0.12
MIN_LANDING_IMPACT = 70  # Innkommende fart mot bakken i piksler per sekund.
HEAD_CRASH = "Føreren traff bakken med hodet"
CHASE_CAUGHT = "Skjelettene tok deg"
GIFTS_LOST = "Du mistet alle gavene"


@dataclass(frozen=True)
class Pickup:
    kind: str
    x: int
    y: float


class Run:
    def __init__(self, terrain, world_id, mode, vehicle_id, upgrades, on_feedback=None):
        self.terrain = terrain
        self.pixels_per_metre = terrain.config.pixels_per_metre
        self.world_id = world_id
        self.mode = mode
        self.vehicle_id = vehicle_id
        self.on_feedback = on_feedback
        self.vehicle = Vehicle(
            START_X, terrain.height_at(START_X), vehicle_id, upgrades,
            course_version=terrain.course_version,
            gravity=terrain.config.gravity,
        )
        self.vehicle.snap_to_ground(terrain)
        self.capacity = 60 + 12 * upgrades.get("tank", 0)
        self.fuel = self.capacity
        self.pedal_down = False
        self.distance = 0.0
        self.coins = 0
        self.deliveries = 0
        self.elapsed = 0.0
        self.reason = None
        self.chase = None
        if mode == "escape":
            max_engine_speed = self.vehicle.spec.speed_for_engine(len(UPGRADE_COSTS))
            self.chase = Chase(START_X, max_engine_speed)
        self.cargo = Cargo() if mode == "post" and terrain.course_version >= 4 else None
        self.package_health = GIFT_CAPACITY if mode == "post" else 0
        self.last_post = set()
        self.airtime = 0.0
        self.rollover_time = 0.0
        self.refuel_amount = 0.0
        self.refuel_until = 0.0
        self.pickups = {}
        self.collected = set()
        self.recorder = ReplayRecorder()
        self.recorder.capture(0, self.vehicle.pose())

    @property
    def score(self):
        return int(self.distance) + self.coins * 5

    def _spawn_sector(self, sector):
        base = sector * SECTOR_WIDTH
        items = []
        for start in (490, 1080, 1900):
            for gap in (0, 68, 136):
                x = base + start + gap
                y = self.terrain.height_at(x)
                if isfinite(y):
                    items.append(Pickup("coin", x, y - 37))
        fuel_x = self.terrain.landmark_x(base + 1580)
        items.append(Pickup("fuel", fuel_x, self.terrain.height_at(fuel_x) - 27))
        return items

    def nearby_pickups(self, left, right):
        sectors = range(max(0, int(left // SECTOR_WIDTH)), max(0, int(right // SECTOR_WIDTH) + 1))
        for index in tuple(self.pickups):
            if index not in sectors:
                del self.pickups[index]
        for index in sectors:
            if index not in self.pickups:
                self.pickups[index] = self._spawn_sector(index)
            for item in self.pickups[index]:
                if left <= item.x <= right and (item.kind, item.x) not in self.collected:
                    yield item

    def nearby_posts(self, left, right):
        if self.mode == "post":
            # En hytte ved en bro kan flyttes inn i dette området fra begge sider.
            first = max(1, int(left // POST_SPACING) - 1)
            last = int(right // POST_SPACING) + 1
            for number in range(first, last + 1):
                x = self.terrain.landmark_x(POST_SPACING * number, margin=65)
                if left <= x <= right:
                    yield x

    def _collect(self):
        car = self.vehicle
        # Nærhet rundt karosseriet tar med både landinger og rolig kjøring.
        for item in list(self.nearby_pickups(car.x - 54, car.x + 54)):
            if abs(item.y - (car.y - 10)) <= 35:
                self.collected.add((item.kind, item.x))
                if item.kind == "coin":
                    amount = 5
                    self.coins += amount
                else:
                    amount = min(24, self.capacity - self.fuel)
                    self.fuel += amount
                    if amount >= 0.5:
                        self.refuel_amount = amount
                        self.refuel_until = self.elapsed + 1.5
                if self.on_feedback and amount > 0:
                    self.on_feedback(item.kind, item.x, item.y, amount)

    def _update_landing(self, dt):
        car = self.vehicle
        if not car.grounded:
            self.airtime += dt
            return
        if self.airtime > MIN_LANDING_AIRTIME:
            if self.cargo is None and car.landing_impact >= HARD_LANDING and self.package_health:
                self.package_health -= 1
            if self.on_feedback and car.landing_impact >= MIN_LANDING_IMPACT:
                # Velg hjulet nærmest bakken, også når bare ett hjul tar landingen.
                wheel_x, _ = min(car.wheels, key=lambda wheel: self.terrain.height_at(wheel[0]) - wheel[1])
                strength = min(1.0, car.landing_impact / (2 * HARD_LANDING))
                self.on_feedback("landing", wheel_x, self.terrain.height_at(wheel_x), strength)
        self.airtime = 0.0

    def _update_post(self):
        if not self.package_health:
            return
        car = self.vehicle
        for x in self.nearby_posts(car.x - 36, car.x + 36):
            if x in self.last_post or abs(self.terrain.height_at(x) - car.y) > 86:
                continue
            self.last_post.add(x)
            self.deliveries += 1
            self.coins += POST_BONUS
            self.package_health = GIFT_CAPACITY
            if self.cargo:
                self.cargo.reset()
            if self.on_feedback:
                self.on_feedback("coin", x, self.terrain.height_at(x) - 68, POST_BONUS)

    def step(self, dt, keys):
        if self.reason:
            return
        self.vehicle.update(dt, keys, self.terrain)
        self.elapsed += dt
        self.distance = max(self.distance, (self.vehicle.x - START_X) / self.pixels_per_metre)
        self.pedal_down = keys[pg.K_d] or keys[pg.K_RIGHT] or keys[pg.K_a] or keys[pg.K_LEFT]
        burn = (0.8 + 1.8 * self.pedal_down) * self.vehicle.spec.fuel_use
        self.fuel = max(0, self.fuel - burn * dt)
        self._collect()
        self._update_landing(dt)
        car = self.vehicle
        if self.mode == "post":
            if self.cargo and self.package_health and self.cargo.update(dt, car):
                self.package_health -= 1
            self._update_post()
        caught = self.chase and self.chase.update(dt, self.elapsed, car.x, self.distance)
        overturned = cos(car.angle) < -0.5 and car.body_contact
        self.rollover_time = self.rollover_time + dt if overturned else max(0, self.rollover_time - dt)
        if car.y > self.terrain.config.fall_y:
            self.reason = "Bilen falt i juvet"
        elif car.head_contact:
            self.reason = HEAD_CRASH
        elif self.mode == "post" and not self.package_health:
            self.reason = GIFTS_LOST
        elif self.rollover_time >= 0.75:
            self.reason = "Bilen veltet"
        elif self.fuel <= 0:
            self.reason = "Tom for drivstoff"
        elif caught:
            self.reason = CHASE_CAUGHT
        self.recorder.capture(self.elapsed, car.pose())
