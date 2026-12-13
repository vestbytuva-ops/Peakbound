"""Track the gifts on the back of the car in Mountain Mail."""

from math import sin

from pygame import Vector2

from game.terrain import Terrain
from game.vehicle import Vehicle


class Cargo:
    """Let the rear gift move while the front gift stays in place."""

    # Measure in pixels from halfway between the wheels.
    REAR = -57
    RAIL_HEIGHT = 5
    HALF_SIZE = 9
    INSIDE = REAR + HALF_SIZE
    OUTSIDE = REAR - HALF_SIZE
    FRONT_SLOT = -23
    SLOT_SPACING = 2 * HALF_SIZE + 1
    BOUNCE = 0.52
    SHOCK_ABSORPTION = 75.0
    MAX_RISE_SPEED = 300.0
    AIR_DRAG = 0.00026
    TIP_SPEED = 65.0
    SETTLE_TIME = 0.5

    def __init__(self, count: int, terrain: Terrain) -> None:
        """Place the loose gift behind any other gift on the car."""
        self.terrain = terrain
        self.front_stop = self.FRONT_SLOT - (count - 1) * self.SLOT_SPACING
        self.x = self.front_stop
        self.height = 0.0
        self._position: Vector2 | None = None
        self._velocity = Vector2()
        self._angle = self._spin = 0.0
        self._slide_speed = 0.0
        self._last_speed = None
        self._settling = self.SETTLE_TIME if count == 1 else 0.0

    def angle(self, car: Vehicle) -> float:
        """Return the angle of the loose gift in radians."""
        if self._position is not None:
            return self._angle
        return car.angle + self._slide_speed * 0.004

    def _launch(self, car: Vehicle) -> None:
        # The back of the car can kick up on landing.
        rebound = self.BOUNCE * (car.landing_impact - self.SHOCK_ABSORPTION)
        rise = min(self.MAX_RISE_SPEED, rebound - 0.6 * car.angular_velocity * self.x)
        if rise <= 0:
            return
        offset = Vector2(self.x, car.spec.cargo_floor - self.HALF_SIZE)
        self._position = offset.rotate_rad(car.angle) + (car.x, car.y)
        self._velocity = car.velocity + Vector2(self._slide_speed, -rise).rotate_rad(car.angle)
        self._angle = car.angle
        self._spin = car.angular_velocity * 0.3

    def _fly(self, dt: float, car: Vehicle, position: Vector2) -> bool:
        # Track the gift on the map while the car moves below it.
        self._velocity.x -= self.AIR_DRAG * self._velocity.x * abs(self._velocity.x) * dt
        self._velocity.y += car.GRAVITY * dt
        position += self._velocity * dt
        self._angle += self._spin * dt
        local = (position - (car.x, car.y)).rotate_rad(-car.angle)
        self.height = car.spec.cargo_floor - self.HALF_SIZE - local.y

        # A gift has to bounce over the rail to fall out.
        blocked = self.height <= self.RAIL_HEIGHT and local.x < self.INSIDE <= self.x
        if blocked or local.x > self.front_stop:
            local.x = self.INSIDE if blocked else self.front_stop
            position.update(local.rotate_rad(car.angle) + (car.x, car.y))
            relative = (self._velocity - car.velocity).rotate_rad(-car.angle)
            relative.x = 0
            self._velocity = car.velocity + relative.rotate_rad(car.angle)
        self.x = local.x
        if self.x <= self.OUTSIDE:
            ground = self.terrain.height_at(position.x)
            return self.height <= self.RAIL_HEIGHT or position.y + self.HALF_SIZE >= ground
        if self.height > self.RAIL_HEIGHT:
            return False
        if self.x < self.INSIDE:
            # The gift tips out if its centre is past the rail.
            self._position = None
            self.height = self.RAIL_HEIGHT
            self._slide_speed = -self.TIP_SPEED if self.x < self.REAR else self.TIP_SPEED
        elif self.height <= 0:
            self._position = None
            self.height = self._slide_speed = 0.0
        return False

    def update(self, dt: float, vehicle: Vehicle) -> bool:
        """Return True only when the whole gift falls off the car."""
        if dt <= 0:
            return False
        speed = vehicle.speed
        acceleration = 0.0 if self._last_speed is None else (speed - self._last_speed) / dt
        self._last_speed = speed
        acceleration = max(-900.0, min(900.0, acceleration))
        self._settling = max(0.0, self._settling - dt)
        if self._position is not None:
            return self._fly(dt, vehicle, self._position)
        if self.height == self.RAIL_HEIGHT:
            self.x += self._slide_speed * dt
            if self.x >= self.INSIDE:
                self.height = self._slide_speed = 0.0
            return self.x <= self.OUTSIDE
        if not self._settling and vehicle.landing_impact > self.SHOCK_ABSORPTION:
            self._launch(vehicle)
            return False

        # Speed alone cannot push a gift through the rail.
        pull = 26 * (self.front_stop - self.x) - 7 * self._slide_speed
        self._slide_speed += (pull + 170 * sin(vehicle.angle) - 0.32 * acceleration) * dt
        self.x += self._slide_speed * dt
        if self.x < self.INSIDE or self.x > self.front_stop:
            self.x = max(self.INSIDE, min(self.front_stop, self.x))
            self._slide_speed = 0.0
        return False
