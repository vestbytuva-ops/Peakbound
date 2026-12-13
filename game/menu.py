"""Build each menu from buttons and labels."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame as pg

from game import MODES
from game.progress import UPGRADE_COSTS, format_currency
from game.terrain import WORLD_PRICES, WORLDS
from game.vehicle import VEHICLES

if TYPE_CHECKING:
    from game.game import Game
    from game.ui import UI

WORLD_UNLOCK_STATE = "unlock_world"
MENU_ACTIONS = {"route", "controls", "pause_controls", "garage", "history", "settings"}
OBJECTIVES = {
    "free": "Drive as far as you can.",
    "post": "Drive as far as you can. The game is over when you lose all your gifts.",
    "escape": "Outrun the skeletons.",
}
UPGRADES = {"engine": "Engine", "tank": "Fuel Tank", "grip": "Tires"}
BACKGROUND = (24, 27, 35)
MUTED = (189, 198, 210)


class MainMenu:
    """Use the same controls on every menu, including pause."""

    def __init__(self, width: int) -> None:
        """Match each menu to its title and drawing method."""
        self.center_x = width // 2
        self.pages = {
            "menu": ("Peakbound", self._home, 80, 72),
            "route": ("Play", self._route, 48, 72),
            "controls": ("Controls", self._controls, 48, 72),
            WORLD_UNLOCK_STATE: ("Unlock Mountain", self._unlock_world, 48, 72),
            "garage": ("Garage", self._garage, 48, 72),
            "history": ("Previous Runs", self._history, 48, 72),
            "settings": ("Settings", self._settings, 48, 72),
            "paused": ("Pause", self._pause, 52, 152),
        }
        self.pages["pause_controls"] = self.pages["controls"]

    def draw(self, screen: pg.Surface, game: Game, ui: UI) -> None:
        """Draw the title and controls for the current page."""
        title, page, size, y = self.pages[game.state]
        ui.text(screen, title, (self.center_x, y), size, bold=True, anchor="midtop")
        page(screen, game, ui)

    def _home(self, screen, game, ui):
        for index, (action, label) in enumerate((
            ("route", "Play"), ("controls", "Controls"), ("settings", "Settings"),
            ("documentation", "Documentation"), ("quit", "Quit"),
        )):
            ui.add(action, label, 210 + 76 * index, width=300, height=56)
        ui.text(screen, "Created by Tuvarakan Thillainthan",
                (self.center_x, screen.get_height() - 20), 20, MUTED, anchor="midbottom")

    def _controls(self, screen: pg.Surface, game: Game, ui: UI) -> None:
        left, right = self.center_x - 240, self.center_x + 240
        for index, (action, keys) in enumerate((
            ("Accelerate", "D or Right arrow"),
            ("Brake or reverse", "A or Left arrow"),
            ("Tilt back / backflip", "Q or Up arrow"),
            ("Tilt forward / frontflip", "E or Down arrow"),
            ("Pause or resume", "Esc"),
            ("Restart run", "R"),
            ("Navigate menus", "Arrow keys or Tab"),
            ("Select", "Enter, Space or click"),
        )):
            y = 190 + 48 * index
            ui.text(screen, action, (left, y), anchor="midleft")
            ui.text(screen, keys, (right, y), color=MUTED, anchor="midright")
        ui.add("back", "Back", 594, width=300)

    def _settings(self, screen, game, ui):
        prefs = game.progress.effects
        sound = "On" if prefs.sound_enabled else "Off"
        shake = f"{prefs.shake_strength}%" if prefs.shake_strength else "Off"
        ui.add("toggle_sound", f"Game Sound: {sound}", 230)
        ui.add("cycle_shake", f"Camera Shake: {shake}", 296)
        ui.add("back", "Back", 410)

    def _route(self, screen, game, ui):
        left, right = self.center_x - 250, self.center_x + 250
        progress = game.progress
        for x, heading in ((left, "Mountain"), (right, "Mode")):
            ui.text(screen, heading, (x, 175), 24, bold=True, anchor="center")
        for index, key in enumerate(WORLD_PRICES):
            owned = progress.is_world_unlocked(key)
            action = ("world:" if owned else "unlock:") + key
            ui.add(action, WORLDS[key].name, 204 + 53 * index, x=left,
                   height=44, active=key == game.world_id)
        for index, (mode, label) in enumerate(MODES.items()):
            ui.add("mode:" + mode, label, 204 + 53 * index, x=right,
                   height=44, active=game.mode == mode)
        car = VEHICLES[game.vehicle_id].name
        ui.add("garage", f"Garage: {car}", 378, x=right)
        ui.add("history", "Previous Runs", 442, x=right)
        ui.text(screen, OBJECTIVES[game.mode], (self.center_x, 525), 20, MUTED, anchor="center")
        start = "Race the Ghost" if game.selected_record() else "Start Driving"
        ui.add("back", "Back", 562, x=self.center_x - 168, width=300)
        ui.add("start", start, 562, x=self.center_x + 168, width=300)

    def _unlock_world(self, screen, game, ui):
        world = game.world_to_unlock
        price = WORLD_PRICES[world]
        missing = price - game.progress.balance
        x = self.center_x
        ui.text(screen, WORLDS[world].name, (x, 218), 32, bold=True, anchor="center")
        ui.text(screen, f"Price {format_currency(price)}", (x, 272), 24, MUTED, anchor="center")
        message = game.unlock_error
        if missing > 0:
            message = f"You are {format_currency(missing)} short."
        if message:
            ui.text(screen, message, (x, 322), 20, MUTED, anchor="center")
        ui.add("back", "Cancel", 392, x=x - 118, width=218)
        ui.add("confirm_unlock", "Unlock", 392, x=x + 118, width=218, enabled=missing <= 0)

    def _garage(self, screen, game, ui):
        left, right = self.center_x - 250, self.center_x + 250
        progress = game.progress
        vehicle = game.vehicle_id
        ui.text(screen, VEHICLES[vehicle].description, (left, 175), 22, anchor="center")
        balance = format_currency(progress.balance)
        ui.text(screen, f"Upgrades: {balance}", (right, 175), 22, anchor="center")
        for index, (key, spec) in enumerate(VEHICLES.items()):
            ui.add("vehicle:" + key, spec.name, 204 + 60 * index, x=left, active=key == vehicle)
        levels = progress.upgrades_for(vehicle)
        for index, (key, label) in enumerate(UPGRADES.items()):
            cost = progress.upgrade_cost(vehicle, key)
            level = f"{levels[key]}/{len(UPGRADE_COSTS)}"
            action = "upgrade:" + key
            enabled = cost is not None and cost <= progress.balance
            ui.add(action, f"{label} {level}", 204 + 60 * index, x=right, enabled=enabled)
            if cost is not None and ui.previewing(action):
                ui.text(screen, f"{label}: {format_currency(cost)}",
                        (right, 409), 20, MUTED, anchor="center")
        ui.add("back", "Back", 602)

    def _history(self, screen, game, ui):
        records = game.progress.records(game.world_id, game.mode)
        if not records:
            ui.text(screen, "No runs saved here yet.", (self.center_x, 215), 23, anchor="center")
        for index, record in enumerate(records[:6]):
            spec = VEHICLES.get(record.vehicle)
            vehicle = spec.name if spec else record.vehicle
            label = f"{record.distance:.0f} m: {vehicle}: {record.created}"
            if record.mode == "post":
                label += f": {record.deliveries} delivered"
            if record.pace_only:
                label += ": Pace only"
            ui.add("select:" + record.id, label, 156 + 56 * index,
                   width=760, height=48, enabled=bool(record.frames))
        if game.ghost_id:
            ui.add("ghost_off", "Turn Off Ghost", 536)
        ui.add("back", "Back", 602)

    def _pause(self, screen, game, ui):
        for index, (action, label) in enumerate((
            ("resume", "Resume"), ("pause_controls", "Controls"),
            ("restart", "Restart"), ("finish", "End Run"),
        )):
            ui.add(action, label, 252 + 66 * index)
