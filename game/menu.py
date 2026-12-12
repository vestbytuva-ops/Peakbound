"""Draw the game menus with Pygame text and rectangles."""
from game import CURRENT_COURSE_VERSION, MODES
from game.progress import UPGRADE_COSTS, format_currency
from game.run import FUEL_END_VERSION
from game.terrain import ROADSIDE_VERSION, WORLD_PRICES, WORLDS
from game.vehicle import VEHICLES


WORLD_UNLOCK_STATE = "unlock_world"
MENU_STATES = {
    "menu", "route", "garage", "history", "settings", WORLD_UNLOCK_STATE,
}
UPGRADES = {"engine": "Engine", "tank": "Fuel Tank", "grip": "Tires"}
BACKGROUND = (24, 27, 35)
MUTED = (189, 198, 210)


class MainMenu:
    def __init__(self, width):
        self.center_x = width // 2

    def draw(self, screen, game, ui):
        screen.fill(BACKGROUND)
        pages = {
            "menu": ("Peakbound", self._home),
            "route": ("Play", self._route),
            WORLD_UNLOCK_STATE: ("Unlock Mountain", self._unlock_world),
            "garage": ("Garage", self._garage),
            "history": ("Previous Runs", self._history),
            "settings": ("Settings", self._settings),
        }
        title, page = pages[game.state]
        size = 80 if game.state == "menu" else 48
        ui.text(screen, title, (self.center_x, 72), size, bold=True, anchor="midtop")
        page(screen, game, ui)
        ui.draw_buttons(screen)

    def _add(self, ui, action, label, y, *, x=None, width=420,
             height=50, active=False, enabled=True):
        center_x = self.center_x if x is None else x
        rect = (center_x - width // 2, y, width, height)
        ui.add(action, rect, label, active=active, enabled=enabled)

    def _home(self, screen, game, ui):
        for index, (action, label) in enumerate((
            ("route", "Play"), ("settings", "Settings"),
            ("documentation", "Documentation"), ("quit", "Quit"),
        )):
            self._add(ui, action, label, 245 + 76 * index, width=300, height=56)
        ui.text(screen, "Created by Tuvarakan Thillainthan",
                (self.center_x, screen.get_height() - 20), 20, MUTED,
                anchor="midbottom")

    def _settings(self, screen, game, ui):
        prefs = game.progress.effects
        sound = "On" if prefs.sound_enabled else "Off"
        shake = f"{prefs.shake_strength}%" if prefs.shake_strength else "Off"
        self._add(ui, "toggle_sound", f"Game Sound: {sound}", 230)
        self._add(ui, "cycle_shake", f"Camera Shake: {shake}", 296)
        self._add(ui, "back", "Back", 410)

    def _route(self, screen, game, ui):
        left, right = self.center_x - 250, self.center_x + 250
        progress = game.progress
        for x, heading in ((left, "Mountain"), (right, "Mode")):
            ui.text(screen, heading, (x, 175), 24, bold=True, anchor="center")
        for index, key in enumerate(WORLD_PRICES):
            owned = progress.is_world_unlocked(key)
            action = ("world:" if owned else "unlock:") + key
            self._add(ui, action, WORLDS[key].name, 204 + 53 * index, x=left,
                      height=44, active=key == game.world_id)
        for index, (mode, label) in enumerate(MODES.items()):
            self._add(ui, "mode:" + mode, label, 204 + 53 * index, x=right,
                      height=44, active=game.mode == mode)
        car = VEHICLES[game.vehicle_id].name
        self._add(ui, "garage", f"Garage: {car}", 378, x=right)
        self._add(ui, "history", "Previous Runs", 442, x=right)
        record = game._selected_record()
        version = record.course_version if record else CURRENT_COURSE_VERSION
        if game.mode == "post":
            objective = "Drive as far as you can. Pass cabins with at least one gift on board."
        elif game.mode == "escape" and version >= ROADSIDE_VERSION:
            objective = "Outrun the pack. Pass guards quickly or jump over them."
        elif game.mode == "escape":
            objective = "Outrun the skeletons and keep your car on its wheels."
        else:
            objective = (
                "Drive as far as you can. Staying upside down ends the run."
            )
        if version >= ROADSIDE_VERSION:
            objective += " Coast to a can if you run out of fuel."
        elif version >= FUEL_END_VERSION:
            objective += " An empty tank ends the run."
        ui.text(screen, objective, (self.center_x, 525), 20, MUTED, anchor="center")
        start = "Race the Ghost" if record else "Start Driving"
        self._add(ui, "back", "Back", 562, x=self.center_x - 168, width=300)
        self._add(ui, "start", start, 562, x=self.center_x + 168, width=300)

    def _unlock_world(self, screen, game, ui):
        world = game.world_to_unlock
        price = WORLD_PRICES[world]
        missing = price - game.progress.balance
        x = self.center_x
        ui.text(screen, WORLDS[world].name, (x, 218), 32, bold=True,
                anchor="center")
        ui.text(screen, f"Price {format_currency(price)}", (x, 272),
                24, MUTED, anchor="center")
        message = game.unlock_error
        if missing > 0:
            message = f"You are {format_currency(missing)} short."
        if message:
            ui.text(screen, message, (x, 322), 20, MUTED, anchor="center")
        self._add(ui, "back", "Cancel", 392, x=x - 118, width=218)
        self._add(ui, "confirm_unlock", "Unlock", 392, x=x + 118, width=218,
                  enabled=missing <= 0)

    def _garage(self, screen, game, ui):
        left, right = self.center_x - 250, self.center_x + 250
        progress = game.progress
        vehicle = game.vehicle_id
        ui.text(screen, VEHICLES[vehicle].description, (left, 175), 22,
                anchor="center")
        balance = format_currency(progress.balance)
        ui.text(screen, f"Upgrades: {balance}", (right, 175), 22,
                anchor="center")
        for index, (key, spec) in enumerate(VEHICLES.items()):
            self._add(ui, "vehicle:" + key, spec.name, 204 + 60 * index, x=left,
                      active=key == vehicle)
        levels = progress.upgrades_for(vehicle)
        for index, (key, label) in enumerate(UPGRADES.items()):
            cost = progress.upgrade_cost(vehicle, key)
            level = f"{levels[key]}/{len(UPGRADE_COSTS)}"
            action = "upgrade:" + key
            enabled = cost is not None and cost <= progress.balance
            self._add(ui, action, f"{label} {level}", 204 + 60 * index,
                      x=right, enabled=enabled)
            if cost is not None and ui.previewing(action):
                ui.text(screen, f"{label}: {format_currency(cost)}",
                        (right, 409), 20, MUTED, anchor="center")
        self._add(ui, "back", "Back", 602)

    def _history(self, screen, game, ui):
        records = game.progress.records(game.world_id, game.mode)
        if not records:
            ui.text(screen, "No runs saved here yet.", (self.center_x, 215),
                    23, anchor="center")
        for index, record in enumerate(records[:6]):
            spec = VEHICLES.get(record.vehicle)
            vehicle = spec.name if spec else record.vehicle
            label = f"{record.distance:.0f} m: {vehicle}: {record.created}"
            if record.mode == "post":
                label += f": {record.deliveries} delivered"
            if record.course_version < CURRENT_COURSE_VERSION:
                label += ": Older course"
            self._add(ui, "select:" + record.id, label, 156 + 56 * index,
                      width=760, height=48, enabled=bool(record.frames))
        if game.ghost_id:
            self._add(ui, "ghost_off", "Turn Off Ghost", 536)
        self._add(ui, "back", "Back", 602)

    def draw_pause(self, screen, ui):
        screen.fill(BACKGROUND)
        ui.text(screen, "Pause", (self.center_x, 152), 52, bold=True, anchor="midtop")
        for index, (action, label) in enumerate((
            ("resume", "Resume"), ("restart", "Restart"), ("finish", "End Run")
        )):
            self._add(ui, action, label, 252 + 66 * index)
        ui.draw_buttons(screen)
