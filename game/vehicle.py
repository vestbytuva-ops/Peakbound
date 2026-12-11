"""Beregn bilens bevegelse og tegn kjøretøy og spøkelsesbiler."""

import math
from dataclasses import dataclass
from functools import lru_cache

import pygame as pg

from game import CURRENT_COURSE_VERSION, speeds
from game.paths import ASSETS

HEAD_POSITION = (84, -18)


@dataclass(frozen=True)
class VehicleSpec:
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
    driver_offset: tuple[int, int] = (0, 0)
    outline_contacts: tuple[tuple[float, float, float], ...] = ()
    downforce: float = 0.0

    def speed_for_engine(self, level):
        return self.speed + speeds.SPEED_PER_ENGINE_LEVEL * level


VEHICLES = {
    "ridge": VehicleSpec(
        "Ridge",
        "Car.png",
        "Tire.png",
        (128, 112),
        13,
        "Lett bil med høy toppfart.",
        470,
        speeds.RIDGE_SPEED,
        1.0,
        1.0,
    ),
    "tinde": VehicleSpec(
        "Tinde",
        "car-monster.png",
        "car-monster-tire.png",
        (130, 99),
        20,
        "Sterk i bakker. Bruker mer drivstoff.",
        565,
        speeds.TINDE_SPEED,
        1.20,
        1.16,
    ),
    "rally": VehicleSpec(
        "Rally",
        "car-rallycar.png",
        "car_gravel_tire.png",
        (129, 92),
        14,
        "Godt grep og rask akselerasjon.",
        525,
        speeds.RALLY_SPEED,
        1.24,
        1.04,
        half_wheelbase=39,
        driver_offset=(-2, 2),
        outline_contacts=(
            (-60, -4, 0),
            (57, -5, 0),
            (-61, -42, 2),
            (-12, -44, 9),
            (17, -33, 1),
        ),
    ),
    "formel": VehicleSpec(
        "Formel",
        "car-racecar.png",
        "car_formula_tire.png",
        (126, 86),
        14,
        "Høy toppfart og mer marktrykk i fart.",
        495,
        speeds.FORMEL_SPEED,
        0.88,
        1.10,
        half_wheelbase=37,
        driver_offset=(23, 14),
        outline_contacts=(
            (-58, -26, 0),
            (50, -1, 0),
            (-61, -35, 1),
            (3, -36, 8),
            (22, -11, 1),
        ),
        downforce=285.0,
    ),
}


@lru_cache(maxsize=None)
def _sprite(filename):
    return pg.image.load(ASSETS / "vehicles" / filename).convert_alpha()


@lru_cache(maxsize=None)
def _vehicle_sprites(spec, wheel_radius):
    # Alle karosserier får samme rotasjonspunkt
    # i bildet, midt mellom hjulene.
    assembled = pg.Surface((256, 172), pg.SRCALPHA)
    left, top = 128 - spec.axle[0], 146 - spec.axle[1]
    seat_x, seat_y = spec.driver_offset
    assembled.blit(
        _sprite("driver-body.png"), (left + 45 + seat_x, top + 22 + seat_y)
    )
    head_x, head_y = HEAD_POSITION
    assembled.blit(
        _sprite("driver-head.png"),
        (left + head_x + seat_x, top + head_y + seat_y),
    )
    assembled.blit(_sprite(spec.image), (left, top))
    body = pg.transform.scale(assembled, (128, 86))
    diameter = wheel_radius * 2
    tire = pg.transform.scale(_sprite(spec.tire), (diameter, diameter))
    ghost_body, ghost_tire = body.copy(), tire.copy()
    ghost_body.set_alpha(120)
    ghost_tire.set_alpha(120)
    return body, tire, ghost_body, ghost_tire


class VehicleSprite:
    """Tegner bilmodellen fra en kjørt eller innspilt posisjon."""

    def __init__(self, vehicle_id, course_version):
        self.spec = VEHICLES[vehicle_id]
        self.half_wheelbase = self.spec.half_wheelbase
        # De to første bilene delte hjulradius
        # og takform i baneversjon 1.
        self._legacy_wheels = course_version == 1 and vehicle_id in (
            "ridge",
            "tinde",
        )
        self.wheel_radius = (
            13 if self._legacy_wheels else self.spec.wheel_radius
        )
        self.body, self.tire, self.ghost_body, self.ghost_tire = (
            _vehicle_sprites(self.spec, self.wheel_radius)
        )

    def draw_pose(self, screen, camera_x, pose, ghost=False, camera_y=0):
        x, y, angle, wheel_angle = pose
        y -= camera_y
        wheel_art = self.ghost_tire if ghost else self.tire
        body_art = self.ghost_body if ghost else self.body
        # Det sammensatte karosseribildet har
        # akslingen 30 piksler under midten.
        body_x = x + 30 * math.sin(angle) - camera_x
        body_y = y - 30 * math.cos(angle)
        body = pg.transform.rotate(body_art, -math.degrees(angle))
        screen.blit(body, body.get_rect(center=(round(body_x), round(body_y))))
        wheel = pg.transform.rotate(wheel_art, wheel_angle)
        span_x = self.half_wheelbase * math.cos(angle)
        span_y = self.half_wheelbase * math.sin(angle)
        for direction in (-1, 1):
            center = (
                round(x + direction * span_x - camera_x),
                round(y + direction * span_y),
            )
            screen.blit(wheel, wheel.get_rect(center=center))


class Vehicle(VehicleSprite):
    """Utvider den tegnbare bilen med kjørefysikk og bakkekontakt."""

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
        self,
        x,
        y,
        vehicle_id="ridge",
        upgrades=None,
        course_version=CURRENT_COURSE_VERSION,
    ):
        # Bilens midtpunkt ligger i samme høyde som hjulakslingene.
        super().__init__(vehicle_id, course_version)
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
        self.pedal_physics = course_version >= 3
        self.surface_physics = course_version >= 5
        self.improved_physics = course_version >= 9
        self.landing_physics = course_version >= 11
        self.steep_slopes = course_version >= 14
        self.tumbling = False
        self.wheel_support = pg.Vector2()
        self.wheel_impulses = [0.0, 0.0]
        head_top = -(self.spec.axle[1] + 18) / 2
        roof = (
            ((-30, -38, 0), (30, -38, 0))
            if self._legacy_wheels
            else (
                (-12, head_top + 9, 8),
                (21, (25 - self.spec.axle[1]) / 2, 1),
            )
        )
        self.body_points = self.spec.outline_contacts or (
            (-53, -8, 0),
            (57, -8, 0),
            *roof,
        )
        self.wheels = [
            (x - self.half_wheelbase, y),
            (x + self.half_wheelbase, y),
        ]

    @property
    def speed(self):
        return self.velocity.x

    @speed.setter
    def speed(self, value):
        self.velocity.x = value

    def snap_to_ground(self, terrain):
        """Setter bilen på bakken ved start og omstart."""
        left = terrain.height_at(self.x - self.half_wheelbase)
        right = terrain.height_at(self.x + self.half_wheelbase)
        self.angle = math.atan2(right - left, 2 * self.half_wheelbase)
        self.y = (left + right) / 2 - self.wheel_radius
        self.velocity.update(0, 0)
        self.angular_velocity = 0.0
        self.body_contact = False
        self.tumbling = False
        self.grounded = self._resolve_contacts(terrain)
        self._update_wheel_positions()

    def _update_wheel_positions(self):
        half_x = self.half_wheelbase * math.cos(self.angle)
        half_y = self.half_wheelbase * math.sin(self.angle)
        self.wheels = [
            (self.x - half_x, self.y - half_y),
            (self.x + half_x, self.y + half_y),
        ]

    def _ground_contact(self, terrain, local_x, local_y, radius):
        # Roter kontaktpunktet med karosseriet,
        # og finn den lokale flaten.
        offset = pg.Vector2(local_x, local_y).rotate_rad(self.angle)
        x, y = self.x + offset.x, self.y + offset.y
        gap = terrain.height_at(x) - y
        slope = terrain.slope_at(x)
        # Avstanden rett ned til en bratt
        # vei er større enn hjulradiusen.
        reach = radius * math.hypot(1, slope) if self.steep_slopes else radius
        if gap > reach + 8:
            return None

        surface_x = x - gap * slope / (1 + slope * slope)
        normal = pg.Vector2(terrain.slope_at(surface_x), -1).normalize()
        separation = pg.Vector2(
            x - surface_x, y - terrain.height_at(surface_x)
        )
        penetration = radius - separation.dot(normal)
        if penetration < 0:
            return None
        return offset, normal, penetration

    def _resolve_contacts(self, terrain):
        self.wheel_support.update(0, 0)
        self.wheel_impulses[:] = (0.0, 0.0)
        wheelbase = self.half_wheelbase
        radius = self.wheel_radius
        # Støtfangere, frontrute og sjåfør
        # kan treffe underlaget ved velt.
        points = [
            (-wheelbase, 0, radius),
            (wheelbase, 0, radius),
            *self.body_points,
        ]
        grounded = False
        for _ in range(4):
            found_contact = False
            for index, point in enumerate(points):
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
                # Bakken skyver bilen ut ved
                # treff, men kan ikke dra den ned.
                normal_speed = (
                    self.velocity.dot(normal) + lever * self.angular_velocity
                )
                if normal_speed < 0:
                    impulse = -normal_speed / effective_mass
                    if wheel_contact:
                        self.landing_impact = max(
                            self.landing_impact, -normal_speed
                        )
                        if self.landing_physics and not self.grounded:
                            impulse *= 1 + self.TIRE_REBOUND
                        self.wheel_impulses[index] += impulse
                        if self.pedal_physics:
                            self.wheel_support += normal * impulse
                    self.velocity += impulse * normal
                    self.angular_velocity += (
                        impulse * lever * self.INVERSE_INERTIA
                    )
                    if not wheel_contact:
                        # Friksjonen bremser punktet på
                        # karosseriet som skraper i bakken.
                        tangent = pg.Vector2(-normal.y, normal.x)
                        arm = offset.cross(tangent)
                        slip = (
                            self.velocity.dot(tangent)
                            + arm * self.angular_velocity
                        )
                        drag = -slip / (1 + arm * arm * self.INVERSE_INERTIA)
                        limit = self.BODY_FRICTION * impulse
                        drag = max(-limit, min(drag, limit))
                        self.velocity += drag * tangent
                        self.angular_velocity += (
                            drag * arm * self.INVERSE_INERTIA
                        )
                correction = max(0, penetration - 0.18) * 0.65 / effective_mass
                self.x += normal.x * correction
                self.y += normal.y * correction
                self.angle += lever * correction * self.INVERSE_INERTIA
            if not found_contact:
                break
        # Begge hjul må bære bilen før
        # luftstyringen aktiveres etter en velt.
        if (
            self.tumbling
            and not self.body_contact
            and all(self.wheel_impulses)
        ):
            self.tumbling = False
        return grounded

    def _traction(self, terrain, load, surface):
        if self.improved_physics:
            # Hvert hjul får grep fra underlaget det faktisk står på.
            half_x = self.half_wheelbase * math.cos(self.angle)
            rear = terrain.surface_at(self.x - half_x)
            front = terrain.surface_at(self.x + half_x)
            load = self.wheel_impulses[0] * self.SURFACE_GRIP.get(
                rear, 1.0
            ) + self.wheel_impulses[1] * self.SURFACE_GRIP.get(front, 1.0)
        elif surface == "ice":
            load *= self.ICE_GRIP_FACTOR
        return load * 0.94 * self.grip

    def _drive(self, dt, throttle, terrain, surface):
        if self.pedal_physics:
            # Normalimpulsen fra begge hjul i forrige
            # delsteg bestemmer veigrep og retning.
            load = self.wheel_support.length()
            if load <= 0:
                return
            tangent = (
                pg.Vector2(-self.wheel_support.y, self.wheel_support.x) / load
            )
        else:
            tangent = pg.Vector2(1, terrain.slope_at(self.x)).normalize()
        speed_in_direction = self.velocity.dot(tangent) * throttle
        if speed_in_direction < -8:
            acceleration = self.BRAKE_ACCELERATION
        else:
            limit = self.drive_speed if throttle > 0 else speeds.REVERSE_SPEED
            strength = (
                self.drive_acceleration
                if throttle > 0
                else self.REVERSE_ACCELERATION
            )
            if surface == "mud":
                limit *= self.MUD_SPEED_FACTOR
                strength *= self.MUD_POWER_FACTOR
            power = max(0.0, min(1.0, (limit - speed_in_direction) / 70))
            acceleration = strength * power
            if self.pedal_physics:
                speed_ratio = min(1.0, max(0.0, speed_in_direction / limit))
                acceleration *= 1 - 0.20 * speed_ratio**2
        if self.pedal_physics:
            traction = self._traction(terrain, load, surface)
            push = throttle * min(acceleration * dt, traction)
            self.velocity += tangent * push
            # Drivkraft under akslingen løfter
            # fronten. Bremsing senker den.
            self.angular_velocity -= (
                self.wheel_radius * push * self.INVERSE_INERTIA
            )
        else:
            self.velocity += tangent * (
                acceleration * self.grip * throttle * dt
            )

    def _step(self, dt, throttle, tilt_acceleration, terrain):
        self.velocity.y += self.GRAVITY * dt
        if self.grounded:
            if (
                self.improved_physics
                and self.spec.downforce
                and self.wheel_support
            ):
                normal = self.wheel_support.normalize()
                road_speed = abs(self.velocity.cross(normal))
                speed_ratio = min(1.0, road_speed / self.spec.speed)
                self.velocity -= normal * (
                    self.spec.downforce * speed_ratio**2 * dt
                )
            surface_at = (
                getattr(terrain, "surface_at", None)
                if self.surface_physics
                else None
            )
            surface = surface_at(self.x) if surface_at else "normal"
            if throttle:
                self._drive(dt, throttle, terrain, surface)
            rolling_drag = self.SURFACE_DRAG.get(surface, self.ROLLING_DRAG)
            self.velocity *= math.exp(-rolling_drag * dt)
            angular_drag = 3.6
            if self.landing_physics and not all(self.wheel_impulses):
                # Med bare ett hjul på bakken kan bilen lettere vippe.
                angular_drag = 1.8
            self.angular_velocity *= math.exp(-angular_drag * dt)
        else:
            self.velocity *= math.exp(-self.AIR_DRAG * dt)
            if not self.tumbling:
                self.angular_velocity += tilt_acceleration * dt
            angular_drag = (
                speeds.AIR_TURN_DRAG if self.improved_physics else 0.55
            )
            self.angular_velocity *= math.exp(-angular_drag * dt)
        limit = (
            speeds.AIR_TURN_SPEED
            if self.improved_physics
            else speeds.EARLY_TURN_SPEED
        )
        self.angular_velocity = max(-limit, min(limit, self.angular_velocity))

        self.x += self.velocity.x * dt
        self.y += self.velocity.y * dt
        self.angle += self.angular_velocity * dt
        self.grounded = self._resolve_contacts(terrain)

        if self.grounded:
            tangent = pg.Vector2(1, terrain.slope_at(self.x)).normalize()
            self.wheel_speed = self.velocity.dot(tangent)
        else:
            self.wheel_speed *= math.exp(-0.15 * dt)
        self.wheel_angle = (
            self.wheel_angle
            - math.degrees(self.wheel_speed * dt / self.wheel_radius)
        ) % 360

    def update(self, dt, keys, terrain):
        gas = keys[pg.K_d] or keys[pg.K_RIGHT]
        reverse = keys[pg.K_a] or keys[pg.K_LEFT]
        throttle = int(gas) - int(reverse)
        tilt_forward = keys[pg.K_e] or keys[pg.K_DOWN]
        tilt_back = keys[pg.K_q] or keys[pg.K_UP]
        tilt = int(tilt_forward) - int(tilt_back)
        if self.pedal_physics and tilt == 0:
            tilt_acceleration = -throttle * speeds.PEDAL_TILT_ACCELERATION
        elif self.improved_physics:
            tilt_acceleration = tilt * speeds.AIR_TURN_ACCELERATION
        else:
            tilt_acceleration = tilt * speeds.PEDAL_TILT_ACCELERATION
        self.landing_impact = 0.0
        self.body_contact = False

        # Små tidssteg gjør landingene
        # stabile også ved lav bildefrekvens.
        remaining = max(0.0, min(dt, 0.05))
        while remaining > 1e-9:
            step = min(remaining, self.MAX_STEP)
            self._step(step, throttle, tilt_acceleration, terrain)
            remaining -= step
        self.angle = (self.angle + math.pi) % math.tau - math.pi
        self._update_wheel_positions()

    def pose(self):
        return self.x, self.y, self.angle, self.wheel_angle

    def draw(self, screen, camera_x=0, camera_y=0):
        self.draw_pose(screen, camera_x, self.pose(), camera_y=camera_y)
