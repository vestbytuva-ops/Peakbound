from pathlib import Path
import random

import pygame as pg


ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "scenery"

# Bakgrunn, fjellkjede, panoramabredde (andel av skjermen) og høyde over horisonten.
MOUNTAINS = {
    "everest": ("seasons-winter-sky.png", "seasons-winter-bg_HD.png", 1.54, 0.19),
    "k2": ("sky-bg-northpole.png", "northpole-bg.png", 0.95, 0.23),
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
        if self.world.id == "fjellveien":
            self._use_fjellveien_scenery(width, height)
        else:
            self._use_mountain_scenery(width, height)

    def _use_mountain_scenery(self, width, height):
        sky_name, ridge_name, width_ratio, top_ratio = MOUNTAINS[self.world.id]
        sky = pg.image.load(ASSET_DIR / sky_name).convert()
        self.sky = pg.transform.smoothscale(sky, (width, height))

        ridge = pg.image.load(ASSET_DIR / ridge_name).convert_alpha()
        tile_w = round(width * width_ratio)
        tile_h = round(tile_w * ridge.get_height() / ridge.get_width())
        tile = pg.transform.smoothscale(ridge, (tile_w, tile_h))
        # Speil annenhver lengde slik at fjellsilhuetten møtes også i bildekantene.
        panorama = pg.Surface((tile_w * 2, tile_h), pg.SRCALPHA)
        panorama.blit(tile, (0, 0))
        panorama.blit(pg.transform.flip(tile, True, False), (tile_w, 0))
        y = round(top_ratio * height)
        self.layers.append((panorama, 0.17, y))
        # Disse arkivbildene har én ensfarget, ugjennomsiktig pikselrad nederst.
        self.valley = (y + tile_h, tile.get_at((0, tile_h - 1)))

        if self.world.id == "k2":
            self.clouds = [(load_sprite("moon-northpole.png", 105), round(width * 0.75), 48, 0.025)]
            self.props = [load_sprite("action-rock.png", 25), load_sprite("action-rock.png", 42),
                          load_sprite("seasons-winter-tree.png", 80)]
        elif self.world.id == "everest":
            self.clouds = [(load_sprite("cloud.png", 42), 205, 94, 0.07),
                           (load_sprite("cloud.png", 27), 925, 68, 0.045)]
            self.props = [load_sprite("seasons-winter-tree.png", 119), load_sprite("action-rock.png", 28),
                          load_sprite("seasons-winter-tree.png", 83)]
        else:
            self.props = [load_sprite("seasons-autumn-tree.png", 115), load_sprite("rock-small.png", 24),
                          load_sprite("seasons-autumn-tree.png", 78)]

    def _use_fjellveien_scenery(self, width, height):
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

    def draw_background(self, screen, camera_x):
        screen.blit(self.sky, (self.sky_left, 0))
        for sprite, x, y, rate in self.clouds:
            offset = (x - camera_x * rate) % self.cloud_span
            screen.blit(sprite, (round(offset - sprite.get_width()), y))
        for image, rate, y in self.layers:
            width = image.get_width()
            offset = round(camera_x * rate) % width
            for x in range(-offset, screen.get_width(), width):
                screen.blit(image, (x, y))
        if self.valley:
            floor_y, color = self.valley
            if floor_y < screen.get_height():
                screen.fill(color, (0, floor_y, screen.get_width(), screen.get_height() - floor_y))

    def draw_props(self, screen, camera_x):
        spacing = self.prop_spacing
        first = int((camera_x - 190) // spacing)
        last = int((camera_x + screen.get_width() + 190) // spacing)
        for index in range(first, last + 1):
            rng = random.Random(self.world.seed + index * 373)
            x = index * spacing + rng.randint(245, 500)
            image = self.props[rng.randrange(len(self.props))]
            if self.terrain.landmark_x(x, margin=image.get_width() // 2) != x:
                continue
            y = round(self.terrain.height_at(x)) + 4
            screen.blit(image, image.get_rect(midbottom=(round(x - camera_x), y)))
