from dataclasses import dataclass
from functools import lru_cache

import pygame as pg

from game.instruments import Instruments
from game.menu import BACKGROUND, MENU_STATES, MUTED, MainMenu
from game.paths import ASSETS
from game.progress import format_currency
from game.run import CAUGHT, OUT_OF_FUEL


PAPER = (255, 251, 241)
BUTTON = (36, 41, 51)
FOCUSED = (56, 73, 92)
PRESSED = (30, 43, 59)
EDGE = (106, 118, 135)
FOCUS_EDGE = (185, 207, 228)
ACTIVE_MARK = (130, 158, 184)
MENU_CONFIRM = ASSETS / "feedback" / "menu-confirm.ogg"
RESULT_TITLES = {CAUGHT: "Caught by Skeletons", OUT_OF_FUEL: OUT_OF_FUEL}
NAVIGATION_KEYS = {pg.K_UP: -1, pg.K_LEFT: -1, pg.K_DOWN: 1, pg.K_RIGHT: 1, pg.K_TAB: 1}


@dataclass
class Button:
    action: str
    rect: pg.Rect
    label: str
    active: bool
    enabled: bool


class UI:
    def __init__(self, width):
        self.center_x = width // 2
        self.fonts = {}
        self.buttons = []
        self.focused_action = None
        self.pointer = None
        self.pressed_action = None
        self.confirm_sound = pg.mixer.Sound(MENU_CONFIRM) if pg.mixer.get_init() else None
        if self.confirm_sound:
            self.confirm_sound.set_volume(0.25)
        self.instruments = Instruments()
        self.menu = MainMenu(width)

    def reset(self):
        self.buttons.clear()
        self.focused_action = None
        self.pressed_action = None
        self.pointer = None

    def play_confirm(self, sound_enabled):
        if not self.confirm_sound:
            return
        self.confirm_sound.stop()
        if sound_enabled:
            self.confirm_sound.play()

    def _available(self):
        return [button for button in self.buttons if button.enabled]

    def previewing(self, action: str) -> bool:
        """Allow price previews on disabled buttons without enabling a purchase."""
        if self.pointer is None:
            return action == self.focused_action
        return any(b.action == action and b.rect.collidepoint(self.pointer) for b in self.buttons)

    def focused_button(self):
        available = self._available()
        if not available:
            return None
        for button in available:
            if button.action == self.focused_action:
                return button
        if self.focused_action is not None:
            # Return focus to the car if an upgrade becomes unavailable.
            return next(
                (button for button in available if button.active), available[0]
            )
        return available[0]

    def handle(self, event):
        if event.type == pg.WINDOWFOCUSLOST:
            self.pressed_action = None
            return None
        available = self._available()
        if event.type == pg.KEYDOWN and available:
            self.pressed_action = None
            self.pointer = None
            focused = self.focused_button()
            if event.key in NAVIGATION_KEYS:
                direction = NAVIGATION_KEYS[event.key]
                if event.key == pg.K_TAB and getattr(event, "mod", 0) & pg.KMOD_SHIFT:
                    direction = -1
                position = (available.index(focused) + direction) % len(available)
                self.focused_action = available[position].action
            elif event.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                return focused.action
        elif (event.type == pg.MOUSEMOTION
              or (event.type in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP) and event.button == 1)):
            self.pointer = event.pos
            target = None
            for button in available:
                if button.rect.collidepoint(self.pointer):
                    target = button.action
                    self.focused_action = target
                    break
            if event.type == pg.MOUSEBUTTONDOWN:
                self.pressed_action = target
            elif event.type == pg.MOUSEBUTTONUP:
                pressed = self.pressed_action
                self.pressed_action = None
                if pressed == target:
                    return target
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

    def add(self, action, rect, label, active=False, enabled=True):
        self.buttons.append(Button(action, pg.Rect(rect), label, active, enabled))

    def draw_buttons(self, screen):
        focused = self.focused_button()
        self.focused_action = focused.action if focused else None
        for button in self.buttons:
            rect = button.rect
            selected = button is focused
            pressed = (button.action == self.pressed_action
                       and rect.collidepoint(self.pointer))
            fill, edge = BUTTON, EDGE
            if selected:
                fill = PRESSED if pressed else FOCUSED
                edge = FOCUS_EDGE
            pg.draw.rect(screen, fill, rect)
            pg.draw.rect(screen, edge, rect, width=2 if selected else 1)
            if button.active:
                marker = pg.Rect(rect.left + 9, rect.centery - 9, 4, 18)
                pg.draw.rect(screen, ACTIVE_MARK, marker)
            color = PAPER if button.enabled else MUTED
            self.text(screen, button.label, rect.center, 23, color, anchor="center")

    def draw(self, screen, game):
        self.buttons.clear()
        if game.state == "playing":
            self.instruments.draw(screen, game.run, self.text)
            return
        if game.state in MENU_STATES:
            self.menu.draw(screen, game, self)
        elif game.state == "paused":
            self.menu.draw_pause(screen, self)
        elif game.state == "result":
            self._result(screen, game)

    def _result(self, screen, game):
        screen.fill(BACKGROUND)
        run = game.run
        x = self.center_x
        title = RESULT_TITLES.get(run.reason, "Results")
        self.text(screen, title, (x, 70), 48, bold=True, anchor="midtop")
        self.text(screen, f"{run.distance:.0f} m", (x, 196), 66, bold=True, anchor="center")
        rows = [f"+{format_currency(run.coins)}"]
        if run.mode == "post":
            rows.append(f"{run.deliveries} delivered")
            if run.gifts_left == 0:
                rows.append("0 gifts left")
        row_y = 263
        for row in rows:
            self.text(screen, row, (x, row_y), 23, MUTED, anchor="center")
            row_y += 36
        status_y = row_y + 7
        if game.pending_save:
            self.text(screen, "Could not save the run", (x, status_y),
                      20, anchor="center")
            actions = [("retry_save", "Retry Save"),
                       ("discard_run", "Return Without Saving")]
        else:
            if game.new_best:
                self.text(screen, "New Record", (x, status_y), 20,
                          bold=True, anchor="center")
            actions = [("retry", "Play Again")]
            if game.last_record and game.last_record.frames:
                actions.append(("race", "Race This Run"))
            actions.append(("menu", "Main Menu"))
        for i, (action, label) in enumerate(actions):
            self.add(action, (x - 210, status_y + 39 + 66 * i, 420, 50), label)
        self.draw_buttons(screen)
