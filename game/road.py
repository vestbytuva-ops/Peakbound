"""En uendelig veilinje. Avstander og høyder er i piksler, fart i px/s."""

from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
import math
import random


@dataclass(frozen=True)
class TerrainConfig:
    pixels_per_metre: int = 20
    point_spacing: int = 20
    chunk_width: int = 640
    block_width: int = 6000
    lookahead_chunks: int = 2
    cache_chunks: int = 8
    block_cache: int = 6
    base_y: int = 505
    fall_y: int = 820
    blend_width: int = 160
    difficulty_distance: int = 24000
    max_slope: float = 0.60
    length_variation: float = 0.23
    height_variation: float = 0.12
    easy_height: float = 0.66
    second_wave: float = 0.27
    roughness_share: float = 0.25
    opening_flat: int = 480
    ramp_lip: float = 0.47
    ramp_fall: float = 0.67
    gravity: float = 620.0
    takeoff_speed: float = 380.0
    takeoff_degrees: float = 24.0
    gap_fraction: tuple = (0.43, 0.74)
    gap_probability: tuple = (0.10, 0.84)
    grass_depth: int = 8
    topsoil_depth: int = 22
    ice_color: tuple = (170, 211, 222)
    mud_color: tuple = (119, 91, 63)
    # Ønsket lengde, amplitude, bølger per parti og maks helning (dy/dx).
    profiles: tuple = (
        ("flat", 800, 0, 0, 0),
        ("rolling", 1200, 46, 1.1, 0.39),
        ("bumps", 760, 12, 4.3, 0.36),
        ("climb", 1120, 230, 0, 0.60),
        ("descent", 1050, 230, 0, 0.60),
        ("ramp", 1050, 185, 0, 0.76),
    )
    # Jord og gress for hver type, også der to typer møtes i én chunk.
    colors: tuple = (
        ("flat", (108, 81, 55), (151, 179, 85)),
        ("rolling", (116, 85, 56), (143, 173, 76)),
        ("bumps", (117, 93, 67), (148, 160, 78)),
        ("climb", (100, 79, 62), (126, 157, 79)),
        ("descent", (109, 82, 62), (137, 162, 84)),
        ("ramp", (125, 88, 60), (164, 173, 81)),
    )

    def __post_init__(self):
        if (self.point_spacing <= 0 or self.chunk_width < self.point_spacing
                or self.chunk_width % self.point_spacing
                or self.block_width % self.point_spacing
                or self.block_width < len(self.profiles) * 4 * self.point_spacing):
            raise ValueError("Chunk- og blokkbredde må passe til punktavstanden.")
        if min(self.blend_width, self.difficulty_distance, self.gravity,
               self.takeoff_speed, self.max_slope, self.block_cache,
               self.cache_chunks, self.pixels_per_metre) <= 0:
            raise ValueError("Terrengmål, fart og tyngdeakselerasjon må være positive.")
        if not (0 < self.gap_fraction[0] <= self.gap_fraction[1] < 1
                and 0 <= self.gap_probability[0] <= self.gap_probability[1] <= 1
                and 0 < self.takeoff_degrees <= 45 and self.lookahead_chunks >= 0):
            raise ValueError("Kontroller åpningen, hoppvinkelen og antall chunks foran bilen.")


def _smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


@dataclass(frozen=True)
class _Section:
    kind: str
    start: int
    end: int
    base_y: float
    amplitude: float
    cycles: float
    phase: float
    lip: int
    gap_end: int


@dataclass(frozen=True)
class _Chunk:
    points: tuple
    solid: tuple
    kinds: tuple


class Road:
    def __init__(self, seed, config=TerrainConfig()):
        self.seed = seed
        self.config = config
        self._profiles = {kind: values for kind, *values in config.profiles}
        self._blocks = lru_cache(maxsize=config.block_cache)(self._make_block)
        self._chunks = OrderedDict()
        self._capacity = config.cache_chunks

    def difficulty_at(self, x):
        """0 ved start, 1 når banen har nådd full vanskelighetsgrad."""
        return min(1.0, max(0.0, x / self.config.difficulty_distance))

    @property
    def max_jump_distance(self):
        cfg = self.config
        return (cfg.takeoff_speed ** 2 * math.sin(2 * math.radians(cfg.takeoff_degrees))
                / cfg.gravity)

    def _make_block(self, index):
        cfg = self.config
        # Hver gruppe av partier får sitt eget frø. Naboer trenger ingen historikk.
        rng = random.Random(f"{self.seed}:{index}")
        step = cfg.point_spacing
        if index == 0:
            order = ["flat", "ramp", "rolling", "climb", "bumps", "descent"]
        else:
            order = list(self._profiles)
            rng.shuffle(order)
            # Legg stigningen først så dalbunnen holder seg innenfor skjermen.
            ascent, descent = order.index("climb"), order.index("descent")
            if descent < ascent:
                order[descent], order[ascent] = "climb", "descent"
        weights = [self._profiles[k][0] * rng.uniform(1 - cfg.length_variation,
                                                      1 + cfg.length_variation)
                   for k in order]
        if index == 0:
            weights[0] = cfg.opening_flat
        left = index * cfg.block_width
        edges = [left]
        total = sum(weights)
        running = 0.0
        for weight in weights:
            running += weight
            edges.append(left + step * round(cfg.block_width * running / total / step))

        difficulty = self.difficulty_at(left)
        scale = cfg.easy_height + (1 - cfg.easy_height) * difficulty
        varied = scale * rng.uniform(1 - cfg.height_variation, 1 + cfg.height_variation)
        # Begge fjellsidene må nå samme platå innenfor sin tillatte helning.
        rise = math.inf
        for i, kind in enumerate(order):
            if kind in ("climb", "descent"):
                _, height, _, slope = self._profiles[kind]
                span = edges[i + 1] - edges[i] - 2 * step
                rise = min(rise, height * varied,
                           span * min(slope, cfg.max_slope) / 1.5)

        sections = []
        base_y = cfg.base_y
        for i, kind in enumerate(order):
            start, end = edges[i:i + 2]
            length = end - start
            _, height, cycles, slope = self._profiles[kind]
            amplitude = height * varied
            phase = rng.random() * math.tau
            lip = start + step * round(cfg.ramp_lip * length / step)
            gap_end = lip
            if kind in ("climb", "descent"):
                amplitude = rise if kind == "climb" else -rise
            elif kind in ("rolling", "bumps"):
                # Største derivert av smoothstep er 1,5. Dette begrenser også
                # helningen når to bølger svinger samme vei ved overgangen.
                rate = math.tau * cycles / length * (1 + cfg.second_wave)
                blend = min(cfg.blend_width, (length - 2 * step) / 2)
                amplitude = min(amplitude, min(slope, cfg.max_slope) / (rate + 1.5 / blend))
            elif kind == "ramp":
                run = lip - start - step
                amplitude = min(amplitude, slope * run / 2)
                chance = cfg.gap_probability[0] + difficulty * (
                    cfg.gap_probability[1] - cfg.gap_probability[0])
                if index > 0 and (index == 1 or rng.random() < chance):
                    # Siste linjestykke gir den faktiske vinkelen på hoppkanten.
                    gradient = amplitude * (2 * run - step) / run ** 2
                    angle = min(math.atan(gradient), math.radians(cfg.takeoff_degrees))
                    reach = cfg.takeoff_speed ** 2 * math.sin(2 * angle) / cfg.gravity
                    fraction = rng.uniform(*cfg.gap_fraction)
                    gap_end += step * int(reach * fraction / step)
            sections.append(_Section(kind, start, end, base_y, amplitude,
                                     cycles, phase, lip, gap_end))
            if kind in ("climb", "descent"):
                base_y -= amplitude
        return tuple(sections)

    def _section(self, x):
        sections = self._blocks(max(0, math.floor(x / self.config.block_width)))
        return next(section for section in sections if x < section.end)

    def _height(self, section, x, chunk_phase, chunk_start):
        cfg = self.config
        d = x - section.start
        length = section.end - section.start
        step = cfg.point_spacing
        if x < 0 or section.kind == "flat":
            return cfg.base_y if x < 0 else section.base_y
        if section.kind in ("climb", "descent"):
            shape = _smoothstep((d - step) / (length - 2 * step))
        elif section.kind == "ramp":
            if x <= section.lip:
                shape = (max(0, d - step) / (section.lip - section.start - step)) ** 2
            else:
                fall = (section.end - section.lip - step) * cfg.ramp_fall
                shape = max(0, 1 - (x - section.lip) / fall) ** 2
        else:
            # Blend inn bølgene over N piksler. Begge ender har vannrett tangent.
            blend = min(cfg.blend_width, (length - 2 * step) / 2)
            envelope = _smoothstep((min(d, length - d) - step) / blend)
            angle = math.tau * section.cycles * d / length
            mix = cfg.second_wave
            waves = ((1 - mix) * math.sin(angle + section.phase)
                     + mix * math.sin(2 * angle - section.phase))
            if section.kind == "bumps":
                # Lokalt frø gir ulik ruhet. Bølgen og helningen dør ut i skjøten.
                u = (x - chunk_start) / cfg.chunk_width
                grain = math.sin(math.pi * u) ** 2 * math.sin(math.tau * u + chunk_phase)
                relative_rate = math.tau * section.cycles / length
                gain = min(1.0, relative_rate * cfg.chunk_width / (3 * math.pi))
                waves += cfg.roughness_share * (gain * grain - waves)
            shape = envelope * waves
        return section.base_y - section.amplitude * shape

    def _build_chunk(self, index):
        cfg = self.config
        start = index * cfg.chunk_width
        phase = random.Random(f"{self.seed}:chunk:{index}").random() * math.tau
        points, solid, kinds = [], [], []
        for x in range(start, start + cfg.chunk_width + 1, cfg.point_spacing):
            section = self._section(x)
            points.append((x, self._height(section, x, phase, start)))
            if x < start + cfg.chunk_width:
                solid.append(not section.lip <= x < section.gap_end)
                kinds.append(section.kind if x >= 0 else "flat")
        return _Chunk(tuple(points), tuple(solid), tuple(kinds))

    def _chunk(self, index):
        if index not in self._chunks:
            self._chunks[index] = self._build_chunk(index)
            if len(self._chunks) > self._capacity:
                self._chunks.popitem(last=False)
        self._chunks.move_to_end(index)
        return self._chunks[index]

    def update_window(self, left, right):
        """Forbered veien foran kameraet og frigjør chunks som er passert."""
        cfg = self.config
        first = math.floor(left / cfg.chunk_width)
        last = math.ceil(right / cfg.chunk_width) - 1 + cfg.lookahead_chunks
        self._capacity = max(cfg.cache_chunks, last - first + 1)
        for index in tuple(self._chunks):
            if not first <= index <= last:
                del self._chunks[index]
        for index in range(first, last + 1):
            self._chunk(index)

    def _cell(self, x):
        cfg = self.config
        index = math.floor(x / cfg.chunk_width)
        local = (x - index * cfg.chunk_width) / cfg.point_spacing
        i = int(local)
        return self._chunk(index), i, local - i

    def kind_at(self, x):
        chunk, i, _ = self._cell(x)
        return chunk.kinds[i]

    def is_gap(self, x):
        chunk, i, fraction = self._cell(x)
        if chunk.solid[i]:
            return False
        if fraction:
            return True
        previous, j, _ = self._cell(x - self.config.point_spacing)
        return not previous.solid[j]

    def height_at(self, x):
        chunk, i, fraction = self._cell(x)
        if not chunk.solid[i] and self.is_gap(x):
            return math.inf
        y = chunk.points[i][1]
        return y + fraction * (chunk.points[i + 1][1] - y)

    def _edge_slope(self, chunk, i):
        if not chunk.solid[i]:
            return None
        return (chunk.points[i + 1][1] - chunk.points[i][1]) / self.config.point_spacing

    def slope_at(self, x):
        # Del normal mellom tilstøtende linjestykker slik at hjulet ruller
        # mykt over prøvepunktene. Et hull har ingen støttende flate.
        chunk, i, t = self._cell(x)
        x0 = chunk.points[i][0]
        step = self.config.point_spacing
        left, j, _ = self._cell(x0 - step)
        a = self._edge_slope(left, j)
        b = self._edge_slope(chunk, i)
        if b is None:
            return a if t == 0 and a is not None else 0.0
        right, k, _ = self._cell(x0 + step)
        c = self._edge_slope(right, k)
        start = b if a is None else (a + b) / 2
        end = b if c is None else (b + c) / 2
        return start + t * (end - start)

    def normal_at(self, x):
        slope = self.slope_at(x)
        length = math.hypot(slope, 1)
        return slope / length, -1 / length

    def visible_segments(self, left, right):
        """Linjestykker med verdenskoordinater, klare for tegning eller kollisjon."""
        cfg = self.config
        edges = []
        for index in range(math.floor(left / cfg.chunk_width),
                           math.ceil(right / cfg.chunk_width)):
            chunk = self._chunk(index)
            for i, solid in enumerate(chunk.solid):
                a, b = chunk.points[i:i + 2]
                if solid and b[0] > left and a[0] < right:
                    edges.append((a, b))
        return edges
