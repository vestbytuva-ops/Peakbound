import random

import pygame as pg

from game.paths import ASSETS
from game.terrain import (MOUNTAIN_ROUTE_VERSION, MOUNTAIN_STAGES, PIXELS_PER_METRE,
                          START_WORLD, VARIED_ROUTE_VERSION)


ASSET_DIR = ASSETS / "scenery"
PROP_GRID = 188
PROP_DENSITY = {
    "woods": 0.93, "clearing": 0.16, "stones": 0.65, "ice": 0.22,
    "valley": 0.78, "mud_valley": 0.78, "rock_garden": 0.78,
    "speed": 0.13, "peak": 0.13, "frozen_descent": 0.13,
}
RIDGE_LIGHT = {
    START_WORLD: (255, 224, 191), "kilimanjaro": (255, 194, 147),
    "everest": (183, 215, 255), "k2": (145, 163, 214),
}

# Sky image, mountain image, width in screens, and height above the horizon.
MOUNTAINS = {
    "everest": ("seasons-winter-sky.png", "seasons-winter-bg_HD.png", 1.54, 0.19),
    "kilimanjaro": ("sky-bg-construction.png", "seasons-autumn-bg_HD.png", 1.80, 0.21),
}


def load_sprite(name, height):
    image = pg.image.load(ASSET_DIR / name).convert_alpha()
    art = image.subsurface(image.get_bounding_rect())
    width = round(height * art.get_width() / art.get_height())
    return pg.transform.smoothscale(art, (width, height))


def _fir(height):
    trunk = load_sprite("tree-part1.png", round(height * 0.52))
    crown = load_sprite("tree-part2.png", round(height * 0.63))
    tree = pg.Surface((max(trunk.get_width(), crown.get_width()), height), pg.SRCALPHA)
    tree.blit(trunk, trunk.get_rect(midbottom=tree.get_rect().midbottom))
    tree.blit(crown, crown.get_rect(midtop=tree.get_rect().midtop))
    return tree


def _panorama(name, width, rate, y, shade=None):
    source = pg.image.load(ASSET_DIR / name).convert_alpha()
    height = round(width * source.get_height() / source.get_width())
    tile = pg.transform.smoothscale(source, (width, height))
    if shade:
        tile.fill((*shade, 255), special_flags=pg.BLEND_RGBA_MULT)
    # Mirror alternate tiles to join the mountain silhouettes at the edges.
    panorama = pg.Surface((width * 2, height), pg.SRCALPHA)
    panorama.blit(tile, (0, 0))
    panorama.blit(pg.transform.flip(tile, True, False), (width, 0))
    return (panorama, rate, y), (y + height, tile.get_at((0, height - 1)))


class Scenery:
    def __init__(self, width, height, terrain):
        self.terrain = terrain
        self.world = terrain.world
        self.cloud_span = width + 300
        self.clouds = []
        self.layers = []
        self.sky_left = 0
        self.valley = None
        self.prop_spacing = 640
        if self.world.id == START_WORLD:
            self._use_mountain_road_scenery(width, height)
        elif self.world.id == "k2":
            self._use_k2_scenery(width, height)
        else:
            self._use_mountain_scenery(width, height)

    def _use_mountain_scenery(self, width, height):
        sky_name, ridge_name, width_ratio, top_ratio = MOUNTAINS[self.world.id]
        sky = pg.image.load(ASSET_DIR / sky_name).convert()
        self.sky = pg.transform.smoothscale(sky, (width, height))

        layer, self.valley = _panorama(ridge_name, round(width * width_ratio), 0.17,
                                       round(top_ratio * height))
        self.layers.append(layer)

        if self.world.id == "everest":
            self.clouds = [(load_sprite("cloud.png", 42), 205, 94, 0.07),
                           (load_sprite("cloud.png", 27), 925, 68, 0.045)]
            self.props = [load_sprite("seasons-winter-tree.png", 119), load_sprite("action-rock.png", 28),
                          load_sprite("seasons-winter-tree.png", 83)]
        else:
            self.props = [load_sprite("seasons-autumn-tree.png", 115), load_sprite("rock-small.png", 24),
                          load_sprite("seasons-autumn-tree.png", 78)]

    def _use_k2_scenery(self, width, height):
        sky = pg.image.load(ASSET_DIR / "sky-bg-northpole.png").convert()
        self.sky = pg.transform.smoothscale(sky, (width, height))
        random_sky = random.Random(self.world.seed)
        for size, count, opacity in ((5, 35, 160), (9, 14, 188), (16, 5, 236)):
            star = load_sprite("ragnarok-star.png", size)
            star.set_alpha(opacity)
            for _ in range(count):
                x = random_sky.randrange(width)
                y = random_sky.randrange(round(height * 0.34))
                self.sky.blit(star, star.get_rect(center=(x, y)))
        moon = load_sprite("moon-northpole.png", round(height * 0.13))
        self.clouds = [(moon, round(width * 0.89), round(height * 0.058), 0.018)]

        ridge, _ = _panorama("seasons-winter-bg_HD.png", round(width * 2.06), 0.082,
                             round(height * 0.105), (143, 156, 194))
        foothills, self.valley = _panorama("northpole-bg.png", round(width * 1.02), 0.215,
                                          round(height * 0.44), (106, 130, 165))
        self.layers.extend((ridge, foothills))
        self.prop_spacing = 520
        self.props = [load_sprite("action-rock.png", 34), load_sprite("action-rock.png", 49),
                      load_sprite("seasons-winter-tree.png", 70), load_sprite("seasons-winter-tree.png", 94)]

    def _use_mountain_road_scenery(self, width, height):
        sky = pg.image.load(ASSET_DIR / "super-countryside-day-sky.png").convert()
        sky_height = max(round(height * 1.22), width * sky.get_height() // sky.get_width())
        sky_width = round(sky_height * sky.get_width() / sky.get_height())
        self.sky = pg.transform.smoothscale(sky, (sky_width, sky_height))
        self.sky_left = (width - sky_width) // 2
        cloud = load_sprite("sky-cloud.png", 44)
        cloud.set_alpha(205)
        self.clouds = [(cloud, x, y, 0.07) for x, y in ((230, 55), (710, 110), (1185, 59), (1490, 142))]
        for name, rate, y, scale, opacity in (
            ("super-countryside-day-parallax2.png", 0.15, 0.18, 0.86, 229),
            ("super-countryside-day-parallax.png", 0.29, 0.19, 1.0, 203),
        ):
            image = pg.image.load(ASSET_DIR / name).convert_alpha()
            layer_width = round(width * scale)
            layer_height = round(layer_width * image.get_height() / image.get_width())
            image = pg.transform.smoothscale(image, (layer_width, layer_height))
            image.set_alpha(opacity)
            self.layers.append((image, rate, round(y * height)))
        self.prop_spacing = 580
        self.props = [_fir(106), _fir(74), load_sprite("rock-small.png", 23),
                      load_sprite("action-bush.png", 28)]

    def draw_background(self, screen, camera_x, camera_y=0):
        screen.blit(self.sky, (self.sky_left, 0))
        for sprite, x, y, rate in self.clouds:
            offset = (x - camera_x * rate) % self.cloud_span
            screen.blit(sprite, (round(offset - sprite.get_width()),
                                 y - round(camera_y * rate)))
        for image, rate, y in self.layers:
            width = image.get_width()
            offset = round(camera_x * rate) % width
            for x in range(-offset, screen.get_width(), width):
                screen.blit(image, (x, y - round(camera_y * rate)))
        if self.valley:
            floor_y, color = self.valley
            floor_y -= round(camera_y * self.layers[-1][1])
            if floor_y < screen.get_height():
                screen.fill(color, (0, floor_y, screen.get_width(), screen.get_height() - floor_y))
        if self.terrain.course_version >= MOUNTAIN_ROUTE_VERSION and camera_x > 0:
            # Fade the distant scenery only, keeping the road and pickups clear.
            progress = min(1, camera_x / (MOUNTAIN_STAGES[-1].start_metres * PIXELS_PER_METRE))
            tint = tuple(round(255 + (c - 255) * progress) for c in RIDGE_LIGHT[self.world.id])
            screen.fill(tint, special_flags=pg.BLEND_RGB_MULT)

    def _route_prop(self, x, rng):
        kind = self.terrain.section_kind_at(x)
        if rng.random() >= PROP_DENSITY.get(kind, 0.37):
            return None
        if self.terrain.course_version >= MOUNTAIN_ROUTE_VERSION:
            # Thin the tree line on high passes and group rocks on rough ground.
            rocky = kind in ("rock_garden", "stones", "staircase", "broken_rhythm")
            if rocky or self.terrain.height_at(x) < 0:
                if self.world.id == "k2":
                    return rng.choice(self.props[:2])
                return self.props[2 if self.world.id == START_WORLD else 1]
            if kind == "valley" and self.world.id == START_WORLD:
                return rng.choice((self.props[1], self.props[3]))
        if self.world.id == START_WORLD:
            use_tree = kind == "woods" and rng.random() < 0.82
            return rng.choice(self.props[:2] if use_tree else self.props[2:])
        return rng.choice(self.props)

    def draw_props(self, screen, camera_x, camera_y=0):
        varied = self.terrain.course_version >= VARIED_ROUTE_VERSION
        spacing = PROP_GRID if varied else self.prop_spacing
        first = int((camera_x - 190) // spacing)
        last = int((camera_x + screen.get_width() + 190) // spacing)
        for index in range(first, last + 1):
            rng = random.Random(self.world.seed + index * 373)
            if varied:
                x = index * spacing + rng.randint(30, spacing - 30)
                image = self._route_prop(x, rng)
            else:
                x = index * spacing + rng.randint(245, 500)
                image = self.props[rng.randrange(len(self.props))]
            if image is None or self.terrain.landmark_x(x, margin=image.get_width() // 2) != x:
                continue
            y = round(self.terrain.height_at(x)) + 4 - camera_y
            screen.blit(image, image.get_rect(midbottom=(round(x - camera_x), y)))
