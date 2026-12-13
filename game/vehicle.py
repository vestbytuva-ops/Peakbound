"""Read the controls, move the car and draw it on the road."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache

import pygame as pg

from game import speeds
from game.paths import ASSETS
from game.replay import Pose
from game.terrain import START_X, Terrain


@dataclass(frozen=True)
class DrivingInput:
    """Store the pedals and tilt direction for one step."""

    throttle: int
    tilt: int
    pedal_down: bool

    @classmethod
    def from_keys(cls, keys: Sequence[bool]) -> DrivingInput:
        """Let arrow keys and letter keys control the same car."""
        gas = keys[pg.K_d] or keys[pg.K_RIGHT]
        reverse = keys[pg.K_a] or keys[pg.K_LEFT]
        tilt_forward = keys[pg.K_e] or keys[pg.K_DOWN]
        tilt_back = keys[pg.K_q] or keys[pg.K_UP]
        return cls(int(gas) - int(reverse), int(tilt_forward) - int(tilt_back),
                   bool(gas or reverse))


@dataclass(frozen=True)
class VehicleSpec:
    """Keep the size, images and driving settings for one car model."""

    name: str
    image: str
    tire: str
    axle: tuple[int, int]
    wheel_radius: int
    description: str
    power: float
    speed: float
    grip: float
    fuel_use: float
    half_wheelbase: float = 40
    driver_offset: tuple[int, int] = (88, -20)
    outline_contacts: tuple[tuple[float, float, float], ...] = ()
    downforce: float = 0.0
    cargo_floor: int = -30

    def speed_for_engine(self, level: int) -> float:
        """Return the upgraded top speed in pixels per second."""
        return self.speed + speeds.SPEED_PER_ENGINE_LEVEL * level


VEHICLES = {
    "ridge": VehicleSpec("Ridge", "Car.png", "Tire.png", (128, 112), 13,
                         "Light car with a high top speed.",
                         470, speeds.RIDGE_SPEED, 1.0, 1.0),
    "summit": VehicleSpec("Summit", "car-monster.png", "car-monster-tire.png",
                          (130, 99), 20, "Climbs well and uses more fuel.",
                          565, speeds.SUMMIT_SPEED, 1.20, 1.16, cargo_floor=-26),
    "rally": VehicleSpec("Rally", "car-rallycar.png", "car_gravel_tire.png", (129, 92), 14,
                         "Good grip and quick acceleration.",
                         525, speeds.RALLY_SPEED, 1.24, 1.04, cargo_floor=-24,
                         half_wheelbase=39, driver_offset=(86, -20),
                         outline_contacts=((-60, -4, 0), (57, -5, 0), (-61, -42, 2),
                                           (-12, -44, 9), (17, -33, 1))),
    "formula": VehicleSpec("Formula", "car-racecar.png", "car_formula_tire.png",
                           (126, 86), 14, "High top speed and downforce.",
                           495, speeds.FORMULA_SPEED, 0.88, 1.10, cargo_floor=-20,
                           half_wheelbase=37, driver_offset=(111, -8),
                           outline_contacts=((-58, -26, 0), (50, -1, 0), (-61, -35, 1),
                                             (3, -36, 8), (22, -11, 1)),
                           downforce=285.0),
}


@cache
def _sprite(filename: str) -> pg.Surface:
    return pg.image.load(ASSETS / "vehicles" / filename).convert_alpha()


@cache
def _vehicle_sprites(spec: VehicleSpec) -> tuple[pg.Surface, ...]:
    # All cars turn around the point halfway between the wheels.
    assembled = pg.Surface((256, 172), pg.SRCALPHA)
    left, top = 128 - spec.axle[0], 146 - spec.axle[1]
    seat_x, seat_y = spec.driver_offset
    assembled.blit(_sprite("driver.png"), (left + seat_x, top + seat_y))
    assembled.blit(_sprite(spec.image), (left, top))
    body = pg.transform.scale(assembled, (128, 86))
    diameter = spec.wheel_radius * 2
    tire = pg.transform.scale(_sprite(spec.tire), (diameter, diameter))
    ghost_body, ghost_tire = body.copy(), tire.copy()
    ghost_body.set_alpha(120)
    ghost_tire.set_alpha(120)
    return body, tire, ghost_body, ghost_tire


class VehicleSprite:
    """Draw both live cars and ghosts from the same set of images."""

    def __init__(self, vehicle_id: str) -> None:
        """Load the car body, tires and wheel spacing for this model."""
        self.spec = VEHICLES[vehicle_id]
        self.half_wheelbase = self.spec.half_wheelbase
        self.wheel_radius = self.spec.wheel_radius
        self.body, self.tire, self.ghost_body, self.ghost_tire = _vehicle_sprites(self.spec)

    def road_pose(self, terrain: Terrain, x: float, wheel_angle: float) -> Pose:
        """Place an older ghost at the same distance on this road."""
        def axle_height(at):
            slope = terrain.slope_at(at)
            return terrain.height_at(at) - self.wheel_radius * math.hypot(1, slope)

        angle = math.atan(terrain.slope_at(x))
        # The wheels look closer together on a steep hill.
        for _ in range(2):
            span = self.half_wheelbase * math.cos(angle)
            rear, front = axle_height(x - span), axle_height(x + span)
            angle = math.atan2(front - rear, 2 * span)
        return x, (rear + front) / 2, angle, wheel_angle

    def draw_pose(
        self, screen: pg.Surface, camera_x: float, pose: Pose,
        ghost: bool = False, camera_y: int = 0,
    ) -> None:
        """Draw the body and wheels at their own angles."""
        x, y, angle, wheel_angle = pose
        y -= camera_y
        wheel_art = self.ghost_tire if ghost else self.tire
        body_art = self.ghost_body if ghost else self.body
        # The wheels sit 30 pixels below the image centre.
        body_x = x + 30 * math.sin(angle) - camera_x
        body_y = y - 30 * math.cos(angle)
        body = pg.transform.rotate(body_art, -math.degrees(angle))
        screen.blit(body, body.get_rect(center=(round(body_x), round(body_y))))
        wheel = pg.transform.rotate(wheel_art, wheel_angle)
        span_x = self.half_wheelbase * math.cos(angle)
        span_y = self.half_wheelbase * math.sin(angle)
        for direction in (-1, 1):
            center = (round(x + direction * span_x - camera_x), round(y + direction * span_y))
            screen.blit(wheel, wheel.get_rect(center=center))


class Vehicle(VehicleSprite):
    """Add movement and road contact to the car shown on screen."""

    GRAVITY = 620.0
    BRAKE_ACCELERATION = 670.0
    REVERSE_ACCELERATION = 350.0
    ROLLING_DRAG = 0.08
    SURFACE_DRAG = {"ice": 0.025, "mud": 0.30}
    ICE_GRIP_FACTOR = 0.43
    MUD_POWER_FACTOR = 0.91
    MUD_SPEED_FACTOR = 0.74
    AIR_DRAG = 0.025
    TIRE_REBOUND = 0.07
    BODY_FRICTION = 0.45
    SURFACE_GRIP = {"ice": ICE_GRIP_FACTOR, "mud": 0.78}
    INVERSE_INERTIA = 1 / 1700
    MAX_STEP = 1 / 240

    def __init__(
        self, x: float, y: float, vehicle_id: str = "ridge",
        upgrades: dict[str, int] | None = None,
    ) -> None:
        """Set the starting position and apply the car's upgrades."""
        super().__init__(vehicle_id)
        levels = upgrades or {}
        engine_level = levels.get("engine", 0)
        self.drive_acceleration = self.spec.power * (1 + 0.10 * engine_level)
        self.drive_speed = self.spec.speed_for_engine(engine_level)
        self.grip = self.spec.grip * (1 + 0.10 * levels.get("grip", 0))
        self.x, self.y = float(x), float(y)
        self.velocity = pg.Vector2()
        self.angle = 0.0
        self.angular_velocity = 0.0
        self.wheel_angle = 0.0
        self.wheel_speed = 0.0
        self.grounded = False
        self.landing_impact = 0.0
        self.body_contact = False
        self.tumbling = False
        self.wheel_support = pg.Vector2()
        self.wheel_impulses = [0.0, 0.0]
        head_top = -(self.spec.axle[1] + 18) / 2
        roof = ((-12, head_top + 9, 8), (21, (25 - self.spec.axle[1]) / 2, 1))
        body = self.spec.outline_contacts or ((-53, -8, 0), (57, -8, 0), *roof)
        # Check the two wheels first, then the body and roof.
        span, radius = self.half_wheelbase, self.wheel_radius
        self.contact_points = ((-span, 0, radius), (span, 0, radius), *body)

    @property
    def speed(self) -> float:
        """Return horizontal speed, negative when moving backwards."""
        return self.velocity.x

    @speed.setter
    def speed(self, value: float) -> None:
        self.velocity.x = value

    def snap_to_ground(self, terrain: Terrain) -> None:
        """Put the car on its wheels and stop it from moving."""
        left = terrain.height_at(self.x - self.half_wheelbase)
        right = terrain.height_at(self.x + self.half_wheelbase)
        self.angle = math.atan2(right - left, 2 * self.half_wheelbase)
        self.y = (left + right) / 2 - self.wheel_radius
        self.velocity.update(0, 0)
        self.angular_velocity = 0.0
        self.body_contact = False
        self.tumbling = False
        self.grounded = self._resolve_contacts(terrain)

    @property
    def wheels(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """Return the positions of the rear and front wheels."""
        half_x = self.half_wheelbase * math.cos(self.angle)
        half_y = self.half_wheelbase * math.sin(self.angle)
        return (self.x - half_x, self.y - half_y), (self.x + half_x, self.y + half_y)

    def _ground_contact(self, terrain, local_x, local_y, radius):
        # Rotate the contact point with the body and sample the road.
        offset = pg.Vector2(local_x, local_y).rotate_rad(self.angle)
        x, y = self.x + offset.x, self.y + offset.y
        gap = terrain.height_at(x) - y
        slope = terrain.slope_at(x)
        # On a slope, the vertical gap can exceed the wheel radius.
        reach = radius * math.hypot(1, slope)
        if gap > reach + 8:
            return None

        # On hills the tire touches the road off-centre.
        surface_x = x - gap * slope / (1 + slope * slope)
        normal = pg.Vector2(terrain.slope_at(surface_x), -1).normalize()
        separation = pg.Vector2(x - surface_x, y - terrain.height_at(surface_x))
        penetration = radius - separation.dot(normal)
        if penetration < 0:
            return None
        return offset, normal, penetration

    def _apply_body_friction(self, offset, normal, impulse):
        """Slow the car where its body scrapes the road."""
        tangent = pg.Vector2(-normal.y, normal.x)
        arm = offset.cross(tangent)
        slip = self.velocity.dot(tangent) + arm * self.angular_velocity
        drag = -slip / (1 + arm * arm * self.INVERSE_INERTIA)
        limit = self.BODY_FRICTION * impulse
        drag = max(-limit, min(drag, limit))
        self.velocity += drag * tangent
        self.angular_velocity += drag * arm * self.INVERSE_INERTIA

    def _resolve_contacts(self, terrain: Terrain) -> bool:
        """Keep the car on the road and measure each tire's load."""
        self.wheel_support.update(0, 0)
        self.wheel_impulses[:] = (0.0, 0.0)
        grounded = False
        # Lifting one end can push the other end into the road.
        for _ in range(4):
            found_contact = False
            for index, point in enumerate(self.contact_points):
                contact = self._ground_contact(terrain, *point)
                if contact is None:
                    continue
                found_contact = True
                wheel_contact = index < 2
                grounded |= wheel_contact
                if not wheel_contact:
                    self.body_contact = True
                    self.tumbling = True
                offset, normal, penetration = contact
                lever = offset.cross(normal)
                effective_mass = 1 + lever * lever * self.INVERSE_INERTIA
                # Only push back if the car moves into the road.
                normal_speed = self.velocity.dot(normal) + lever * self.angular_velocity
                if normal_speed < 0:
                    impulse = -normal_speed / effective_mass
                    if wheel_contact:
                        self.landing_impact = max(self.landing_impact, -normal_speed)
                        if not self.grounded:
                            impulse *= 1 + self.TIRE_REBOUND
                        self.wheel_impulses[index] += impulse
                        self.wheel_support += normal * impulse
                    self.velocity += impulse * normal
                    self.angular_velocity += impulse * lever * self.INVERSE_INERTIA
                    if not wheel_contact:
                        self._apply_body_friction(offset, normal, impulse)
                correction = max(0, penetration - 0.18) * 0.65 / effective_mass
                self.x += normal.x * correction
                self.y += normal.y * correction
                self.angle += lever * correction * self.INVERSE_INERTIA
            if not found_contact:
                break
        # Restore air control once both wheels support the car again.
        if self.tumbling and not self.body_contact and all(self.wheel_impulses):
            self.tumbling = False
        return grounded

    def _traction(self, terrain: Terrain) -> float:
        # Each tire gets its grip from the surface beneath it.
        half_x = self.half_wheelbase * math.cos(self.angle)
        rear = terrain.surface_at(self.x - half_x)
        front = terrain.surface_at(self.x + half_x)
        load = (self.wheel_impulses[0] * self.SURFACE_GRIP.get(rear, 1.0)
                + self.wheel_impulses[1] * self.SURFACE_GRIP.get(front, 1.0))
        return load * 0.94 * self.grip

    def _drive(self, dt, throttle, terrain, surface, engine_running):
        # Use the push from both wheels to follow the slope.
        load = self.wheel_support.length()
        if load <= 0:
            return
        tangent = pg.Vector2(-self.wheel_support.y, self.wheel_support.x) / load
        speed_in_direction = self.velocity.dot(tangent) * throttle
        if not engine_running:
            # With an empty tank, the pedals can only slow the car down.
            if speed_in_direction >= 0:
                return
            acceleration = min(self.BRAKE_ACCELERATION, -speed_in_direction / dt)
        elif speed_in_direction < -8:
            acceleration = self.BRAKE_ACCELERATION
        else:
            limit = self.drive_speed if throttle > 0 else speeds.REVERSE_SPEED
            strength = self.drive_acceleration if throttle > 0 else self.REVERSE_ACCELERATION
            if surface == "mud":
                limit *= self.MUD_SPEED_FACTOR
                strength *= self.MUD_POWER_FACTOR
            power = max(0.0, min(1.0, (limit - speed_in_direction) / 70))
            acceleration = strength * power
            speed_ratio = min(1.0, max(0.0, speed_in_direction / limit))
            acceleration *= 1 - 0.20 * speed_ratio ** 2
        push = throttle * min(acceleration * dt, self._traction(terrain))
        self.velocity += tangent * push
        # Acceleration lifts the front. Braking lowers it.
        self.angular_velocity -= self.wheel_radius * push * self.INVERSE_INERTIA

    def _step(self, dt, throttle, tilt_acceleration, terrain, engine_running):
        self.velocity.y += self.GRAVITY * dt
        if self.grounded:
            if self.spec.downforce and self.wheel_support:
                normal = self.wheel_support.normalize()
                road_speed = abs(self.velocity.cross(normal))
                speed_ratio = min(1.0, road_speed / self.spec.speed)
                self.velocity -= normal * (self.spec.downforce * speed_ratio ** 2 * dt)
            surface = terrain.surface_at(self.x)
            if throttle:
                self._drive(dt, throttle, terrain, surface, engine_running)
            rolling_drag = self.SURFACE_DRAG.get(surface, self.ROLLING_DRAG)
            self.velocity *= math.exp(-rolling_drag * dt)
            # A car balanced on one tire tips more easily.
            angular_drag = 3.6 if all(self.wheel_impulses) else 1.8
            self.angular_velocity *= math.exp(-angular_drag * dt)
        else:
            self.velocity *= math.exp(-self.AIR_DRAG * dt)
            if not self.tumbling:
                self.angular_velocity += tilt_acceleration * dt
            self.angular_velocity *= math.exp(-speeds.AIR_TURN_DRAG * dt)
        limit = speeds.AIR_TURN_SPEED
        self.angular_velocity = max(-limit, min(limit, self.angular_velocity))

        self.x += self.velocity.x * dt
        self.y += self.velocity.y * dt
        # Stop at the start line, even if the player holds reverse.
        if self.x < START_X:
            self.x = START_X
            self.velocity.x = max(0.0, self.velocity.x)
        self.angle += self.angular_velocity * dt
        self.grounded = self._resolve_contacts(terrain)

        if self.grounded:
            tangent = pg.Vector2(1, terrain.slope_at(self.x)).normalize()
            self.wheel_speed = self.velocity.dot(tangent)
        else:
            self.wheel_speed *= math.exp(-0.15 * dt)
        rotation = math.degrees(self.wheel_speed * dt / self.wheel_radius)
        self.wheel_angle = (self.wheel_angle - rotation) % 360

    def update(
        self, dt: float, controls: DrivingInput, terrain: Terrain, *, engine_running: bool = True,
    ) -> None:
        """Move the car and record the hardest landing in this step."""
        throttle, tilt = controls.throttle, controls.tilt
        tilt_acceleration = tilt * speeds.AIR_TURN_ACCELERATION
        if tilt == 0 and engine_running:
            tilt_acceleration = -throttle * speeds.PEDAL_TILT_ACCELERATION
        self.landing_impact = 0.0
        self.body_contact = False

        # Short steps keep a fast car from going through the road.
        remaining = max(0.0, min(dt, 0.05))
        while remaining > 1e-9:
            step = min(remaining, self.MAX_STEP)
            self._step(step, throttle, tilt_acceleration, terrain, engine_running)
            remaining -= step
        self.angle = (self.angle + math.pi) % math.tau - math.pi

    def pose(self) -> Pose:
        """Return the car position, body angle and wheel angle."""
        return self.x, self.y, self.angle, self.wheel_angle

    def draw(self, screen: pg.Surface, camera_x: float = 0, camera_y: int = 0) -> None:
        """Draw the car at its current position."""
        self.draw_pose(screen, camera_x, self.pose(), camera_y=camera_y)
