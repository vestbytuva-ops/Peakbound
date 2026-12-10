from math import degrees

import pygame as pg

from game import CURRENT_COURSE_VERSION, MODES
from game.camera import Camera
from game.chase import ChaseView
from game.feedback import DriveFeedback
from game.paths import ASSETS
from game.progress import ProgressStore
from game.replay import GhostReplay
from game.run import Run
from game.scenery import Scenery
from game.terrain import START_WORLD, Terrain, WORLD_PRICES
from game.ui import HUD
from game.vehicle import Vehicle, VEHICLES


FIXED_STEP = 1 / 120
CAR_KEYS = dict(zip((pg.K_1, pg.K_2, pg.K_3, pg.K_4), VEHICLES))


class Game:
    def __init__(self, width, height, save_path=None):
        self.width = width
        self.height = height
        self.progress = ProgressStore(save_path)
        self.ui = HUD(width, height)
        self.feedback = DriveFeedback()
        self.feedback.sound_enabled = self.progress.effects.sound_enabled
        self.camera = Camera(width)
        self.world_id = START_WORLD
        self.vehicle_id = "ridge"
        self.mode = "free"
        self.ghost_record = None
        self.terrain = None
        self.pending_save = False
        self.notice = self.progress.error or ""
        self.running = True
        self.accumulator = 0.0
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

        self.start_run()

    def transition(self, state):
        if state != "playing":
            self.feedback.stop_engine()
        self.state = state
        self.accumulator = 0

    def start_run(self):
        record = self.ghost_record
        version = record.course_version if record else CURRENT_COURSE_VERSION
        if (self.terrain is None or self.terrain.world.id != self.world_id
                or self.terrain.course_version != version):
            self.terrain = Terrain.for_course(self.world_id, version)
            self.scenery = Scenery(self.width, self.height, self.terrain)
        self.terrain.update_window(0, self.width)
        self.feedback.reset()
        self.run = Run(self.terrain, self.world_id, self.mode, self.vehicle_id,
                       self.progress.upgrades_for(self.vehicle_id),
                       on_feedback=self.feedback.emit)
        if self.run.chase and self.chase_view is None:
            self.chase_view = ChaseView()
        self.ghost = GhostReplay(record.frames) if record else None
        ghost_id = record.vehicle if record and record.vehicle in VEHICLES else self.vehicle_id
        self.ghost_vehicle = Vehicle(0, 0, ghost_id, course_version=version) if record else None
        self.camera.x = 0.0
        self.transition("playing")

    def save_result(self):
        if not self.pending_save:
            return True
        run = self.run
        frames = run.recorder.finish(run.elapsed, run.vehicle.pose())
        record = self.progress.save_run(
            run.world_id, run.mode, run.vehicle_id, run.distance, run.coins,
            run.deliveries, run.elapsed, run.reason, frames,
            course_version=run.terrain.course_version,
        )
        if record is None:
            self.notice = self.progress.error or "Kunne ikke lagre turen."
            return False
        self.pending_save = False
        self.notice = ""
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

    def restart(self, key=pg.K_r):
        if self.state != "result" and not self.finish_run("Turen ble startet på nytt"):
            return
        if self.pending_save and not self.save_result():
            return
        self.notice = ""
        if key in CAR_KEYS:
            self.vehicle_id = CAR_KEYS[key]
        elif key == pg.K_f:
            worlds = [w for w in WORLD_PRICES if self.progress.is_world_unlocked(w)]
            self.world_id = worlds[(worlds.index(self.world_id) + 1) % len(worlds)]
        elif key == pg.K_m:
            modes = tuple(MODES)
            self.mode = modes[(modes.index(self.mode) + 1) % len(modes)]
        if key == pg.K_g:
            record = self.progress.best(self.world_id, self.mode)
            self.ghost_record = record if record and record.frames else None
            if not self.ghost_record:
                self.notice = "Kjør og lagre en tur på fjellet først."
        elif key != pg.K_r:
            self.ghost_record = None
        self.start_run()

    @property
    def next_mountain(self):
        return next((w for w in WORLD_PRICES if not self.progress.is_world_unlocked(w)), None)

    def handle_event(self, event):
        if event.type == pg.QUIT:
            self.request_quit()
        elif event.type == pg.WINDOWFOCUSLOST and self.state == "playing":
            self.transition("paused")
        elif event.type == pg.KEYDOWN and not getattr(event, "repeat", False):
            key = event.key
            if key == pg.K_ESCAPE:
                if self.state == "result":
                    self.request_quit()
                else:
                    self.transition("paused" if self.state == "playing" else "playing")
            elif key == pg.K_r:
                self.restart()
            elif self.state != "playing" and not self.pending_save:
                if key in CAR_KEYS or key in (pg.K_f, pg.K_m, pg.K_g):
                    self.restart(key)
                elif key == pg.K_u and self.next_mountain:
                    world = self.next_mountain
                    if self.progress.unlock_world(world):
                        self.notice = "Fjellet er åpnet. Trykk F for å bytte fjell."
                    else:
                        self.notice = self.progress.error

    def update(self, dt, keys):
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
        self.terrain.update_window(self.camera.x, self.width)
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
        camera_x = self.camera.x + self.feedback.camera_offset(self.progress.effects.shake_strength)
        self.scenery.draw_background(screen, camera_x)
        self.scenery.draw_props(screen, camera_x)
        self.terrain.draw(screen, camera_x)
        self._draw_pickups(screen, camera_x)
        if self.run.chase:
            self.chase_view.draw(
                screen, self.run.chase, self.terrain, camera_x,
                self.run.elapsed,
            )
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
