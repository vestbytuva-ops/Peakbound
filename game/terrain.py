"""Build mountain courses and sample the road under the car."""

from bisect import bisect_right
from collections import OrderedDict
from dataclasses import dataclass, replace
from functools import lru_cache
import math
import random

import pygame as pg

from game import CURRENT_COURSE_VERSION
from game.paths import ASSETS

Color = tuple[int, int, int]
STAGES = ASSETS / "stages"
CHUNK_WIDTH = 640
PLANK_WIDTH = 64
BRIDGE_APPROACH = 160
EDGE_STEPS = 24
VARIED_ROUTE_VERSION = 10
WEATHER_ROUTE_VERSION = 12
DIFFICULTY_ROUTE_VERSION = 13
MOUNTAIN_PASS_VERSION = 14
PROGRESSIVE_ROUTE_VERSION = 16
MOUNTAIN_ROUTE_VERSION = 19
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

# The offset aligns each road texture with the tire contact line.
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
ROUGH_HEIGHT = {"everest": 7, "k2": 9, "kilimanjaro": 4, START_WORLD: 5}


@dataclass(frozen=True)
class WorldSpec:
    id: str
    name: str
    description: str
    difficulty: str
    accent: Color
    seed: int
    spacing: int
    crest: int
    valley: int
    radius: int
    sky: tuple[Color, Color]
    far_rock: Color
    near_rock: Color
    soil: tuple[Color, Color, Color]
    surface: Color


WORLDS = {
    "everest": WorldSpec(
        "everest", "Mount Everest", "Snowy ridges and icy descents.", "Hard",
        (167, 221, 238), 4831, 477, 365, 522, 208,
        ((62, 103, 152), (203, 228, 237)), (128, 166, 190), (88, 124, 150),
        ((78, 97, 120), (95, 117, 139), (66, 83, 105)), (207, 229, 237),
    ),
    "k2": WorldSpec(
        "k2", "K2", "The steepest climbs, with more ice and mud.", "Very hard",
        (252, 180, 143), 7141, 433, 366, 534, 170,
        ((55, 55, 104), (253, 188, 153)), (139, 118, 160), (81, 81, 129),
        ((54, 54, 76), (77, 73, 98), (46, 44, 66)), (189, 202, 229),
    ),
    "kilimanjaro": WorldSpec(
        "kilimanjaro", "Kilimanjaro", "Long climbs across a golden plain.",
        "Medium",
        (239, 195, 119), 5189, 573, 381, 507, 260,
        ((92, 166, 179), (250, 218, 159)), (155, 153, 138), (120, 123, 98),
        ((108, 71, 47), (135, 90, 53), (94, 61, 45)), (190, 157, 83),
    ),
    START_WORLD: WorldSpec(
        START_WORLD, "Mountain Road", "Wide valleys and a high mountain pass.",
        "Easy",
        (165, 207, 124), 3041, 520, 380, 515, 230,
        ((116, 176, 208), (222, 236, 206)), (145, 174, 158), (103, 140, 104),
        ((95, 72, 49), (125, 94, 58), (75, 59, 42)), (145, 174, 72),
    ),
}


@dataclass(frozen=True)
class RouteLayout:
    width: int
    height_scale: float
    easy_sections: tuple[str, ...]
    challenge_sections: tuple[str, ...]


# Alternate easy sections with challenges.
ROUTE_LAYOUTS = {
    START_WORLD: RouteLayout(2280, 0.78, ("woods", "clearing", "woods", "clearing"),
                             ("bridge", "rolls", "stones", "climb")),
    "kilimanjaro": RouteLayout(2680, 0.94, ("clearing", "rolls", "clearing", "woods"),
                               ("climb", "stones", "ridge", "bridge")),
    "everest": RouteLayout(2380, 1.0, ("ice", "clearing", "ice", "rolls"),
                           ("ridge", "bridge", "climb", "stones")),
    "k2": RouteLayout(2240, 1.08, ("mud", "ice", "stones", "clearing"),
                      ("drop", "ridge", "bridge", "drop")),
}

# Each point pairs a fraction of the section with a height offset in pixels.
SECTION_PROFILES = {
    "clearing": ((0.18, 0), (0.78, 0), (0.91, 7)),
    "woods": ((0.18, -8), (0.36, -31), (0.55, -8), (0.77, -14), (0.90, -3)),
    "rolls": ((0.18, -8), (0.36, -63), (0.51, -4), (0.68, -52), (0.85, 14)),
    "climb": ((0.14, 11), (0.56, -143), (0.76, -138), (0.94, -12)),
    "bridge": ((0.23, -22), (0.38, -33), (0.62, -33), (0.89, 8)),
    "stones": ((0.19, -12), (0.43, -42), (0.64, 9), (0.80, -23)),
    "ice": ((0.21, -29), (0.38, 9), (0.74, 9), (0.90, -7)),
    "mud": ((0.18, -23), (0.35, 13), (0.74, 13), (0.85, 0)),
    "ridge": ((0.13, 14), (0.47, -155), (0.62, -147), (0.90, -8)),
    "drop": ((0.16, -7), (0.50, -192), (0.62, -158), (0.82, 27), (0.93, 19)),
}

# Surface patches start and end at fractions of the section length.
ROUTE_WEATHER = {
    START_WORLD: {
        "woods": ("mud", 0.23, 0.50),
        "rolls": ("ice", 0.35, 0.61),
    },
    "kilimanjaro": {
        "clearing": ("mud", 0.39, 0.66),
        "climb": ("mud", 0.24, 0.48),
        "ridge": ("ice", 0.62, 0.90),
    },
    "everest": {
        "ice": ("ice", 0.19, 0.55),
        "clearing": ("mud", 0.40, 0.67),
        "climb": ("mud", 0.25, 0.52),
    },
    "k2": {
        "mud": ("mud", 0.23, 0.61),
        "stones": ("mud", 0.32, 0.65),
        "ice": ("ice", 0.18, 0.56),
        "ridge": ("ice", 0.57, 0.90),
    },
}

# Keep the easy stretches and make the challenges between them harder.
DIFFICULTY_LAYOUTS = {
    START_WORLD: replace(ROUTE_LAYOUTS[START_WORLD], height_scale=0.88,
                         challenge_sections=("bridge", "foothills", "stones", "climb")),
    "kilimanjaro": replace(ROUTE_LAYOUTS["kilimanjaro"], height_scale=1.04,
                           challenge_sections=("terrace", "stones", "ridge", "bridge")),
    "everest": replace(ROUTE_LAYOUTS["everest"], height_scale=1.08,
                       challenge_sections=("snow_ridge", "bridge", "ridge", "stones")),
    "k2": replace(ROUTE_LAYOUTS["k2"], height_scale=1.15,
                  challenge_sections=("jump", "ridge", "bridge", "drop")),
}
# The optional third value sets crest curvature in inverse pixels.
DIFFICULTY_PROFILES = SECTION_PROFILES | {
    "foothills": ((0.16, 20), (0.35, -80), (0.48, 4), (0.70, -104), (0.87, 5)),
    "terrace": ((0.13, 22), (0.53, -245), (0.72, -238), (0.96, 5)),
    "ice": ((0.15, -42), (0.32, -88), (0.54, 22), (0.76, 22), (0.90, 4)),
    "snow_ridge": ((0.16, 10), (0.43, -172), (0.59, -166), (0.81, 28), (0.94, 8)),
    "mud": ((0.12, 10), (0.28, -41), (0.57, -116), (0.75, -105), (0.93, 14)),
    "drop": ((0.14, 9), (0.48, -190), (0.61, -193), (0.75, 49), (0.88, -13), (0.96, 5)),
    "jump": ((0.13, 7), (0.39, -88), (0.55, -230, 1 / 94), (0.725, 55),
             (0.88, -45), (0.95, 1)),
}

# Wide crests give the player time to level the car before descending.
# Both ends of a bridge sit on the same plateau.
HIGH_PASS_PROFILES = {
    "bridge": ((0.03, 0), (0.39, -800), (0.61, -800), (0.98, 0)),
    "climb": ((0.04, 8), (0.56, -960), (0.65, -964), (0.98, 0)),
    "terrace": ((0.04, 12), (0.56, -837), (0.70, -830), (0.96, 5)),
    "ridge": ((0.04, 5), (0.48, -815), (0.58, -804), (0.98, 0)),
    "snow_ridge": ((0.04, 10), (0.50, -860), (0.61, -848), (0.96, 8)),
    "jump": ((0.04, 7), (0.54, -855, 1 / 140), (0.85, 25), (0.94, -15)),
    "drop": ((0.03, 0), (0.53, -875), (0.61, -867), (0.96, 8)),
}
PASS_PROFILES = DIFFICULTY_PROFILES | HIGH_PASS_PROFILES

MOUNTAIN_PROFILES = PASS_PROFILES | {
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

# Each mountain has its own mix of recovery sections and challenges.
MOUNTAIN_SECTIONS = {
    START_WORLD: (("woods", "valley", "speed", "rolls", "mud_valley", "stones", "broken_rhythm"),
                  ("foothills", "double_jump", "terrace", "long_climb", "jump", "climb", "staircase")),
    "kilimanjaro": (("valley", "rolls", "mud_valley", "speed", "rock_garden", "mud", "stones"),
                    ("climb", "staircase", "long_climb", "terrace", "double_jump", "ridge", "peak")),
    "everest": (("rolls", "ice", "frozen_descent", "valley", "stones", "speed", "broken_rhythm"),
                ("snow_ridge", "ridge", "double_jump", "peak", "jump", "climb", "drop")),
    "k2": (("stones", "ice", "mud_valley", "rock_garden", "frozen_descent", "rolls", "broken_rhythm"),
           ("ridge", "drop", "staircase", "double_jump", "climb", "peak", "jump")),
}


@dataclass(frozen=True)
class MountainStage:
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
    metres = max(0, x - START_X) / PIXELS_PER_METRE
    return next(s for s in reversed(MOUNTAIN_STAGES) if metres >= s.start_metres)


# Match ice and mud placement to the new hill profiles.
DIFFICULTY_WEATHER = {
    START_WORLD: ROUTE_WEATHER[START_WORLD] | {"foothills": ("ice", 0.37, 0.48)},
    "kilimanjaro": ROUTE_WEATHER["kilimanjaro"] | {"terrace": ("mud", 0.25, 0.44)},
    "everest": ROUTE_WEATHER["everest"] | {
        "ice": ("ice", 0.34, 0.68), "snow_ridge": ("ice", 0.61, 0.82),
    },
    "k2": ROUTE_WEATHER["k2"] | {"ice": ("ice", 0.34, 0.68), "mud": ("mud", 0.19, 0.55)},
}


@dataclass(frozen=True)
class RoutePhase:
    """Define the settings that apply from a given section onward."""

    first_section: int
    sections: dict[str, tuple[tuple[str, ...], tuple[str, ...]]]
    profiles: dict[str, tuple[tuple[float, ...], ...]]
    pass_scale: float
    bump_strength: float
    weather_fraction: float


# Each pair lists the easy section types first, then the challenges.
ROUTE_PHASES = (
    RoutePhase(
        first_section=0,
        sections={
            START_WORLD: (("woods", "clearing"), ("rolls", "stones")),
            "kilimanjaro": (("clearing", "rolls"), ("rolls", "climb")),
            "everest": (("rolls", "ice"), ("ridge", "stones")),
            "k2": (("mud", "ice"), ("ridge", "drop")),
        },
        profiles=SECTION_PROFILES,
        pass_scale=1.0, bump_strength=0.0, weather_fraction=0.10,
    ),
    RoutePhase(
        first_section=4,
        sections={
            START_WORLD: (("woods", "rolls", "stones"),
                          ("foothills", "climb", "terrace")),
            "kilimanjaro": (
                ("rolls", "woods", "mud"), ("terrace", "ridge", "climb")
            ),
            "everest": (("ice", "rolls", "stones"),
                        ("ridge", "snow_ridge", "climb")),
            "k2": (("ice", "mud", "stones"), ("terrace", "ridge", "jump")),
        },
        profiles=PASS_PROFILES,
        pass_scale=0.62, bump_strength=0.34, weather_fraction=0.24,
    ),
    RoutePhase(
        first_section=10,
        sections={
            START_WORLD: (("woods", "rolls", "stones"),
                          ("climb", "foothills", "terrace", "ridge")),
            "kilimanjaro": (
                ("rolls", "mud", "stones"),
                ("terrace", "ridge", "climb", "jump"),
            ),
            "everest": (("ice", "rolls", "stones"),
                        ("snow_ridge", "ridge", "jump", "drop")),
            "k2": (("mud", "ice", "stones", "rolls"),
                   ("jump", "drop", "snow_ridge", "climb")),
        },
        profiles=PASS_PROFILES,
        pass_scale=0.90, bump_strength=0.62, weather_fraction=0.36,
    ),
)


# Older replays use the road profiles from their original courses.
MOUNTAIN_ROAD_PROFILE = (
    (0, 505, 0), (360, 505, 0), (795, 396, 1 / 205), (1245, 513, -1 / 295),
    (1750, 366, 1 / 180), (2240, 531, -1 / 300), (2675, 406, 1 / 177),
    (3115, 493, -1 / 330), (3640, 350, 1 / 167), (4170, 512, -1 / 245),
    (4705, 397, 1 / 190), (5220, 505, 0), (6020, 505, 0),
)
MOUNTAIN_ROAD_X = tuple(point[0] for point in MOUNTAIN_ROAD_PROFILE)
CHALLENGE_ROAD_PROFILE = (
    (0, 505, 0), (360, 505, 0), (795, 396, 1 / 205), (1245, 513, -1 / 295),
    (1740, 335, 1 / 200), (2240, 531, -1 / 300), (2675, 377, 1 / 185),
    (3230, 542, -1 / 320), (3600, 264, 1 / 194), (4070, 526, -1 / 260),
    (4530, 338, 1 / 190), (5210, 523, -1 / 285), (5650, 334, 1 / 195), (6020, 505, 0),
)
CHALLENGE_ROAD_X = tuple(point[0] for point in CHALLENGE_ROAD_PROFILE)
CHALLENGE_HEIGHT = {
    START_WORLD: (0.67, 1.24, 3700),
    "kilimanjaro": (0.80, 1.07, 4600),
    "everest": (0.87, 1.10, 4200),
    "k2": (0.93, 1.20, 3500),
}
PROGRESSION_ROAD_PROFILE = (
    (0, 505, 0), (360, 505, 0), (850, 412, 1 / 230), (1250, 510, -1 / 300),
    (1750, 385, 1 / 227), (2240, 524, -1 / 310), (2690, 406, 1 / 218),
    (3180, 524, -1 / 319), (3710, 351, 1 / 220), (4190, 515, -1 / 270),
    (4780, 367, 1 / 210), (5260, 526, -1 / 290), (5690, 418, 1 / 207), (6020, 505, 0),
)
PROGRESSION_ROAD_X = tuple(point[0] for point in PROGRESSION_ROAD_PROFILE)
# An early jump lets the player practice balancing the car.
STARTER_ROAD_PROFILE = (
    *PROGRESSION_ROAD_PROFILE[:2],
    (925, 393, 1 / 120), (1380, 535, -1 / 300),
    *PROGRESSION_ROAD_PROFILE[4:],
)
STARTER_ROAD_X = tuple(point[0] for point in STARTER_ROAD_PROFILE)
PROGRESSION_HEIGHT = {
    START_WORLD: (0.64, 0.70, 5500),
    "kilimanjaro": (1.00, 1.05, 4500),
    "everest": (0.87, 1.01, 4200),
    "k2": (0.94, 1.11, 3900),
}


WEATHER_SECTIONS = {
    "everest": {
        1: ("ice", -90, 145), 4: ("mud", -70, 170),
        5: ("ice", -75, 165), 7: ("mud", -60, 155),
    },
    "k2": {
        0: ("mud", -106, 206), 1: ("ice", -85, 192), 3: ("ice", -43, 197),
        4: ("mud", -92, 192), 5: ("ice", -94, 206), 6: ("mud", -80, 196),
    },
}


def _curve(start, end):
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
    start, width, y, a2, a3, a4, a5 = curve
    t = (x - start) / width
    y += t * t * (a2 + t * (a3 + t * (a4 + t * a5)))
    slope = t * (2 * a2 + t * (3 * a3 + t * (4 * a4 + t * 5 * a5))) / width
    return y, slope


MOUNTAIN_ROAD_CURVES = _road_curves(MOUNTAIN_ROAD_PROFILE)
CHALLENGE_ROAD_CURVES = _road_curves(CHALLENGE_ROAD_PROFILE)
PROGRESSION_ROAD_CURVES = _road_curves(PROGRESSION_ROAD_PROFILE)
STARTER_ROAD_CURVES = _road_curves(STARTER_ROAD_PROFILE)
# A longer first jump gives the player time to level the car or flip.
JUMP_ROAD_CURVES = _road_curves((
    *STARTER_ROAD_PROFILE[:2], (925, 285, 1 / 85), (1380, 545, -1 / 330),
    *STARTER_ROAD_PROFILE[4:],
))


def _start_x(world_id):
    return MOUNTAIN_ROAD_X[-1] if world_id == START_WORLD else 350


@lru_cache(maxsize=512)
def _profile_point(world_id, index):
    world = WORLDS[world_id]
    start_x = _start_x(world_id)
    if index == 0:
        return start_x, 505, 0

    # Seed each point separately so generation order cannot change the road.
    rng = random.Random(world.seed + 1009 * index)
    x = start_x + index * world.spacing + rng.randint(-34, 34)
    if index % 2:
        return x, world.crest + rng.randint(-12, 14), 1 / (world.radius + rng.randint(-16, 16))
    return x, world.valley + rng.randint(-15, 14), -1 / (world.radius + rng.randint(25, 95))


@lru_cache(maxsize=512)
def _generated_curve(world_id, index):
    return _curve(_profile_point(world_id, index), _profile_point(world_id, index + 1))


def _curve_at(world_id, x, course_version):
    if world_id == START_WORLD and x < MOUNTAIN_ROAD_X[-1]:
        if course_version >= 7:
            curves = (JUMP_ROAD_CURVES if course_version >= 8
                      else STARTER_ROAD_CURVES)
            return curves[bisect_right(STARTER_ROAD_X, x) - 1]
        if course_version >= 5:
            return PROGRESSION_ROAD_CURVES[bisect_right(PROGRESSION_ROAD_X, x) - 1]
        if course_version >= 4:
            return CHALLENGE_ROAD_CURVES[bisect_right(CHALLENGE_ROAD_X, x) - 1]
        return MOUNTAIN_ROAD_CURVES[bisect_right(MOUNTAIN_ROAD_X, x) - 1]
    start = _start_x(world_id)
    if x < start:
        return None
    index = int((x - start) // WORLDS[world_id].spacing)
    if x < _profile_point(world_id, index)[0]:
        index -= 1
    elif x >= _profile_point(world_id, index + 1)[0]:
        index += 1
    return _generated_curve(world_id, index)


def _progress(x):
    distance = max(0, x - 360)
    return distance / (distance + 7200)


@dataclass(frozen=True)
class RoadSection:
    kind: str
    start: int
    width: int
    points: tuple[int, ...]
    curves: tuple
    bump_strength: float


def _route_start(world_id):
    return FIRST_JUMP_END if world_id == START_WORLD else START_STRAIGHT


def _section_index(world_id, x):
    return int((x - _route_start(world_id)) // ROUTE_LAYOUTS[world_id].width)


def _boundary_height(seed, index):
    if index == 0:
        return ROAD_LEVEL
    rng = random.Random(seed + 563 * index)
    return ROAD_LEVEL + rng.randint(-15, 15)


def _route_phase(index):
    return next(phase for phase in reversed(ROUTE_PHASES)
                if index >= phase.first_section)


def _section_order(choices, group, seed, challenge):
    order = list(choices)
    if group:
        # Each group has its own seed and can be generated on demand.
        random.Random(seed + 7177 * group + challenge).shuffle(order)
    return order


def _section_kind(choices, slot, seed, challenge, avoid_repeat=False):
    group, position = divmod(slot, len(choices))
    order = _section_order(choices, group, seed, challenge)
    if avoid_repeat and group and position < 2:
        # Swapping only the first two leaves every group's last choice stable.
        previous = _section_order(choices, group - 1, seed, challenge)
        if order[0] == previous[-1]:
            order[0], order[1] = order[1], order[0]
    return order[position]


@lru_cache(maxsize=128)
def _varied_section(world_id, index, course_version):
    """Build one section from the world seed, index, and course version."""
    world, layout = WORLDS[world_id], ROUTE_LAYOUTS[world_id]
    profiles = SECTION_PROFILES
    if course_version >= DIFFICULTY_ROUTE_VERSION:
        layout = DIFFICULTY_LAYOUTS[world_id]
        profiles = DIFFICULTY_PROFILES
    if course_version >= MOUNTAIN_PASS_VERSION:
        profiles = PASS_PROFILES
    slot, challenge = divmod(index, 2)
    choices = layout.challenge_sections if challenge else layout.easy_sections
    group, position = divmod(slot, len(choices))
    order = _section_order(choices, group, world.seed, challenge)
    kind = order[position]
    start = _route_start(world_id) + layout.width * index
    pass_scale = 1.0
    bump_strength = 0.70 if kind == "stones" else 0.0
    # Older replays need the original section order and heights.
    if course_version >= MOUNTAIN_ROUTE_VERSION:
        profiles = MOUNTAIN_PROFILES
        if kind != "bridge":
            # One bridge per challenge group. Skip its slot without skipping a hill.
            if challenge:
                slot -= group + int(position > order.index("bridge"))
            choices = MOUNTAIN_SECTIONS[world_id][challenge]
            kind = _section_kind(choices, slot, world.seed, challenge, avoid_repeat=True)
        stage = mountain_stage(start)
        pass_scale = stage.climb_scale if challenge else 1.0
        bumpy = kind in ("woods", "rolls", "stones", "rock_garden", "broken_rhythm")
        bump_strength = stage.bump_strength if bumpy else 0.0
    elif course_version >= PROGRESSIVE_ROUTE_VERSION:
        phase = _route_phase(index)
        profiles = phase.profiles
        # Keep bridges in their original slots.
        if kind != "bridge":
            choices = phase.sections[world_id][challenge]
            phase_slot = (index - phase.first_section) // 2
            kind = _section_kind(choices, phase_slot, world.seed, challenge)
        bumpy = kind in ("woods", "rolls", "stones")
        bump_strength = phase.bump_strength if bumpy else 0.0
        if kind in HIGH_PASS_PROFILES:
            pass_scale = phase.pass_scale
    # Adjacent sections meet at the same height with zero slope.
    left = _boundary_height(world.seed, index)
    right = _boundary_height(world.seed, index + 1)
    rng = random.Random(world.seed + 1907 * index)
    scale = layout.height_scale * (
        rng.uniform(0.90, 1.03) + 0.15 * _progress(start)
    )
    scale *= pass_scale
    points = [(start, left, 0)]
    for fraction, offset, *crest in profiles[kind]:
        fraction += rng.uniform(-0.012, 0.012)
        x = start + round(layout.width * fraction)
        height_offset = offset * scale
        if course_version >= MOUNTAIN_PASS_VERSION and kind == "bridge":
            # Short approaches limit how high the bridge ends can be.
            height_offset = max(height_offset, -0.36 * layout.width)
        y = left + (right - left) * fraction + height_offset
        points.append((x, y, crest[0] if crest else 0))
    points.append((start + layout.width, right, 0))
    return RoadSection(kind, start, layout.width,
                       tuple(point[0] for point in points),
                       _road_curves(points), bump_strength)


def _section_surface(world, x, course_version):
    index = _section_index(world.id, x)
    if index < 0:
        if world.id == START_WORLD:
            return _natural_surface(world, x, VARIED_ROUTE_VERSION - 1)
        return ROAD_LEVEL, 0.0, 0.0
    section = _varied_section(world.id, index, course_version)
    y, slope = _sample_curve(section.curves[bisect_right(section.points, x) - 1], x)
    distance = x - FIRST_JUMP_END
    if world.id == START_WORLD and 0 <= distance < INTRO_BLEND:
        # Blend the first landing into the start of the woods.
        old_y, old_slope, old_rough = _natural_surface(world, x, VARIED_ROUTE_VERSION - 1)
        t = distance / INTRO_BLEND
        weight = t ** 3 * (10 + t * (6 * t - 15))
        change = 30 * t ** 2 * (1 - t) ** 2 / INTRO_BLEND
        return (old_y + (y - old_y) * weight,
                old_slope + (slope - old_slope) * weight + (y - old_y) * change,
                old_rough * (1 - weight))
    if section.bump_strength:
        # Fade bumps in and out in both the height and the slope.
        t = (x - section.start) / section.width
        rough = math.sin(math.pi * t) ** 2
        rough_slope = math.pi / section.width * math.sin(math.tau * t)
        amplitude = ROUGH_HEIGHT[world.id] * section.bump_strength
        return (y + amplitude * rough * math.sin(x / 23),
                slope + amplitude * (rough_slope * math.sin(x / 23)
                                     + rough * math.cos(x / 23) / 23),
                rough)
    return y, slope, 0.0


def _natural_surface(world, x, course_version):
    """Return the road height, slope, and surface roughness."""
    if course_version >= VARIED_ROUTE_VERSION:
        return _section_surface(world, x, course_version)
    if x <= 0:
        return 505, 0.0, 0.0
    curve = _curve_at(world.id, x, course_version)
    if curve is None:
        return 505, 0.0, 0.0
    y, slope = _sample_curve(curve, x)
    if course_version == 1:
        return y, slope, 0.0

    # Ridges grow taller with distance, then gradually level off.
    distance = max(0, x - 360)
    if course_version >= 5:
        base_height, extra_height, ramp_length = PROGRESSION_HEIGHT[world.id]
    elif course_version == 4:
        base_height, extra_height, ramp_length = CHALLENGE_HEIGHT[world.id]
    else:
        base_height, extra_height, ramp_length = 0.58, 0.90, 7200
    progress = distance / (distance + ramp_length)
    growth = ramp_length / (distance + ramp_length) ** 2 if distance else 0
    height_scale = base_height + extra_height * progress
    slope = height_scale * slope + (y - 505) * extra_height * growth
    y = 505 + (y - 505) * height_scale

    # The wheels and the renderer use the same rounded bumps on rocky roads.
    phase = x / 205 + world.seed % 31
    patch = (1 + math.sin(phase)) / 2
    rough = progress * patch
    rough_slope = growth * patch + progress * math.cos(phase) / 410
    amplitude = ROUGH_HEIGHT[world.id]
    bumps = amplitude * (0.65 * math.sin(x / 22) + 0.35 * math.sin(x / 41))
    bumps_slope = amplitude * (0.65 / 22 * math.cos(x / 22) + 0.35 / 41 * math.cos(x / 41))
    return y + rough * bumps, slope + rough_slope * bumps + rough * bumps_slope, rough


@dataclass(frozen=True)
class BridgeSpan:
    start: int
    end: int
    deck_y: float
    depth: int

    def ravine_floor(self, x):
        # The ravine slopes down from both ends of the bridge.
        distance = min(x - self.start, self.end - x)
        t = min(1, distance / (0.28 * (self.end - self.start)))
        return self.deck_y + self.depth * t * (2 - t)


@lru_cache(maxsize=128)
def _bridge_span(world_id, index, surface_version):
    world = WORLDS[world_id]
    if surface_version >= VARIED_ROUTE_VERSION:
        if index < 0:
            return None
        section = _varied_section(world_id, index, surface_version)
        if section.kind != "bridge":
            return None
        center = section.start + section.width // 2
    else:
        center = 2240 if index == -1 else _profile_point(world_id, 2 + 8 * index)[0]
    progress = _progress(center)
    planks = 3 + int(progress * 4)
    half = planks * PLANK_WIDTH // 2
    # Set deck height from both banks. Using the valley floor can make
    # the approach to a long bridge almost vertical on steep courses.
    bank = half + BRIDGE_APPROACH * 0.55
    left_bank = _natural_surface(world, center - bank, surface_version)[0]
    right_bank = _natural_surface(world, center + bank, surface_version)[0]
    return BridgeSpan(center - half, center + half, round((left_bank + right_bank) / 2),
                      round(108 + 112 * progress))


def _nearest_bridge(world, x, course_version):
    if course_version >= VARIED_ROUTE_VERSION:
        return _bridge_span(world.id, _section_index(world.id, x), course_version)
    surface_version = course_version if course_version >= 4 else 2
    if world.id == START_WORLD and x < _start_x(world.id):
        return _bridge_span(world.id, -1, surface_version)
    # A bridge every eighth hill lets us find the nearest one directly.
    spacing = world.spacing
    origin = _start_x(world.id) + 2 * spacing
    index = int((x - origin + 4 * spacing) // (8 * spacing))
    return _bridge_span(world.id, index, surface_version) if index >= 0 else None


@dataclass(frozen=True)
class WeatherSection:
    surface: str
    start: int
    end: int


def _progressive_weather(world_id, index):
    # Keep section boundaries and the steepest climbs clear of ice and mud.
    if index < 2 or index % 2:
        return None
    phase = _route_phase(index)
    slot = (index - max(2, phase.first_section)) // 2
    ice_first = world_id in ("everest", "k2")
    surface = "ice" if ice_first == (slot % 2 == 0) else "mud"
    half_width = phase.weather_fraction / 2
    return surface, 0.61 - half_width, 0.61 + half_width


def _mountain_weather(world_id, index, section):
    if index < 2 or section.kind in ("bridge", "speed"):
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
def _weather_section(world_id, index, course_version):
    if course_version >= VARIED_ROUTE_VERSION:
        if index < 0:
            return None
        section = _varied_section(world_id, index, course_version)
        if course_version >= WEATHER_ROUTE_VERSION:
            if course_version >= MOUNTAIN_ROUTE_VERSION:
                placement = _mountain_weather(world_id, index, section)
            elif course_version >= PROGRESSIVE_ROUTE_VERSION:
                placement = _progressive_weather(world_id, index)
            else:
                patterns = ROUTE_WEATHER
                if course_version >= DIFFICULTY_ROUTE_VERSION:
                    patterns = DIFFICULTY_WEATHER
                placement = patterns[world_id].get(section.kind)
            if placement is None:
                return None
            surface, start, end = placement
            return WeatherSection(
                surface,
                section.start + round(section.width * start),
                section.start + round(section.width * end),
            )
        if section.kind not in WEATHER_ART:
            return None
        center = section.start + section.width // 2
        half = round(section.width * (0.075 if section.kind == "ice" else 0.06))
        return WeatherSection(section.kind, center - half, center + half)
    placement = WEATHER_SECTIONS[world_id].get(index % 8)
    if index <= 0 or placement is None:
        return None
    surface, offset, length = placement
    center = _profile_point(world_id, index)[0]
    start = center + offset
    end = start + length
    span = _nearest_bridge(WORLDS[world_id], center, course_version)
    if span and center < span.start:
        end = min(end, span.start - BRIDGE_APPROACH)
    elif span and center > span.end:
        start = max(start, span.end + BRIDGE_APPROACH)
    elif span:
        return None
    return WeatherSection(surface, start, end) if start < end else None


@lru_cache(maxsize=1024)
def _road_sample(world_id, course_version, x):
    world = WORLDS[world_id]
    if course_version == 1:
        return _natural_surface(world, x, 1)
    span = _nearest_bridge(world, x, course_version)
    if span and span.start <= x <= span.end:
        return span.deck_y, 0.0, 0.0
    y, slope, rough = _natural_surface(world, x, course_version)
    if span:
        distance = max(span.start - x, x - span.end)
        if distance < BRIDGE_APPROACH:
            t = distance / BRIDGE_APPROACH
            # Match the road slope at the approach and level off at the deck.
            weight = t * t * (3 - 2 * t)
            direction = -1 if x < span.start else 1
            change = direction * 6 * t * (1 - t) / BRIDGE_APPROACH
            slope = slope * weight + (y - span.deck_y) * change
            y = span.deck_y + (y - span.deck_y) * weight
            rough *= weight
    return y, slope, rough


def _edge_variants(edge, rock, anchor):
    """Precompute blends of the two surface textures for this course."""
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
    def __init__(self, world_id="everest", course_version=CURRENT_COURSE_VERSION):
        self.world = WORLDS[world_id]
        self.course_version = course_version
        self.texture_y = 100 if course_version >= 4 else 215
        self._chunks = OrderedDict()
        ground, edge, self.edge_y = GROUND_ART[world_id]
        self.ground = pg.image.load(STAGES / ground).convert()
        self.edges = _edge_variants(pg.image.load(STAGES / edge).convert_alpha(),
                                    pg.image.load(STAGES / "terrain-cave-surface.png").convert_alpha(),
                                    self.edge_y)
        self.plank = pg.image.load(STAGES / "BridgeWoodBlock.png").convert_alpha()
        self.weather_art = {}
        if course_version >= WEATHER_ROUTE_VERSION or (
            course_version >= 5 and world_id in WEATHER_SECTIONS
        ):
            self.weather_art = {
                surface: (pg.image.load(STAGES / ground).convert(),
                          pg.image.load(STAGES / edge).convert_alpha(), anchor)
                for surface, (ground, edge, anchor) in WEATHER_ART.items()
            }

    def height_at(self, x):
        return _road_sample(self.world.id, self.course_version, x)[0]

    def slope_at(self, x):
        return _road_sample(self.world.id, self.course_version, x)[1]

    def section_kind_at(self, x):
        index = _section_index(self.world.id, x)
        if index >= 0:
            return _varied_section(self.world.id, index, self.course_version).kind
        if self.world.id == START_WORLD and x >= START_STRAIGHT:
            return "woods"
        return "clearing"

    def _weather_section_at(self, x):
        if not self.weather_art:
            return None
        if self.course_version >= VARIED_ROUTE_VERSION:
            index = _section_index(self.world.id, x)
        else:
            index = round((x - _start_x(self.world.id)) / self.world.spacing)
        section = _weather_section(self.world.id, index, self.course_version)
        return section if section and section.start <= x < section.end else None

    def surface_at(self, x: float) -> str:
        """Return the surface material drawn at the wheel position."""
        section = self._weather_section_at(x)
        return section.surface if section else "normal"

    def bridge_at(self, x):
        if self.course_version == 1:
            return None
        span = _nearest_bridge(self.world, x, self.course_version)
        return span if span and span.start <= x <= span.end else None

    def landmark_x(self, x, margin=65):
        """Move a landmark in a ravine to the nearest bank."""
        if self.course_version == 1:
            return x
        span = _nearest_bridge(self.world, x, self.course_version)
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
                steep_wall = abs(span.ravine_floor(world_x + 1) - span.ravine_floor(world_x - 1)) > 2
                rim = None if steep_wall else EDGE_STEPS
            else:
                y, _, rough = _road_sample(self.world.id, self.course_version, world_x)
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
        tile_y = -((top - self.texture_y) % ground_h)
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
            if self.world.id == START_WORLD and self.course_version >= VARIED_ROUTE_VERSION:
                self._draw_stream(image, span, start, top)
            for plank_x in range(span.start, span.end, PLANK_WIDTH):
                image.blit(self.plank, (plank_x - start, span.deck_y - top - 7))
        return image, top

    def draw(self, screen, camera_x, camera_y=0):
        left = round(camera_x)
        height = screen.get_height()
        if self.course_version >= MOUNTAIN_ROUTE_VERSION:
            # Cache enough ground below the road for the camera to follow valleys.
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
