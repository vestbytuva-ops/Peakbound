from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pygame as pg

from game.instruments import Instruments
from game.menu import MainMenu, MENU_STATES, MODES
from game.terrain import WORLDS
from game.vehicle import VEHICLES


INK = (15, 25, 35)
PAPER = (255, 251, 241)
MUTED = (214, 222, 218)
GOLD = (255, 208, 127)
RESULT_MEDAL = Path(__file__).resolve().parents[1] / "assets" / "menu" / "result-medal.png"


def _result_shade(width, height):
    strip = pg.Surface((1, height), pg.SRCALPHA)
    for y in range(height):
        fraction = min(1.0, max(0.0, (y / height - 0.12) / 0.70))
        strip.set_at((0, y), (8, 17, 24, round(34 + 202 * fraction ** 0.6)))
    return pg.transform.scale(strip, (width, height))


@dataclass
class Button:
    action: str
    rect: pg.Rect
    label: str
    active: bool
    enabled: bool


class UI:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.fonts = {}
        self.buttons = []
        self.focus = 0
        self.keyboard = True
        self.pointer = (-1, -1)
        self.instruments = Instruments()
        self.menu = MainMenu(width, height)
        self.result_shade = _result_shade(width, height)
        medal = pg.image.load(RESULT_MEDAL).convert_alpha()
        medal = medal.subsurface(medal.get_bounding_rect())
        self.medal = pg.transform.smoothscale(medal, (32, 45))
        self.result_coin = pg.transform.smoothscale(self.instruments.coin_icon, (30, 30))
        self.result_parcel = pg.transform.smoothscale(self.instruments.parcel, (30, 30))

    def reset(self):
        self.buttons.clear()
        self.focus = 0
        self.keyboard = True

    def handle(self, event):
        available = [button for button in self.buttons if button.enabled]
        if not available:
            return None
        self.focus %= len(available)
        if event.type == pg.MOUSEMOTION:
            self.pointer = event.pos
            self.keyboard = False
            for index, button in enumerate(available):
                if button.rect.collidepoint(self.pointer):
                    self.focus = index
                    break
        if event.type == pg.MOUSEBUTTONUP and event.button == 1:
            self.pointer = event.pos
            for button in available:
                if button.rect.collidepoint(event.pos):
                    return button.action
        if event.type == pg.KEYDOWN:
            if event.key in (pg.K_TAB, pg.K_DOWN, pg.K_RIGHT, pg.K_UP, pg.K_LEFT):
                backwards = event.key in (pg.K_UP, pg.K_LEFT) or getattr(event, "mod", 0) & pg.KMOD_SHIFT
                self.focus = (self.focus + (-1 if backwards else 1)) % len(available)
                self.keyboard = True
            elif event.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                return available[self.focus].action
        return None

    @lru_cache(maxsize=320)
    def _label(self, value, size, color, bold, heading):
        key = (size, bold, heading)
        if key not in self.fonts:
            family = "agencyfb,bahnschrift,impact" if heading else "segoeui,arial"
            self.fonts[key] = pg.font.SysFont(family, size, bold=bold or heading)
        return self.fonts[key].render(value, True, color)

    def text(self, screen, value, pos, size=22, color=PAPER, bold=False, anchor="topleft", *, heading=False):
        image = self._label(str(value), size, color, bold, heading)
        return screen.blit(image, image.get_rect(**{anchor: pos}))

    def box(self, screen, rect, fill, outline, radius):
        pg.draw.rect(screen, fill, rect, border_radius=radius)
        if outline:
            pg.draw.rect(screen, outline, rect, width=1, border_radius=radius)

    def add(self, action, rect, label, active=False, enabled=True):
        self.buttons.append(Button(action, pg.Rect(rect), label, active, enabled))

    def _draw_result_buttons(self, screen):
        available = [button for button in self.buttons if button.enabled]
        focused = available[self.focus % len(available)] if self.keyboard and available else None
        for button in available:
            r = button.rect
            selected = button is focused or (not self.keyboard and r.collidepoint(self.pointer))
            if selected:
                pg.draw.line(screen, GOLD, (r.left + 5, r.centery), (r.left + 23, r.centery), 2)
            self.text(screen, button.label, (r.left + 36, r.centery), 27,
                      GOLD if selected else PAPER, anchor="midleft")

    def draw(self, screen, game):
        self.buttons.clear()
        if game.state == "playing":
            self.instruments.draw(screen, game.run, self.text)
            return
        if game.state in MENU_STATES:
            self.menu.draw(screen, game, self)
        elif game.state == "paused":
            self.menu.draw_pause(screen, game, self)
        elif game.state == "result":
            self._result(screen, game)
            return
        if game.notice:
            self.box(screen, (245, 666, 790, 39), INK, GOLD, 9)
            self.text(screen, game.notice, (640, 686), 16, PAPER, anchor="center")

    def _result(self, screen, game):
        screen.blit(self.result_shade, (0, 0))
        run = game.run
        left = self.width * 7 // 100
        right = self.width * 64 // 100
        base = self.height * 84 // 100
        world = WORLDS[run.world_id].name
        vehicle = VEHICLES[run.vehicle_id].name
        context = f"{world}  ·  {MODES[run.mode]}  ·  {vehicle}"
        self.text(screen, context, (left, base - 365), 22, MUTED)
        self.text(screen, run.reason, (left, base - 319), 32, PAPER)
        distance = self.text(screen, f"{run.distance:.0f}", (left - 4, base - 281), 128,
                             heading=True)
        self.text(screen, "m", (distance.right + 10, base - 176), 44, MUTED, anchor="midleft")
        y = base - 124
        pg.draw.line(screen, MUTED, (left, y), (right - 62, y), width=1)
        y += 36
        score = self.text(screen, f"{run.score} poeng", (left, y), 24, anchor="midleft")
        coin = self.result_coin.get_rect(midleft=(score.right + 31, y))
        screen.blit(self.result_coin, coin)
        earnings = self.text(screen, f"+{run.coins} mynter", (coin.right + 8, y), 24, anchor="midleft")
        if run.mode == "post":
            parcel = self.result_parcel.get_rect(midleft=(earnings.right + 31, y))
            screen.blit(self.result_parcel, parcel)
            self.text(screen, f"{run.deliveries} levert", (parcel.right + 8, y), 24, anchor="midleft")

        if game.new_best:
            medal = self.medal.get_rect(midleft=(left, base - 18))
            screen.blit(self.medal, medal)
            self.text(screen, "Ny rekord", (medal.right + 11, base - 18), 24, GOLD, True, "midleft")
        elif game.pending_save:
            self.text(screen, "Turen kunne ikke lagres", (left, base - 18), 24, GOLD, anchor="midleft")
        elif game.last_record is None:
            self.text(screen, "Kjør litt lenger for å lagre et forsøk.", (left, base - 18),
                      23, MUTED, anchor="midleft")

        width = self.width - left - right
        if game.pending_save:
            actions = [("retry_save", "Prøv å lagre igjen"), ("discard_run", "Gå til meny uten å lagre")]
        else:
            actions = [("retry", "Kjør igjen")]
            if game.last_record and game.last_record.frames:
                actions.append(("race", "Slå denne turen"))
            actions.append(("menu", "Til hovedmenyen"))
        for i, (action, label) in enumerate(actions):
            row = base - 205 + 57 * i
            self.add(action, (right, row, width, 51), label)
        self._draw_result_buttons(screen)
        if game.notice:
            self.text(screen, game.notice, (left, self.height - 42), 18, MUTED, anchor="midleft")
