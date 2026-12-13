"""Build the road and use its shape for both driving and drawing."""

from __future__ import annotations

import math
import random
from bisect import bisect_right
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache

import pygame as pg

from game.paths import ASSETS

STAGES = ASSETS / "stages"
CHUNK_WIDTH = 640
PLANK_WIDTH = 64
BRIDGE_APPROACH = 160
CHALLENGES_PER_BRIDGE = 4
EDGE_STEPS = 24
START_X = 150
PIXELS_PER_METRE = 20
START_WORLD = "mountain_road"
WORLD_PRICES = {START_WORLD: 0, "kilimanjaro": 100, "everest": 250, "k2": 500}
ROAD_LEVEL = 505
START_STRAIGHT = 360
FIRST_JUMP_END = 1380
INTRO_BLEND = 320
STREAM_COLOR = (55, 105, 123)
STREAM_EDGE = (132, 182, 184)

# The last number lines up the road image with the tires.
GROUND_ART = {
    "everest": ("terrain-wintersports-ground.png", "terrain-wintersports-surface.png", 11),
    "k2": ("terrain-cliffs-ground.jpg", "arctic-surface.png", 11),
    "kilimanjaro": ("terrain-seasons-summer.png", "terrain-seasons-spring-surface.png", 4),
    START_WORLD: ("terrain-ground.png", "terrain-surface.png", 11),
}
WEATHER_ART = {
    "ice": ("terrain-seasons-ice.png", "seasons-ice-surface.png", 6),
    "mud": ("terrain-mud.jpg", "terrain-mud-surface.png", 3),
}


@dataclass(frozen=True)
class WorldSpec:
    """Set the seed, hill size and bridge pattern for one mountain."""

    id: str
    name: str
    seed: int
    width: int
    height_scale: float
    bridge_slot: int
    rough_height: int


WORLDS = {
    "everest": WorldSpec("everest", "Mount Everest", 4831, 2380, 1.08, 1, 7),
    "k2": WorldSpec("k2", "K2", 7141, 2240, 1.15, 2, 9),
    "kilimanjaro": WorldSpec("kilimanjaro", "Kilimanjaro", 5189, 2680, 1.04, 3, 4),
    START_WORLD: WorldSpec(START_WORLD, "Mountain Road", 3041, 2280, 0.88, 0, 5),
}

# Each point sets how far along the section it is,
# the height in pixels and how sharply the hill bends.
MOUNTAIN_PROFILES = {
    "woods": ((0.18, -8), (0.36, -31), (0.55, -8), (0.77, -14), (0.90, -3)),
    "rolls": ((0.18, -8), (0.36, -63), (0.51, -4), (0.68, -52), (0.85, 14)),
    "stones": ((0.19, -12), (0.43, -42), (0.64, 9), (0.80, -23)),
    "foothills": ((0.16, 20), (0.35, -80), (0.48, 4), (0.70, -104), (0.87, 5)),
    "ice": ((0.15, -42), (0.32, -88), (0.54, 22), (0.76, 22), (0.90, 4)),
    "mud": ((0.12, 10), (0.28, -41), (0.57, -116), (0.75, -105), (0.93, 14)),
    "bridge": ((0.03, 0), (0.39, -800), (0.61, -800), (0.98, 0)),
    "climb": ((0.04, 8), (0.56, -960), (0.65, -964), (0.98, 0)),
    "terrace": ((0.04, 12), (0.56, -837), (0.70, -830), (0.96, 5)),
    "ridge": ((0.04, 5), (0.48, -815), (0.58, -804), (0.98, 0)),
    "snow_ridge": ((0.04, 10), (0.50, -860), (0.61, -848), (0.96, 8)),
    "jump": ((0.04, 7), (0.54, -855, 1 / 140), (0.85, 25), (0.94, -15)),
    "drop": ((0.03, 0), (0.53, -875), (0.61, -867), (0.96, 8)),
    "valley": ((0.22, -60), (0.52, 78), (0.80, -55)),
    "speed": ((0.12, -82), (0.42, 18), (0.80, 18), (0.94, -12)),
    "mud_valley": ((0.19, -76), (0.42, 43), (0.63, 48), (0.86, -93)),
    "rock_garden": ((0.16, -34), (0.32, 7), (0.43, -43), (0.56, -2),
                    (0.67, -70), (0.84, 8)),
    "broken_rhythm": ((0.10, 12), (0.23, -67), (0.35, 16), (0.63, -88),
                      (0.72, -35), (0.83, -63), (0.93, 7)),
    "frozen_descent": ((0.29, -210), (0.41, -208), (0.76, 50), (0.89, 33)),
    "long_climb": ((0.04, 6), (0.65, -940), (0.73, -920), (0.98, 0)),
    "staircase": ((0.04, 0), (0.24, -293), (0.32, -302), (0.55, -646),
                  (0.65, -639), (0.96, 0)),
    "peak": ((0.04, 6), (0.48, -905, 1 / 240), (0.90, 16), (0.96, -4)),
    "double_jump": ((0.04, 0), (0.24, -230, 1 / 135), (0.42, 12),
                    (0.68, -335, 1 / 145), (0.93, 0)),
}

# Each mountain has a list of easier and harder sections.
MOUNTAIN_SECTIONS = {
    START_WORLD: (
        ("woods", "valley", "speed", "rolls", "mud_valley", "stones", "broken_rhythm"),
        ("foothills", "double_jump", "terrace", "long_climb", "jump", "climb", "staircase"),
    ),
    "kilimanjaro": (
        ("valley", "rolls", "mud_valley", "speed", "rock_garden", "mud", "stones"),
        ("climb", "staircase", "long_climb", "terrace", "double_jump", "ridge", "peak"),
    ),
    "everest": (
        ("rolls", "ice", "frozen_descent", "valley", "stones", "speed", "broken_rhythm"),
        ("snow_ridge", "ridge", "double_jump", "peak", "jump", "climb", "drop"),
    ),
    "k2": (
        ("stones", "ice", "mud_valley", "rock_garden", "frozen_descent", "rolls", "broken_rhythm"),
        ("ridge", "drop", "staircase", "double_jump", "climb", "peak", "jump"),
    ),
}


@dataclass(frozen=True)
class MountainStage:
    """Set hill size, bumps and the length of mud or ice patches."""

    start_metres: int
    climb_scale: float
    bump_strength: float
    coverage: float


MOUNTAIN_STAGES = (
    MountainStage(0, 0.24, 0.08, 0.09),
    MountainStage(500, 0.58, 0.32, 0.17),
    MountainStage(1200, 0.77, 0.48, 0.24),
    MountainStage(2500, 0.86, 0.62, 0.31),
    MountainStage(4000, 0.91, 0.76, 0.39),
)


def mountain_stage(x: float) -> MountainStage:
    """Choose the difficulty from the distance along the road."""
    metres = max(0, x - START_X) / PIXELS_PER_METRE
    return next(s for s in reversed(MOUNTAIN_STAGES) if metres >= s.start_metres)


def _curve(start, end):
    """Join two points smoothly so the road is flat at both ends."""
    # Set the height and bend at both ends. Both slopes are zero.
    x1, y1, curvature1 = start
    x2, y2, curvature2 = end
    width = x2 - x1
    change = y2 - y1
    q1 = curvature1 * width ** 2
    q2 = curvature2 * width ** 2

    return (
        x1, width, y1, q1 / 2,
        10 * change - 1.5 * q1 + 0.5 * q2,
        -15 * change + 1.5 * q1 - q2,
        6 * change - 0.5 * q1 + 0.5 * q2,
    )


def _road_curves(points):
    return tuple(_curve(a, b) for a, b in zip(points, points[1:]))


def _sample_curve(curve, x):
    # Get the height and slope from the same curve.
    start, width, y, a2, a3, a4, a5 = curve
    t = (x - start) / width
    y += t * t * (a2 + t * (a3 + t * (a4 + t * a5)))
    slope = t * (2 * a2 + t * (3 * a3 + t * (4 * a4 + t * 5 * a5))) / width
    return y, slope


# Mountain Road always starts with the same jump.
JUMP_POINTS = (
    (0, ROAD_LEVEL, 0), (START_STRAIGHT, ROAD_LEVEL, 0), (925, 285, 1 / 85),
    (FIRST_JUMP_END, 545, -1 / 330), (1750, 385, 1 / 227),
)
JUMP_X = tuple(point[0] for point in JUMP_POINTS)
JUMP_CURVES = _road_curves(JUMP_POINTS)


def _jump_surface(x: float) -> tuple[float, float, float]:
    if x <= 0:
        return ROAD_LEVEL, 0.0, 0.0
    y, slope = _sample_curve(JUMP_CURVES[bisect_right(JUMP_X, x) - 1], x)
    world = WORLDS[START_WORLD]
    distance = max(0, x - START_STRAIGHT)
    ramp_length = 5500
    progress = distance / (distance + ramp_length)
    growth = ramp_length / (distance + ramp_length) ** 2 if distance else 0
    height_scale = 0.64 + 0.70 * progress
    slope = height_scale * slope + (y - ROAD_LEVEL) * 0.70 * growth
    y = ROAD_LEVEL + (y - ROAD_LEVEL) * height_scale

    # Draw the same bumps the wheels roll over.
    phase = x / 205 + world.seed % 31
    patch = (1 + math.sin(phase)) / 2
    rough = progress * patch
    rough_slope = growth * patch + progress * math.cos(phase) / 410
    amplitude = world.rough_height
    bumps = amplitude * (0.65 * math.sin(x / 22) + 0.35 * math.sin(x / 41))
    bumps_slope = amplitude * (0.65 / 22 * math.cos(x / 22) + 0.35 / 41 * math.cos(x / 41))
    return y + rough * bumps, slope + rough_slope * bumps + rough * bumps_slope, rough


def _progress(x: float) -> float:
    distance = max(0, x - START_STRAIGHT)
    return distance / (distance + 7200)


@dataclass(frozen=True)
class RoadSection:
    """Store the shape and position of one part of the road."""

    kind: str
    start: int
    width: int
    points: tuple[int, ...]
    curves: tuple
    bump_strength: float


def _route_start(world_id: str) -> int:
    return FIRST_JUMP_END if world_id == START_WORLD else START_STRAIGHT


def _section_index(world_id: str, x: float) -> int:
    return int((x - _route_start(world_id)) // WORLDS[world_id].width)


def _boundary_height(seed: int, index: int) -> int:
    if index == 0:
        return ROAD_LEVEL
    rng = random.Random(seed + 563 * index)
    return ROAD_LEVEL + rng.randint(-15, 15)


def _section_order(choices, group, seed, challenge):
    order = list(choices)
    if group:
        # A separate seed lets us build the groups in any order.
        random.Random(seed + 7177 * group + challenge).shuffle(order)
    return order


def _section_kind(world: WorldSpec, index: int) -> str:
    """Alternate easier roads with hills and occasional bridges."""
    # Even sections give the driver a break between challenges.
    slot, challenge = divmod(index, 2)
    if challenge:
        group, position = divmod(slot, CHALLENGES_PER_BRIDGE)
        order = _section_order(range(CHALLENGES_PER_BRIDGE), group, world.seed, challenge)
        bridge = order.index(world.bridge_slot)
        if position == bridge:
            return "bridge"
        # Skip the bridge when counting hills.
        slot -= group + int(position > bridge)

    choices = MOUNTAIN_SECTIONS[world.id][challenge]
    group, position = divmod(slot, len(choices))
    order = _section_order(choices, group, world.seed, challenge)
    if group and position < 2:
        # Check that the next group starts with a new hill.
        previous = _section_order(choices, group - 1, world.seed, challenge)
        if order[0] == previous[-1]:
            order[0], order[1] = order[1], order[0]
    return order[position]


@lru_cache(maxsize=128)
def _varied_section(world_id: str, index: int) -> RoadSection:
    """Build one section from the mountain seed and section number."""
    world = WORLDS[world_id]
    kind = _section_kind(world, index)
    start = _route_start(world_id) + world.width * index
    stage = mountain_stage(start)
    bumpy = kind in ("woods", "rolls", "stones", "rock_garden", "broken_rhythm")
    # Both sections meet at the same height on flat ground.
    left = _boundary_height(world.seed, index)
    right = _boundary_height(world.seed, index + 1)
    rng = random.Random(world.seed + 1907 * index)
    scale = world.height_scale * (rng.uniform(0.90, 1.03) + 0.15 * _progress(start))
    if index % 2:
        scale *= stage.climb_scale
    points = [(start, left, 0)]
    for fraction, offset, *crest in MOUNTAIN_PROFILES[kind]:
        fraction += rng.uniform(-0.012, 0.012)
        x = start + round(world.width * fraction)
        height_offset = offset * scale
        if kind == "bridge":
            # Leave enough space to drive up to the bridge.
            height_offset = max(height_offset, -0.36 * world.width)
        y = left + (right - left) * fraction + height_offset
        points.append((x, y, crest[0] if crest else 0))
    points.append((start + world.width, right, 0))
    return RoadSection(kind, start, world.width, tuple(point[0] for point in points),
                       _road_curves(points), stage.bump_strength if bumpy else 0.0)


def _section_surface(world: WorldSpec, x: float) -> tuple[float, float, float]:
    """Find the height, slope and size of the bumps at this point."""
    index = _section_index(world.id, x)
    if index < 0:
        return _jump_surface(x) if world.id == START_WORLD else (ROAD_LEVEL, 0.0, 0.0)
    section = _varied_section(world.id, index)
    y, slope = _sample_curve(section.curves[bisect_right(section.points, x) - 1], x)
    distance = x - FIRST_JUMP_END
    if world.id == START_WORLD and 0 <= distance < INTRO_BLEND:
        # Blend the first landing into the start of the woods.
        jump_y, jump_slope, jump_rough = _jump_surface(x)
        t = distance / INTRO_BLEND
        weight = t ** 3 * (10 + t * (6 * t - 15))
        change = 30 * t ** 2 * (1 - t) ** 2 / INTRO_BLEND
        return (jump_y + (y - jump_y) * weight,
                jump_slope + (slope - jump_slope) * weight + (y - jump_y) * change,
                jump_rough * (1 - weight))
    if section.bump_strength:
        # Make bumps smaller at each end for a smooth join.
        t = (x - section.start) / section.width
        rough = math.sin(math.pi * t) ** 2
        rough_slope = math.pi / section.width * math.sin(math.tau * t)
        amplitude = world.rough_height * section.bump_strength
        return (y + amplitude * rough * math.sin(x / 23),
                slope + amplitude * (rough_slope * math.sin(x / 23)
                                     + rough * math.cos(x / 23) / 23),
                rough)
    return y, slope, 0.0


@dataclass(frozen=True)
class BridgeSpan:
    """Describe where the bridge starts and ends above the valley."""

    start: int
    end: int
    deck_y: int
    depth: int

    def ravine_floor(self, x: float) -> float:
        """Find the ground below the bridge at this point."""
        distance = min(x - self.start, self.end - x)
        t = min(1, distance / (0.28 * (self.end - self.start)))
        return self.deck_y + self.depth * t * (2 - t)


@lru_cache(maxsize=128)
def _bridge_span(world_id: str, index: int) -> BridgeSpan | None:
    if index < 0:
        return None
    world = WORLDS[world_id]
    section = _varied_section(world_id, index)
    if section.kind != "bridge":
        return None
    center = section.start + section.width // 2
    progress = _progress(center)
    planks = 3 + int(progress * 4)
    half = planks * PLANK_WIDTH // 2
    # Use both banks to set the bridge height.
    # This keeps the ramp from getting too steep.
    bank = half + BRIDGE_APPROACH * 0.55
    left_bank = _section_surface(world, center - bank)[0]
    right_bank = _section_surface(world, center + bank)[0]
    return BridgeSpan(center - half, center + half, round((left_bank + right_bank) / 2),
                      round(108 + 112 * progress))


def _nearest_bridge(world: WorldSpec, x: float) -> BridgeSpan | None:
    return _bridge_span(world.id, _section_index(world.id, x))


@dataclass(frozen=True)
class WeatherSection:
    """Mark where a patch of ice or mud starts and ends."""

    surface: str
    start: int
    end: int


def _mountain_weather(world_id, index, section):
    if section.kind in ("bridge", "speed"):
        return None
    rng = random.Random(WORLDS[world_id].seed + 3911 * index)
    length = mountain_stage(section.start).coverage * rng.uniform(0.74, 1.10)
    if section.kind == "frozen_descent":
        return "ice", 0.39, 0.39 + length
    if section.kind == "mud_valley":
        return "mud", 0.53 - length / 2, 0.53 + length / 2
    surface = "ice" if world_id in ("everest", "k2") else "mud"
    if index % 2:
        # Keep climbs clear. Short patches on the way down test braking.
        if section.kind not in ("ridge", "drop", "snow_ridge", "terrace", "climb"):
            return None
        return surface, 0.72, 0.72 + length / 2
    if world_id == "k2" and section.kind in ("stones", "rock_garden"):
        surface = "mud"
    start = rng.uniform(0.12, 0.90 - length)
    return surface, start, start + length


@lru_cache(maxsize=256)
def _weather_section(world_id: str, index: int) -> WeatherSection | None:
    if index < 2:
        return None
    section = _varied_section(world_id, index)
    placement = _mountain_weather(world_id, index, section)
    if placement is None:
        return None
    surface, start, end = placement
    return WeatherSection(surface, section.start + round(section.width * start),
                          section.start + round(section.width * end))


@lru_cache(maxsize=1024)
def _road_sample(world_id: str, x: float) -> tuple[float, float, float]:
    world = WORLDS[world_id]
    span = _nearest_bridge(world, x)
    if span and span.start <= x <= span.end:
        return span.deck_y, 0.0, 0.0
    y, slope, rough = _section_surface(world, x)
    if span:
        distance = max(span.start - x, x - span.end)
        if distance < BRIDGE_APPROACH:
            t = distance / BRIDGE_APPROACH
            # Ease the slope into the flat bridge.
            weight = t * t * (3 - 2 * t)
            direction = -1 if x < span.start else 1
            change = direction * 6 * t * (1 - t) / BRIDGE_APPROACH
            slope = slope * weight + (y - span.deck_y) * change
            y = span.deck_y + (y - span.deck_y) * weight
            rough *= weight
    return y, slope, rough


def _edge_variants(edge, rock, anchor):
    """Mix the road and rock images once for this mountain."""
    width = max(edge.get_width(), rock.get_width())
    height = max(edge.get_height(), anchor - 3 + rock.get_height())
    variants = []
    for step in range(EDGE_STEPS + 1):
        layer = pg.Surface((width, height), pg.SRCALPHA)
        for sprite, y, opacity in ((edge, 0, 1 - step / EDGE_STEPS),
                                   (rock, anchor - 3, step / EDGE_STEPS)):
            if opacity:
                sprite.set_alpha(round(255 * opacity))
                for x in range(0, width, sprite.get_width()):
                    layer.blit(sprite, (x, y))
        variants.append(layer)
    return variants


class Terrain:
    """Use the same road shape for the wheels and the picture."""

    def __init__(self, world_id: str = START_WORLD) -> None:
        """Load this mountain's road and bridge images."""
        self.world = WORLDS[world_id]
        self._chunks = OrderedDict()
        ground, edge, self.edge_y = GROUND_ART[world_id]
        self.ground = pg.image.load(STAGES / ground).convert()
        surface = pg.image.load(STAGES / edge).convert_alpha()
        rock = pg.image.load(STAGES / "terrain-cave-surface.png").convert_alpha()
        self.edges = _edge_variants(surface, rock, self.edge_y)
        self.plank = pg.image.load(STAGES / "BridgeWoodBlock.png").convert_alpha()
        self.weather_art = {
            surface: (pg.image.load(STAGES / ground).convert(),
                      pg.image.load(STAGES / edge).convert_alpha(), anchor)
            for surface, (ground, edge, anchor) in WEATHER_ART.items()
        }

    def height_at(self, x: float) -> float:
        """Return the road's height in pixels, starting at the top."""
        return _road_sample(self.world.id, x)[0]

    def slope_at(self, x: float) -> float:
        """Return the slope, which is negative when driving uphill."""
        return _road_sample(self.world.id, x)[1]

    def section_kind_at(self, x: float) -> str:
        """Identify the type of road here, including the start area."""
        index = _section_index(self.world.id, x)
        if index >= 0:
            return _varied_section(self.world.id, index).kind
        if self.world.id == START_WORLD and x >= START_STRAIGHT:
            return "woods"
        return "clearing"

    def _weather_section_at(self, x: float) -> WeatherSection | None:
        index = _section_index(self.world.id, x)
        section = _weather_section(self.world.id, index)
        return section if section and section.start <= x < section.end else None

    def surface_at(self, x: float) -> str:
        """Find out whether the wheel is on ice, mud or normal road."""
        section = self._weather_section_at(x)
        return section.surface if section else "normal"

    def bridge_at(self, x: float) -> BridgeSpan | None:
        """Return the bridge under this point, if there is one."""
        span = _nearest_bridge(self.world, x)
        return span if span and span.start <= x <= span.end else None

    def landmark_x(self, x: int, margin: int = 65) -> int:
        """Keep landmarks clear of bridges and their edges."""
        span = _nearest_bridge(self.world, x)
        if span and span.start - margin <= x <= span.end + margin:
            if x <= (span.start + span.end) / 2:
                return span.start - margin - 1
            return span.end + margin + 1
        return x

    def _draw_stream(self, image, span, start, top):
        water_y = round(span.deck_y + span.depth * 0.42) - top
        left = max(0, span.start - start)
        right = min(CHUNK_WIDTH, span.end - start)
        bed = []
        for x in range(left, right):
            y = round(span.ravine_floor(x + start)) - top
            if y >= water_y:
                bed.append((x, y))
        if bed:
            surface = (bed[0][0], water_y), (bed[-1][0], water_y)
            pg.draw.polygon(image, STREAM_COLOR, [*surface, *reversed(bed)])
            pg.draw.line(image, STREAM_EDGE, *surface, width=2)

    def _build_chunk(self, index, bottom):
        start = index * CHUNK_WIDTH
        spans = set()
        outline = []
        rims = []
        for x in range(CHUNK_WIDTH):
            world_x = start + x
            span = self.bridge_at(world_x)
            if span:
                spans.add(span)
                y = span.ravine_floor(world_x)
                # Show rock on steep walls to avoid stretching the road.
                rise = span.ravine_floor(world_x + 1) - span.ravine_floor(world_x - 1)
                rim = None if abs(rise) > 2 else EDGE_STEPS
            else:
                y, _, rough = _road_sample(self.world.id, world_x)
                rim = round(EDGE_STEPS * max(0.0, min(1.0, (rough - 0.15) * 1.5)))
            outline.append((x, round(y)))
            rims.append(rim)

        # Size the image to include the highest peak in this chunk.
        highest = min(y for _, y in outline)
        if spans:
            highest = min(highest, min(span.deck_y for span in spans))
        top = highest - max(self.edge_y, 7)
        outline = [(x, y - top) for x, y in outline]
        height = max(1, bottom - top)
        image = pg.Surface((CHUNK_WIDTH, height), pg.SRCALPHA)
        ground_w, ground_h = self.ground.get_size()
        tile_y = -((top - 100) % ground_h)
        for x in range(-(start % ground_w), CHUNK_WIDTH, ground_w):
            for y in range(tile_y, height, ground_h):
                image.blit(self.ground, (x, y))

        pg.draw.polygon(image, (0, 0, 0, 0), [(0, 0), (CHUNK_WIDTH - 1, 0)] + outline[::-1])
        for (x, y), rim in zip(outline, rims):
            if rim is None:
                continue
            world_x = start + x
            edge, anchor = self.edges[rim], self.edge_y
            section = self._weather_section_at(world_x)
            if section:
                depth = min(30, world_x - section.start + 1, section.end - world_x)
                lower_rim = anchor + depth
                if lower_rim < edge.get_height():
                    image.blit(edge, (x, y + depth), (
                        world_x % edge.get_width(), lower_rim, 1, edge.get_height() - lower_rim,
                    ))
                ground, edge, anchor = self.weather_art[section.surface]
                image.blit(ground, (x, y), (world_x % ground.get_width(), 0, 1, depth))
            column = (world_x % edge.get_width(), 0, 1, edge.get_height())
            image.blit(edge, (x, y - anchor), column)
        for span in spans:
            if self.world.id == START_WORLD:
                self._draw_stream(image, span, start, top)
            for plank_x in range(span.start, span.end, PLANK_WIDTH):
                image.blit(self.plank, (plank_x - start, span.deck_y - top - 7))
        return image, top

    def draw(self, screen: pg.Surface, camera_x: float, camera_y: int = 0) -> None:
        """Draw the visible road and reuse sections drawn earlier."""
        left = round(camera_x)
        height = screen.get_height()
        # Keep enough ground in view when the camera moves down.
        height += height // 4
        first = left // CHUNK_WIDTH
        last = (left + screen.get_width() - 1) // CHUNK_WIDTH
        for index in range(first, last + 1):
            key = (index, height)
            if key not in self._chunks:
                self._chunks[key] = self._build_chunk(index, height)
                if len(self._chunks) > 10:
                    self._chunks.popitem(last=False)
            self._chunks.move_to_end(key)
            image, top = self._chunks[key]
            screen.blit(image, (index * CHUNK_WIDTH - left, top - camera_y))
