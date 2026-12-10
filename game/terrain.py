"""Terrenget bruker samme veilinje til tegning, plassering og hjulkontakt."""

from itertools import groupby

import pygame as pg

from game import CURRENT_COURSE_VERSION
from game.legacy_terrain import START_WORLD, WORLD_PRICES, WORLDS, LegacyTerrain
from game.road import Road, TerrainConfig


class Terrain(Road):
    course_version = CURRENT_COURSE_VERSION

    def __init__(self, world_id=START_WORLD, config=TerrainConfig(), seed=None):
        self.world = WORLDS[world_id]
        super().__init__(self.world.seed if seed is None else seed, config)
        self.palette = {kind: (soil, grass) for kind, soil, grass in config.colors}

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
        bottom = screen.get_height()
        edges = self.visible_segments(left, left + screen.get_width())
        # Samle nabokanter til ett polygon per parti. Et hull deler polygonet.
        def band(item):
            index, (start, _) = item
            x = start[0]
            # Avstanden hopper ved en manglende kant. Da må et nytt polygon begynne.
            return self.kind_at(x), self.surface_at(x), x - index * self.config.point_spacing

        for (kind, material, _), group in groupby(enumerate(edges), key=band):
            first, *rest = (edge for _, edge in group)
            path = [first[0], first[1], *(end for _, end in rest)]
            line = [(x - left, round(y)) for x, y in path]
            base = [(line[-1][0], bottom), (line[0][0], bottom)]
            soil, grass = self.palette[kind]
            if material == "ice":
                grass = self.config.ice_color
            elif material == "mud":
                grass = self.config.mud_color
            pg.draw.polygon(screen, soil, line + base)
            self._draw_band(screen, line, self.config.topsoil_depth, self.world.soil[0])
            self._draw_band(screen, line, self.config.grass_depth, grass)

    @staticmethod
    def _draw_band(screen, line, depth, color):
        lower = [(x, y + depth) for x, y in reversed(line)]
        pg.draw.polygon(screen, color, line + lower)
