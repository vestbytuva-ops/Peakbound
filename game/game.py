"""Connect the menus, driving controls and saved runs."""

from __future__ import annotations

import os
import webbrowser
from collections.abc import Sequence
from math import degrees
from pathlib import Path

import pygame as pg

from game import MODES
from game.camera import Camera
from game.cargo import Cargo
from game.chase import ChaseView
from game.feedback import DriveFeedback
from game.menu import MENU_ACTIONS, WORLD_UNLOCK_STATE
from game.paths import ASSETS, documentation_path
from game.progress import ProgressStore, RunRecord
from game.replay import GhostReplay
from game.run import Run
from game.scenery import Scenery
from game.terrain import START_WORLD, WORLD_PRICES, Terrain
from game.ui import UI
from game.vehicle import VEHICLES, VehicleSprite

FIXED_STEP = 1 / 120
RUN_STATES = {"playing", "paused", "pause_controls"}
ESCAPE_ACTIONS = {"playing": "pause", "paused": "resume", "menu": "quit"}


def _open_documentation() -> None:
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
    """Manage the menus, the current run and the results."""

    def __init__(self, width: int, height: int, save_path: Path | None = None) -> None:
        """Load the player profile and prepare the first menu."""
        self.width = width
        self.height = height
        self.state = "menu"
        self.progress = ProgressStore(save_path)
        self.ui = UI(width)
        self.feedback = DriveFeedback()
        self.feedback.sound_enabled = self.progress.effects.sound_enabled
        self.camera = Camera(width, height)
        last = self.progress.last_run
        self.world_id = ""
        self.mode = last.mode if last else "free"
        self.vehicle_id = last.vehicle if last else "ridge"
        self.world_to_unlock: str | None = None
        self.unlock_error = None
        self.run: Run | None = None
        self.ghost = self.ghost_vehicle = None
        self.ghost_target: RunRecord | None = None
        self.last_record: RunRecord | None = None
        self.new_best = False
        self.pending_save = False
        self.running = True
        self.accumulator = 0.0
        self._choose_world(last.world if last else START_WORLD)
        self.sprites = {}
        self.chase_view = None
        for key, filename, size in (
            ("coin", "Coin5.png", (40, 40)),
            ("fuel", "fuel-canister.png", (48, 48)),
            ("gift", "package.png", (Cargo.HALF_SIZE * 2, Cargo.HALF_SIZE * 2)),
            ("depot", "workshop-out.png", (116, 116)),
        ):
            image = pg.image.load(ASSETS / "pickups" / filename).convert_alpha()
            self.sprites[key] = pg.transform.smoothscale(image, size)

    def transition(self, state: str) -> None:
        """Switch screens and clear input from the previous screen."""
        if state != "playing":
            self.feedback.stop_engine()
        if state != WORLD_UNLOCK_STATE:
            self.world_to_unlock = None
            self.unlock_error = None
        self.state = state
        self.accumulator = 0
        self.ui.reset()

    def _choose_world(self, world_id: str) -> None:
        if self.world_id == world_id or not self.progress.is_world_unlocked(world_id):
            return
        self.world_id = world_id
        self.ghost_id = None
        self.terrain = Terrain(world_id)
        self.scenery = Scenery(self.width, self.height, self.terrain)
        self.camera.x = self.camera.y = 0.0

    def selected_record(self) -> RunRecord | None:
        """Find the selected ghost for this mountain and mode."""
        if not self.ghost_id:
            return None
        return next((record for record in self.progress.records(self.world_id, self.mode)
                     if record.id == self.ghost_id and record.frames), None)

    def start_run(self) -> None:
        """Start with the selected car, upgrades and optional ghost."""
        if not self.save_result():
            return
        if not self.progress.is_world_unlocked(self.world_id):
            self.transition("route")
            return
        # Saving a new run may remove the old one from the history.
        self.ghost_target = self.selected_record()
        self.feedback.reset()
        self.run = Run(self.terrain, self.world_id, self.mode, self.vehicle_id,
                       self.progress.upgrades_for(self.vehicle_id),
                       on_feedback=self.feedback.emit)
        self.ghost = self.ghost_vehicle = None
        if self.ghost_target:
            target = self.ghost_target
            ghost_id = target.vehicle if target.vehicle in VEHICLES else self.vehicle_id
            self.ghost_vehicle = VehicleSprite(ghost_id)
            self.ghost = GhostReplay(target.frames, pace_only=target.pace_only)
        self.camera.x = self.camera.y = 0.0
        self.last_record = None
        self.new_best = False
        self.transition("playing")

    def save_result(self) -> bool:
        """Keep an unsaved run so the player can try saving again."""
        if not self.pending_save:
            return True
        run = self.run
        if run is None or run.reason is None:
            return False
        frames = run.recorder.finish(run.elapsed, run.vehicle.pose())
        record = self.progress.save_run(
            run.world_id, run.mode, run.vehicle_id, run.distance, run.coins,
            run.deliveries, run.elapsed, run.reason, frames,
        )
        if record is None:
            return False
        self.last_record = record
        self.pending_save = False
        self.new_best = self.progress.best(run.world_id, run.mode) == record
        return True

    def finish_run(self, reason: str) -> bool:
        """End the run and report whether the results were saved."""
        if self.run is None or self.state not in RUN_STATES:
            return False
        self.run.reason = reason
        self.pending_save = self.run.elapsed >= 1 or self.run.coins > 0
        saved = self.save_result()
        self.transition("result")
        return saved

    def request_quit(self) -> None:
        """Save before quitting and stay open if saving fails."""
        if self.state in RUN_STATES and not self.finish_run("Run ended"):
            return
        if self.save_result():
            self.running = False

    def action(self, action: str) -> None:
        """Run a command from a menu button or a key."""
        if action == "quit":
            self.request_quit()
        elif action == "documentation":
            _open_documentation()
        elif action in MENU_ACTIONS:
            self.transition(action)
        elif action in ("start", "retry", "race"):
            if action == "race":
                if self.last_record is None:
                    return
                self.ghost_id = self.last_record.id
            self.start_run()
        elif action == "restart":
            if self.finish_run("Run restarted"):
                self.start_run()
        elif action in ("resume", "pause"):
            self.transition("playing" if action == "resume" else "paused")
        elif action == "finish":
            self.finish_run("Run ended")
        elif action == "retry_save":
            self.save_result()
        elif action == "confirm_unlock" and self.state == WORLD_UNLOCK_STATE:
            if self.world_to_unlock is None:
                return
            if self.progress.unlock_world(self.world_to_unlock):
                self._choose_world(self.world_to_unlock)
                self.transition("route")
            else:
                self.unlock_error = self.progress.error
        elif action == "back" and self.state == "pause_controls":
            self.transition("paused")
        elif action in ("back", "menu"):
            if self.save_result():
                from_route = self.state in ("garage", "history", WORLD_UNLOCK_STATE)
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
            self._select_option(kind, value)

    def _select_option(self, kind: str, value: str) -> None:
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

    def handle_event(self, event: pg.event.Event) -> None:
        """Handle window events and pass clicks and keys to the menu."""
        if event.type == pg.QUIT:
            self.request_quit()
            return
        if event.type == pg.WINDOWFOCUSLOST and self.state == "playing":
            self.transition("paused")
            return
        if event.type == pg.KEYDOWN:
            if event.key == pg.K_ESCAPE:
                self.action(ESCAPE_ACTIONS.get(self.state, "back"))
                return
            if event.key == pg.K_r and self.state in ("playing", "paused", "result"):
                self.action("retry" if self.state == "result" else "restart")
                return
        if self.state != "playing":
            action = self.ui.handle(event)
            if action:
                self.action(action)
                self.ui.play_confirm(self.progress.effects.sound_enabled)

    def update(self, dt: float, keys: Sequence[bool]) -> None:
        """Advance the run in fixed steps and move the camera."""
        if self.state != "playing" or self.run is None:
            return
        dt = max(0, min(dt, 0.05))
        self.feedback.update(dt)
        # Each step takes the same time, even on slower computers.
        self.accumulator += dt
        while self.accumulator >= FIXED_STEP:
            self.run.step(FIXED_STEP, keys)
            self.accumulator -= FIXED_STEP
            if self.run.reason:
                self.finish_run(self.run.reason)
                break
        self.camera.update(dt, self.run.vehicle.x, self.run.vehicle.y)
        if self.state == "playing":
            self.feedback.update_engine(dt, self.run.vehicle.speed, self.run.throttle,
                                        engine_running=self.run.engine_running)

    def _draw_pickups(self, screen: pg.Surface, run: Run, camera_x: float, camera_y: int) -> None:
        shift = round(camera_x)
        for x in run.nearby_posts(shift - 120, shift + self.width + 120):
            sprite = self.sprites["depot"]
            y = round(self.terrain.height_at(x)) + 5 - camera_y
            screen.blit(sprite, sprite.get_rect(midbottom=(x - shift, y)))
        for item in run.nearby_pickups(shift - 40, shift + self.width + 40):
            sprite = self.sprites[item.kind]
            center = (item.x - shift, round(item.y) - camera_y)
            screen.blit(sprite, sprite.get_rect(center=center))

    def _draw_gifts(self, screen: pg.Surface, run: Run, camera_x: float, camera_y: int) -> None:
        cargo = run.cargo
        if cargo is None:
            return
        car = run.vehicle

        def position(x, y):
            offset = pg.Vector2(x, y).rotate_rad(car.angle)
            return round(car.x + offset.x - camera_x), round(car.y + offset.y) - camera_y

        floor = car.spec.cargo_floor
        front = cargo.FRONT_SLOT + cargo.HALF_SIZE
        rail = [position(cargo.REAR, floor - cargo.RAIL_HEIGHT),
                position(cargo.REAR, floor), position(front, floor)]
        pg.draw.lines(screen, (42, 38, 41), False, rail, 3)
        art = self.sprites["gift"]
        y = floor - cargo.HALF_SIZE
        if run.gifts_left > 1:
            fixed = pg.transform.rotate(art, -degrees(car.angle))
            screen.blit(fixed, fixed.get_rect(center=position(cargo.FRONT_SLOT, y)))
        sprite = pg.transform.rotate(art, -degrees(cargo.angle(car)))
        center = position(cargo.x, y - cargo.height)
        screen.blit(sprite, sprite.get_rect(center=center))

    def draw(self, screen: pg.Surface) -> None:
        """Draw the current menu or the road, cars and dashboard."""
        run = self.run
        if self.state != "playing" or run is None:
            self.ui.draw(screen, self)
            return
        shake = self.feedback.camera_offset(self.progress.effects.shake_strength)
        camera_x = self.camera.x + shake
        camera_y = round(self.camera.y)
        self.scenery.draw_background(screen, camera_x, camera_y)
        self.scenery.draw_props(screen, camera_x, camera_y)
        self.terrain.draw(screen, camera_x, camera_y)
        self._draw_pickups(screen, run, camera_x, camera_y)
        if run.chase:
            if self.chase_view is None:
                self.chase_view = ChaseView()
            self.chase_view.draw(screen, run.chase, self.terrain, camera_x,
                                 run.elapsed, camera_y)
        if self.ghost and self.ghost_vehicle:
            pose = self.ghost.pose_at(run.elapsed)
            if pose is not None:
                if self.ghost.pace_only:
                    pose = self.ghost_vehicle.road_pose(self.terrain, pose[0], pose[3])
                self.ghost_vehicle.draw_pose(screen, camera_x, pose, ghost=True, camera_y=camera_y)
        run.vehicle.draw(screen, camera_x, camera_y)
        self._draw_gifts(screen, run, camera_x, camera_y)
        self.feedback.draw(screen, camera_x, camera_y)
        self.ui.draw(screen, self)
