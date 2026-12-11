"""Spill av lyd, partikler og kameraristing ved hendelser i en tur."""

from dataclasses import dataclass
from math import sin

import pygame as pg

from game.paths import ASSETS


def animation_frames(path, start_size, end_size, opacity=255):
    source = pg.image.load(path).convert_alpha()
    frames = []
    for index in range(16):
        progress = index / 15
        side = round(start_size + (end_size - start_size) * progress)
        image = pg.transform.smoothscale(source, (side, side))
        # Behold den opprinnelige fargen et
        # øyeblikk før effekten tones ut.
        image.set_alpha(round(opacity * min(1, (1 - progress) / 0.75)))
        frames.append(image)
    return frames


@dataclass
class Particle:
    frames: list
    x: float
    y: float
    dx: float
    dy: float
    lifetime: float
    age: float = 0.0

    def draw(self, screen, camera_x, camera_y=0):
        progress = self.age / self.lifetime
        travel = 1 - (1 - progress) ** 2
        image = self.frames[round(progress * (len(self.frames) - 1))]
        center = (
            round(self.x + self.dx * travel - camera_x),
            round(self.y + self.dy * travel - camera_y),
        )
        screen.blit(image, image.get_rect(center=center))


class DriveFeedback:
    def __init__(self):
        art = ASSETS / "feedback"
        self.dust = animation_frames(art / "dust.png", 13, 37, 155)
        self.spark = animation_frames(art / "spark.png", 12, 5)
        self.icons = {
            kind: animation_frames(
                ASSETS / "instruments" / f"{kind}-icon.png", 24, 24
            )
            for kind in ("coin", "fuel")
        }
        self.sounds = {}
        self.engine = None
        if pg.mixer.get_init():
            for kind, filename, volume in (
                ("coin", "coin.ogg", 0.32),
                ("fuel", "refuel.ogg", 0.45),
                ("landing", "landing.ogg", 0.32),
            ):
                sound = pg.mixer.Sound(art / filename)
                sound.set_volume(volume)
                self.sounds[kind] = sound
            self.engine = pg.mixer.Sound(art / "engine.ogg")
        self.sound_enabled = True
        self.particles = []
        self.trauma = 0.0
        self.shake_age = 0.0

    def reset(self):
        self.stop_engine()
        self.particles.clear()
        self.trauma = 0.0
        self.shake_age = 0.0
        for sound in self.sounds.values():
            sound.stop()

    def stop_engine(self):
        if self.engine and self.engine.get_num_channels():
            self.engine.stop()

    def update_engine(self, speed, pedal_down):
        if self.engine is None:
            return
        rolling_speed = abs(speed)
        if not self.sound_enabled or (rolling_speed < 3 and not pedal_down):
            self.stop_engine()
            return
        # La motoren høres i lav fart, også når bilen triller uten gass.
        speed_ratio = min(rolling_speed / 480, 1.0)
        self.engine.set_volume(
            0.075 + 0.055 * speed_ratio + 0.025 * pedal_down
        )
        if not self.engine.get_num_channels():
            self.engine.play(loops=-1)

    def emit(self, kind, x, y, amount=0):
        if kind == "landing":
            force = max(0.0, min(1.0, amount))
            if self.sound_enabled and force >= 0.45 and kind in self.sounds:
                channel = self.sounds[kind].play()
                if channel:
                    channel.set_volume(force)
            reach = 14 + 22 * force
            for direction in (-1, 1):
                self.particles.append(
                    Particle(
                        self.dust,
                        x,
                        y - 5,
                        direction * reach,
                        -5 - 7 * force,
                        0.26 + force * 0.17,
                    )
                )
            if force >= 0.45:
                self.particles.append(
                    Particle(
                        self.dust,
                        x,
                        y - 5,
                        0,
                        -12 - 10 * force,
                        0.24 + 0.12 * force,
                    )
                )
            if self.trauma == 0.0:
                self.shake_age = 0.0
            self.trauma = min(1.0, self.trauma + 0.22 + 0.70 * force)
        elif kind in self.icons:
            if self.sound_enabled and kind in self.sounds:
                self.sounds[kind].play()
            self.particles.append(
                Particle(self.icons[kind], x, y - 27, 0, -24, 0.40)
            )
            if kind == "coin":
                for direction in (-1, 1):
                    self.particles.append(
                        Particle(
                            self.spark,
                            x + direction * 5,
                            y - 14,
                            direction * 15,
                            -16,
                            0.22,
                        )
                    )

    def update(self, dt):
        for particle in self.particles:
            particle.age += dt
        self.particles = [p for p in self.particles if p.age < p.lifetime]
        if self.trauma > 0:
            self.shake_age += dt
            self.trauma = max(0.0, self.trauma - 2.8 * dt)

    def camera_offset(self, strength):
        if strength == 0 or self.trauma == 0.0:
            return 0.0
        wave = sin(48 * self.shake_age)
        return 5 * self.trauma**2 * wave * max(0, min(strength, 100)) / 100

    def draw(self, screen, camera_x, camera_y=0):
        for particle in self.particles:
            particle.draw(screen, camera_x, camera_y)
