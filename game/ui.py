from dataclasses import dataclass
from functools import lru_cache

import pygame as pg

from game.instruments import Instruments
from game.menu import MainMenu, MENU_STATES


INK = (15, 25, 35)
PANEL = (23, 37, 49)
FIELD = (30, 48, 62)
EDGE = (50, 73, 86)
PAPER = (242, 247, 242)
MUTED = (165, 189, 198)
LIME = (208, 235, 147)
GOLD = (255, 203, 104)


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
        self.shade = pg.Surface((width, height), pg.SRCALPHA)
        self.shade.fill((9, 17, 26, 188))
        self.instruments = Instruments()
        self.menu = MainMenu(width, height)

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
        if event.type == pg.MOUSEBUTTONUP and event.button == 1:
            self.pointer = event.pos
            for button in available:
                if button.rect.collidepoint(event.pos):
                    return button.action
        if event.type == pg.KEYDOWN:
            if event.key in (pg.K_TAB, pg.K_DOWN, pg.K_RIGHT, pg.K_UP, pg.K_LEFT):
                backwards = event.key in (pg.K_UP, pg.K_LEFT) or getattr(event, "mod", 0) & pg.KMOD_SHIFT
                self.focus = (self.focus + (-1 if backwards else 1)) % len(available) if self.keyboard else 0
                self.keyboard = True
            elif event.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                return available[self.focus].action
        return None

    @lru_cache(maxsize=320)
    def _label(self, value, size, color, bold):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = pg.font.SysFont("segoeui,arial", size, bold=bold)
        return self.fonts[key].render(value, True, color)

    def text(self, screen, value, pos, size=22, color=PAPER, bold=False, anchor="topleft"):
        image = self._label(str(value), size, color, bold)
        screen.blit(image, image.get_rect(**{anchor: pos}))

    def box(self, screen, rect, fill=PANEL, outline=EDGE, radius=13):
        pg.draw.rect(screen, fill, rect, border_radius=radius)
        if outline:
            pg.draw.rect(screen, outline, rect, width=1, border_radius=radius)

    def add(self, action, rect, label, active=False, enabled=True):
        self.buttons.append(Button(action, pg.Rect(rect), label, active, enabled))

    def _draw_buttons(self, screen):
        available = [b for b in self.buttons if b.enabled]
        focused = available[self.focus % len(available)] if self.keyboard and available else None
        for button in self.buttons:
            r = button.rect
            primary = button.action in ("start", "retry", "resume", "race")
            hover = button.enabled and r.collidepoint(self.pointer)
            bg = LIME if primary else ((39, 65, 69) if button.active else FIELD)
            if hover and not primary:
                bg = (48, 72, 82)
            elif hover:
                bg = (227, 246, 179)
            if not button.enabled:
                bg = PANEL
            line = LIME if button.active else EDGE
            self.box(screen, r, bg, line, 9)
            if button is focused:
                pg.draw.rect(screen, GOLD, r.inflate(6, 6), width=2, border_radius=12)
            fg = INK if primary else (PAPER if button.enabled else MUTED)
            self.text(screen, button.label, r.center, 18, fg, True, "center")

    def draw(self, screen, game):
        self.buttons.clear()
        if game.state == "playing":
            self.instruments.draw(screen, game.run, self.text)
            return
        if game.state in MENU_STATES:
            self.menu.draw(screen, game, self)
        else:
            screen.blit(self.shade, (0, 0))
            if game.state == "paused":
                self._pause(screen)
            elif game.state == "result":
                self._result(screen, game)
            self._draw_buttons(screen)
        if game.notice:
            self.box(screen, (245, 666, 790, 39), INK, GOLD, 9)
            self.text(screen, game.notice, (640, 686), 16, PAPER, anchor="center")

    def _pause(self, screen):
        self.box(screen, (406, 164, 468, 374), INK)
        self.text(screen, "Pause", (640, 199), 48, PAPER, True, "midtop")
        self.add("resume", (458, 291, 364, 49), "Fortsett")
        self.add("restart", (458, 351, 364, 49), "Start på nytt")
        self.add("finish", (458, 411, 364, 49), "Avslutt turen")

    def _result(self, screen, game):
        run = game.run
        self.box(screen, (311, 116, 658, 496), INK)
        self.text(screen, run.reason, (640, 142), 38, PAPER, True, "midtop")
        self.text(screen, f"{run.distance:.0f} m", (640, 200), 68, LIME, True, "midtop")
        package_word = "pakke" if run.deliveries == 1 else "pakker"
        tail = f" · {run.deliveries} {package_word} levert" if run.mode == "post" else ""
        self.text(screen, f"{run.score} poeng · +{run.coins} mynter{tail}", (640, 301), 22, PAPER, False, "midtop")
        line = "Rekord lagret" if game.new_best else "Turen er lagret som spøkelsesbil"
        if game.last_record is None:
            line = "Kjør litt lenger for å lagre et forsøk." if not game.progress.error else game.progress.error
        self.text(screen, line, (640, 351), 17, MUTED, anchor="midtop")
        self.add("retry", (357, 409, 271, 60), "Kjør igjen",
                 enabled=not game.pending_save)
        self.add("race", (649, 409, 271, 60), "Slå denne turen",
                 enabled=bool(game.last_record and game.last_record.frames))
        if game.pending_save:
            self.add("retry_save", (357, 489, 271, 52), "Prøv å lagre igjen")
            self.add("discard_run", (649, 489, 271, 52), "Gå til meny uten å lagre")
        else:
            self.add("menu", (357, 489, 563, 52), "Til hovedmenyen")
