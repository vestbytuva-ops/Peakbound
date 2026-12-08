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
    suspension_travel: float = 28.0

    def speed_for_engine(self, level):
        return self.speed + 18 * level


VEHICLES = {
    "ridge": VehicleSpec(
        "Ridge", "Car.png", "Tire.png", (128, 112), 13,
        "Lavt forbruk og jevn fjæring.", 470, 510, 1.0, 1.0,
    ),
    "tinde": VehicleSpec(
        "Tinde", "car-monster.png", "car-monster-tire.png", (130, 99), 20,
        "Sterk i bakker med lang fjæringsvei.", 565, 465, 1.20, 1.16,
        loose_grip=1.10, suspension_travel=36,
    ),
    "rally": VehicleSpec(
        "Rally", "car-rallycar.png", "car_gravel_tire.png", (129, 92), 14,
        "Best grep på is og gjørme.", 525, 495, 1.24, 1.04,
        half_wheelbase=39, driver_offset=(-2, 2), loose_grip=1.40,
        suspension_travel=31,
        outline_contacts=((-60, -4, 0), (57, -5, 0), (-61, -42, 2),
                          (-12, -44, 9), (17, -33, 1)),
    ),
    "formel": VehicleSpec(
        "Formel", "car-racecar.png", "car_formula_tire.png", (126, 86), 14,
        "Høy fart og mer marktrykk når farten øker.", 495, 590, 0.88, 1.10,
        half_wheelbase=37, driver_offset=(23, 14), loose_grip=0.90,
        downforce=300, suspension_travel=16,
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
    GRAVITY = 470.0
    SUSPENSION_DAMPING = 5.0
    BRAKE_ACCELERATION = 670.0
    REVERSE_ACCELERATION = 350.0
    REVERSE_SPEED = 190.0
    ROLLING_DRAG = 0.08
    SURFACE_DRAG = {"ice": 0.025, "mud": 0.30}
    SURFACE_GRIP = {"ice": 0.43, "mud": 0.63}
    MUD_POWER_FACTOR = 0.91
    MUD_SPEED_FACTOR = 0.74
    AIR_DRAG = 0.025
    AIR_TORQUE = 16.0
    MAX_SPIN = 6.9
    SPIN_DRAG = 1.45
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
        self.wheel_support = pg.Vector2()
        self.wheel_loads = [0.0, 0.0]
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
        travel = self.spec.suspension_travel
        self.suspension_droop = travel * 0.44
        # I hvile bærer hver fjær halve vekten ved normal hjulhøyde.
        self.spring_rate = self.GRAVITY / (2 * self.suspension_droop)
        # Den harde hjulkollisjonen stopper hjulet ved full kompresjon.
        stop = self.suspension_droop - travel
        self.contact_points = ((-span, stop, radius), (span, stop, radius),
                               *body_points)
        head_x, head_y = HEAD_POSITION
        seat_x, seat_y = self.spec.driver_offset
        axle_x, axle_y = self.spec.axle
        self.head_points = tuple(
            pg.Vector2((head_x + seat_x + x - axle_x) / 2,
                       (head_y + seat_y + y - axle_y) / 2)
            for x, y in HEAD_OUTLINE
        )
        self.wheels = [(self.x - span, self.y), (self.x + span, self.y)]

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
        self.grounded |= self._update_suspension(0, terrain)

    def _ground_contact(self, terrain, local_x, local_y, radius):
        # Roter kontaktpunktet med karosseriet, og finn den lokale flaten.
        offset = pg.Vector2(local_x, local_y).rotate_rad(self.angle)
        x, y = self.x + offset.x, self.y + offset.y
        gap = terrain.height_at(x) - y
        if gap > radius + 14:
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

    def _update_suspension(self, dt, terrain):
        # Hvert hjul kan trekkes opp i karosseriet når bakken presser på.
        down = pg.Vector2(0, 1).rotate_rad(self.angle)
        wheels = []
        support = pg.Vector2()
        angular_impulse = 0.0
        grounded = False
        for index, base_x in enumerate((-self.half_wheelbase,
                                        self.half_wheelbase)):
            contact = self._ground_contact(
                terrain, base_x, self.suspension_droop, self.wheel_radius,
            )
            if contact is None:
                offset = pg.Vector2(base_x, self.suspension_droop)
                offset.rotate_rad_ip(self.angle)
            else:
                offset, normal, penetration = contact
                alignment = -down.dot(normal)
                if alignment > 0.35:
                    compression = min(self.spec.suspension_travel,
                                      penetration / alignment)
                    offset -= down * compression
                    lever = offset.cross(normal)
                    normal_speed = (self.velocity.dot(normal)
                                    + lever * self.angular_velocity)
                    force = (self.spring_rate * compression
                             - self.SUSPENSION_DAMPING * normal_speed)
                    impulse = max(0, force) * dt
                    self.wheel_loads[index] += impulse
                    support += normal * impulse
                    angular_impulse += lever * impulse
                    grounded |= force > 0
                    self.landing_impact = max(
                        self.landing_impact, -normal_speed,
                    )
            wheels.append((self.x + offset.x, self.y + offset.y))
        self.wheels = wheels
        self.velocity += support
        self.wheel_support += support
        self.angular_velocity += angular_impulse * self.INVERSE_INERTIA
        return grounded

    def _resolve_contacts(self, terrain):
        self.wheel_support.update(0, 0)
        self.wheel_loads = [0.0, 0.0]
        self.body_contact = False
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
                    if index < 2:
                        self.wheel_support += normal * impulse
                        self.wheel_loads[index] += impulse
                    self.velocity += impulse * normal
                    self.angular_velocity += (
                        impulse * lever * self.INVERSE_INERTIA
                    )
                    if index >= 2:
                        # Friksjon bremser karosseriet når det skraper i bakken.
                        tangent = pg.Vector2(-normal.y, normal.x)
                        arm = offset.cross(tangent)
                        slip = (self.velocity.dot(tangent)
                                + arm * self.angular_velocity)
                        mass_factor = 1 + arm * arm * self.INVERSE_INERTIA
                        grip = 0.7 * impulse
                        friction = max(-grip, min(grip, -slip / mass_factor))
                        self.velocity += tangent * friction
                        self.angular_velocity += (
                            arm * friction * self.INVERSE_INERTIA
                        )
                correction = max(0, penetration - 0.18) * 0.65 / effective_mass
                self.x += normal.x * correction
                self.y += normal.y * correction
                self.angle += lever * correction * self.INVERSE_INERTIA
            if not found_contact:
                break
        return grounded

    def _drive(self, dt, throttle, terrain, surface):
        # Trykket på hjulene fra forrige delsteg bestemmer veigrepet.
        load = self.wheel_support.length()
        if load <= 0:
            return
        tangent = pg.Vector2(-self.wheel_support.y, self.wheel_support.x) / load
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
            speed_ratio = min(1.0, max(0.0, speed_in_direction / limit))
            acceleration *= 1 - 0.20 * speed_ratio ** 2
        # Forhjulet kan være på is mens bakhjulet fortsatt står på grus.
        traction = 0.0
        for (x, _), wheel_load in zip(self.wheels, self.wheel_loads):
            material = terrain.surface_at(x)
            grip = self.grip
            if material in self.SURFACE_GRIP:
                grip *= self.SURFACE_GRIP[material] * self.spec.loose_grip
            traction += 0.94 * wheel_load * grip
        push = throttle * min(acceleration * dt, traction)
        self.velocity += tangent * push
        self.angular_velocity -= (
            self.wheel_radius * push * self.INVERSE_INERTIA
        )

    def _step(self, dt, throttle, tilt, terrain):
        self.velocity.y += self.GRAVITY * dt
        if self.grounded or self.body_contact:
            if self.grounded and self.spec.downforce:
                # Marktrykket øker med kvadratet av farten.
                ratio = min(1.0, abs(self.speed) / self.spec.speed)
                self.velocity.y += self.spec.downforce * ratio ** 2 * dt
            surface = terrain.surface_at(self.x)
            if self.grounded and throttle:
                self._drive(dt, throttle, terrain, surface)
            rolling_drag = self.SURFACE_DRAG.get(surface, self.ROLLING_DRAG)
            self.velocity *= math.exp(-rolling_drag * dt)
            self.angular_velocity *= math.exp(-0.8 * dt)
        else:
            self.velocity *= math.exp(-self.AIR_DRAG * dt)
            # Pedalen endrer rotasjonsfarten. Motsatt pedal bremser spinnet.
            torque = self.AIR_TORQUE
            if tilt * self.angular_velocity < 0:
                torque *= 1.8
            spin = self.angular_velocity + tilt * torque * dt
            spin *= math.exp(-self.SPIN_DRAG * dt)
            self.angular_velocity = max(-self.MAX_SPIN,
                                        min(self.MAX_SPIN, spin))

        self.x += self.velocity.x * dt
        self.y += self.velocity.y * dt
        self.angle += self.angular_velocity * dt
        # Sjekk før hjul og karosseri flyttes ut av underlaget.
        self.head_contact = self._head_touches_ground(terrain)
        self.grounded = self._resolve_contacts(terrain)
        self.grounded |= self._update_suspension(dt, terrain)

        if self.grounded:
            tangent = pg.Vector2(1, terrain.slope_at(self.x)).normalize()
            self.wheel_speed = self.velocity.dot(tangent)
        elif throttle:
            target = self.drive_speed if throttle > 0 else -self.REVERSE_SPEED
            change = self.BRAKE_ACCELERATION * dt
            self.wheel_speed += max(-change,
                                    min(change, target - self.wheel_speed))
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
        if not (nose_up or nose_down):
            tilt = -throttle
        self.landing_impact = 0.0
        self.head_contact = False

        # Små tidssteg gjør landingene stabile også ved lav bildefrekvens.
        remaining = max(0.0, min(dt, 0.05))
        while remaining > 1e-9 and not self.head_contact:
            step = min(remaining, self.MAX_STEP)
            self._step(step, throttle, tilt, terrain)
            remaining -= step
        self.angle = (self.angle + math.pi) % math.tau - math.pi

    def pose(self):
        return self.x, self.y, self.angle, self.wheel_angle

    def draw_pose(self, screen, camera_x, pose, ghost=False, wheels=None):
        x, y, angle, wheel_angle = pose
        wheel_art = self.ghost_tire if ghost else self.tire
        body_art = self.ghost_body if ghost else self.body
        if wheels is None:
            span_x = self.half_wheelbase * math.cos(angle)
            span_y = self.half_wheelbase * math.sin(angle)
            wheels = ((x - span_x, y - span_y), (x + span_x, y + span_y))
        wheel_centers = [
            (round(wx - camera_x), round(wy)) for wx, wy in wheels
        ]
        if not ghost:
            # Festet ligger innenfor karosseriet og følger vinkelen på bilen.
            mount_x = self.half_wheelbase - 20
            for side, hub in zip((-1, 1), wheel_centers):
                mount = pg.Vector2(side * mount_x, -12).rotate_rad(angle)
                start = (round(x + mount.x - camera_x), round(y + mount.y))
                pg.draw.line(screen, (43, 47, 51), start, hub, width=5)

        # Akslingen ligger 30 piksler under midten av karosseribildet.
        body_x = x + 30 * math.sin(angle) - camera_x
        body_y = y - 30 * math.cos(angle)
        body = pg.transform.rotate(body_art, -math.degrees(angle))
        screen.blit(body, body.get_rect(center=(round(body_x), round(body_y))))
        wheel = pg.transform.rotate(wheel_art, wheel_angle)
        for center in wheel_centers:
            screen.blit(wheel, wheel.get_rect(center=center))

    def draw(self, screen, camera_x=0):
        self.draw_pose(screen, camera_x, self.pose(), wheels=self.wheels)
