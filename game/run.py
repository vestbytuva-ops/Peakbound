from dataclasses import dataclass
from math import atan, copysign, cos, radians, remainder, tau
import random

from game.cargo import BOUNCING_GIFTS_VERSION, Cargo, LegacyCargo
from game.chase import Chase
from game.replay import ReplayRecorder
from game.terrain import MOUNTAIN_ROUTE_VERSION, PIXELS_PER_METRE, ROADSIDE_VERSION, START_X
from game.vehicle import DrivingInput, Vehicle


SECTOR_WIDTH = 2400
STEEP_GRADE = 1.2
PICKUP_REACH = 54
STOP_SPEED = 0.25 * PIXELS_PER_METRE
STOP_DELAY = 2.0
COIN_VALUE = 5
FLIP_REWARD = 10
FLIP_LANDING_TIME = 0.55
FLIP_LANDING_MARGIN = radians(20)
POST_SPACING = 2100
GIFT_CAPACITY = 2
HARD_LANDING = 195
MIN_LANDING_AIRTIME = 0.12
MIN_LANDING_IMPACT = 70  # Speed toward the ground in pixels per second.
ROLLOVER_DELAY = 0.75
FUEL_LIMIT_VERSION = 17
FUEL_END_VERSION = 18
OUT_OF_FUEL = "Out of Fuel"
CAUGHT = "The skeletons caught you"


@dataclass(frozen=True)
class Pickup:
    kind: str
    x: int
    y: float


class Run:
    """Track the car, rewards, and outcome of a single run."""

    def __init__(self, terrain, world_id, mode, vehicle_id, upgrades,
                 on_feedback=None):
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
        self.stopped_time = 0.0
        self.pedal_down = False
        self.throttle = 0
        self.distance = 0.0
        self.coins = 0
        self.flip_name = ""
        self.flip_reward = 0
        self.flip_reward_until = 0.0
        self._takeoff_angle = 0.0
        self._flip_rotation = 0.0
        self._jump_flips = []
        self._landing_deadline = 0.0
        self.delivered_posts = set()
        self.elapsed = 0.0
        self.reason = None
        self.chase = Chase(START_X, self.vehicle, terrain) if mode == "escape" else None
        self.gifts_left = GIFT_CAPACITY if mode == "post" else 0
        self.reset_cargo()
        self.gift_lost_until = 0.0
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
        return max(0.0, (self.vehicle.x - START_X) / PIXELS_PER_METRE)

    @property
    def engine_running(self):
        """Return whether the engine can provide power on this run."""
        return self.fuel > 0 or (
            self.terrain.course_version < FUEL_LIMIT_VERSION
        )

    @property
    def deliveries(self):
        return len(self.delivered_posts)

    def _spawn_sector(self, sector):
        base = sector * SECTOR_WIDTH
        if self.terrain.course_version >= MOUNTAIN_ROUTE_VERSION:
            return self._mountain_pickups(base)
        items = []
        for start in (490, 1080, 1900):
            for gap in (0, 68, 136):
                x = base + start + gap
                items.append(Pickup("coin", x, self.terrain.height_at(x) - 37))
        fuel_x = base + 1580
        items.append(Pickup("fuel", fuel_x, self.terrain.height_at(fuel_x) - 27))
        return items

    def _fuel_stop(self, base, rng):
        candidates = (base + rng.randint(1250, 1750) for _ in range(7))
        return min(candidates, key=lambda x: abs(self.terrain.slope_at(x)))

    def _mountain_pickups(self, base):
        """Keep the same coins and fuel stops on every visit to a sector."""
        road = self.terrain
        rng = random.Random(road.world.seed + base)
        fuel = self._fuel_stop(base, rng)
        items = [Pickup("fuel", fuel, road.height_at(fuel) - 27)]
        # Look for a crest in each gap and leave room for the widest coin group.
        middle = (base + fuel) // 2
        groups = []
        for low, high in ((base + 360, middle - 150), (middle + 150, fuel - 180),
                          (fuel + 180, base + SECTOR_WIDTH - 160)):
            crest = next((x for x in range(low, high, 40)
                          if road.slope_at(x - 80) < -0.14 and road.slope_at(x + 80) > 0.14), None)
            groups.append((crest or rng.randint(low, high), crest is not None))
        # Give the longest line of coins to a jump, or a random stretch of road.
        rng.shuffle(groups)
        groups.sort(key=lambda group: group[1])
        for count, (center, crest) in enumerate(groups, start=2):
            spacing = rng.randint(60, 80)
            for i in range(count):
                t = i / (count - 1)
                x = center + round((t - 0.5) * (count - 1) * spacing)
                lift = 88 * t * (1 - t) if crest else 0
                items.append(Pickup("coin", x, road.height_at(x) - 37 - lift))
        if base and road.course_version >= ROADSIDE_VERSION:
            # Check the whole gap, including the part in the previous sector.
            previous = base - SECTOR_WIDTH
            start = self._fuel_stop(previous, random.Random(road.world.seed + previous))
            gap = range(start, fuel, PIXELS_PER_METRE)
            if any(abs(road.slope_at(x)) >= STEEP_GRADE for x in gap):
                # Keep both new gaps between 40 and 80 metres, clear of coins.
                stop = min(range(base + 150, base + 181, 10), key=lambda x: abs(road.slope_at(x)))
                items.append(Pickup("fuel", stop, road.height_at(stop) - 27))
        return items

    def nearby_pickups(self, left, right):
        sectors = range(max(0, int(left // SECTOR_WIDTH)), max(0, int(right // SECTOR_WIDTH) + 1))
        for index in tuple(self.pickups):
            # Keep adjacent sectors for the wider view drawn between physics steps.
            if index < sectors.start - 1 or index > sectors.stop:
                del self.pickups[index]
        for index in sectors:
            if index not in self.pickups:
                self.pickups[index] = self._spawn_sector(index)
            for item in self.pickups[index]:
                if left <= item.x <= right and (item.kind, item.x) not in self.collected:
                    yield item

    def nearby_posts(self, left, right):
        if self.mode == "post":
            # A bridge can shift a cabin into range from either side.
            first = max(1, int(left // POST_SPACING) - 1)
            last = int(right // POST_SPACING) + 1
            for number in range(first, last + 1):
                x = self.terrain.landmark_x(POST_SPACING * number, margin=65)
                if left <= x <= right:
                    yield x

    def _collect(self):
        car = self.vehicle
        # Allow pickup on both a low landing and a slow drive past.
        for item in list(self.nearby_pickups(car.x - PICKUP_REACH, car.x + PICKUP_REACH)):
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

    def _check_fuel(self, dt):
        """Allow a car with an empty tank to coast all the way to a fuel can."""
        version = self.terrain.course_version
        if self.fuel > 0 or version < FUEL_END_VERSION:
            self.stopped_time = 0.0
            return
        if version < ROADSIDE_VERSION:
            self._stop(OUT_OF_FUEL)
            return

        car = self.vehicle
        if not (car.grounded or car.body_contact) or car.velocity.length() >= STOP_SPEED:
            self.stopped_time = 0.0
            return
        self.stopped_time += dt
        if self.stopped_time >= STOP_DELAY - 1e-9 and not self._can_reach_fuel():
            self._stop(OUT_OF_FUEL)

    def _can_reach_fuel(self):
        car = self.vehicle
        if abs(car.speed) <= 0.1:
            return False
        # With exponential rolling drag, speed / drag is the remaining coast
        # distance on level ground. Check both directions, including rollback.
        surface = self.terrain.surface_at(car.x)
        drag = car.SURFACE_DRAG.get(surface, car.ROLLING_DRAG)
        coast = abs(car.speed) / drag
        if car.speed * self.terrain.slope_at(car.x) > 0:
            # Gravity can keep a slow car moving downhill past the flat-road limit.
            coast = max(coast, 6 * PIXELS_PER_METRE)
        reach = PICKUP_REACH + coast
        nearby = self.nearby_pickups(car.x - reach, car.x + reach)
        return any(item.kind == "fuel" and (item.x - car.x) * car.speed > 0
                   for item in nearby)

    def _track_air_turn(self, previous_angle):
        if not self.airtime:
            self._takeoff_angle = previous_angle
        # Unwrap the angle so a correction only subtracts from the turn.
        self._flip_rotation += remainder(self.vehicle.angle - previous_angle, tau)
        if abs(self._flip_rotation) < tau - 1e-9:
            if not self.vehicle.grounded or abs(self._flip_rotation) <= tau / 2:
                return
            # A car jumping uphill can land facing downhill after a full flip.
            landing_angle = atan(self.terrain.slope_at(self.vehicle.x))
            turn = self._flip_rotation + self._takeoff_angle - landing_angle
            if abs(turn) < tau - FLIP_LANDING_MARGIN:
                return
        name = "Backflip" if self._flip_rotation < 0 else "Frontflip"
        self._jump_flips.append(name)
        self._flip_rotation -= copysign(tau, self._flip_rotation)

    def _update_flips(self, previous_angle):
        """Pay for airborne turns once the car lands on its wheels."""
        car = self.vehicle
        if not self._landing_deadline:
            if car.grounded and not self.airtime:
                return
            if not car.tumbling:
                self._track_air_turn(previous_angle)
            if not car.grounded and not car.body_contact:
                return
            self._flip_rotation = 0.0
            if not self._jump_flips:
                return
            self._landing_deadline = self.elapsed + FLIP_LANDING_TIME

        # Freeze the count on first contact and let a one-wheel landing settle.
        alignment = cos(car.angle - atan(self.terrain.slope_at(car.x)))
        if self.elapsed <= self._landing_deadline and not self.rollover_time:
            if not car.grounded or car.tumbling or alignment <= 0.5:
                return
            count = len(self._jump_flips)
            self.flip_name = self._jump_flips[0] if count == 1 else f"{count} flips"
            self.flip_reward = FLIP_REWARD * count
            self.coins += self.flip_reward
            self.flip_reward_until = self.elapsed + 1.2
        self.reset_flips()

    def reset_flips(self):
        self._jump_flips.clear()
        self._landing_deadline = 0.0
        self._flip_rotation = 0.0

    def _update_landing(self, dt):
        car = self.vehicle
        if not car.grounded:
            self.airtime += dt
            return False
        landed = self.airtime > MIN_LANDING_AIRTIME
        self.airtime = 0.0
        if landed and self.on_feedback and car.landing_impact >= MIN_LANDING_IMPACT:
            # Use the closest wheel when one wheel touches down first.
            wheel_x, _ = min(car.wheels, key=lambda wheel: self.terrain.height_at(wheel[0]) - wheel[1])
            strength = min(1.0, car.landing_impact / (2 * HARD_LANDING))
            self.on_feedback("landing", wheel_x, self.terrain.height_at(wheel_x), strength)
        return landed and car.landing_impact >= HARD_LANDING

    def reset_cargo(self):
        """Place the remaining gifts on the bed using this run's rules."""
        self.cargo = None
        if self.gifts_left and self.terrain.course_version >= BOUNCING_GIFTS_VERSION:
            self.cargo = Cargo(self.gifts_left, self.terrain)
        elif self.gifts_left and self.terrain.course_version >= 4:
            self.cargo = LegacyCargo()

    def lose_gift(self):
        if self.gifts_left:
            self.gifts_left -= 1
            self.gift_lost_until = self.elapsed + 1.5
            if self.gifts_left == 0:
                self._stop("All gifts lost")
            elif isinstance(self.cargo, Cargo):
                self.reset_cargo()

    def _update_post(self, dt, hard_landing):
        car = self.vehicle
        lost_gift = self.cargo.update(dt, car) if self.cargo else hard_landing
        if lost_gift:
            self.lose_gift()
            if self.reason:
                return
        for x in self.nearby_posts(car.x - 36, car.x + 36):
            # Count each cabin once, even if the car rolls back past it.
            if abs(self.terrain.height_at(x) - car.y) <= 86:
                self.delivered_posts.add(x)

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
        self.distance = max(self.distance, self.current_distance)
        # Measure tilt against the road to allow steep climbs.
        on_roof = car.body_contact and (
            cos(car.angle - atan(self.terrain.slope_at(car.x))) < -0.5
        )
        self.rollover_time = self.rollover_time + dt if on_roof else 0.0
        self._update_flips(previous_angle)
        if self.rollover_time >= ROLLOVER_DELAY:
            if self.mode == "post":
                # Right the car so the remaining gifts can still be delivered.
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
        if self.chase and self.chase.update(dt, self.elapsed, car, self.distance):
            self._stop(CAUGHT)
        # Count fuel pickups and deliveries before checking the tank.
        if not self.reason:
            self._check_fuel(dt)
