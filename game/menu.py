"""Hovedmeny, fjellvalg, garasje, spillerprofil og turhistorikk."""
from functools import lru_cache
from math import atan2, exp, sin

import pygame as pg

from game import CURRENT_COURSE_VERSION, MODES
from game.paths import ASSETS
from game.progress import UPGRADE_COSTS
from game.terrain import WORLD_PRICES, WORLDS
from game.vehicle import VEHICLES, Vehicle


PREVIEW_CAMERA_X = 210
TITLE_ZOOM = 1.20
CAMERA_STOPS = {"title": 315, "menu": PREVIEW_CAMERA_X, "route": 725, "garage": 948, "history": 635,
                "profile": 905, "settings": 800}
MENU_STATES = frozenset(CAMERA_STOPS)
UPGRADES = {"engine": "Motor", "tank": "Drivstofftank", "grip": "Dekk"}
PAPER = (255, 251, 241)
MUTED = (214, 222, 218)
GOLD = (255, 208, 127)
DISABLED = (185, 196, 191)
BUTTON_FILL = (12, 24, 33, 216)
BUTTON_EDGE = (116, 146, 155, 158)
BUTTON_FOCUS = (31, 52, 58, 244)


def _ease(t):
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=20)
def _font(size, heading=False):
    family = "agencyfb,bahnschrift,impact" if heading else "segoeui,arial"
    return pg.font.SysFont(family, size, bold=heading)


@lru_cache(maxsize=320)
def _text(value, size, color, heading):
    return _font(size, heading).render(value, True, color)


def _label(layer, value, pos, size=22, color=PAPER, heading=False, anchor="midleft"):
    image = _text(str(value), size, color, heading)
    layer.blit(image, image.get_rect(**{anchor: pos}))


@lru_cache(maxsize=128)
def _fit(value, size, width):
    font = _font(size)
    if font.size(value)[0] <= width:
        return value
    while value and font.size(value + "…")[0] > width:
        value = value[:-1]
    return value + "…"


def _veil(width, height):
    # Keep the sky clear and darken the landscape behind the lower menu labels.
    strip = pg.Surface((1, height), pg.SRCALPHA)
    for y in range(height):
        amount = _ease(max(0.0, min(1.0, (y / height - 0.25) / 0.64)))
        strip.set_at((0, y), (8, 19, 27, round(15 + 185 * amount)))
    return pg.transform.scale(strip, (width, height))


def _title_shade(width, height):
    strip = pg.Surface((width, 1), pg.SRCALPHA)
    for x in range(width):
        fade = _ease(max(0.0, min(1.0, (x / width - 0.36) / 0.52)))
        strip.set_at((x, 0), (10, 23, 30, round(207 * (1 - fade))))
    return pg.transform.scale(strip, (width, height))


class MainMenu:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.state = "title"
        self.clock = 0.0
        self.elapsed = 0.0
        self.step = 1 / 60
        self.reduced_motion = False
        self.camera_from = self.camera_base = float(CAMERA_STOPS["title"] - 66)
        self.zoom_from = self.zoom = TITLE_ZOOM
        self.preview = pg.Surface((width, height)).convert()
        self.title_shade = _title_shade(width, height)
        self.layer = pg.Surface((width, height), pg.SRCALPHA)
        self.weights = {}
        self.rows = []
        self.veil = _veil(width, height)
        self.side_shade = pg.Surface((width, height), pg.SRCALPHA)
        strip = pg.Surface((width, 1), pg.SRCALPHA)
        for x in range(width):
            side = _ease(max(0.0, min(1.0, (x / width - 0.30) / 0.24)))
            strip.set_at((x, 0), (7, 19, 26, round(side * 151)))
        pg.transform.scale(strip, (width, height), self.side_shade)
        self.icons = {state: pg.image.load(ASSETS / "menu" / name).convert_alpha()
                      for state, name in (("route", "start-flag.png"), ("garage", "garage-toolbox.png"),
                                          ("history", "replay-camera.png"))}
        gear = pg.image.load(ASSETS / "menu" / "button-settings.png").convert_alpha()
        self.icons["settings"] = pg.transform.smoothscale(gear, (64, 64))
        self.button_icons = {}
        for action, page in (("route", "route"), ("garage", "garage"), ("history", "history"),
                             ("settings", "settings")):
            art = self.icons[page]
            bounds = art.get_bounding_rect()
            size = bounds.fit(pg.Rect(0, 0, 29, 29)).size
            self.button_icons[action] = pg.transform.smoothscale(art.subsurface(bounds), size)
        self.cars = {key: Vehicle(0, 0, key) for key in VEHICLES}
        self.garage_portraits = {}
        for key, car in self.cars.items():
            canvas = pg.Surface((320, 180), pg.SRCALPHA)
            car.draw_pose(canvas, 0, (160, 125, 0, 0))
            portrait = canvas.subsurface(canvas.get_bounding_rect())
            self.garage_portraits[key] = pg.transform.scale_by(portrait, 2)
        coin = pg.image.load(ASSETS / "instruments" / "coin-icon.png").convert_alpha()
        self.wallet_coin = pg.transform.smoothscale(coin, (29, 29))

    @property
    def camera_x(self):
        if self.reduced_motion:
            return self.camera_base
        return self.camera_base + 44 * sin(self.clock * 0.11)

    def enter(self, state):
        if state == self.state:
            return
        self.camera_from = self.camera_base
        self.zoom_from = self.zoom
        self.state = state
        self.elapsed = 0.0
        self.weights.clear()
        self.layer.fill((0, 0, 0, 0))

    def update(self, dt, state, reduced_motion=False):
        self.reduced_motion = reduced_motion
        self.enter(state)
        self.step = max(0.0, min(dt, 0.1))
        if state == "paused":
            return
        target_zoom = TITLE_ZOOM if state == "title" else 1.0
        if reduced_motion:
            self.elapsed = 1.0
            self.camera_base = float(CAMERA_STOPS[state])
            self.zoom = target_zoom
            return
        self.clock += self.step
        self.elapsed += self.step
        pan = _ease(min(1.0, self.elapsed / 0.40))
        self.camera_base = self.camera_from + (CAMERA_STOPS[state] - self.camera_from) * pan
        self.zoom = self.zoom_from + (target_zoom - self.zoom_from) * pan

    def draw_preview(self, screen, world, game):
        if game.state != "garage":
            self._parked_car(world, game)
        if world is not screen:
            crop = pg.Rect(0, 0, round(self.width / self.zoom), round(self.height / self.zoom))
            crop.center = world.get_rect().center
            pg.transform.smoothscale(world.subsurface(crop), screen.get_size(), screen)

    def _parked_car(self, screen, game):
        car = self.cars[game.vehicle_id]
        x = 1210
        half = car.half_wheelbase
        left = game.terrain.height_at(x - half)
        right = game.terrain.height_at(x + half)
        angle = atan2(right - left, 2 * half)
        car.draw_pose(screen, self.camera_x, (x, (left + right) / 2 - car.wheel_radius, angle, 0))

    def _button(self, ui, action, rect, label, *, detail="", sub="", size=25, active=False, enabled=True):
        ui.add(action, rect, label, active=active, enabled=enabled)
        self.rows.append((ui.buttons[-1], detail, sub, size))

    def _buttons(self, layer, ui):
        focused = ui.focused_button()
        blend = 1.0 if self.reduced_motion else 1 - exp(-28 * self.step)
        for button, detail, sub, size in self.rows:
            pressed = button.action == ui.pressed_action and button.rect.collidepoint(ui.pointer)
            r = button.rect.inflate(0, -6).move(0, 2 if pressed else 0)
            selected = button is focused
            weight = self.weights.get(button.action, float(selected))
            weight += (float(selected) - weight) * blend
            self.weights[button.action] = weight
            fill = BUTTON_FOCUS if selected else BUTTON_FILL
            edge = GOLD if selected or button.active else BUTTON_EDGE
            pg.draw.rect(layer, (4, 10, 16, 180), r.move(0, 3), border_radius=4)
            pg.draw.rect(layer, fill, r, border_radius=4)
            pg.draw.rect(layer, edge, r, width=1, border_radius=4)
            if selected:
                pg.draw.rect(layer, GOLD, (r.left + 2, r.top + 5, 4, r.height - 10), border_radius=1)
            x = r.left + 16
            y = r.centery - (11 if sub else 0)
            color = GOLD if selected or button.active else PAPER
            if not button.enabled:
                color = DISABLED
            icon = self.button_icons.get(button.action) if self.state == "menu" else None
            if icon:
                layer.blit(icon, icon.get_rect(center=(x + 14, r.centery)))
                x += 39
            offset = 0 if self.reduced_motion else round(4 * weight)
            detail = _fit(detail, 18, round(r.width * 0.63))
            space = r.right - x - 20 - (_font(18).size(detail)[0] + 14 if detail else 0)
            _label(layer, _fit(button.label, size, space), (x + offset, y), size, color)
            if sub:
                _label(layer, _fit(sub, 16, r.right - x - 20), (x + offset, y + 24), 16, MUTED)
            if detail:
                _label(layer, detail, (r.right - 14, y), 18, color if button.active else MUTED,
                       anchor="midright")

    def draw(self, screen, game, ui):
        self.enter(game.state)
        if game.state == "title":
            self._draw_title(screen, ui)
            return
        screen.blit(self.veil, (0, 0))
        if game.state != "menu":
            screen.blit(self.side_shade, (0, 0))

        self.rows.clear()
        self.layer.fill((0, 0, 0, 0))
        if game.state == "menu":
            self._home(game, ui)
        else:
            {"route": self._route, "garage": self._garage, "history": self._history,
             "profile": self._profile, "settings": self._settings}[game.state](game, ui)
        self._buttons(self.layer, ui)
        screen.blit(self.layer, (0, 0))

    def _draw_title(self, screen, ui):
        screen.blit(self.title_shade, (0, 0))
        left = self.width * 7 // 100
        center_y = self.height * 37 // 100
        reveal = _ease(min(1.0, self.elapsed / 0.38))
        y = center_y + round(12 * (1 - reveal))
        self.layer.fill((0, 0, 0, 0))
        _label(self.layer, "PEAKBOUND", (left + 2, y + 4), 132, (9, 18, 21), heading=True)
        _label(self.layer, "PEAKBOUND", (left, y), 132, PAPER, heading=True)
        self.layer.set_alpha(round(168 + 87 * reveal))
        screen.blit(self.layer, (0, 0))
        self.layer.set_alpha(255)

        button = pg.Rect(left + 3, center_y + 92, 338, 57)
        ui.add("open_menu", button, "Åpne hovedmenyen")
        hovered = button.collidepoint(ui.pointer)
        pressed = hovered and ui.pressed_action == "open_menu"
        draw_rect = button.move(0, 2 if pressed and not self.reduced_motion else 0)
        if ui.keyboard:
            pg.draw.rect(screen, PAPER, button.inflate(8, 8), width=2, border_radius=9)
        pg.draw.rect(screen, (12, 23, 27), draw_rect.move(0, 3), border_radius=6)
        pg.draw.rect(screen, (255, 225, 170) if hovered else GOLD, draw_rect, border_radius=6)
        ui.text(screen, ui.buttons[-1].label, (draw_rect.left + 19, draw_rect.centery),
                23, (30, 32, 31), bold=True, anchor="midleft")
        key = pg.Rect(draw_rect.right - 73, draw_rect.centery - 15, 58, 30)
        pg.draw.rect(screen, (84, 64, 42), key, width=1, border_radius=4)
        _label(screen, "Enter", key.center, 17, (43, 38, 29), anchor="center")

    def draw_pause(self, screen, game, ui):
        screen.blit(self.veil, (0, 0))
        self.layer.fill((0, 0, 0, 0))
        x = self.width * 7 // 100
        baseline = self.height - 134
        _label(screen, "PAUSE", (x - 5, baseline - 30), 90, heading=True)
        context = f"{WORLDS[game.run.world_id].name}  ·  {int(game.run.distance)} m"
        _label(screen, context, (x, baseline + 39), 24, MUTED)

        self.rows.clear()
        left = self.width * 59 // 100
        width = self.width - x - left
        for i, (action, label, shortcut) in enumerate((("resume", "Fortsett", "Esc"),
                                                     ("restart", "Start på nytt", "R"),
                                                     ("finish", "Avslutt turen", ""))):
            self._button(ui, action, (left, baseline - 96 + 56 * i, width, 54), label,
                         detail=shortcut, size=31)
        self._buttons(self.layer, ui)
        screen.blit(self.layer, (0, 0))

    def _home(self, game, ui):
        world = WORLDS[game.world_id].name
        vehicle = VEHICLES[game.vehicle_id].name
        _label(self.layer, "PEAKBOUND", (82, 519), 105, heading=True)
        _label(self.layer, world, (88, 586), 27)
        _label(self.layer, f"{MODES[game.mode]}  ·  {vehicle}", (89, 625), 19, MUTED)
        profile = f"{game.progress.name}  ·  {game.progress.balance} mynter"
        _label(self.layer, profile, (1199, 657), 18, MUTED, anchor="midright")
        best = game.progress.best(game.world_id, game.mode)
        if best:
            score = f"{best.distance:.0f} m" if game.mode == "free" else f"{best.deliveries} levert"
            _label(self.layer, "Rekord  ·  " + score, (89, 658), 18, GOLD)
        selected = game._selected_record()
        start = "Kjør mot spøkelsesbilen" if selected else "Start kjøring"
        for index, (action, label) in enumerate((("start", start), ("route", "Velg fjell og modus"),
                                                 ("garage", "Garasje"), ("history", "Tidligere turer"),
                                                 ("profile", "Spillerprofil"), ("settings", "Innstillinger"),
                                                 ("quit", "Avslutt spillet"))):
            self._button(ui, action, (589, 310 + 50 * index, 435, 48), label, size=31)

    def _page_title(self, game, ui, title, subtitle):
        icon = self.icons.get(game.state)
        if icon is not None:
            self.layer.blit(icon, icon.get_rect(bottomleft=(83, 493)))
        _label(self.layer, title, (80, 535), 76, heading=True)
        if subtitle:
            _label(self.layer, subtitle, (84, 593), 19, MUTED)
        self._button(ui, "back", (85, 621, 220, 43), "Tilbake", size=23)

    def _settings(self, game, ui):
        x, width = 630, 548
        prefs = game.progress.effects
        _label(self.layer, "Bevegelse", (x, 229), 32, heading=True)
        self._button(ui, "toggle_motion", (x, 260, width, 62), "Reduser bevegelse",
                     detail="På" if prefs.reduced_motion else "Av",
                     sub="Roer ned effektene og holder menyene i ro.")
        self._button(ui, "cycle_shake", (x, 340, width, 62), "Kameraristing",
                     detail="Av" if prefs.reduced_motion else f"{prefs.shake_strength} %",
                     sub=("Slå av «Reduser bevegelse» for å justere."
                          if prefs.reduced_motion else "Velg styrken på ristingen ved harde landinger."),
                     enabled=not prefs.reduced_motion)
        _label(self.layer, "Lyd", (x, 471), 32, heading=True)
        self._button(ui, "toggle_sound", (x, 501, width, 58), "Effektlyd",
                     detail="På" if prefs.sound_enabled else "Av")
        self._page_title(game, ui, "INNSTILLINGER", "")

    def _route(self, game, ui):
        x, width = 630, 548
        progress = game.progress
        _label(self.layer, "Fjell", (x, 78), 32, heading=True)
        self._wallet(x + width, 78, progress.balance)
        for index, (key, price) in enumerate(WORLD_PRICES.items()):
            spec = WORLDS[key]
            owned = progress.is_world_unlocked(key)
            selected = key == game.world_id
            label, sub = spec.name, spec.difficulty
            if owned:
                detail = "Valgt" if selected else "Åpen"
            elif price > progress.balance:
                detail = f"Låst · {price} mynter"
                sub += f" · Mangler {price - progress.balance} mynter"
            else:
                label = f"Lås opp {spec.name}"
                detail = f"{price} mynter"
            action = ("world:" if owned else "unlock:") + key
            self._button(ui, action, (x, 107 + 64 * index, width, 62), label, sub=sub,
                         detail=detail, active=selected and owned, enabled=owned or progress.balance >= price)
        _label(self.layer, "Spillmodus", (x, 400), 32, heading=True)
        descriptions = {"free": "Kjør så langt du kan.",
                        "post": "Lever gaver ved husene. Du får 10 mynter per hus.",
                        "escape": "Hold avstand til skjelettene som jager deg."}
        for index, (mode, label) in enumerate(MODES.items()):
            self._button(ui, "mode:" + mode, (x, 424 + 55 * index, width, 54), label,
                         sub=descriptions[mode], active=game.mode == mode)
        self._button(ui, "start", (x, 599, width, 56), "Start kjøring", size=32,
                     enabled=progress.is_world_unlocked(game.world_id))
        world = WORLDS[game.world_id]
        self._page_title(game, ui, "VELG FJELL", world.description)

    def _wallet(self, right, y, balance):
        value = _text(f"{balance} mynter", 20, GOLD, False)
        rect = value.get_rect(midright=(right, y))
        self.layer.blit(self.wallet_coin, self.wallet_coin.get_rect(midright=(rect.left - 8, y)))
        self.layer.blit(value, rect)

    def _profile(self, game, ui):
        x, width = 630, 548
        progress = game.progress
        totals = progress.totals
        _label(self.layer, "Spillstatistikk", (x, 104), 32, heading=True)
        self._wallet(x + width, 104, progress.balance)

        rows = (("Registrerte turer", totals.runs, ""), ("Kjørelengde", totals.distance, " m"),
                ("Opptjente mynter", totals.coins, ""))
        for index, (label, value, unit) in enumerate(rows):
            row = pg.Rect(x, 139 + index * 82, width, 72)
            pg.draw.rect(self.layer, BUTTON_FILL, row, border_radius=4)
            pg.draw.rect(self.layer, BUTTON_EDGE, row, width=1, border_radius=4)
            _label(self.layer, label, (row.left + 19, row.centery), 25)
            amount = f"{round(value):,}".replace(",", " ") + unit
            value_room = row.width - _font(25).size(label)[0] - 60
            value_width = _font(34, True).size(amount)[0]
            size = min(34, round(34 * value_room / value_width))
            _label(self.layer, amount, (row.right - 18, row.centery), size,
                   GOLD, heading=True, anchor="midright")

        _label(self.layer, "Kjørelengden summerer den lengste distansen på hver tur.", (x, 394),
               19, MUTED)
        if totals.partial_history:
            _label(self.layer, "Tidligere tall bygger på turene som fantes i lagringen.", (x, 423),
                   19, MUTED)

        record = progress.last_run
        if record is not None:
            world = WORLDS[record.world].name
            mode = MODES[record.mode]
            vehicle = VEHICLES[record.vehicle].name
            _label(self.layer, "Sist kjørt", (x, 487), 28, heading=True)
            _label(self.layer, f"{world}  ·  {mode}  ·  {vehicle}", (x, 522), 21, MUTED)

        self._page_title(game, ui, "SPILLERPROFIL", _fit(progress.name, 19, 470))

    def _garage(self, game, ui):
        x, width = 630, 548
        progress = game.progress
        vehicle_id = game.vehicle_id
        spec = VEHICLES[vehicle_id]
        _label(self.layer, "GARASJE", (84, 112), 58, heading=True)
        portrait = self.garage_portraits[vehicle_id]
        self.layer.blit(portrait, portrait.get_rect(midbottom=(282, 404)))
        _label(self.layer, spec.name, (82, 467), 74, heading=True)
        _label(self.layer, spec.description, (87, 522), 20, PAPER)
        _label(self.layer, "Kjøretøy", (x, 91), 32, heading=True)
        self._wallet(x + width, 91, progress.balance)
        column_width = (width - 46) // 2
        for index, (key, spec) in enumerate(VEHICLES.items()):
            row, column = divmod(index, 2)
            selected = key == vehicle_id
            rect = (x + column * (column_width + 46), 127 + row * 54, column_width, 50)
            self._button(ui, "vehicle:" + key, rect, spec.name, detail="Valgt" if selected else "",
                         active=selected, enabled=not game.editing_name)
        top = 127 + ((len(VEHICLES) + 1) // 2) * 54 + 50
        _label(self.layer, f"Oppgrader {VEHICLES[vehicle_id].name}", (x, top), 32, heading=True)
        levels = progress.upgrades_for(vehicle_id)
        for index, (key, label) in enumerate(UPGRADES.items()):
            cost = progress.upgrade_cost(vehicle_id, key)
            affordable = cost is not None and progress.balance >= cost
            detail = "Maksnivå" if cost is None else f"{cost} mynter"
            sub = f"Nivå {levels[key]} av {len(UPGRADE_COSTS)}"
            if affordable:
                detail = "Kjøp · " + detail
            elif cost is not None:
                sub += f" · Mangler {cost - progress.balance} mynter"
            self._button(ui, "upgrade:" + key, (x, top + 29 + index * 72, width, 66), label,
                         sub=sub, detail=detail, enabled=affordable and not game.editing_name)
        if game.editing_name:
            _label(self.layer, game.name_input + "│", (87, 572), 23, GOLD)
            self._button(ui, "name_save", (87, 601, 300, 43), "Lagre navn", size=23)
        else:
            self._button(ui, "name", (87, 560, 362, 48), progress.name, detail="Endre navn", size=23)
            self._button(ui, "back", (87, 621, 220, 43), "Tilbake", size=23)

    def _history(self, game, ui):
        x, width = 630, 548
        _label(self.layer, "Kjør mot en tidligere tur", (x, 98), 32, heading=True)
        records = game.progress.records(game.world_id, game.mode)
        best = game.progress.best(game.world_id, game.mode)
        for index, record in enumerate(records[:6]):
            vehicle = VEHICLES[record.vehicle].name if record.vehicle in VEHICLES else record.vehicle
            details = [vehicle, f"{record.score} poeng"]
            if best and record.id == best.id:
                details.append("Rekord")
            if record.course_version < CURRENT_COURSE_VERSION:
                details.append("Tidligere løype")
            score = f"{record.distance:.0f} m"
            if record.mode == "post":
                score += f" · {record.deliveries} levert"
            self._button(ui, "select:" + record.id, (x, 132 + index * 68, width, 60), score,
                         sub=" · ".join(details), detail=record.created, active=record.id == game.ghost_id,
                         enabled=bool(record.frames))
        if not records:
            _label(self.layer, "Ingen turer lagret her ennå.", (x, 188), 25)
            _label(self.layer, "Fullfør en tur på dette fjellet i valgt modus.", (x, 235), 18, MUTED)
        if game.ghost_id:
            self._button(ui, "ghost_off", (x, 578, width, 49), "Slå av spøkelsesbilen", size=23)
        self._page_title(game, ui, "TURHISTORIKK", f"{WORLDS[game.world_id].name}  ·  {MODES[game.mode]}")
