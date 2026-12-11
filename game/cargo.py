"""Bevegelsen til gavene på bilen i Fjellpost."""

from math import sin


class Cargo:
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
        acceleration = (
            0.0
            if self._last_speed is None
            else (speed - self._last_speed) / dt
        )
        self._last_speed = speed
        acceleration = max(-900.0, min(900.0, acceleration))

        impact = 0.0
        if vehicle.grounded:
            if self._airtime > 0.10:
                impact = vehicle.landing_impact
            self._airtime = 0.0
        else:
            self._airtime += dt

        # Strikken trekker pakken mot midten. Helling,
        # bremsing og rotasjon kan skyve den mot samme kant.
        slope_force = 285.0 * sin(vehicle.angle) if vehicle.grounded else 0.0
        load = (
            slope_force - 0.51 * acceleration - 55.0 * vehicle.angular_velocity
        )
        restoring_force = (
            self.SPRING_STRENGTH * self.offset
            + self.DAMPING * self._slide_speed
        )
        self._slide_speed += (load - restoring_force) * dt
        self._slide_speed -= 0.14 * impact * sin(vehicle.angle)
        self.offset += self._slide_speed * dt

        edge_impact = False
        if abs(self.offset) > self.SLIDE_LIMIT:
            self.offset = max(
                -self.SLIDE_LIMIT, min(self.SLIDE_LIMIT, self.offset)
            )
            edge_impact = abs(self._slide_speed) >= 24
            self._slide_speed *= -0.28

        self._cooldown = max(0.0, self._cooldown - dt)
        unstable = (
            abs(self.offset) >= 8 or abs(vehicle.angular_velocity) >= 1.7
        )
        if self._cooldown == 0 and (
            edge_impact or impact >= 185 or (impact >= 125 and unstable)
        ):
            self._cooldown = self.DAMAGE_COOLDOWN
            return True
        return False
