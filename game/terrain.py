"""Terrenget bruker samme veilinje til tegning, plassering og hjulkontakt."""

import pygame as pg

from game import CURRENT_COURSE_VERSION
from game.legacy_terrain import START_WORLD, WORLD_PRICES, WORLDS, LegacyTerrain
from game.road import Road, TerrainConfig, _smoothstep


class Terrain(Road):
    course_version = CURRENT_COURSE_VERSION

    def __init__(self, world_id=START_WORLD, config=TerrainConfig(), seed=None):
        self.world = WORLDS[world_id]
        super().__init__(self.world.seed if seed is None else seed, config)
        self.palette = {kind: (soil, grass) for kind, soil, grass in config.colors}
        self._images = {}

    @classmethod
    def for_course(cls, world_id, version):
        if version < CURRENT_COURSE_VERSION:
            return LegacyTerrain(world_id, version)
        return cls(world_id)

    def update_window(self, camera_x, width):
        super().update_window(camera_x, camera_x + width)

    def surface_at(self, x):
        if self.world.id in ("everest", "k2"):
            return {"descent": "ice", "bumps": "mud"}.get(self.kind_at(x), "normal")
        return "normal"

    def landmark_x(self, x, margin=0):
        """Hold hele gjenstanden på fast grunn, også om en kant treffer hullet."""
        start = x - margin
        end = x + margin
        step = self.config.point_spacing
        while start <= end:
            if self.is_gap(start):
                while self.is_gap(start):
                    start += step
                return start + margin
            if start == end:
                break
            start = min(start + step, end)
        return x

    def draw(self, screen, camera_x):
        left = round(camera_x)
        width = self.config.chunk_width
        first = left // width
        last = (left + screen.get_width() - 1) // width
        visible = {}
        for index in range(first, last + 1):
            key = (index, screen.get_height())
            image = self._images.get(key)
            if image is None:
                image = self._draw_chunk(*key)
            visible[key] = image
            screen.blit(image, (index * width - left, 0))
        self._images = visible

    def _draw_chunk(self, index, bottom):
        width = self.config.chunk_width
        start = index * width
        image = pg.Surface((width, bottom), pg.SRCALPHA)
        for a, b in self.visible_segments(start, start + width):
            x = (a[0] + b[0]) / 2
            section = self._section(x)
            soil, grass = self.palette[section.kind]
            distance = x - section.start
            if 0 <= distance < self.config.blend_width:
                previous = self.kind_at(section.start - self.config.point_spacing)
                old_soil, old_grass = self.palette[previous]
                weight = _smoothstep(distance / self.config.blend_width)
                soil = pg.Color(old_soil).lerp(soil, weight)
                grass = pg.Color(old_grass).lerp(grass, weight)
            material = self.surface_at(x)
            if material == "ice":
                grass = self.config.ice_color
            elif material == "mud":
                grass = self.config.mud_color
            line = [(a[0] - start, round(a[1])), (b[0] - start, round(b[1]))]
            base = [(line[1][0], bottom), (line[0][0], bottom)]
            pg.draw.polygon(image, soil, line + base)
            self._draw_band(image, line, self.config.topsoil_depth, self.world.soil[0])
            self._draw_band(image, line, self.config.grass_depth, grass)
        return image

    @staticmethod
    def _draw_band(screen, line, depth, color):
        lower = [(x, y + depth) for x, y in reversed(line)]
        pg.draw.polygon(screen, color, line + lower)
