from bisect import bisect_right
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
import math
import random

import pygame as pg

from game.road import TerrainConfig
from game.paths import ASSETS

Color = tuple[int, int, int]
STAGES = ASSETS / "stages"
CHUNK_WIDTH = 640
PLANK_WIDTH = 64
BRIDGE_APPROACH = 160
EDGE_STEPS = 24
START_WORLD = "fjellveien"
WORLD_PRICES = {START_WORLD: 0, "kilimanjaro": 100, "everest": 250, "k2": 500}

# Originale teksturer fra spritearkivet. Tallet plasserer kanten ved hjulenes kontaktlinje.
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
        "everest", "Mount Everest", "Høye snørygger, is og gjørme.", "Vanskelig",
        (167, 221, 238), 4831, 477, 365, 522, 208,
        ((62, 103, 152), (203, 228, 237)), (128, 166, 190), (88, 124, 150),
        ((78, 97, 120), (95, 117, 139), (66, 83, 105)), (207, 229, 237),
    ),
    "k2": WorldSpec(
        "k2", "K2", "De bratteste kneikene, med mer is og gjørme.", "Svært vanskelig",
        (252, 180, 143), 7141, 433, 366, 534, 170,
        ((55, 55, 104), (253, 188, 153)), (139, 118, 160), (81, 81, 129),
        ((54, 54, 76), (77, 73, 98), (46, 44, 66)), (189, 202, 229),
    ),
    "kilimanjaro": WorldSpec(
        "kilimanjaro", "Kilimanjaro", "Lengre stigninger over en gyllen slette.", "Middels",
        (239, 195, 119), 5189, 573, 381, 507, 260,
        ((92, 166, 179), (250, 218, 159)), (155, 153, 138), (120, 123, 98),
        ((108, 71, 47), (135, 90, 53), (94, 61, 45)), (190, 157, 83),
    ),
    START_WORLD: WorldSpec(
        START_WORLD, "Fjellveien", "Milde bakker og brede daler.", "Lett",
        (165, 207, 124), 3041, 520, 380, 515, 230,
        ((116, 176, 208), (222, 236, 206)), (145, 174, 158), (103, 140, 104),
        ((95, 72, 49), (125, 94, 58), (75, 59, 42)), (145, 174, 72),
    ),
}

# dette har jeg ikek hard kodet, men gjort sånn at jeg kan bestemme bakkene for 300 meter så generes resten automatisk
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
# Et tidlig hopp lar spilleren øve på å balansere bilen.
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


MOUNTAIN_ROAD_CURVES = _road_curves(MOUNTAIN_ROAD_PROFILE)
CHALLENGE_ROAD_CURVES = _road_curves(CHALLENGE_ROAD_PROFILE)
PROGRESSION_ROAD_CURVES = _road_curves(PROGRESSION_ROAD_PROFILE)
STARTER_ROAD_CURVES = _road_curves(STARTER_ROAD_PROFILE)
# Et lengre svev på første rygg gir tid til å rette opp eller ta en salto.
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

    # Hvert punkt har en egen startverdi for tilfeldige tall. Rekkefølgen påvirker ikke banen.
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


def _natural_surface(world, x, course_version):
    """Returner høyde, stigning og mengde stein i veibanen."""
    if x <= 0:
        return 505, 0.0, 0.0
    curve = _curve_at(world.id, x, course_version)
    if curve is None:
        return 505, 0.0, 0.0
    start, width, y, a2, a3, a4, a5 = curve
    t = (x - start) / width
    y += t * t * (a2 + t * (a3 + t * (a4 + t * a5)))
    slope = t * (2 * a2 + t * (3 * a3 + t * (4 * a4 + t * 5 * a5))) / width
    if course_version == 1:
        return y, slope, 0.0

    # Lengre turer gir høyere rygger. Tilveksten flater ut på lange distanser.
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

    # Steinpartiene har avrundede kuler. Samme profil brukes av hjul og tegning.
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
        # Fjellveggene går ned fra hvert brofeste og åpner et synlig juv.
        distance = min(x - self.start, self.end - x)
        t = min(1, distance / (0.28 * (self.end - self.start)))
        return self.deck_y + self.depth * t * (2 - t)


@lru_cache(maxsize=128)
def _bridge_span(world_id, index, surface_version):
    world = WORLDS[world_id]
    center = 2240 if index == -1 else _profile_point(world_id, 2 + 8 * index)[0]
    progress = _progress(center)
    planks = 3 + int(progress * 4)
    half = planks * PLANK_WIDTH // 2
    # Legg dekket mellom breddene. Å velge høyden fra dalbunnen ville gitt
    # en nesten loddrett utforkant på lange broer sent i de bratteste banene.
    bank = half + BRIDGE_APPROACH * 0.55
    left_bank = _natural_surface(world, center - bank, surface_version)[0]
    right_bank = _natural_surface(world, center + bank, surface_version)[0]
    return BridgeSpan(center - half, center + half, round((left_bank + right_bank) / 2),
                      round(108 + 112 * progress))


def _nearest_bridge(world, x, course_version):
    surface_version = course_version if course_version >= 4 else 2
    if world.id == START_WORLD and x < _start_x(world.id):
        return _bridge_span(world.id, -1, surface_version)
    # Hver åttende kneik får en bro. Direkte oppslag holder også langt ute i banen.
    spacing = world.spacing
    origin = _start_x(world.id) + 2 * spacing
    index = int((x - origin + 4 * spacing) // (8 * spacing))
    return _bridge_span(world.id, index, surface_version) if index >= 0 else None


@dataclass(frozen=True)
class WeatherSection:
    surface: str
    start: int
    end: int


@lru_cache(maxsize=256)
def _weather_section(world_id, index, course_version):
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
            # Null stigning ved brua og uendret stigning der tilkjøringen begynner.
            weight = t * t * (3 - 2 * t)
            direction = -1 if x < span.start else 1
            change = direction * 6 * t * (1 - t) / BRIDGE_APPROACH
            slope = slope * weight + (y - span.deck_y) * change
            y = span.deck_y + (y - span.deck_y) * weight
            rough *= weight
    return y, slope, rough


def _edge_variants(edge, rock, anchor):
    """Bland de to originale overflatene i faste trinn en gang per bane."""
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


class LegacyTerrain:
    """Gjenskaper banene til opptak fra versjon 1–8."""

    config = TerrainConfig()

    def __init__(self, world_id, course_version):
        self.world = WORLDS[world_id]
        self.course_version = course_version
        self.top = 100 if course_version >= 4 else 215
        self._chunks = OrderedDict()
        ground, edge, self.edge_y = GROUND_ART[world_id]
        self.ground = pg.image.load(STAGES / ground).convert()
        self.edges = _edge_variants(pg.image.load(STAGES / edge).convert_alpha(),
                                    pg.image.load(STAGES / "terrain-cave-surface.png").convert_alpha(),
                                    self.edge_y)
        self.plank = pg.image.load(STAGES / "BridgeWoodBlock.png").convert_alpha()
        self.weather_art = {}
        if course_version >= 5 and world_id in WEATHER_SECTIONS:
            self.weather_art = {
                surface: (pg.image.load(STAGES / ground).convert(),
                          pg.image.load(STAGES / edge).convert_alpha(), anchor)
                for surface, (ground, edge, anchor) in WEATHER_ART.items()
            }

    def height_at(self, x):
        return _road_sample(self.world.id, self.course_version, x)[0]

    def slope_at(self, x):
        return _road_sample(self.world.id, self.course_version, x)[1]

    def _weather_section_at(self, x):
        if not self.weather_art:
            return None
        index = round((x - _start_x(self.world.id)) / self.world.spacing)
        section = _weather_section(self.world.id, index, self.course_version)
        return section if section and section.start <= x < section.end else None

    def surface_at(self, x: float) -> str:
        """Gi hjulene materialet som tegnes ved denne posisjonen."""
        section = self._weather_section_at(x)
        return section.surface if section else "normal"

    def bridge_at(self, x):
        if self.course_version == 1:
            return None
        span = _nearest_bridge(self.world, x, self.course_version)
        return span if span and span.start <= x <= span.end else None

    def landmark_x(self, x, margin=65):
        """Flytt et veimerke til nærmeste bredd hvis det ellers havner i juvet."""
        if self.course_version == 1:
            return x
        span = _nearest_bridge(self.world, x, self.course_version)
        if span and span.start - margin <= x <= span.end + margin:
            if x <= (span.start + span.end) / 2:
                return span.start - margin - 1
            return span.end + margin + 1
        return x

    def _build_chunk(self, index, height):
        start = index * CHUNK_WIDTH
        image = pg.Surface((CHUNK_WIDTH, height), pg.SRCALPHA)
        ground_w, ground_h = self.ground.get_size()
        for x in range(-(start % ground_w), CHUNK_WIDTH, ground_w):
            for y in range(0, height, ground_h):
                image.blit(self.ground, (x, y))

        spans = set()
        outline = []
        rims = []
        for x in range(CHUNK_WIDTH):
            world_x = start + x
            span = self.bridge_at(world_x)
            if span:
                spans.add(span)
                y = span.ravine_floor(world_x)
                # På bratte juvvegger vises snittflaten, uten en strukket veistripe.
                steep_wall = abs(span.ravine_floor(world_x + 1) - span.ravine_floor(world_x - 1)) > 2
                rim = None if steep_wall else EDGE_STEPS
            else:
                y, _, rough = _road_sample(self.world.id, self.course_version, world_x)
                rim = round(EDGE_STEPS * max(0.0, min(1.0, (rough - 0.15) * 1.5)))
            outline.append((x, round(y - self.top)))
            rims.append(rim)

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
            for plank_x in range(span.start, span.end, PLANK_WIDTH):
                image.blit(self.plank, (plank_x - start, span.deck_y - self.top - 7))
        return image

    def draw(self, screen, camera_x):
        left = round(camera_x)
        height = max(1, screen.get_height() - self.top)
        first = left // CHUNK_WIDTH
        last = (left + screen.get_width() - 1) // CHUNK_WIDTH
        for index in range(first, last + 1):
            key = (index, height)
            if key not in self._chunks:
                self._chunks[key] = self._build_chunk(index, height)
                if len(self._chunks) > 10:
                    self._chunks.popitem(last=False)
            self._chunks.move_to_end(key)
            screen.blit(self._chunks[key], (index * CHUNK_WIDTH - left, self.top))

    def update_window(self, camera_x, width):
        """Gamle baner bygger teksturchunks når de tegnes."""
