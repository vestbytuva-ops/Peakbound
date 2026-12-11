"""Skjelettjakten og animasjonene i Flukt."""

from math import sin, tau
from plistlib import load
from re import findall

import pygame as pg

from game import speeds
from game.paths import ASSETS

STARTING_GAP = 350
CATCH_DISTANCE = 42
MAX_PACK_SIZE = 14
FRAME_COUNT = 12


class Chase:
    def __init__(self, start_x, max_engine_speed):
        self.front_x = start_x - STARTING_GAP
        self.size = 3
        self.max_speed = speeds.SKELETON_MAX_SPEED_RATIO * max_engine_speed
        self.speed = min(speeds.SKELETON_START_SPEED, self.max_speed)

    def gap(self, car_x):
        return max(0.0, car_x - self.front_x)

    def update(self, dt, elapsed, car_x, distance):
        self.size = min(
            MAX_PACK_SIZE, 3 + int(elapsed / 8) + int(distance / 95)
        )
        self.front_x += self.speed * dt
        # Farten byttes etter fysikksteget. Avrunding fjerner støy i
        # turklokka ved hvert tidsskille.
        speed_steps = int(
            round(elapsed, 8) // speeds.SKELETON_INTERVAL_SECONDS
        )
        target_speed = (
            speeds.SKELETON_START_SPEED
            + speed_steps * speeds.SKELETON_SPEED_INCREASE
        )
        self.speed = min(target_speed, self.max_speed)
        return self.gap(car_x) <= CATCH_DISTANCE


def _skeleton_parts():
    folder = ASSETS / "chase"
    atlas = pg.image.load(folder / "skeleton.png").convert_alpha()
    with (folder / "skeleton.plist").open("rb") as file:
        frames = load(file)["frames"]
    parts = {}
    for name, data in frames.items():
        x, y, width, height = map(int, findall(r"\d+", data["frame"]))
        if data["rotated"]:
            image = pg.transform.rotate(
                atlas.subsurface((x, y, height, width)), 90
            )
        else:
            image = atlas.subsurface((x, y, width, height))
        parts[name.removeprefix("skeleton-").removesuffix(".png")] = (
            pg.transform.smoothscale_by(image, 0.23)
        )
    return parts


def _draw_bone(canvas, art, start, angle):
    axis = pg.Vector2(0, art.get_height() - 2).rotate(angle)
    image = pg.transform.rotate(art, -angle)
    center = start + axis * 0.5
    canvas.blit(
        image, image.get_rect(center=(round(center.x), round(center.y)))
    )
    return start + axis


def _skeleton_frame(parts, phase):
    canvas = pg.Surface((90, 112), pg.SRCALPHA)
    hip = pg.Vector2(43, 60 + 1.6 * sin(2 * phase))
    shoulder = hip - pg.Vector2(0, parts["body"].get_height() - 3).rotate(14)
    stride = sin(phase)
    for side in (-1, 1):
        leg_swing = stride * side
        upper_angle = -38 * leg_swing
        knee = _draw_bone(canvas, parts["leg1"], hip, upper_angle)
        ankle = _draw_bone(
            canvas,
            parts["leg2"],
            knee,
            upper_angle + 38 * max(0.0, -leg_swing),
        )
        foot = parts["foot"]
        canvas.blit(
            foot, foot.get_rect(midleft=(round(ankle.x - 3), round(ankle.y)))
        )

    for side in (-1, 1):
        if side == 1:
            _draw_bone(canvas, parts["body"], shoulder, 14)
            head = parts["head"]
            canvas.blit(
                head,
                head.get_rect(
                    midbottom=(round(shoulder.x + 5), round(shoulder.y + 3))
                ),
            )
        arm_angle = 8 + 33 * stride * side
        elbow = _draw_bone(canvas, parts["arm"], shoulder + (0, 3), arm_angle)
        _draw_bone(canvas, parts["hand"], elbow, arm_angle - 59)

    return canvas.subsurface(
        (0, 0, canvas.get_width(), canvas.get_bounding_rect().bottom)
    ).copy()


class ChaseView:
    def __init__(self):
        parts = _skeleton_parts()
        self.frames = [
            _skeleton_frame(parts, frame * tau / FRAME_COUNT)
            for frame in range(FRAME_COUNT)
        ]

    def draw(self, screen, chase, terrain, camera_x, elapsed, camera_y=0):
        for index in reversed(range(chase.size)):
            position = chase.front_x - index * 33
            x = round(position - camera_x)
            if not -45 <= x <= screen.get_width() + 45:
                continue
            frame = (int(elapsed * 26) + index * 4) % FRAME_COUNT
            sprite = self.frames[frame]
            y = round(terrain.height_at(position)) + 2 - camera_y
            screen.blit(sprite, sprite.get_rect(midbottom=(x, y)))
