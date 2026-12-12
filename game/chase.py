"""Control and animate the skeletons in Escape mode."""

from dataclasses import dataclass
from math import cos, hypot, sin, tau
from plistlib import load
from re import findall

import pygame as pg

from game import speeds
from game.paths import ASSETS
from game.progress import UPGRADE_COSTS
from game.terrain import (
    MOUNTAIN_STAGES, PIXELS_PER_METRE, ROADSIDE_VERSION, START_X, mountain_stage,
)


STARTING_GAP = 350
CATCH_DISTANCE = 42
PURSUIT_VERSION = 20
SPRINT_GAP = 5 * PIXELS_PER_METRE
LEGACY_PACK_LIMIT = 14
FRAME_COUNT = 12
PACK_START = 5
PACK_LIMIT = 18
FIRST_SEARCH = START_X + 60 * PIXELS_PER_METRE
LOOK_AHEAD = 950
BEHIND_CAMERA = 550
GUARD_SEPARATION = 400
DROP_LOOKBACK = 300
SLOPE_PENALTY = 220
GUARD_WIDTH = 30
GUARD_HEIGHT = 68
PATROL_RADIUS = 45
PATROL_PERIOD = 3.2
ALERT_DISTANCE = 220
# Metres between search areas and the pace needed to pass before a grab.
GUARD_STAGES = ((180, 0.55), (145, 0.63), (115, 0.66), (90, 0.68), (75, 0.70))


def car_hitbox(car):
    half = round(car.half_wheelbase)
    return pg.Rect(round(car.x) - half, round(car.y) - 30, 2 * half, 30 + car.wheel_radius)


@dataclass
class RoadGuard:
    """Wait or patrol near a landing and give a fast car time to pass."""

    home: int
    patrol: bool
    delay: float
    alert_time: float = 0.0

    def __post_init__(self):
        self.x = self.home
        self.facing_left = True

    @property
    def ready(self):
        return self.alert_time >= self.delay

    def hitbox(self, terrain):
        bottom = round(terrain.height_at(self.x))
        return pg.Rect(round(self.x) - GUARD_WIDTH // 2, bottom - GUARD_HEIGHT,
                       GUARD_WIDTH, GUARD_HEIGHT)

    def update(self, dt, elapsed, car, terrain):
        if self.patrol:
            phase = tau * elapsed / PATROL_PERIOD
            self.x = self.home + PATROL_RADIUS * sin(phase)
            self.facing_left = cos(phase) < 0
        if abs(self.x - car.x) > ALERT_DISTANCE:
            self.alert_time = 0.0
            return False
        self.alert_time += dt
        return self.ready and self.hitbox(terrain).colliderect(car_hitbox(car))


class Chase:
    """Move the lead skeleton along the road and track the rest of the pack."""

    def __init__(self, start_x, vehicle, terrain):
        self.front_x = start_x - STARTING_GAP
        self.large_pack = terrain.course_version >= ROADSIDE_VERSION
        self.size = PACK_START if self.large_pack else 3
        self.guards = []
        self.next_search = FIRST_SEARCH
        self.patrol_next = False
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

    def _landing_score(self, x):
        # Look for a level spot after a descent, away from bridge decks.
        road = self.terrain
        if road.bridge_at(x):
            return -float("inf")
        drop = road.height_at(x) - road.height_at(x - DROP_LOOKBACK)
        return drop - SLOPE_PENALTY * abs(road.slope_at(x))

    def _place_guards(self, car):
        while self.next_search <= car.x + LOOK_AHEAD:
            start = self.next_search
            stage = MOUNTAIN_STAGES.index(mountain_stage(start))
            spacing, pace = GUARD_STAGES[stage]
            self.next_search += spacing * PIXELS_PER_METRE
            candidates = range(start, self.next_search - GUARD_SEPARATION, 40)
            spot = max(candidates, key=self._landing_score)
            crossing = ALERT_DISTANCE + car.half_wheelbase + GUARD_WIDTH / 2
            delay = crossing / (self.engine_speed * pace)
            self.guards.append(RoadGuard(spot, self.patrol_next, delay))
            self.patrol_next = not self.patrol_next

    def _advance_pack(self, dt, elapsed, car, distance):
        growth = int(elapsed / 8) + int(distance / 95)
        if self.large_pack:
            self.size = min(PACK_LIMIT, PACK_START + growth)
        else:
            self.size = min(LEGACY_PACK_LIMIT, 3 + growth)
        # Only version 21 recorded guards on the road ahead of the car.
        if self.terrain.course_version == ROADSIDE_VERSION:
            self._place_guards(car)
        if self.terrain.course_version >= PURSUIT_VERSION:
            self.speed = self._pursuit_speed(elapsed, car.x)
            self.front_x += self.speed * dt
        else:
            # Older recordings advance before each speed increase.
            self.front_x += self.speed * dt
            steps = int(round(elapsed, 8) // speeds.SKELETON_INTERVAL_SECONDS)
            target = speeds.SKELETON_START_SPEED + steps * speeds.SKELETON_SPEED_INCREASE
            self.speed = min(target, self.max_speed)

    def update(self, dt, elapsed, car, distance):
        if self.size:
            self._advance_pack(dt, elapsed, car, distance)
            if self.gap(car.x) == 0:
                return True
        if not self.guards:
            return False
        self.guards = [g for g in self.guards if g.x >= car.x - BEHIND_CAMERA]
        return any(guard.update(dt, elapsed, car, self.terrain) for guard in self.guards)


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
        self.left_frames = [pg.transform.flip(frame, True, False) for frame in self.frames]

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
        for guard in chase.guards:
            x = round(guard.x - camera_x)
            if not -45 <= x <= screen.get_width() + 45:
                continue
            frames = self.left_frames if guard.facing_left else self.frames
            sprite = frames[int(elapsed * 14) % FRAME_COUNT if guard.patrol else 0]
            y = round(terrain.height_at(guard.x)) + 2 - camera_y
            rect = sprite.get_rect(midbottom=(x, y))
            screen.blit(sprite, rect)
            if guard.alert_time:
                color = (247, 126, 109) if guard.ready else (241, 197, 103)
                pg.draw.circle(screen, (26, 29, 35), (x, rect.top - 13), 10)
                pg.draw.line(screen, color, (x, rect.top - 19), (x, rect.top - 13), 3)
                pg.draw.circle(screen, color, (x, rect.top - 9), 2)
