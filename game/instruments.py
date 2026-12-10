import pygame as pg

from game.paths import ASSETS
from game.run import GIFT_CAPACITY, PIXELS_PER_METRE


MAX_SPEED = 120
PAPER = (246, 241, 222)
MUTED = (191, 206, 201)
GREEN = (181, 226, 146)
GOLD = (241, 197, 103)
RED = (247, 126, 109)
SHADOW = (15, 21, 24)


def _sprite(filename, folder="instruments"):
    return pg.image.load(ASSETS / folder / filename).convert_alpha()


class Instruments:
    def __init__(self):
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
        text(screen, value, pos, size, color, True, anchor)

    def draw(self, screen, run, text):
        center_x = screen.get_width() // 2
        floor = screen.get_height() - 14
        left = center_x - self.face.get_width() // 2
        top = floor - self.face_bottom - 24
        screen.blit(self.face, (left, top))

        # Bare nålen beveger seg. De originale merkene på skiven forblir synlige.
        speed = run.vehicle.velocity.length() / PIXELS_PER_METRE * 3.6
        angle = 120 - 240 * min(1, speed / MAX_SPEED)
        pivot = pg.Vector2(center_x, top + 128)
        offset = pg.Vector2(-0.5, -41).rotate(-angle)
        needle = pg.transform.rotate(self.needle, angle)
        screen.blit(needle, needle.get_rect(center=(round(pivot.x + offset.x),
                                                    round(pivot.y + offset.y))))
        self._readout(screen, text, f"{speed:.0f} km/t", (center_x, floor), 22, anchor="midbottom")

        info_x = left - 185
        distance_y = floor - 120
        coins_y = floor - 49
        screen.blit(self.distance_icon, self.distance_icon.get_rect(midleft=(info_x, distance_y)))
        self._readout(screen, text, f"{int(run.distance)} m", (info_x + 73, distance_y), 25)
        screen.blit(self.coin_icon, self.coin_icon.get_rect(midleft=(info_x, coins_y)))
        self._readout(screen, text, f"{run.coins}", (info_x + 73, coins_y - 12), 23, GOLD)
        self._readout(screen, text, f"{run.score} poeng", (info_x + 73, coins_y + 15), 16, MUTED)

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
        value = f"+{run.refuel_amount:.0f}" if run.refuel_until > run.elapsed else f"{fraction:.0%}"
        self._readout(screen, text, value, (rail.centerx, rail.bottom + 2), 17,
                      GREEN if value.startswith("+") else PAPER, anchor="midtop")
        if run.mode == "post":
            screen.blit(self.parcel, self.parcel.get_rect(midleft=(tank_x, coins_y)))
            color = RED if run.package_health < GIFT_CAPACITY else PAPER
            self._readout(screen, text, f"{run.package_health}/{GIFT_CAPACITY} gaver · {run.deliveries} levert",
                          (tank_x + 70, coins_y), 17, color)
        elif run.chase:
            color = RED if run.chase.gap(run.vehicle.x) < 5 * PIXELS_PER_METRE else PAPER
            self._readout(screen, text, f"Skjeletter: {run.chase.size}",
                          (tank_x + 5, coins_y), 18, color)
