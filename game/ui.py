"""Share buttons, keyboard controls and text across screens."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

import pygame as pg

from game.instruments import Instruments
from game.menu import BACKGROUND, MUTED, MainMenu
from game.paths import ASSETS
from game.progress import RunRecord, format_currency, run_score
from game.run import CAUGHT, OUT_OF_FUEL, Run

if TYPE_CHECKING:
    from game.game import Game

PAPER = (255, 251, 241)
BUTTON = (36, 41, 51)
FOCUSED = (56, 73, 92)
PRESSED = (30, 43, 59)
EDGE = (106, 118, 135)
FOCUS_EDGE = (185, 207, 228)
ACTIVE_MARK = (130, 158, 184)
WIN = (139, 223, 176)
DRAW = (245, 203, 127)
LOSS = (248, 157, 146)
MENU_CONFIRM = ASSETS / "feedback" / "menu-confirm.ogg"
RESULT_TITLES = {CAUGHT: "Caught by Skeletons", OUT_OF_FUEL: OUT_OF_FUEL}
NAVIGATION_KEYS = {pg.K_UP: -1, pg.K_LEFT: -1, pg.K_DOWN: 1, pg.K_RIGHT: 1, pg.K_TAB: 1}


def _race_result(run: Run, ghost: RunRecord) -> tuple[str, tuple[int, int, int]]:
    """Compare the two scores using the same rules as the records."""
    score, target = run_score(run), run_score(ghost)
    if score == target:
        return "You tied the ghost", DRAW
    won = score > target
    winner = "You won" if won else "The ghost won"
    gap = abs(run.distance - ghost.distance)
    if gap == 0:
        label = f"{winner} on deliveries"
    else:
        margin = f"{gap:.0f} m" if gap >= 1 else "less than 1 m"
        label = f"{winner} by {margin}"
    return label, WIN if won else LOSS


@lru_cache(maxsize=320)
def _render(font, value, color):
    """Reuse text images until the cache fills up."""
    return font.render(value, True, color)


@dataclass
class Button:
    """Link a menu action to its label, area and current state."""

    action: str
    rect: pg.Rect
    label: str
    active: bool
    enabled: bool


class UI:
    """Draw the menus and dashboard and handle menu input."""

    def __init__(self, width: int) -> None:
        """Set up shared menu controls, sounds and instruments."""
        self.center_x = width // 2
        self.fonts = {}
        self.reset()
        self.confirm_sound = None
        if pg.mixer.get_init() is not None:
            self.confirm_sound = pg.mixer.Sound(MENU_CONFIRM)
            self.confirm_sound.set_volume(0.25)
        self.instruments = Instruments()
        self.menu = MainMenu(width)

    def reset(self) -> None:
        """Clear old buttons and selections when changing screens."""
        self.buttons: list[Button] = []
        self.focused_action = None
        self.pressed_action = None
        self.pointer = None

    def play_confirm(self, sound_enabled: bool) -> None:
        """Play the menu sound once if sound is on."""
        if not self.confirm_sound:
            return
        self.confirm_sound.stop()
        if sound_enabled:
            self.confirm_sound.play()

    def previewing(self, action: str) -> bool:
        """Show a price even if the player cannot afford the upgrade."""
        if self.pointer is None:
            return action == self.focused_action
        return any(b.action == action and b.rect.collidepoint(self.pointer) for b in self.buttons)

    def _available(self) -> list[Button]:
        return [button for button in self.buttons if button.enabled]

    def focused_button(self, available: list[Button] | None = None) -> Button | None:
        """Find the selected button or the first available one."""
        if available is None:
            available = self._available()
        if not available:
            return None
        if self.focused_action is None:
            return available[0]
        for button in available:
            if button.action == self.focused_action:
                return button
        # Return focus to the car if an upgrade becomes unavailable.
        return next((button for button in available if button.active), available[0])

    def handle(self, event: pg.event.Event) -> str | None:
        """Return the action chosen with the mouse or keyboard."""
        if event.type == pg.WINDOWFOCUSLOST:
            self.pressed_action = None
            return None
        available = self._available()
        if event.type == pg.KEYDOWN:
            self.pressed_action = None
            self.pointer = None
            focused = self.focused_button(available)
            if focused is None:
                return None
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
            target = next((b.action for b in available if b.rect.collidepoint(event.pos)), None)
            if target:
                self.focused_action = target
            if event.type == pg.MOUSEBUTTONDOWN:
                self.pressed_action = target
            elif event.type == pg.MOUSEBUTTONUP:
                pressed = self.pressed_action
                self.pressed_action = None
                if pressed == target:
                    return target
        return None

    def _label(self, value, size, color, bold):
        key = size, bold
        if key not in self.fonts:
            self.fonts[key] = pg.font.SysFont("segoeui,arial", size, bold=bold)
        return _render(self.fonts[key], value, color)

    def text(
        self, screen: pg.Surface, value: str, pos: tuple[int, int], size: int = 22,
        color: tuple[int, int, int] = PAPER, bold: bool = False, anchor: str = "topleft",
    ) -> pg.Rect:
        """Draw a label and return the area it covers."""
        image = self._label(str(value), size, color, bold)
        return screen.blit(image, image.get_rect(**{anchor: pos}))

    def add(
        self, action: str, label: str, y: int, *, x: int | None = None, width: int = 420,
        height: int = 50, active: bool = False, enabled: bool = True,
    ) -> None:
        """Add a button for this frame with its position and action."""
        rect = pg.Rect(0, y, width, height)
        rect.centerx = self.center_x if x is None else x
        self.buttons.append(Button(action, rect, label, active, enabled))

    def draw_buttons(self, screen: pg.Surface) -> None:
        """Highlight the selected button and dim unavailable choices."""
        focused = self.focused_button()
        self.focused_action = focused.action if focused else None
        for button in self.buttons:
            rect = button.rect
            selected = button is focused
            fill, edge = (FOCUSED, FOCUS_EDGE) if selected else (BUTTON, EDGE)
            held = button.action == self.pressed_action
            if selected and held and self.pointer is not None and rect.collidepoint(self.pointer):
                fill = PRESSED
            pg.draw.rect(screen, fill, rect)
            pg.draw.rect(screen, edge, rect, width=2 if selected else 1)
            if button.active:
                marker = pg.Rect(rect.left + 9, rect.centery - 9, 4, 18)
                pg.draw.rect(screen, ACTIVE_MARK, marker)
            color = PAPER if button.enabled else MUTED
            self.text(screen, button.label, rect.center, 23, color, anchor="center")

    def draw(self, screen: pg.Surface, game: Game) -> None:
        """Show the dashboard during a run or draw the active menu."""
        self.buttons.clear()
        if game.state == "playing":
            if game.run is not None:
                self.instruments.draw(screen, game.run, self.text)
            return
        screen.fill(BACKGROUND)
        if game.state == "result":
            self._result(screen, game)
        else:
            self.menu.draw(screen, game, self)
        self.draw_buttons(screen)

    def _result(self, screen, game):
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
        for i, row in enumerate(rows):
            self.text(screen, row, (x, 263 + i * 36), 23, MUTED, anchor="center")
        status_y = 270 + len(rows) * 36
        if game.ghost_target:
            label, color = _race_result(run, game.ghost_target)
            self.text(screen, label, (x, status_y), 23, color, True, "center")
            status_y += 35
        if game.pending_save:
            self.text(screen, "Could not save the run", (x, status_y), 20, anchor="center")
            actions = [("retry_save", "Retry Save"), ("discard_run", "Return Without Saving")]
        else:
            if game.new_best:
                self.text(screen, "New Record", (x, status_y), 20, bold=True, anchor="center")
            actions = [("retry", "Play Again")]
            if game.last_record and game.last_record.frames:
                actions.append(("race", "Race This Run"))
            actions.append(("menu", "Main Menu"))
        for i, (action, label) in enumerate(actions):
            self.add(action, label, status_y + 39 + 66 * i)
