"""Play sounds and show effects for driving, pickups and landings."""

from dataclasses import dataclass
from math import sin, sqrt
from pathlib import Path

import pygame as pg

from game.paths import ASSETS

ENGINE_LAYERS = ("engine", "engine-drive", "engine-rev")
COIN_NOTES = ("coin", "coin-mid", "coin-high")
EFFECT_VOLUMES = {
    "refuel": 0.30,
    "landing": 0.46,
    **dict.fromkeys(COIN_NOTES, 0.18),
}


def animation_frames(
    path: Path, start_size: int, end_size: int, opacity: int = 255,
) -> list[pg.Surface]:
    """Make a set of images that change size and fade away."""
    source = pg.image.load(path).convert_alpha()
    frames = []
    for index in range(16):
        progress = index / 15
        side = round(start_size + (end_size - start_size) * progress)
        image = pg.transform.smoothscale(source, (side, side))
        # Keep the original color briefly before fading out.
        image.set_alpha(round(opacity * min(1, (1 - progress) / 0.75)))
        frames.append(image)
    return frames


@dataclass
class Particle:
    """Store one short effect, such as a cloud of dust."""

    frames: list[pg.Surface]
    x: float
    y: float
    dx: float
    dy: float
    lifetime: float
    age: float = 0.0

    def draw(self, screen: pg.Surface, camera_x: float, camera_y: int = 0) -> None:
        """Draw the image that matches the age of this effect."""
        progress = self.age / self.lifetime
        travel = 1 - (1 - progress) ** 2
        image = self.frames[round(progress * (len(self.frames) - 1))]
        center = (round(self.x + self.dx * travel - camera_x),
                  round(self.y + self.dy * travel - camera_y))
        screen.blit(image, image.get_rect(center=center))


class DriveFeedback:
    """Handle sounds, dust and camera shake separately from the car."""

    def __init__(self) -> None:
        """Load images and any sounds the computer can play."""
        art = ASSETS / "feedback"
        self.dust = animation_frames(art / "dust.png", 13, 37, 155)
        self.spark = animation_frames(art / "spark.png", 12, 5)
        self.icons = {
            kind: animation_frames(ASSETS / "instruments" / f"{kind}-icon.png", 24, 24)
            for kind in ("coin", "fuel")
        }
        self.sounds = {}
        self.engine_layers = []
        if pg.mixer.get_init() is not None:
            for name in ENGINE_LAYERS:
                self.engine_layers.append(pg.mixer.Sound(art / f"{name}.ogg"))
            for name, volume in EFFECT_VOLUMES.items():
                sound = pg.mixer.Sound(art / f"{name}.ogg")
                sound.set_volume(volume)
                self.sounds[name] = sound
        self.revs = 0.0
        self.coin_note = 0
        self.coin_time_left = 0.0
        self.sound_enabled = True
        self.particles = []
        self.trauma = 0.0
        self.shake_age = 0.0

    def reset(self) -> None:
        """Clear all effects before starting a new run."""
        self.stop_engine()
        self.particles.clear()
        self.coin_time_left = 0.0
        self.trauma = 0.0
        self.shake_age = 0.0
        for sound in self.sounds.values():
            sound.stop()

    def stop_engine(self) -> None:
        """Fade out the engine sound to avoid a click."""
        if self.revs > 0:
            for sound in self.engine_layers:
                sound.fadeout(30)
            self.revs = 0.0

    def update_engine(
        self, dt: float, speed: float, throttle: int, *, engine_running: bool = True,
    ) -> None:
        """Match the engine sound to the car's speed and pedals."""
        stopped = abs(speed) < 3 and not throttle
        if not self.sound_enabled or not engine_running or stopped:
            self.stop_engine()
            return
        if not self.engine_layers or dt <= 0:
            return

        # Only raise the pitch if the pedal matches the direction.
        accelerating = throttle != 0 and throttle * speed >= 0
        target = 0.75 * min(abs(speed) / 520, 1.0) + 0.25 * accelerating
        self.revs += (target - self.revs) * min(1.0, 8 * dt)
        volume = 0.09 + 0.10 * self.revs

        # Mix the sounds so the engine changes pitch smoothly.
        position = self.revs * (len(self.engine_layers) - 1)
        for index, sound in enumerate(self.engine_layers):
            weight = max(0.0, 1.0 - abs(position - index))
            sound.set_volume(volume * sqrt(weight))
            if not sound.get_num_channels():
                sound.play(loops=-1, fade_ms=25)

    def _play_pickup(self, kind: str) -> None:
        if not self.sound_enabled or not self.sounds:
            return
        if kind == "fuel":
            self.sounds["refuel"].play()
            return
        # Cycle through three notes for coins collected in a row.
        if self.coin_time_left <= 0:
            self.coin_note = 0
        self.sounds[COIN_NOTES[self.coin_note]].play()
        self.coin_note = (self.coin_note + 1) % len(COIN_NOTES)
        self.coin_time_left = 0.45

    def emit(self, kind: str, x: float, y: float, amount: float = 0) -> None:
        """Show pickups or kick up dust on landing."""
        if kind == "landing":
            force = max(0.0, min(1.0, amount))
            if self.sound_enabled and kind in self.sounds:
                channel = self.sounds[kind].play()
                if channel is not None:
                    channel.set_volume(sqrt(force))
            reach = 14 + 22 * force
            for direction in (-1, 1):
                self.particles.append(Particle(self.dust, x, y - 5, direction * reach,
                                               -5 - 7 * force, 0.26 + force * 0.17))
            if force >= 0.45:
                self.particles.append(Particle(self.dust, x, y - 5, 0,
                                               -12 - 10 * force, 0.24 + 0.12 * force))
            if self.trauma == 0.0:
                self.shake_age = 0.0
            self.trauma = min(1.0, self.trauma + 0.22 + 0.70 * force)
        elif kind in self.icons:
            self._play_pickup(kind)
            self.particles.append(
                Particle(self.icons[kind], x, y - 27, 0, -24, 0.40)
            )
            if kind == "coin":
                for direction in (-1, 1):
                    self.particles.append(Particle(self.spark, x + direction * 5, y - 14,
                                                   direction * 15, -16, 0.22))

    def update(self, dt: float) -> None:
        """Fade the shake and remove effects that have ended."""
        self.coin_time_left -= dt
        for particle in self.particles:
            particle.age += dt
        self.particles = [p for p in self.particles if p.age < p.lifetime]
        if self.trauma > 0:
            self.shake_age += dt
            self.trauma = max(0.0, self.trauma - 2.8 * dt)

    def camera_offset(self, strength: int) -> float:
        """Return the camera shake in pixels for this frame."""
        if strength == 0 or self.trauma == 0.0:
            return 0.0
        wave = sin(48 * self.shake_age)
        return 5 * self.trauma ** 2 * wave * max(0, min(strength, 100)) / 100

    def draw(self, screen: pg.Surface, camera_x: float, camera_y: int = 0) -> None:
        """Draw the effects at their positions along the road."""
        for particle in self.particles:
            particle.draw(screen, camera_x, camera_y)
