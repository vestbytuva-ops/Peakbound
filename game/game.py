from math import degrees

import pygame as pg

from game import CURRENT_COURSE_VERSION, MODES
from game.camera import Camera
from game.chase import ChaseView
from game.feedback import DriveFeedback
from game.menu import MENU_STATES
from game.paths import ASSETS
from game.progress import ProgressStore
from game.replay import GhostReplay
from game.run import Run
from game.scenery import Scenery
from game.terrain import START_WORLD, Terrain, WORLDS
from game.ui import UI
from game.vehicle import Vehicle, VEHICLES


FIXED_STEP = 1 / 120
ESCAPE_ACTIONS = {"playing": "pause", "paused": "resume", "menu": "quit"}


class Game:
    def __init__(self, width, height, save_path=None):
        self.width = width
        self.height = height
        self.progress = ProgressStore(save_path)
        self.ui = UI(width, height)
        self.feedback = DriveFeedback()
        self.feedback.reduced_motion = self.progress.effects.reduced_motion
        self.feedback.sound_enabled = self.progress.effects.sound_enabled
        self.ui.menu.update(0, "title", self.progress.effects.reduced_motion)
        self.camera = Camera(width)
        last = self.progress.last_run
        self.world_id, self.mode, self.vehicle_id = (
            (last.world, last.mode, last.vehicle) if last else (START_WORLD, "free", "ridge")
        )
        self.run = None
        self.ghost_id = None
        self.ghost = None
        self.ghost_vehicle = None
        self.last_record = None
        self.new_best = False
        self.pending_save = False
        self.editing_name = False
        self.name_input = ""
        self.notice = self.progress.error or ""
        self.state = "title"
        self.running = True
        self.accumulator = 0.0
        self.terrain = Terrain(self.world_id)
        self.scenery = Scenery(width, height, self.terrain)
        self.sprites = {}
        self.chase_view = None
        for key, filename, size in (
            ("coin", "Coin5.png", (40, 40)),
            ("fuel", "fuel-canister.png", (48, 48)),
            ("parcel", "package.png", (21, 21)),
            ("depot", "workshop-out.png", (116, 116)),
        ):
            image = pg.image.load(ASSETS / "pickups" / filename).convert_alpha()
            self.sprites[key] = pg.transform.smoothscale(image, size)

    def transition(self, state):
        if state != "playing":
            self.feedback.stop_engine()
        self.state = state
        self.accumulator = 0
        self.ui.reset()
        self.ui.menu.enter(state)

    def _choose_world(self, world_id):
        if not self.progress.is_world_unlocked(world_id):
            self.notice = "Lås opp fjellet i fjellvalget først."
            return
        self.notice = ""
        if self.world_id != world_id:
            self.world_id = world_id
            self.ghost_id = None
            self.terrain = Terrain(world_id)
            self.scenery = Scenery(self.width, self.height, self.terrain)
            self.camera.x = 0.0

    def _selected_record(self):
        return next((record for record in self.progress.records(self.world_id, self.mode)
                     if record.id == self.ghost_id and record.frames), None)

    def start_run(self):
        if self.pending_save and not self.save_result():
            return
        if not self.progress.is_world_unlocked(self.world_id):
            self.transition("route")
            self.notice = "Velg et åpent fjell for å starte turen."
            return
        record = self._selected_record()
        course_version = record.course_version if record else CURRENT_COURSE_VERSION
        if self.terrain.course_version != course_version:
            self.terrain = Terrain(self.world_id, course_version)
            self.scenery = Scenery(self.width, self.height, self.terrain)
        self.feedback.reset()
        self.run = Run(self.terrain, self.world_id, self.mode, self.vehicle_id,
                       self.progress.upgrades_for(self.vehicle_id),
                       on_feedback=self.feedback.emit)
        if self.run.chase and self.chase_view is None:
            self.chase_view = ChaseView()
        self.ghost = GhostReplay(record.frames) if record else None
        ghost_id = record.vehicle if record and record.vehicle in VEHICLES else self.vehicle_id
        self.ghost_vehicle = Vehicle(0, 0, ghost_id, course_version=course_version) if record else None
        self.camera.x = 0.0
        self.last_record = None
        self.new_best = False
        self.notice = ""
        self.transition("playing")

    def save_result(self):
        if not self.pending_save:
            return True
        run = self.run
        best_before = self.progress.best(run.world_id, run.mode)
        frames = run.recorder.finish(run.elapsed, run.vehicle.pose())
        record = self.progress.save_run(
            run.world_id, run.mode, run.vehicle_id, run.distance, run.coins,
            run.deliveries, run.elapsed, run.reason, frames,
            course_version=run.terrain.course_version,
        )
        if record is None:
            self.notice = self.progress.error or "Kunne ikke lagre turen."
            return False
        self.last_record = record
        self.pending_save = False
        self.notice = ""
        best_now = self.progress.best(run.world_id, run.mode)
        self.new_best = bool(best_now and best_now.id == record.id
                             and (best_before is None or best_before.id != record.id))
        return True

    def finish_run(self, reason):
        if self.state not in ("playing", "paused"):
            return False
        self.run.reason = reason
        self.pending_save = self.run.elapsed >= 1 or self.run.coins > 0
        saved = self.save_result()
        self.transition("result")
        return saved

    def request_quit(self):
        if self.state in ("playing", "paused") and not self.finish_run("Turen ble avsluttet"):
            return
        self.running = False

    def _finish_name(self, save):
        if save and not self.progress.set_name(self.name_input):
            self.notice = self.progress.error or "Skriv et gyldig navn."
            return
        self.editing_name = False
        pg.key.stop_text_input()
        self.notice = ""

    def action(self, action):
        if action == "quit":
            self.request_quit()
        elif action in ("route", "garage", "settings", "profile"):
            self.notice = ""
            self.transition(action)
        elif action == "name_save":
            self._finish_name(True)
        elif action == "name":
            self.editing_name = True
            self.name_input = self.progress.name
            pg.key.start_text_input()
        elif action in ("start", "retry"):
            self.start_run()
        elif action == "race":
            self.ghost_id = self.last_record.id
            self.start_run()
        elif action == "restart":
            if self.finish_run("Turen ble startet på nytt"):
                self.start_run()
        elif action == "resume":
            self.transition("playing")
        elif action == "pause":
            self.transition("paused")
        elif action == "finish":
            self.finish_run("Turen ble avsluttet")
        elif action == "retry_save":
            self.save_result()
        elif action in ("back", "home", "menu"):
            if self.editing_name:
                self._finish_name(False)
            if self.pending_save and not self.save_result():
                return
            self.notice = ""
            self.transition("menu")
        elif action == "discard_run":
            self.pending_save = False
            self.notice = ""
            self.transition("menu")
        elif action in ("history", "ghost"):
            self.transition("history")
        elif action == "cycle_shake":
            self.progress.cycle_shake()
            self.notice = self.progress.error or ""
        elif action == "toggle_motion":
            self.progress.toggle_motion()
            self.feedback.reduced_motion = self.progress.effects.reduced_motion
            self.notice = self.progress.error or ""
        elif action == "toggle_sound":
            self.progress.toggle_sound()
            self.feedback.sound_enabled = self.progress.effects.sound_enabled
            self.notice = self.progress.error or ""
        elif action == "ghost_off":
            self.ghost_id = None
            self.transition("menu")
        else:
            kind, _, value = action.partition(":")
            if kind == "world":
                self._choose_world(value)
            elif kind == "unlock":
                if self.progress.unlock_world(value):
                    self._choose_world(value)
                    self.notice = f"{WORLDS[value].name} er nå åpent for alle kjøretøy."
                else:
                    self.notice = self.progress.error or "Kunne ikke låse opp fjellet."
            elif kind == "mode" and value in MODES and value != self.mode:
                self.mode = value
                self.ghost_id = None
                self.notice = ""
            elif kind == "vehicle" and value in VEHICLES:
                self.vehicle_id = value
                self.notice = ""
            elif kind == "select":
                self.ghost_id = value
                self.transition("menu")
            elif kind == "upgrade":
                if self.progress.buy_upgrade(self.vehicle_id, value):
                    self.notice = f"{VEHICLES[self.vehicle_id].name} er oppgradert og klar for neste tur."
                else:
                    self.notice = self.progress.error or "Oppgraderingen kunne ikke kjøpes."

    def handle_event(self, event):
        if event.type == pg.QUIT:
            self.request_quit()
            return
        if event.type == getattr(pg, "WINDOWFOCUSLOST", -1) and self.state == "playing":
            self.transition("paused")
            return
        if self.state == "title":
            if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                self.request_quit()
            elif event.type == pg.KEYDOWN or self.ui.handle(event) == "open_menu":
                self.transition("menu")
                self.ui.play_confirm(self.progress.effects.sound_enabled)
            return
        if self.editing_name:
            if event.type == pg.TEXTINPUT:
                self.name_input = (self.name_input + event.text)[:24]
                return
            if event.type == pg.KEYDOWN:
                if event.key == pg.K_BACKSPACE:
                    self.name_input = self.name_input[:-1]
                elif event.key == pg.K_ESCAPE:
                    self._finish_name(False)
                elif event.key == pg.K_RETURN:
                    self._finish_name(True)
                return
        if event.type == pg.KEYDOWN:
            if event.key == pg.K_ESCAPE:
                self.action(ESCAPE_ACTIONS.get(self.state, "back"))
                return
            if event.key == pg.K_r:
                if self.state in ("playing", "paused", "result"):
                    self.action("retry" if self.state == "result" else "restart")
                    return
        if self.state != "playing":
            action = self.ui.handle(event)
            if action:
                self.action(action)
                self.ui.play_confirm(self.progress.effects.sound_enabled)

    def update(self, dt, keys):
        if self.state in MENU_STATES or self.state == "paused":
            self.ui.menu.update(dt, self.state, self.progress.effects.reduced_motion)
        if self.state != "playing":
            return
        dt = max(0, min(dt, 0.05))
        self.feedback.update(dt)
        self.accumulator += dt
        while self.accumulator >= FIXED_STEP:
            self.run.step(FIXED_STEP, keys)
            self.accumulator -= FIXED_STEP
            if self.run.reason:
                self.finish_run(self.run.reason)
                break
        self.camera.update(dt, self.run.vehicle.x)
        if self.state == "playing":
            self.feedback.update_engine(self.run.vehicle.speed, self.run.pedal_down)

    def _draw_pickups(self, screen, camera_x):
        shift = round(camera_x)
        run = self.run
        for x in run.nearby_posts(shift - 120, shift + self.width + 120):
            sprite = self.sprites["depot"]
            y = round(self.terrain.height_at(x)) + 5
            screen.blit(sprite, sprite.get_rect(midbottom=(x - shift, y)))
        for item in run.nearby_pickups(shift - 40, shift + self.width + 40):
            sprite = self.sprites[item.kind]
            screen.blit(sprite, sprite.get_rect(center=(item.x - shift, round(item.y))))

    def draw(self, screen):
        showing_run = self.state in ("playing", "paused", "result") and self.run is not None
        if showing_run:
            camera_x = self.camera.x + self.feedback.camera_offset(self.progress.effects.shake_strength)
        else:
            camera_x = self.ui.menu.camera_x
        menu = self.ui.menu
        showing_menu = self.state in MENU_STATES
        world = menu.preview if showing_menu and menu.zoom > 1.0 else screen
        self.scenery.draw_background(world, camera_x)
        self.scenery.draw_props(world, camera_x)
        self.terrain.draw(world, camera_x)
        if showing_menu:
            menu.draw_preview(screen, world, self)
        if showing_run:
            self._draw_pickups(screen, camera_x)
            if self.run.chase:
                self.chase_view.draw(screen, self.run.chase, self.terrain, camera_x, self.run.elapsed,
                                     reduced_motion=self.progress.effects.reduced_motion)
            if self.ghost:
                pose = self.ghost.pose_at(self.run.elapsed)
                if pose is not None:
                    self.ghost_vehicle.draw_pose(screen, camera_x, pose, ghost=True)
            car = self.run.vehicle
            car.draw(screen, camera_x)
            if self.run.mode == "post" and self.run.package_health:
                art = self.sprites["parcel"]
                cargo = self.run.cargo
                tilt = cargo.tilt if cargo else 0
                slide = cargo.offset if cargo else 0
                sprite = pg.transform.rotate(art, -degrees(car.angle + tilt))
                for gift_index in range(self.run.package_health):
                    offset = pg.Vector2(-36 + 17 * gift_index + slide, -34).rotate_rad(car.angle)
                    center = (round(car.x + offset.x - camera_x), round(car.y + offset.y))
                    screen.blit(sprite, sprite.get_rect(center=center))
            self.feedback.draw(screen, camera_x)
        self.ui.draw(screen, self)
