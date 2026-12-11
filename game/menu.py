"""Tegn menyer med tekst og rektangler fra Pygame."""

import pygame as pg

from game import CURRENT_COURSE_VERSION, MODES
from game.progress import UPGRADE_COSTS, format_currency
from game.run import post_goal_for
from game.terrain import WORLD_PRICES, WORLDS
from game.vehicle import VEHICLES

MENU_STATES = {"menu", "route", "garage", "history", "settings"}
UPGRADES = {"engine": "Motor", "tank": "Drivstofftank", "grip": "Dekk"}
BACKGROUND = (24, 27, 35)
MUTED = (189, 198, 210)


class MainMenu:
    def __init__(self, width, height):
        self.center_x = width // 2
        self.shade = pg.Surface((width, height), pg.SRCALPHA)
        self.shade.fill((*BACKGROUND, 232))

    def draw(self, screen, game, ui):
        screen.fill(BACKGROUND)
        pages = {
            "menu": ("Peakbound", self._home),
            "route": ("Spill", self._route),
            "garage": ("Garasje", self._garage),
            "history": ("Tidligere turer", self._history),
            "settings": ("Innstillinger", self._settings),
        }
        title, page = pages[game.state]
        size = 80 if game.state == "menu" else 48
        ui.text(
            screen,
            title,
            (self.center_x, 72),
            size,
            bold=True,
            anchor="midtop",
        )
        page(screen, game, ui)
        ui.draw_buttons(screen)

    def _add(
        self,
        ui,
        action,
        label,
        y,
        *,
        x=None,
        width=420,
        height=50,
        active=False,
        enabled=True,
    ):
        center_x = self.center_x if x is None else x
        rect = (center_x - width // 2, y, width, height)
        ui.add(action, rect, label, active=active, enabled=enabled)

    def _home(self, screen, game, ui):
        for index, (action, label) in enumerate(
            (
                ("route", "Spill"),
                ("settings", "Innstillinger"),
                ("quit", "Avslutt"),
            )
        ):
            self._add(
                ui, action, label, 245 + 76 * index, width=300, height=56
            )

    def _settings(self, screen, game, ui):
        prefs = game.progress.effects
        sound = "På" if prefs.sound_enabled else "Av"
        shake = f"{prefs.shake_strength} %" if prefs.shake_strength else "Av"
        self._add(ui, "toggle_sound", f"Spilllyd · {sound}", 230)
        self._add(ui, "cycle_shake", f"Kameraristing · {shake}", 296)
        self._add(ui, "back", "Tilbake", 410)

    def _route(self, screen, game, ui):
        left, right = self.center_x - 250, self.center_x + 250
        progress = game.progress
        for x, heading in ((left, "Fjell"), (right, "Modus")):
            ui.text(screen, heading, (x, 175), 24, bold=True, anchor="center")
        for index, (key, price) in enumerate(WORLD_PRICES.items()):
            owned = progress.is_world_unlocked(key)
            action = ("world:" if owned else "unlock:") + key
            self._add(
                ui,
                action,
                WORLDS[key].name,
                204 + 53 * index,
                x=left,
                height=44,
                active=key == game.world_id,
                enabled=owned or price <= progress.balance,
            )
        for index, (mode, label) in enumerate(MODES.items()):
            self._add(
                ui,
                "mode:" + mode,
                label,
                204 + 53 * index,
                x=right,
                height=44,
                active=game.mode == mode,
            )
        car = VEHICLES[game.vehicle_id].name
        self._add(ui, "garage", f"Garasje · {car}", 378, x=right)
        self._add(ui, "history", "Tidligere turer", 442, x=right)
        record = game._selected_record()
        if game.mode == "post":
            goal = post_goal_for(record)
            objective = (
                f"Nå {goal} ulike posthytter. "
                "Mister du begge gavene, taper du."
            )
        elif game.mode == "escape":
            objective = (
                "Unngå skjelettene og hold bilen på hjulene så lenge du kan."
            )
        else:
            objective = (
                "Kjør så langt du kan. "
                "Turen ender hvis bilen blir liggende på taket."
            )
        ui.text(
            screen, objective, (self.center_x, 525), 20, MUTED, anchor="center"
        )
        start = "Kjør mot spøkelsesbilen" if record else "Start kjøring"
        self._add(ui, "back", "Tilbake", 562, x=self.center_x - 168, width=300)
        self._add(ui, "start", start, 562, x=self.center_x + 168, width=300)

    def _garage(self, screen, game, ui):
        left, right = self.center_x - 250, self.center_x + 250
        progress = game.progress
        vehicle = game.vehicle_id
        ui.text(
            screen,
            VEHICLES[vehicle].description,
            (left, 175),
            22,
            anchor="center",
        )
        balance = format_currency(progress.balance)
        ui.text(
            screen,
            f"Oppgraderinger · {balance}",
            (right, 175),
            22,
            anchor="center",
        )
        for index, (key, spec) in enumerate(VEHICLES.items()):
            self._add(
                ui,
                "vehicle:" + key,
                spec.name,
                204 + 60 * index,
                x=left,
                active=key == vehicle,
            )
        levels = progress.upgrades_for(vehicle)
        for index, (key, label) in enumerate(UPGRADES.items()):
            cost = progress.upgrade_cost(vehicle, key)
            level = f"{levels[key]}/{len(UPGRADE_COSTS)}"
            price = "Maksnivå" if cost is None else format_currency(cost)
            self._add(
                ui,
                "upgrade:" + key,
                f"{label} {level} · {price}",
                204 + 60 * index,
                x=right,
                enabled=cost is not None and cost <= progress.balance,
            )
        self._add(ui, "back", "Tilbake", 602)

    def _history(self, screen, game, ui):
        records = game.progress.records(game.world_id, game.mode)
        if not records:
            ui.text(
                screen,
                "Ingen turer lagret her ennå.",
                (self.center_x, 215),
                23,
                anchor="center",
            )
        for index, record in enumerate(records[:6]):
            spec = VEHICLES.get(record.vehicle)
            vehicle = spec.name if spec else record.vehicle
            label = f"{record.distance:.0f} m · {vehicle} · {record.created}"
            if record.mode == "post":
                label += f" · {record.deliveries} levert"
            if record.course_version < CURRENT_COURSE_VERSION:
                label += " · Eldre versjon"
            self._add(
                ui,
                "select:" + record.id,
                label,
                156 + 56 * index,
                width=760,
                height=48,
                enabled=bool(record.frames),
            )
        if game.ghost_id:
            self._add(ui, "ghost_off", "Slå av spøkelsesbilen", 536)
        self._add(ui, "back", "Tilbake", 602)

    def draw_pause(self, screen, ui):
        screen.blit(self.shade, (0, 0))
        ui.text(
            screen,
            "Pause",
            (self.center_x, 152),
            52,
            bold=True,
            anchor="midtop",
        )
        for index, (action, label) in enumerate(
            (
                ("resume", "Fortsett"),
                ("restart", "Start på nytt"),
                ("finish", "Avslutt turen"),
            )
        ):
            self._add(ui, action, label, 252 + 66 * index)
        ui.draw_buttons(screen)
