from functools import lru_cache

import pygame as pg

from game import MODES
from game.instruments import Instruments
from game.terrain import WORLD_PRICES, WORLDS


PAPER = (255, 251, 241)
GOLD = (255, 208, 127)


class HUD:
    def __init__(self, width, height):
        self.instruments = Instruments()
        self.shade = pg.Surface((width, height), pg.SRCALPHA)
        self.shade.fill((13, 23, 32, 185))

    @staticmethod
    @lru_cache(maxsize=24)
    def _font(size, bold):
        return pg.font.SysFont("segoeui,arial", size, bold=bold)

    def text(self, screen, value, pos, size=22, color=PAPER,
             bold=False, anchor="topleft"):
        image = self._font(size, bold).render(value, True, color)
        screen.blit(image, image.get_rect(**{anchor: pos}))

    def draw(self, screen, game):
        run = game.run
        self.instruments.draw(screen, run, self.text)
        route = (f"{run.vehicle.spec.name}  ·  {game.terrain.world.name}"
                 f"  ·  {MODES[run.mode]}")
        if game.ghost:
            route += "  ·  Spøkelsesløp"
        if game.state == "playing":
            if run.elapsed < 5:
                self.text(screen, route, (24, 18), bold=True)
                self.text(screen, "→ Gass   ← Brems   Esc Pause", (24, 48), 18)
            if game.notice:
                self.text(screen, game.notice, (24, 80), 18, GOLD)
            return

        screen.blit(self.shade, (0, 0))
        x, y = screen.get_rect().center
        title = "Pause" if game.state == "paused" else run.reason
        self.text(screen, title, (x, y - 90), 42, bold=True, anchor="center")
        self.text(screen, f"{route}  ·  {int(run.distance)} m",
                  (x, y - 40), 23, anchor="center")
        if game.pending_save:
            controls = "R prøv lagring igjen  ·  Esc avslutt uten å lagre turen"
        elif game.state == "paused":
            controls = "Esc fortsett  ·  R start på nytt"
        else:
            controls = "R start på nytt  ·  Esc avslutt"
        self.text(screen, controls, (x, y + 12), anchor="center")
        if not game.pending_save:
            self.text(screen, "Ny tur: 1–4 bytt bil  ·  F bytt fjell  ·  M bytt modus  ·  G kjør mot rekord",
                      (x, y + 50), 18, anchor="center")
            mountain = game.next_mountain
            if mountain:
                offer = f"U åpne {WORLDS[mountain].name} for {WORLD_PRICES[mountain]} mynter"
                self.text(screen, offer, (x, y + 76), 18, anchor="center")
        if game.notice:
            self.text(screen, game.notice, (x, y + 96), 18, GOLD, anchor="center")
