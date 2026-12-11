from dataclasses import dataclass
from math import atan, copysign, cos, remainder, tau

from game.cargo import Cargo
from game.chase import Chase
from game.progress import UPGRADE_COSTS
from game.replay import ReplayRecorder
from game.vehicle import DrivingInput, Vehicle


START_X = 150
PIXELS_PER_METRE = 20
SECTOR_WIDTH = 2400
COIN_VALUE = 5
FLIP_REWARD = 10
POST_SPACING = 2100
GIFT_CAPACITY = 2
POST_GOAL = 5
HARD_LANDING = 195
MIN_LANDING_AIRTIME = 0.12
MIN_LANDING_IMPACT = 70  # Innkommende fart mot bakken i piksler per sekund.
ROLLOVER_DELAY = 0.75
FUEL_LIMIT_VERSION = 17
FUEL_END_VERSION = 18
OUT_OF_FUEL = "Out of Fuel"


@dataclass(frozen=True)
class Pickup:
    kind: str
    x: int
    y: float


def post_goal_for(record):
    """En tidligere posttur slås ved å nå minst én hytte lenger."""
    if record and record.mode == "post":
        return max(POST_GOAL, record.deliveries + 1)
    return POST_GOAL


class Run:
    """Holder styr på bilen, belønningene og utfallet av én tur."""

    def __init__(self, terrain, world_id, mode, vehicle_id, upgrades,
                 on_feedback=None, *, post_goal=POST_GOAL):
        self.terrain = terrain
        self.world_id = world_id
        self.mode = mode
        self.vehicle_id = vehicle_id
        self.on_feedback = on_feedback
        self.vehicle = Vehicle(
            START_X, terrain.height_at(START_X), vehicle_id, upgrades,
            course_version=terrain.course_version,
        )
        self.vehicle.snap_to_ground(terrain)
        self.capacity = 60 + 12 * upgrades.get("tank", 0)
        self.fuel = self.capacity
        self.pedal_down = False
        self.throttle = 0
        self.distance = 0.0
        self.coins = 0
        self.flip_reward = 0
        self.flip_reward_until = 0.0
        self._flip_rotation = 0.0
        self._jump_flips = 0
        self.deliveries = 0
        self.post_goal = post_goal
        self.elapsed = 0.0
        self.reason = None
        self.chase = None
        if mode == "escape":
            max_engine_speed = self.vehicle.spec.speed_for_engine(len(UPGRADE_COSTS))
            self.chase = Chase(START_X, max_engine_speed)
        self.cargo = Cargo() if mode == "post" and terrain.course_version >= 4 else None
        self.gifts_left = GIFT_CAPACITY if mode == "post" else 0
        self.gift_lost_until = 0.0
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
    def current_distance(self):
        return (self.vehicle.x - START_X) / PIXELS_PER_METRE

    @property
    def engine_running(self):
        """Angir om motoren kan gi kraft på denne turen."""
        return self.fuel > 0 or (
            self.terrain.course_version < FUEL_LIMIT_VERSION
        )

    @property
    def post_complete(self):
        return self.mode == "post" and self.deliveries >= self.post_goal

    def _spawn_sector(self, sector):
        base = sector * SECTOR_WIDTH
        items = []
        for start in (490, 1080, 1900):
            for gap in (0, 68, 136):
                x = base + start + gap
                items.append(Pickup("coin", x, self.terrain.height_at(x) - 37))
        fuel_x = base + 1580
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
                    amount = COIN_VALUE
                    self.coins += amount
                else:
                    amount = min(24, self.capacity - self.fuel)
                    self.fuel += amount
                    if amount >= 0.5:
                        self.refuel_amount = amount
                        self.refuel_until = self.elapsed + 1.5
                if self.on_feedback and amount > 0:
                    self.on_feedback(item.kind, item.x, item.y, amount)

    def _update_flips(self, previous_angle):
        car = self.vehicle
        if car.body_contact or car.tumbling:
            self._jump_flips = None
        elif self._jump_flips is not None and (not car.grounded or self.airtime > 0):
            # Vinkelen hopper fra pi til -pi når bilen roterer forbi en halv runde.
            turn = remainder(car.angle - previous_angle, tau)
            if turn * self._flip_rotation < 0:
                self._flip_rotation = 0.0
            self._flip_rotation += turn
            if abs(self._flip_rotation) >= tau - 1e-9:
                self._jump_flips += 1
                self._flip_rotation -= copysign(tau, self._flip_rotation)

        if car.grounded:
            if self._jump_flips and cos(car.angle - atan(self.terrain.slope_at(car.x))) > 0.5:
                self.flip_reward = FLIP_REWARD * self._jump_flips
                self.coins += self.flip_reward
                self.flip_reward_until = self.elapsed + 1.2
            self._flip_rotation = 0.0
            self._jump_flips = 0

    def _update_landing(self, dt):
        car = self.vehicle
        if not car.grounded:
            self.airtime += dt
            return False
        landed = self.airtime > MIN_LANDING_AIRTIME
        self.airtime = 0.0
        if landed and self.on_feedback and car.landing_impact >= MIN_LANDING_IMPACT:
            # Velg hjulet nærmest bakken, også når bare ett hjul tar landingen.
            wheel_x, _ = min(car.wheels, key=lambda wheel: self.terrain.height_at(wheel[0]) - wheel[1])
            strength = min(1.0, car.landing_impact / (2 * HARD_LANDING))
            self.on_feedback("landing", wheel_x, self.terrain.height_at(wheel_x), strength)
        return landed and car.landing_impact >= HARD_LANDING

    def _update_post(self, dt, hard_landing):
        car = self.vehicle
        lost_gift = self.cargo.update(dt, car) if self.cargo else hard_landing
        if lost_gift:
            self.gifts_left -= 1
            self.gift_lost_until = self.elapsed + 1.5
            if self.gifts_left == 0:
                self._stop("All gifts lost")
                return
        for x in self.nearby_posts(car.x - 36, car.x + 36):
            if x in self.last_post or abs(self.terrain.height_at(x) - car.y) > 86:
                continue
            self.last_post.add(x)
            self.deliveries += 1
            if self.post_complete:
                self._stop("Mail run complete")
                return

    def _stop(self, reason):
        self.reason = reason
        self.pedal_down = False
        self.throttle = 0
        self.vehicle.velocity.update(0, 0)
        self.vehicle.angular_velocity = 0.0
        self.vehicle.wheel_speed = 0.0

    def step(self, dt, keys):
        if self.reason:
            return
        car = self.vehicle
        controls = DrivingInput.from_keys(keys)
        previous_angle = car.angle
        car.update(dt, controls, self.terrain,
                   engine_running=self.engine_running)
        self.elapsed += dt
        self._update_flips(previous_angle)
        self.distance = max(self.distance, self.current_distance)
        # Mål vinkelen mot bakken, slik at en bratt bakke kan kjøres normalt.
        on_roof = car.body_contact and (
            cos(car.angle - atan(self.terrain.slope_at(car.x))) < -0.5
        )
        self.rollover_time = self.rollover_time + dt if on_roof else 0.0
        if self.rollover_time >= ROLLOVER_DELAY:
            if self.mode == "post":
                # Sett bilen på hjul så spilleren kan fortsette med gavene som er igjen.
                car.snap_to_ground(self.terrain)
                self.rollover_time = 0.0
            else:
                self._stop("Car rolled over")
        self.recorder.capture(self.elapsed, car.pose())
        if self.reason:
            return

        self.pedal_down = controls.pedal_down
        self.throttle = controls.throttle
        burn = (0.8 + 1.8 * self.pedal_down) * car.spec.fuel_use
        self.fuel = max(0, self.fuel - burn * dt)
        self._collect()
        hard_landing = self._update_landing(dt)
        if self.mode == "post":
            self._update_post(dt, hard_landing)
        if self.chase and self.chase.update(dt, self.elapsed, car.x, self.distance):
            self._stop("The skeletons caught you")
        # Påfyll og fullførte leveringer teller før vi sjekker tanken.
        if (not self.reason and self.fuel == 0
                and self.terrain.course_version >= FUEL_END_VERSION):
            self._stop(OUT_OF_FUEL)
