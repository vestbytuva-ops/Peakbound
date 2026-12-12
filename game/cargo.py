"""Keep track of gifts on the cargo bed in Mountain Mail."""

from math import sin

from pygame import Vector2


BOUNCING_GIFTS_VERSION = 23


class Cargo:
    """The gift nearest the tailgate can move. The cab protects the next one."""

    # Pixel offsets from the axle midpoint. The front of the car is to the right.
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

    def __init__(self, count, terrain):
        self.terrain = terrain
        self.front_stop = self.FRONT_SLOT - (count - 1) * self.SLOT_SPACING
        self.x = self.front_stop
        self.height = 0.0
        self._position = None
        self._velocity = Vector2()
        self._angle = self._spin = 0.0
        self._slide_speed = 0.0
        self._last_speed = None
        self._settling = self.SETTLE_TIME if count == 1 else 0.0

    def angle(self, car):
        if self._position is not None:
            return self._angle
        return car.angle + self._slide_speed * 0.004

    def _launch(self, car):
        # A rotating bed can lift the rear gift faster than the front axle.
        rebound = self.BOUNCE * (car.landing_impact - self.SHOCK_ABSORPTION)
        rise = min(self.MAX_RISE_SPEED, rebound - 0.6 * car.angular_velocity * self.x)
        if rise <= 0:
            return
        offset = Vector2(self.x, car.spec.cargo_floor - self.HALF_SIZE)
        self._position = offset.rotate_rad(car.angle) + (car.x, car.y)
        self._velocity = car.velocity + Vector2(self._slide_speed, -rise).rotate_rad(car.angle)
        self._angle = car.angle
        self._spin = car.angular_velocity * 0.3

    def _fly(self, dt, car):
        # Fly in world coordinates so the car can move underneath the gift.
        self._velocity.x -= self.AIR_DRAG * self._velocity.x * abs(self._velocity.x) * dt
        self._velocity.y += car.GRAVITY * dt
        self._position += self._velocity * dt
        self._angle += self._spin * dt
        local = (self._position - (car.x, car.y)).rotate_rad(-car.angle)
        self.height = car.spec.cargo_floor - self.HALF_SIZE - local.y

        # The gift must clear the rail before it can move past the tailgate.
        blocked = self.height <= self.RAIL_HEIGHT and local.x < self.INSIDE <= self.x
        if blocked or local.x > self.front_stop:
            local.x = self.INSIDE if blocked else self.front_stop
            self._position = local.rotate_rad(car.angle) + (car.x, car.y)
            relative = (self._velocity - car.velocity).rotate_rad(-car.angle)
            relative.x = 0
            self._velocity = car.velocity + relative.rotate_rad(car.angle)
        self.x = local.x
        if self.x <= self.OUTSIDE:
            ground = self.terrain.height_at(self._position.x)
            return self.height <= self.RAIL_HEIGHT or self._position.y + self.HALF_SIZE >= ground
        if self.height > self.RAIL_HEIGHT:
            return False
        if self.x < self.INSIDE:
            # A gift on the rail tips toward its center of mass.
            self._position = None
            self.height = self.RAIL_HEIGHT
            self._slide_speed = -self.TIP_SPEED if self.x < self.REAR else self.TIP_SPEED
        elif self.height <= 0:
            self._position = None
            self.height = self._slide_speed = 0.0
        return False

    def update(self, dt, vehicle):
        """Count a loss only once the whole gift has fallen outside the bed."""
        if dt <= 0:
            return False
        speed = vehicle.speed
        acceleration = 0.0 if self._last_speed is None else (speed - self._last_speed) / dt
        self._last_speed = speed
        acceleration = max(-900.0, min(900.0, acceleration))
        self._settling = max(0.0, self._settling - dt)
        if self._position is not None:
            return self._fly(dt, vehicle)
        if self.height == self.RAIL_HEIGHT:
            self.x += self._slide_speed * dt
            if self.x >= self.INSIDE:
                self.height = self._slide_speed = 0.0
            return self.x <= self.OUTSIDE
        if not self._settling and vehicle.landing_impact > self.SHOCK_ABSORPTION:
            self._launch(vehicle)
            return False

        # While the gift is on the bed, the rail holds it even at top speed.
        pull = 26 * (self.front_stop - self.x) - 7 * self._slide_speed
        self._slide_speed += (pull + 170 * sin(vehicle.angle) - 0.32 * acceleration) * dt
        self.x += self._slide_speed * dt
        if self.x < self.INSIDE or self.x > self.front_stop:
            self.x = max(self.INSIDE, min(self.front_stop, self.x))
            self._slide_speed = 0.0
        return False


class LegacyCargo:
    """Keep the original slide and impact rules for courses 4 through 22."""

    SLIDE_LIMIT = 13.0
    SPRING_STRENGTH = 26.0
    DAMPING = 7.0
    DAMAGE_COOLDOWN = 0.50

    def __init__(self):
        self.offset = 0.0
        self._slide_speed = 0.0
        self._last_speed = None
        self._airtime = 0.0
        self._cooldown = 0.0

    @property
    def tilt(self):
        return self.offset * 0.024 + self._slide_speed * 0.003

    def update(self, dt, vehicle):
        if dt <= 0:
            return False
        speed = vehicle.velocity.x
        acceleration = 0.0 if self._last_speed is None else (speed - self._last_speed) / dt
        self._last_speed = speed
        acceleration = max(-900.0, min(900.0, acceleration))

        impact = 0.0
        if vehicle.grounded:
            if self._airtime > 0.10:
                impact = vehicle.landing_impact
            self._airtime = 0.0
        else:
            self._airtime += dt

        # The strap pulls the gifts toward the center. Slopes, braking,
        # and rotation can push them toward the same edge.
        slope_force = 285.0 * sin(vehicle.angle) if vehicle.grounded else 0.0
        load = slope_force - 0.51 * acceleration - 55.0 * vehicle.angular_velocity
        restoring_force = self.SPRING_STRENGTH * self.offset + self.DAMPING * self._slide_speed
        self._slide_speed += (load - restoring_force) * dt
        self._slide_speed -= 0.14 * impact * sin(vehicle.angle)
        self.offset += self._slide_speed * dt

        edge_impact = False
        if abs(self.offset) > self.SLIDE_LIMIT:
            self.offset = max(-self.SLIDE_LIMIT, min(self.SLIDE_LIMIT, self.offset))
            edge_impact = abs(self._slide_speed) >= 24
            self._slide_speed *= -0.28

        self._cooldown = max(0.0, self._cooldown - dt)
        unstable = abs(self.offset) >= 8 or abs(vehicle.angular_velocity) >= 1.7
        if self._cooldown == 0 and (edge_impact or impact >= 185 or (impact >= 125 and unstable)):
            self._cooldown = self.DAMAGE_COOLDOWN
            return True
        return False
