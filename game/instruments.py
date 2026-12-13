"""Show speed, fuel, distance and progress during a run."""

from collections.abc import Callable

import pygame as pg

from game.paths import ASSETS
from game.progress import format_currency
from game.run import GIFT_CAPACITY, PIXELS_PER_METRE, Run

MAX_SPEED = 120
PAPER = (246, 241, 222)
GREEN = (181, 226, 146)
GOLD = (241, 197, 103)
RED = (247, 126, 109)
SHADOW = (15, 21, 24)


def _sprite(filename, folder="instruments"):
    return pg.image.load(ASSETS / folder / filename).convert_alpha()


class Instruments:
    """Draw the dashboard shared by all three modes."""

    def __init__(self) -> None:
        """Load the dial, needle and icons once."""
        self.face = _sprite("meter-rpm.png")
        self.needle = _sprite("meter-needle.png")
        self.fuel_icon = _sprite("fuel-icon.png")
        self.distance_icon = _sprite("distance-icon.png")
        self.coin_icon = _sprite("coin-icon.png")
        self.track = _sprite("progressbar-bg.png")
        self.parcel = _sprite("package.png", folder="pickups")
        self.face_bottom = self.face.get_bounding_rect().bottom

    @staticmethod
    def _readout(screen, text, value, pos, size, color=PAPER, anchor="midleft"):
        x, y = pos
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 2)):
            text(screen, value, (x + dx, y + dy), size, SHADOW, True, anchor)
        return text(screen, value, pos, size, color, True, anchor)

    def draw(self, screen: pg.Surface, run: Run, text: Callable[..., pg.Rect]) -> None:
        """Show the gauges, rewards and any gift or chase details."""
        center_x = screen.get_width() // 2
        floor = screen.get_height() - 14
        left = center_x - self.face.get_width() // 2
        top = floor - self.face_bottom - 24
        screen.blit(self.face, (left, top))

        # Rotate only the needle so the dial markings stay in place.
        speed = run.vehicle.velocity.length() / PIXELS_PER_METRE * 3.6
        angle = 120 - 240 * min(1, speed / MAX_SPEED)
        pivot = pg.Vector2(center_x, top + 128)
        offset = pg.Vector2(-0.5, -41).rotate(-angle)
        needle = pg.transform.rotate(self.needle, angle)
        screen.blit(needle, needle.get_rect(center=(round(pivot.x + offset.x),
                                                    round(pivot.y + offset.y))))
        self._readout(screen, text, f"{speed:.0f} km/h", (center_x, floor), 22,
                      anchor="midbottom")

        info_x = left - 185
        distance_y = floor - 120
        coins_y = floor - 49
        screen.blit(self.distance_icon, self.distance_icon.get_rect(midleft=(info_x, distance_y)))
        self._readout(screen, text, f"{round(run.current_distance)} m",
                      (info_x + 73, distance_y), 25)
        amount = self._readout(screen, text, format_currency(run.coins),
                               (left - 12, coins_y), 23, GOLD, "midright")
        icon = self.coin_icon.get_rect(midright=(amount.left - 8, coins_y))
        screen.blit(self.coin_icon, icon)
        if run.elapsed < run.flip_reward_until:
            bonus = f"{run.flip_name} +{format_currency(run.flip_reward)}"
            self._readout(screen, text, bonus, (center_x, 55), 24, GOLD,
                          anchor="center")

        tank_x = left + self.face.get_width() + 7
        tank_y = floor - 120
        screen.blit(self.fuel_icon, self.fuel_icon.get_rect(midleft=(tank_x, tank_y)))
        rail = self.track.get_rect(midleft=(tank_x + 70, tank_y))
        inner = rail.inflate(-10, -10)
        fraction = max(0, min(1, run.fuel / run.capacity))
        pg.draw.rect(screen, SHADOW, inner)
        if fraction:
            color = RED if fraction < 0.22 else GREEN
            fill = pg.Rect(inner.x, inner.y, max(1, round(inner.width * fraction)), inner.height)
            pg.draw.rect(screen, color, fill)
        screen.blit(self.track, rail)
        if run.refuel_until > run.elapsed:
            value, color = f"+{run.refuel_amount:.0f}", GREEN
        elif not run.engine_running:
            value, color = "Empty tank", RED
        else:
            value, color = f"{fraction:.0%}", PAPER
        self._readout(screen, text, value, (rail.centerx, rail.bottom + 2),
                      17, color, anchor="midtop")
        if run.mode == "post":
            screen.blit(self.parcel, self.parcel.get_rect(midleft=(tank_x, coins_y)))
            color = RED if run.gifts_left < GIFT_CAPACITY else PAPER
            gifts = f"{run.gifts_left}/{GIFT_CAPACITY} gifts left"
            cabins = f"{run.deliveries} delivered"
            self._readout(screen, text, gifts,
                          (tank_x + 70, coins_y - 9), 23, color)
            self._readout(screen, text, cabins,
                          (tank_x + 70, coins_y + 16), 17)
            if run.elapsed < run.gift_lost_until:
                self._readout(screen, text, "Gift lost",
                              (tank_x + 70, coins_y + 39), 19, RED)
        elif run.chase:
            lead = run.chase.gap(run.vehicle.x) / PIXELS_PER_METRE
            color = RED if lead <= 3 else GOLD if lead <= 5 else PAPER
            self._readout(screen, text, f"Lead: {lead:.1f} m",
                          (tank_x + 5, coins_y - 9), 23, color)
            self._readout(screen, text, f"Skeletons: {run.chase.size}",
                          (tank_x + 5, coins_y + 16), 17)
