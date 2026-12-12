"""Control and animate the skeletons in Escape mode."""

from math import hypot, sin, tau
from plistlib import load
from re import findall

import pygame as pg

from game import speeds
from game.paths import ASSETS
from game.progress import UPGRADE_COSTS
from game.terrain import PIXELS_PER_METRE


STARTING_GAP = 350
CATCH_DISTANCE = 42
PURSUIT_VERSION = 20
SPRINT_GAP = 5 * PIXELS_PER_METRE
MAX_PACK_SIZE = 14
FRAME_COUNT = 12


class Chase:
    """Move the lead skeleton along the road and track the rest of the pack."""

    def __init__(self, start_x, vehicle, terrain):
        self.front_x = start_x - STARTING_GAP
        self.size = 3
        self.terrain = terrain
        self.engine_speed = vehicle.drive_speed
        self.max_speed = self.engine_speed * speeds.SKELETON_SPRINT_RATIO
        self.speed = 0.0
        if terrain.course_version < PURSUIT_VERSION:
            top_speed = vehicle.spec.speed_for_engine(len(UPGRADE_COSTS))
            self.max_speed = speeds.SKELETON_MAX_SPEED_RATIO * top_speed
            self.speed = min(speeds.SKELETON_START_SPEED, self.max_speed)

    def gap(self, car_x):
        """Return the distance in pixels the pack must close to catch the car."""
        return max(0.0, car_x - self.front_x - CATCH_DISTANCE)

    def _pursuit_speed(self, elapsed, car_x):
        progress = min(1.0, elapsed / speeds.SKELETON_RAMP_SECONDS)
        ratio = speeds.SKELETON_JOG_RATIO + progress * (
            speeds.SKELETON_RUN_RATIO - speeds.SKELETON_JOG_RATIO
        )
        # The pack builds pace over four seconds and sprints to close a big lead.
        pace = self.engine_speed * ratio * min(1.0, elapsed / 4)
        sprint = max(0, self.gap(car_x) - SPRINT_GAP) * 1.5 * min(1.0, elapsed)
        speed = min(pace + sprint, self.max_speed)

        # Follow the road surface and slow down on climbs and in mud.
        slope = self.terrain.slope_at(self.front_x)
        if self.terrain.surface_at(self.front_x) == "mud":
            speed *= 0.8
        uphill = max(0, -slope)
        return speed / (hypot(1, slope) * (1 + 0.25 * uphill))

    def update(self, dt, elapsed, car_x, distance):
        self.size = min(MAX_PACK_SIZE, 3 + int(elapsed / 8) + int(distance / 95))
        if self.terrain.course_version >= PURSUIT_VERSION:
            self.speed = self._pursuit_speed(elapsed, car_x)
            self.front_x += self.speed * dt
        else:
            # Older recordings advance before each speed increase.
            self.front_x += self.speed * dt
            steps = int(round(elapsed, 8) // speeds.SKELETON_INTERVAL_SECONDS)
            target = speeds.SKELETON_START_SPEED + steps * speeds.SKELETON_SPEED_INCREASE
            self.speed = min(target, self.max_speed)
        return self.gap(car_x) == 0


def _skeleton_parts():
    folder = ASSETS / "chase"
    atlas = pg.image.load(folder / "skeleton.png").convert_alpha()
    with (folder / "skeleton.plist").open("rb") as file:
        frames = load(file)["frames"]
    parts = {}
    for name, data in frames.items():
        x, y, width, height = map(int, findall(r"\d+", data["frame"]))
        if data["rotated"]:
            image = pg.transform.rotate(atlas.subsurface((x, y, height, width)), 90)
        else:
            image = atlas.subsurface((x, y, width, height))
        parts[name.removeprefix("skeleton-").removesuffix(".png")] = pg.transform.smoothscale_by(image, 0.23)
    return parts


def _draw_bone(canvas, art, start, angle):
    axis = pg.Vector2(0, art.get_height() - 2).rotate(angle)
    image = pg.transform.rotate(art, -angle)
    center = start + axis * 0.5
    canvas.blit(image, image.get_rect(center=(round(center.x), round(center.y))))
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
        ankle = _draw_bone(canvas, parts["leg2"], knee, upper_angle + 38 * max(0.0, -leg_swing))
        foot = parts["foot"]
        canvas.blit(foot, foot.get_rect(midleft=(round(ankle.x - 3), round(ankle.y))))

    for side in (-1, 1):
        if side == 1:
            _draw_bone(canvas, parts["body"], shoulder, 14)
            head = parts["head"]
            canvas.blit(head, head.get_rect(midbottom=(round(shoulder.x + 5), round(shoulder.y + 3))))
        arm_angle = 8 + 33 * stride * side
        elbow = _draw_bone(canvas, parts["arm"], shoulder + (0, 3), arm_angle)
        _draw_bone(canvas, parts["hand"], elbow, arm_angle - 59)

    return canvas.subsurface((0, 0, canvas.get_width(), canvas.get_bounding_rect().bottom)).copy()


class ChaseView:
    def __init__(self):
        parts = _skeleton_parts()
        self.frames = [_skeleton_frame(parts, frame * tau / FRAME_COUNT) for frame in range(FRAME_COUNT)]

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
