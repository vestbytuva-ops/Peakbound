import math
from dataclasses import dataclass
from functools import lru_cache

import pygame as pg

from game import CURRENT_COURSE_VERSION
from game.paths import ASSETS


HEAD_POSITION = (84, -18)
# Punkter langs den synlige kanten av driver-head.png, før bildet halveres.
HEAD_OUTLINE = (
    (4, 32), (12, 12), (25, 1), (43, 0), (49, 5), (56, 20), (57, 24),
)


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
    loose_grip: float = 1.0
    downforce: float = 0.0

    def speed_for_engine(self, level):
        return self.speed + 18 * level


VEHICLES = {
    "ridge": VehicleSpec(
        "Ridge", "Car.png", "Tire.png", (128, 112), 13,
        "Lavt forbruk og jevne kjøreegenskaper.", 470, 510, 1.0, 1.0,
    ),
    "tinde": VehicleSpec(
        "Tinde", "car-monster.png", "car-monster-tire.png", (130, 99), 20,
        "Sterk i bakker, men bruker mer drivstoff.", 565, 465, 1.20, 1.16,
        loose_grip=1.10,
    ),
    "rally": VehicleSpec(
        "Rally", "car-rallycar.png", "car_gravel_tire.png", (129, 92), 14,
        "Best grep på is og gjørme.", 525, 495, 1.24, 1.04,
        half_wheelbase=39, driver_offset=(-2, 2), loose_grip=1.40,
        outline_contacts=((-60, -4, 0), (57, -5, 0), (-61, -42, 2),
                          (-12, -44, 9), (17, -33, 1)),
    ),
    "formel": VehicleSpec(
        "Formel", "car-racecar.png", "car_formula_tire.png", (126, 86), 14,
        "Høy fart og mer marktrykk når farten øker.", 495, 590, 0.88, 1.10,
        half_wheelbase=37, driver_offset=(23, 14), loose_grip=0.90,
        downforce=300,
        outline_contacts=((-58, -26, 0), (50, -1, 0), (-61, -35, 1),
                          (3, -36, 8), (22, -11, 1)),
    ),
}


@lru_cache(maxsize=None)
def _sprite(filename):
    return pg.image.load(ASSETS / "vehicles" / filename).convert_alpha()


@lru_cache(maxsize=None)
def _vehicle_sprites(spec, wheel_radius):
    # Alle karosserier får samme rotasjonspunkt i bildet, midt mellom hjulene.
    assembled = pg.Surface((256, 172), pg.SRCALPHA)
    left, top = 128 - spec.axle[0], 146 - spec.axle[1]
    seat_x, seat_y = spec.driver_offset
    assembled.blit(
        _sprite("driver-body.png"), (left + 45 + seat_x, top + 22 + seat_y),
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


class Vehicle:
    # Piksler og sekunder. Juster disse verdiene for å endre kjørefølelsen.
    GRAVITY = 620.0
    BRAKE_ACCELERATION = 670.0
    REVERSE_ACCELERATION = 350.0
    REVERSE_SPEED = 190.0
    ROLLING_DRAG = 0.08
    SURFACE_DRAG = {"ice": 0.025, "mud": 0.30}
    ICE_GRIP_FACTOR = 0.43
    MUD_GRIP_FACTOR = 0.63
    MUD_POWER_FACTOR = 0.91
    MUD_SPEED_FACTOR = 0.74
    AIR_DRAG = 0.025
    AIR_TILT = 2.8
    AIR_TURN_SPEED = 15.0
    AIR_TURN_RESPONSE = 16.0
    INVERSE_INERTIA = 1 / 1700
    MAX_STEP = 1 / 240

    def __init__(
        self, x, y, vehicle_id="ridge", upgrades=None,
        course_version=CURRENT_COURSE_VERSION,
    ):
        # Bilens midtpunkt ligger i samme høyde som hjulakslingene.
        self.spec = VEHICLES[vehicle_id]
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
        self.head_contact = False
        self.pedal_physics = course_version >= 3
        self.surface_physics = course_version >= 5
        self.stunt_physics = course_version >= 6
        self.wheel_support = pg.Vector2()
        legacy_wheels = (
            course_version == 1 and vehicle_id in ("ridge", "tinde")
        )
        self.wheel_radius = 13 if legacy_wheels else self.spec.wheel_radius
        # Spøkelsesløp på gamle baner beholder de gamle kontaktpunktene.
        head_top = -(self.spec.axle[1] + 18) / 2
        roof = ((-30, -38, 0), (30, -38, 0)) if legacy_wheels else (
            (-12, head_top + 9, 8), (21, (25 - self.spec.axle[1]) / 2, 1),
        )
        body_points = self.spec.outline_contacts or (
            (-53, -8, 0), (57, -8, 0), *roof,
        )
        self.half_wheelbase = self.spec.half_wheelbase
        span, radius = self.half_wheelbase, self.wheel_radius
        self.contact_points = ((-span, 0, radius), (span, 0, radius),
                               *body_points)
        head_x, head_y = HEAD_POSITION
        seat_x, seat_y = self.spec.driver_offset
        axle_x, axle_y = self.spec.axle
        self.head_points = tuple(
            pg.Vector2((head_x + seat_x + x - axle_x) / 2,
                       (head_y + seat_y + y - axle_y) / 2)
            for x, y in HEAD_OUTLINE
        )
        self._update_wheel_positions()

        sprites = _vehicle_sprites(self.spec, self.wheel_radius)
        self.body, self.tire, self.ghost_body, self.ghost_tire = sprites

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
        self.head_contact = False
        self.grounded = self._resolve_contacts(terrain)
        self._update_wheel_positions()

    def _update_wheel_positions(self):
        half_x = self.half_wheelbase * math.cos(self.angle)
        half_y = self.half_wheelbase * math.sin(self.angle)
        self.wheels = [(self.x - half_x, self.y - half_y),
                       (self.x + half_x, self.y + half_y)]

    def _ground_contact(self, terrain, local_x, local_y, radius):
        # Roter kontaktpunktet med karosseriet, og finn den lokale flaten.
        offset = pg.Vector2(local_x, local_y).rotate_rad(self.angle)
        x, y = self.x + offset.x, self.y + offset.y
        gap = terrain.height_at(x) - y
        if gap > radius + 8:
            return None

        slope = terrain.slope_at(x)
        surface_x = x - gap * slope / (1 + slope * slope)
        normal = pg.Vector2(terrain.slope_at(surface_x), -1).normalize()
        surface_y = terrain.height_at(surface_x)
        separation = pg.Vector2(x - surface_x, y - surface_y)
        penetration = radius - separation.dot(normal)
        if penetration < 0:
            return None
        return offset, normal, penetration

    def _head_touches_ground(self, terrain):
        for point in self.head_points:
            offset = point.rotate_rad(self.angle)
            if self.y + offset.y >= terrain.height_at(self.x + offset.x):
                return True
        return False

    def _resolve_contacts(self, terrain):
        self.wheel_support.update(0, 0)
        grounded = False
        for _ in range(4):
            found_contact = False
            for index, point in enumerate(self.contact_points):
                contact = self._ground_contact(terrain, *point)
                if contact is None:
                    continue
                found_contact = True
                grounded |= index < 2
                self.body_contact |= index >= 2
                offset, normal, penetration = contact
                lever = offset.cross(normal)
                effective_mass = 1 + lever * lever * self.INVERSE_INERTIA
                # Bakken skyver bilen ut ved treff, men kan ikke dra den ned.
                normal_speed = (self.velocity.dot(normal)
                                + lever * self.angular_velocity)
                if normal_speed < 0:
                    if index < 2:
                        self.landing_impact = max(
                            self.landing_impact, -normal_speed,
                        )
                    impulse = -normal_speed / effective_mass
                    if self.pedal_physics and index < 2:
                        self.wheel_support += normal * impulse
                    self.velocity += impulse * normal
                    self.angular_velocity += (
                        impulse * lever * self.INVERSE_INERTIA
                    )
                correction = max(0, penetration - 0.18) * 0.65 / effective_mass
                self.x += normal.x * correction
                self.y += normal.y * correction
                self.angle += lever * correction * self.INVERSE_INERTIA
            if not found_contact:
                break
        return grounded

    def _drive(self, dt, throttle, terrain, surface):
        if self.pedal_physics:
            # Trykket på hjulene fra forrige delsteg bestemmer veigrepet.
            load = self.wheel_support.length()
            if load <= 0:
                return
            tangent = pg.Vector2(-self.wheel_support.y, self.wheel_support.x)
            tangent /= load
        else:
            tangent = pg.Vector2(1, terrain.slope_at(self.x)).normalize()
        speed_in_direction = self.velocity.dot(tangent) * throttle
        if speed_in_direction < -8:
            acceleration = self.BRAKE_ACCELERATION
        else:
            limit = self.drive_speed if throttle > 0 else self.REVERSE_SPEED
            strength = (self.drive_acceleration if throttle > 0
                        else self.REVERSE_ACCELERATION)
            if surface == "mud":
                limit *= self.MUD_SPEED_FACTOR
                strength *= self.MUD_POWER_FACTOR
            power = max(0.0, min(1.0, (limit - speed_in_direction) / 70))
            acceleration = strength * power
            if self.pedal_physics:
                speed_ratio = min(1.0, max(0.0, speed_in_direction / limit))
                acceleration *= 1 - 0.20 * speed_ratio ** 2
        if self.pedal_physics:
            traction = load * 0.94 * self.grip
            if surface == "ice":
                traction *= self.ICE_GRIP_FACTOR
            if self.stunt_physics and surface in ("ice", "mud"):
                traction *= self.spec.loose_grip
                if surface == "mud":
                    traction *= self.MUD_GRIP_FACTOR
            push = throttle * min(acceleration * dt, traction)
            self.velocity += tangent * push
            # Drivkraft under akslingen løfter fronten; bremsing senker den.
            self.angular_velocity -= (
                self.wheel_radius * push * self.INVERSE_INERTIA
            )
        else:
            push = acceleration * self.grip * throttle * dt
            self.velocity += tangent * push

    def _step(self, dt, throttle, tilt, terrain):
        self.velocity.y += self.GRAVITY * dt
        if self.grounded:
            if self.stunt_physics and self.spec.downforce:
                # Marktrykket øker med kvadratet av farten.
                ratio = min(1.0, abs(self.speed) / self.spec.speed)
                self.velocity.y += self.spec.downforce * ratio ** 2 * dt
            surface_at = getattr(terrain, "surface_at", None)
            surface = (
                surface_at(self.x)
                if surface_at and self.surface_physics else "normal"
            )
            if throttle:
                self._drive(dt, throttle, terrain, surface)
            rolling_drag = self.SURFACE_DRAG.get(surface, self.ROLLING_DRAG)
            self.velocity *= math.exp(-rolling_drag * dt)
            self.angular_velocity *= math.exp(-3.6 * dt)
        else:
            self.velocity *= math.exp(-self.AIR_DRAG * dt)
            if self.stunt_physics:
                # Rotasjonen bremser når spilleren slipper tasten.
                target = tilt * self.AIR_TURN_SPEED
                response = 1 - math.exp(-self.AIR_TURN_RESPONSE * dt)
                self.angular_velocity += (
                    target - self.angular_velocity
                ) * response
            else:
                self.angular_velocity += tilt * self.AIR_TILT * dt
                self.angular_velocity *= math.exp(-0.55 * dt)
        if self.grounded or not self.stunt_physics:
            self.angular_velocity = max(-4.0, min(4.0, self.angular_velocity))

        self.x += self.velocity.x * dt
        self.y += self.velocity.y * dt
        self.angle += self.angular_velocity * dt
        # Sjekk før hjul og karosseri flyttes ut av underlaget.
        self.head_contact = self._head_touches_ground(terrain)
        self.grounded = self._resolve_contacts(terrain)

        if self.grounded:
            tangent = pg.Vector2(1, terrain.slope_at(self.x)).normalize()
            self.wheel_speed = self.velocity.dot(tangent)
        else:
            self.wheel_speed *= math.exp(-0.15 * dt)
        wheel_turn = math.degrees(self.wheel_speed * dt / self.wheel_radius)
        self.wheel_angle = (self.wheel_angle - wheel_turn) % 360

    def update(self, dt, keys, terrain):
        gas = keys[pg.K_d] or keys[pg.K_RIGHT]
        reverse = keys[pg.K_a] or keys[pg.K_LEFT]
        throttle = int(gas) - int(reverse)
        nose_down = keys[pg.K_e] or keys[pg.K_DOWN]
        nose_up = keys[pg.K_q] or keys[pg.K_UP]
        tilt = int(nose_down) - int(nose_up)
        if self.pedal_physics and not self.stunt_physics and tilt == 0:
            tilt = -throttle
        self.landing_impact = 0.0
        self.body_contact = False
        self.head_contact = False

        # Små tidssteg gjør landingene stabile også ved lav bildefrekvens.
        remaining = max(0.0, min(dt, 0.05))
        while remaining > 1e-9 and not self.head_contact:
            step = min(remaining, self.MAX_STEP)
            self._step(step, throttle, tilt, terrain)
            remaining -= step
        self.angle = (self.angle + math.pi) % math.tau - math.pi
        self._update_wheel_positions()

    def pose(self):
        return self.x, self.y, self.angle, self.wheel_angle

    def draw_pose(self, screen, camera_x, pose, ghost=False):
        x, y, angle, wheel_angle = pose
        wheel_art = self.ghost_tire if ghost else self.tire
        body_art = self.ghost_body if ghost else self.body
        # Akslingen ligger 30 piksler under midten av karosseribildet.
        body_x = x + 30 * math.sin(angle) - camera_x
        body_y = y - 30 * math.cos(angle)
        body = pg.transform.rotate(body_art, -math.degrees(angle))
        screen.blit(body, body.get_rect(center=(round(body_x), round(body_y))))
        wheel = pg.transform.rotate(wheel_art, wheel_angle)
        span_x = self.half_wheelbase * math.cos(angle)
        span_y = self.half_wheelbase * math.sin(angle)
        for direction in (-1, 1):
            center = (round(x + direction * span_x - camera_x),
                      round(y + direction * span_y))
            screen.blit(wheel, wheel.get_rect(center=center))

    def draw(self, screen, camera_x=0):
        self.draw_pose(screen, camera_x, self.pose())
