import os
import webbrowser
from math import degrees

import pygame as pg

from game import CURRENT_COURSE_VERSION, MODES
from game.camera import Camera
from game.cargo import Cargo
from game.chase import ChaseView
from game.feedback import DriveFeedback
from game.menu import MENU_STATES, WORLD_UNLOCK_STATE
from game.paths import ASSETS, documentation_path
from game.progress import ProgressStore
from game.replay import GhostReplay
from game.run import Run
from game.scenery import Scenery
from game.terrain import MOUNTAIN_ROUTE_VERSION, START_WORLD, WORLD_PRICES, Terrain
from game.test_drive import TestDrive
from game.ui import UI
from game.vehicle import VEHICLES, DrivingInput, VehicleSprite


FIXED_STEP = 1 / 120
ESCAPE_ACTIONS = {"playing": "pause", "paused": "resume", "menu": "quit"}


def _open_documentation():
    try:
        path = documentation_path()
        if not path.is_file():
            return
        open_file = getattr(os, "startfile", None)
        if open_file:
            open_file(path)
        else:
            webbrowser.open(path.as_uri())
    except (OSError, webbrowser.Error):
        return


class Game:
    """Manage the menus, the active run, and saved results."""

    def __init__(self, width, height, save_path=None):
        self.width = width
        self.height = height
        self.state = "menu"
        self.progress = ProgressStore(save_path)
        self.ui = UI(width)
        self.feedback = DriveFeedback()
        self.feedback.sound_enabled = self.progress.effects.sound_enabled
        self.camera = Camera(width, height)
        last = self.progress.last_run
        self.world_id, self.mode, self.vehicle_id = (
            (last.world, last.mode, last.vehicle) if last else (START_WORLD, "free", "ridge")
        )
        self.world_to_unlock = None
        self.unlock_error = None
        self.run = None
        self.test_drive = None
        self.ghost_id = None
        self.ghost = None
        self.ghost_vehicle = None
        self.last_record = None
        self.new_best = False
        self.pending_save = False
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
            if key == "parcel":
                side = Cargo.HALF_SIZE * 2
                self.sprites["gift"] = pg.transform.smoothscale(image, (side, side))

    def transition(self, state):
        if state != "playing":
            self.feedback.stop_engine()
        if state != WORLD_UNLOCK_STATE:
            self.world_to_unlock = None
            self.unlock_error = None
        self.state = state
        self.accumulator = 0
        self.ui.reset()

    def _choose_world(self, world_id):
        if not self.progress.is_world_unlocked(world_id):
            return
        if self.world_id != world_id:
            self.world_id = world_id
            self.ghost_id = None
            self.terrain = Terrain(world_id)
            self.scenery = Scenery(self.width, self.height, self.terrain)
            self.camera.x = self.camera.y = 0.0

    def _selected_record(self):
        return next((record for record in self.progress.records(self.world_id, self.mode)
                     if record.id == self.ghost_id and record.frames), None)

    def start_run(self):
        if self.pending_save and not self.save_result():
            return
        if not self.progress.is_world_unlocked(self.world_id):
            self.transition("route")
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
        self.ghost = GhostReplay(record.frames) if record else None
        ghost_id = record.vehicle if record and record.vehicle in VEHICLES else self.vehicle_id
        self.ghost_vehicle = VehicleSprite(ghost_id, course_version) if record else None
        self.camera.x = self.camera.y = 0.0
        self.last_record = None
        self.new_best = False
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
            return False
        self.last_record = record
        self.pending_save = False
        best_now = self.progress.best(run.world_id, run.mode)
        self.new_best = bool(best_now and best_now.id == record.id
                             and (best_before is None or best_before.id != record.id))
        return True

    def finish_run(self, reason):
        if self.state not in ("playing", "paused"):
            return False
        if self.test_drive:
            self._toggle_test_drive()
            self.transition("playing")
            return True
        self.run.reason = reason
        self.pending_save = self.run.elapsed >= 1 or self.run.coins > 0
        saved = self.save_result()
        self.transition("result")
        return saved

    def request_quit(self):
        if self.test_drive:
            self._toggle_test_drive()
        if (self.state in ("playing", "paused")
                and not self.finish_run("Run ended")):
            return
        self.running = False

    def _toggle_test_drive(self):
        self.feedback.reset()
        self.accumulator = 0.0
        if self.test_drive:
            self.run = self.test_drive.original
            self.camera.x, self.camera.y = self.test_drive.camera_position
            self.test_drive = None
        else:
            self.test_drive = TestDrive(self.run, self.camera)
            self.run = self.test_drive.copy_run()

    def action(self, action):
        if action == "quit":
            self.request_quit()
        elif action == "documentation":
            _open_documentation()
        elif action in MENU_STATES - {"menu", WORLD_UNLOCK_STATE}:
            self.transition(action)
        elif action in ("start", "retry"):
            self.start_run()
        elif action == "race":
            self.ghost_id = self.last_record.id
            self.start_run()
        elif action == "restart":
            if self.test_drive:
                self.feedback.reset()
                self.camera.x, self.camera.y = self.test_drive.camera_position
                self.run = self.test_drive.copy_run()
                self.transition("playing")
            elif self.finish_run("Run restarted"):
                self.start_run()
        elif action == "resume":
            self.transition("playing")
        elif action == "pause":
            self.transition("paused")
        elif action == "finish":
            self.finish_run("Run ended")
        elif action == "retry_save":
            self.save_result()
        elif action == "confirm_unlock" and self.state == WORLD_UNLOCK_STATE:
            if self.progress.unlock_world(self.world_to_unlock):
                self._choose_world(self.world_to_unlock)
                self.transition("route")
            else:
                self.unlock_error = self.progress.error
        elif action in ("back", "home", "menu"):
            if self.pending_save and not self.save_result():
                return
            from_route = self.state in (
                "garage", "history", WORLD_UNLOCK_STATE,
            )
            self.transition("route" if from_route else "menu")
        elif action == "discard_run":
            self.pending_save = False
            self.transition("menu")
        elif action == "cycle_shake":
            self.progress.cycle_shake()
        elif action == "toggle_sound":
            self.progress.toggle_sound()
            self.feedback.sound_enabled = self.progress.effects.sound_enabled
            if not self.feedback.sound_enabled:
                self.feedback.reset()
        elif action == "ghost_off":
            self.ghost_id = None
            self.transition("route")
        else:
            kind, _, value = action.partition(":")
            if kind == "world":
                self._choose_world(value)
            elif kind == "unlock" and value in WORLD_PRICES:
                self.world_to_unlock = value
                self.unlock_error = None
                self.transition(WORLD_UNLOCK_STATE)
            elif kind == "mode" and value in MODES and value != self.mode:
                self.mode = value
                self.ghost_id = None
            elif kind == "vehicle" and value in VEHICLES:
                self.vehicle_id = value
            elif kind == "select":
                self.ghost_id = value
                self.transition("route")
            elif kind == "upgrade":
                self.progress.buy_upgrade(self.vehicle_id, value)

    def handle_event(self, event):
        if event.type == pg.QUIT:
            self.request_quit()
            return
        if event.type == getattr(pg, "WINDOWFOCUSLOST", -1) and self.state == "playing":
            self.transition("paused")
            return
        if event.type == pg.KEYDOWN:
            if event.key == pg.K_F1 and self.state == "playing":
                self._toggle_test_drive()
                return
            if self.test_drive and self.state == "playing" and pg.K_F2 <= event.key <= pg.K_F9:
                self.test_drive.handle(event.key, self.run, self.camera)
                return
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
        if self.state != "playing":
            return
        if self.test_drive:
            if self.run.reason:
                self.feedback.stop_engine()
                return
            if self.test_drive.waiting:
                controls = DrivingInput.from_keys(keys)
                if not (controls.pedal_down or controls.tilt):
                    return
                self.test_drive.waiting = False
        dt = max(0, min(dt, 0.05))
        self.feedback.update(dt)
        # Keep the physics step fixed even when the frame rate varies.
        self.accumulator += dt
        while self.accumulator >= FIXED_STEP:
            self.run.step(FIXED_STEP, keys)
            self.accumulator -= FIXED_STEP
            if self.run.reason:
                if not self.test_drive:
                    self.finish_run(self.run.reason)
                break
        self.camera.update(dt, self.run.vehicle.x, self.run.vehicle.y,
                           follow_valleys=self.terrain.course_version >= MOUNTAIN_ROUTE_VERSION)
        if self.state == "playing":
            self.feedback.update_engine(
                dt, self.run.vehicle.speed, self.run.throttle,
                engine_running=self.run.engine_running,
            )

    def _draw_pickups(self, screen, camera_x, camera_y):
        shift = round(camera_x)
        run = self.run
        for x in run.nearby_posts(shift - 120, shift + self.width + 120):
            sprite = self.sprites["depot"]
            y = round(self.terrain.height_at(x)) + 5 - camera_y
            screen.blit(sprite, sprite.get_rect(midbottom=(x - shift, y)))
        for item in run.nearby_pickups(shift - 40, shift + self.width + 40):
            sprite = self.sprites[item.kind]
            center = (item.x - shift, round(item.y) - camera_y)
            screen.blit(sprite, sprite.get_rect(center=center))

    def _draw_gifts(self, screen, camera_x, camera_y):
        car = self.run.vehicle
        cargo = self.run.cargo

        def position(x, y):
            offset = pg.Vector2(x, y).rotate_rad(car.angle)
            return round(car.x + offset.x - camera_x), round(car.y + offset.y) - camera_y

        if isinstance(cargo, Cargo):
            floor = car.spec.cargo_floor
            front = cargo.FRONT_SLOT + cargo.HALF_SIZE
            rail = [position(cargo.REAR, floor - cargo.RAIL_HEIGHT),
                    position(cargo.REAR, floor), position(front, floor)]
            pg.draw.lines(screen, (42, 38, 41), False, rail, 3)
            art = self.sprites["gift"]
            y = floor - cargo.HALF_SIZE
            if self.run.gifts_left > 1:
                fixed = pg.transform.rotate(art, -degrees(car.angle))
                screen.blit(fixed, fixed.get_rect(center=position(cargo.FRONT_SLOT, y)))
            sprite = pg.transform.rotate(art, -degrees(cargo.angle(car)))
            center = position(cargo.x, y - cargo.height)
            screen.blit(sprite, sprite.get_rect(center=center))
        else:
            tilt = cargo.tilt if cargo else 0
            slide = cargo.offset if cargo else 0
            sprite = pg.transform.rotate(self.sprites["parcel"], -degrees(car.angle + tilt))
            for index in range(self.run.gifts_left):
                center = position(-36 + 17 * index + slide, -34)
                screen.blit(sprite, sprite.get_rect(center=center))

    def draw(self, screen):
        if self.state != "playing":
            self.ui.draw(screen, self)
            return
        camera_x = self.camera.x + self.feedback.camera_offset(self.progress.effects.shake_strength)
        camera_y = round(self.camera.y)
        self.scenery.draw_background(screen, camera_x, camera_y)
        self.scenery.draw_props(screen, camera_x, camera_y)
        self.terrain.draw(screen, camera_x, camera_y)
        self._draw_pickups(screen, camera_x, camera_y)
        if self.run.chase:
            if self.chase_view is None:
                self.chase_view = ChaseView()
            self.chase_view.draw(
                screen, self.run.chase, self.terrain, camera_x,
                self.run.elapsed, camera_y,
            )
        if self.ghost:
            pose = self.ghost.pose_at(self.run.elapsed)
            if pose is not None:
                self.ghost_vehicle.draw_pose(
                    screen, camera_x, pose, ghost=True, camera_y=camera_y
                )
        car = self.run.vehicle
        car.draw(screen, camera_x, camera_y)
        if self.run.gifts_left:
            self._draw_gifts(screen, camera_x, camera_y)
        self.feedback.draw(screen, camera_x, camera_y)
        self.ui.draw(screen, self)
        if self.test_drive:
            self.test_drive.draw(screen, self.run, self.ui.text, camera_x, camera_y)
