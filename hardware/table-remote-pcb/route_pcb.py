"""Track router for the shield: grid A* over both copper layers, standard library only.

Reads the placed board gen_pcb.py wrote (pads, nets, keep-out rule areas), routes every net pad
to pad, and writes the tracks and vias back into the board file. The board edge comes from
layout.py, the same outline gen_pcb.py draws. Clearances are stricter than KiCad's defaults so
that DRC passes with margin; check_pcb.py runs that DRC.
Run after gen_pcb.py: uv run --python 3.12 route_pcb.py
"""

import heapq
import logging
import math
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

import gen_pcb
import layout
from check_netlist import run_kicad
from sexpr import Node, child, children, find_block, parse

LOGGER = logging.getLogger("route_pcb")

Point = tuple[float, float]

GRID = 0.25  # mm between routing grid points
CLEARANCE = 0.3  # copper to copper; KiCad's default rule is 0.2
EDGE_CLEARANCE = 0.6  # copper to board edge; KiCad's default rule is 0.5
KEEPOUT_MARGIN = 0.05  # how far a track edge stays outside a rule area
LAYERS = ("F.Cu", "B.Cu")
TOP, BOTTOM = 0, 1
POWER_NETS = ("+3V3", "GND")
TRACK_WIDTH = {"signal": 0.3, "power": 0.5}
VIA_SIZE, VIA_DRILL = 0.8, 0.4
RADIUS = {"signal": TRACK_WIDTH["signal"] / 2, "power": TRACK_WIDTH["power"] / 2,
          "via": VIA_SIZE / 2}
KINDS = tuple(RADIUS)
# Costs, in mm of straight track: a via is worth a detour, the bottom layer is kept for crossings
# so a ground pour there stays whole, and a bend costs a little so tracks run straight.
VIA_COST = 4.0
TURN_COST = 0.4
LAYER_COST = (1.0, 1.6)
HEURISTIC_WEIGHT = 1.1  # slightly greedy A*: much faster, routes a few percent longer at worst
# Routing order: tightest groups first (the screen bus squeezes between two header rows), the
# wide power nets last, where there is the most room left.
NET_ORDER = ("/TFT_", "/BTN_", "/JOY_", "+3V3", "GND")
BLOCKED = 255
NO_NET_PREFIX = "unconnected-"
ARC_STEPS = 8  # straight pieces per rounded board corner


# ---------------------------------------------------------------- shapes


@dataclass(frozen=True)
class Disc:
    centre: Point
    radius: float

    def distance(self, point: Point) -> float:
        return math.dist(point, self.centre) - self.radius

    def box(self) -> tuple[float, float, float, float]:
        (x, y), r = self.centre, self.radius
        return x - r, y - r, x + r, y + r


@dataclass(frozen=True)
class Capsule:
    """A track: every point within radius of the segment a-b."""

    a: Point
    b: Point
    radius: float

    def distance(self, point: Point) -> float:
        return segment_distance(point, self.a, self.b) - self.radius

    def box(self) -> tuple[float, float, float, float]:
        r = self.radius
        return (min(self.a[0], self.b[0]) - r, min(self.a[1], self.b[1]) - r,
                max(self.a[0], self.b[0]) + r, max(self.a[1], self.b[1]) + r)


@dataclass(frozen=True)
class Box:
    """An axis-aligned rectangle (pads here are turned by multiples of 90 degrees only)."""

    centre: Point
    half: Point

    def distance(self, point: Point) -> float:
        dx = max(abs(point[0] - self.centre[0]) - self.half[0], 0.0)
        dy = max(abs(point[1] - self.centre[1]) - self.half[1], 0.0)
        return math.hypot(dx, dy)

    def box(self) -> tuple[float, float, float, float]:
        (x, y), (hx, hy) = self.centre, self.half
        return x - hx, y - hy, x + hx, y + hy


Shape = Disc | Capsule | Box


def segment_distance(point: Point, a: Point, b: Point) -> float:
    (px, py), (ax, ay), (bx, by) = point, a, b
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def row_spans(polygon: list[Point], y: float) -> list[tuple[float, float]]:
    """x ranges inside the polygon along the horizontal line at y (even-odd rule)."""
    crossings = sorted(
        a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
        for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True)
        if (a[1] <= y) != (b[1] <= y)
    )
    return list(zip(crossings[::2], crossings[1::2], strict=True))


def pad_shape(shape: str, centre: Point, size: Point) -> Shape:
    width, height = size
    long_half = (max(width, height) - min(width, height)) / 2
    axis = (long_half, 0.0) if width >= height else (0.0, long_half)
    builders: dict[str, Callable[[], Shape]] = {
        "circle": lambda: Disc(centre, width / 2),
        "oval": lambda: Capsule((centre[0] - axis[0], centre[1] - axis[1]),
                                (centre[0] + axis[0], centre[1] + axis[1]), min(width, height) / 2),
    }
    return builders.get(shape, lambda: Box(centre, (width / 2, height / 2)))()


# ---------------------------------------------------------------- board reading


@dataclass(frozen=True)
class Pad:
    reference: str
    number: str
    centre: Point
    shape: Shape
    layers: tuple[int, ...]
    net: str
    through: bool


@dataclass(frozen=True)
class RuleArea:
    polygon: list[Point]
    layers: tuple[int, ...]


def to_shield(x: float, y: float) -> Point:
    return x - gen_pcb.BOARD_OFFSET[0], y - gen_pcb.BOARD_OFFSET[1]


def numbers(node: list[Node], start: int = 1) -> list[float]:
    return [float(str(value)) for value in node[start:]]


def copper_layers(pad: list[Node]) -> tuple[int, ...]:
    names = [str(name) for name in child(pad, "layers")[1:]]
    return (TOP, BOTTOM) if "*.Cu" in names else tuple(
        index for index, layer in enumerate(LAYERS) if layer in names)


def read_pads(board: Node) -> Iterator[Pad]:
    for footprint in children(board, "footprint"):
        fx, fy, *turn = numbers(child(footprint, "at"))
        angle = math.radians(turn[0] if turn else 0.0)
        reference = next(str(prop[2]) for prop in children(footprint, "property")
                         if prop[1] == "Reference")
        for pad in children(footprint, "pad"):
            px, py, *pad_turn = numbers(child(pad, "at"))
            centre = to_shield(fx + px * math.cos(angle) + py * math.sin(angle),
                               fy - px * math.sin(angle) + py * math.cos(angle))
            width, height = numbers(child(pad, "size"))
            quarter_turns = round((pad_turn[0] if pad_turn else 0.0) / 90) % 2
            size = (height, width) if quarter_turns else (width, height)
            nets = children(pad, "net")
            net = str(nets[0][1]) if nets else ""
            yield Pad(reference, str(pad[1]), centre, pad_shape(str(pad[3]), centre, size),
                      copper_layers(pad), net, str(pad[2]) != "smd")


def read_rule_areas(board: Node) -> Iterator[RuleArea]:
    for zone in children(board, "zone"):
        if not children(zone, "keepout"):
            continue
        points = children(child(child(zone, "polygon"), "pts"), "xy")
        polygon = [to_shield(*numbers(point)) for point in points]
        names = [str(name) for head in ("layer", "layers") for found in children(zone, head)
                 for name in found[1:]]
        yield RuleArea(polygon, tuple(index for index, layer in enumerate(LAYERS)
                                      if layer in names))


def corner_arc(centre: Point, start_angle: float) -> list[Point]:
    cx, cy = centre
    r = layout.CORNER_R
    angles = [start_angle + math.pi / 2 * step / ARC_STEPS for step in range(ARC_STEPS + 1)]
    return [(cx + r * math.cos(angle), cy + r * math.sin(angle)) for angle in angles]


def board_outline(notches: list[layout.Rect]) -> list[Point]:
    """The same outline gen_pcb.py draws, with the rounded corners as short straight pieces."""
    jack, tag = notches
    r, w, d = layout.CORNER_R, layout.SHIELD_W, layout.SHIELD_D
    return [
        *corner_arc((r, r), math.pi)[1:],
        (jack.x0, 0.0), (jack.x0, jack.y1), (jack.x1, jack.y1), (jack.x1, 0.0),
        (tag.x0, 0.0), (tag.x0, tag.y1), (w, tag.y1),
        *corner_arc((w - r, d - r), 0.0),
        *corner_arc((r, d - r), math.pi / 2),
    ]


# ---------------------------------------------------------------- grid


@dataclass
class Grid:
    """Per copper layer and per kind of copper (signal track, power track, via): which net, if
    any, may put the centre of that copper on each grid point. 0 = any net, 255 = none."""

    nx: int
    ny: int
    maps: dict[tuple[str, int], bytearray] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.maps = {(kind, layer): bytearray(self.nx * self.ny)
                     for kind in KINDS for layer in (TOP, BOTTOM)}

    @property
    def size(self) -> int:
        return self.nx * self.ny

    def point(self, cell: int) -> Point:
        row, column = divmod(cell, self.nx)
        return column * GRID, row * GRID

    def nearest(self, point: Point) -> int:
        column = min(max(round(point[0] / GRID), 0), self.nx - 1)
        row = min(max(round(point[1] / GRID), 0), self.ny - 1)
        return row * self.nx + column

    def cells_in(self, box: tuple[float, float, float, float]) -> Iterator[int]:
        x0, y0, x1, y1 = box
        columns = range(max(math.ceil(x0 / GRID), 0), min(math.floor(x1 / GRID), self.nx - 1) + 1)
        for row in range(max(math.ceil(y0 / GRID), 0), min(math.floor(y1 / GRID), self.ny - 1) + 1):
            yield from (row * self.nx + column for column in columns)

    def claim(self, kind: str, layer: int, cell: int, net: int) -> None:
        grid_map = self.maps[(kind, layer)]
        old = grid_map[cell]
        grid_map[cell] = net if old in (0, net) else BLOCKED

    def mark(self, shape: Shape, reach: float, layers: tuple[int, ...], net: int) -> None:
        """Keep other nets' copper of every kind at least reach away from shape."""
        for kind in KINDS:
            limit = reach + RADIUS[kind]
            x0, y0, x1, y1 = shape.box()
            near = [cell for cell in self.cells_in((x0 - limit, y0 - limit, x1 + limit,
                                                    y1 + limit))
                    if shape.distance(self.point(cell)) < limit]
            for layer in layers:
                for cell in near:
                    self.claim(kind, layer, cell, net)

    def mark_polygon(self, polygon: list[Point], layers: tuple[int, ...], margin: float,
                     outside: bool = False) -> None:
        """Block the inside of a polygon (or its outside) plus a band along its edges."""
        for row in range(self.ny):
            covered = [False] * self.nx
            for x0, x1 in row_spans(polygon, row * GRID):
                start, stop = max(math.ceil(x0 / GRID), 0), min(math.floor(x1 / GRID), self.nx - 1)
                covered[start:stop + 1] = [True] * max(stop + 1 - start, 0)
            blocked = [row * self.nx + column for column, inside in enumerate(covered)
                       if inside != outside]
            for grid_map in (self.maps[(kind, layer)] for kind in KINDS for layer in layers):
                for cell in blocked:
                    grid_map[cell] = BLOCKED
        for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True):
            self.mark(Capsule(a, b, 0.0), margin, layers, BLOCKED)

    def open_for(self, kind: str, layer: int, cell: int, net: int) -> bool:
        return self.maps[(kind, layer)][cell] in (0, net)


# ---------------------------------------------------------------- routing


@dataclass(frozen=True)
class Terminal:
    """Where a connection may start or end: grid states (layer * cells + cell) on the copper,
    and the point a short stub joins them to (the pad or via centre)."""

    name: str
    anchor: Point
    states: frozenset[int]


@dataclass(frozen=True)
class Segment:
    start: Point
    end: Point
    layer: int
    width: float
    net: str


@dataclass(frozen=True)
class Via:
    at: Point
    net: str


@dataclass
class Copper:
    segments: list[Segment] = field(default_factory=list)
    vias: list[Via] = field(default_factory=list)


MOVES = [(dx, dy, math.hypot(dx, dy) * GRID) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
         if dx or dy]


class Router:
    def __init__(self, grid: Grid, net_ids: dict[str, int]) -> None:
        self.grid = grid
        self.net_ids = net_ids
        self.copper = Copper()

    def state(self, layer: int, cell: int) -> int:
        return layer * self.grid.size + cell

    def split(self, state: int) -> tuple[int, int]:
        layer, cell = divmod(state, self.grid.size)
        return layer, cell

    def pad_terminal(self, pad: Pad) -> Terminal:
        """Grid points inside the pad's copper, on each of its layers."""
        cells = [cell for cell in self.grid.cells_in(pad.shape.box())
                 if pad.shape.distance(self.grid.point(cell)) <= 0.0]
        cells = cells or [self.grid.nearest(pad.centre)]
        states = frozenset(self.state(layer, cell) for layer in pad.layers for cell in cells)
        return Terminal(f"{pad.reference}.{pad.number}", pad.centre, states)

    def estimate(self, state: int, goal: Point) -> float:
        x, y = self.grid.point(self.split(state)[1])
        dx, dy = abs(x - goal[0]), abs(y - goal[1])
        return HEURISTIC_WEIGHT * (max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy))

    def steps(self, state: int, net: int, kind: str, free_switch: set[int]
              ) -> Iterator[tuple[int, float, int]]:
        """(next state, cost, move index): eight planar moves, then a change of layer."""
        layer, cell = self.split(state)
        row, column = divmod(cell, self.grid.nx)
        for move, (dx, dy, length) in enumerate(MOVES):
            next_column, next_row = column + dx, row + dy
            inside = 0 <= next_column < self.grid.nx and 0 <= next_row < self.grid.ny
            next_cell = next_row * self.grid.nx + next_column
            if inside and self.grid.open_for(kind, layer, next_cell, net):
                yield self.state(layer, next_cell), length * LAYER_COST[layer], move
        other = 1 - layer
        if not self.grid.open_for(kind, other, cell, net):
            return
        if cell in free_switch:
            yield self.state(other, cell), 0.0, len(MOVES)
        elif all(self.grid.open_for("via", side, cell, net) for side in (TOP, BOTTOM)):
            yield self.state(other, cell), VIA_COST, len(MOVES)

    def search(self, net: int, kind: str, sources: set[int], target: Terminal,
               free_switch: set[int]) -> list[int] | None:
        best = dict.fromkeys(sources, 0.0)
        heading: dict[int, int] = {}
        parent: dict[int, int] = {}
        heap = [(self.estimate(state, target.anchor), 0.0, state) for state in sources]
        heapq.heapify(heap)
        while heap:
            _, cost, state = heapq.heappop(heap)
            if cost > best[state]:
                continue
            if state in target.states:
                return self.trace(parent, state)
            for nxt, step, move in self.steps(state, net, kind, free_switch):
                bend = TURN_COST if heading.get(state, move) != move and move < len(MOVES) else 0.0
                total = cost + step + bend
                if total < best.get(nxt, math.inf):
                    best[nxt], parent[nxt] = total, state
                    heading[nxt] = move if move < len(MOVES) else heading.get(state, move)
                    heapq.heappush(heap, (total + self.estimate(nxt, target.anchor), total, nxt))
        return None

    @staticmethod
    def trace(parent: dict[int, int], state: int) -> list[int]:
        path = [state]
        while path[-1] in parent:
            path.append(parent[path[-1]])
        return path[::-1]

    def to_copper(self, path: list[int], anchors: dict[int, Point], net: str, width: float,
                  free_switch: set[int]) -> tuple[list[Segment], list[Via]]:
        """Grid path to straight segments (collinear points merged) and vias at layer changes,
        with a stub from a pad or via centre at either end."""
        segments: list[Segment] = []
        vias: list[Via] = []
        runs: list[list[int]] = [[path[0]]]
        for previous, state in pairwise(path):
            same_layer = self.split(previous)[0] == self.split(state)[0]
            runs[-1:] = [runs[-1] + [state]] if same_layer else [runs[-1], [state]]
            cell = self.split(state)[1]
            vias += [] if same_layer or cell in free_switch else [Via(self.grid.point(cell), net)]
        for run in runs:
            layer = self.split(run[0])[0]
            points = [anchors.get(run[0], self.grid.point(self.split(run[0])[1]))]
            points += [self.grid.point(self.split(state)[1]) for state in run]
            points.append(anchors.get(run[-1], points[-1]))
            segments += [Segment(a, b, layer, width, net) for a, b in straight_runs(points)]
        return segments, vias

    def commit(self, segments: list[Segment], vias: list[Via]) -> None:
        for segment in segments:
            net = self.net_ids[segment.net]
            self.grid.mark(Capsule(segment.start, segment.end, segment.width / 2), CLEARANCE,
                           (segment.layer,), net)
        for via in vias:
            self.grid.mark(Disc(via.at, VIA_SIZE / 2), CLEARANCE, (TOP, BOTTOM),
                           self.net_ids[via.net])
        self.copper.segments += segments
        self.copper.vias += vias

    def route_net(self, net: str, terminals: list[Terminal], free_switch: set[int]) -> int:
        """Prim-style: join the nearest unjoined terminal to everything joined so far. Returns
        how many terminals could not be joined."""
        net_id = self.net_ids[net]
        kind = "power" if net in POWER_NETS else "signal"
        width = TRACK_WIDTH[kind]
        joined = [terminals[0]]
        tree = set(terminals[0].states)
        anchors = dict.fromkeys(terminals[0].states, terminals[0].anchor)
        failures = 0
        waiting = terminals[1:]
        while waiting:
            target = min(waiting, key=lambda terminal: min(
                math.dist(terminal.anchor, done.anchor) for done in joined))
            waiting.remove(target)
            path = self.search(net_id, kind, tree, target, free_switch)
            if path is None:
                LOGGER.error("no route for %s to %s", net, target.name)
                failures += 1
                continue
            ends = anchors | dict.fromkeys(target.states, target.anchor)
            segments, vias = self.to_copper(path, ends, net, width, free_switch)
            self.commit(segments, vias)
            joined.append(target)
            tree |= set(path) | target.states
            tree |= {self.state(side, self.grid.nearest(via.at)) for via in vias
                     for side in (TOP, BOTTOM)}
            anchors |= dict.fromkeys(target.states, target.anchor)
        return failures


def straight_runs(points: list[Point]) -> list[tuple[Point, Point]]:
    """Consecutive points to segments, merging points that keep the same direction."""
    unique = [point for index, point in enumerate(points)
              if index == 0 or math.dist(point, points[index - 1]) > 1e-9]
    if len(unique) < 2:
        return []
    corners = [unique[0]]
    for before, here, after in zip(unique, unique[1:], unique[2:], strict=False):
        cross = (here[0] - before[0]) * (after[1] - here[1]) - (here[1] - before[1]) * (
            after[0] - here[0])
        corners += [here] if abs(cross) > 1e-9 else []
    corners.append(unique[-1])
    return list(pairwise(corners))


# ---------------------------------------------------------------- setup


def net_rank(net: str) -> tuple[int, str]:
    rank = next((index for index, prefix in enumerate(NET_ORDER) if net.startswith(prefix)),
                len(NET_ORDER))
    return rank, net


def is_routed(net: str) -> bool:
    return bool(net) and not net.startswith(NO_NET_PREFIX)


def seed_copper() -> tuple[tuple[str, str], list[Segment], list[Via]]:
    """Tag pad 16 is boxed in by the antenna keep-out, the board edge and the tag body, so it
    starts with a fixed stub to a via inside the body's keep-out window (gen_pcb.py)."""
    tag_x, tag_y = layout.TAG_ORIGIN
    inset = gen_pcb.TAG_PAD_SIZE[0] / 2 - gen_pcb.TAG_PAD_OUTSIDE
    pad = (tag_x + layout.TAG_W - inset, gen_pcb.tag_power_y())
    via = gen_pcb.tag_power_via()
    segment = Segment(pad, via, TOP, TRACK_WIDTH["power"], "+3V3")
    return ("U2", "16"), [segment], [Via(via, "+3V3")]


def build_grid(pads: list[Pad], areas: list[RuleArea], net_ids: dict[str, int]) -> Grid:
    grid = Grid(round(layout.SHIELD_W / GRID) + 1, round(layout.SHIELD_D / GRID) + 1)
    measurements = layout.load_measurements(layout.MEASUREMENTS)
    outline = board_outline([layout.dc_jack_notch(measurements), layout.tag_notch()])
    grid.mark_polygon(outline, (TOP, BOTTOM), EDGE_CLEARANCE, outside=True)
    for area in areas:
        grid.mark_polygon(area.polygon, area.layers, KEEPOUT_MARGIN)
    for pad in pads:
        owner = net_ids.get(pad.net, BLOCKED)
        layers = (TOP, BOTTOM) if pad.through else pad.layers
        grid.mark(pad.shape, CLEARANCE, layers, owner)
    return grid


def route(board: Node) -> tuple[Copper, int]:
    # KiCad saves footprints in uuid order, which changes on every gen_pcb.py run: sort, so the
    # same placement always routes the same way.
    pads = sorted(read_pads(board), key=lambda pad: (pad.reference, pad.number, pad.centre))
    areas = list(read_rule_areas(board))
    nets = sorted({pad.net for pad in pads if is_routed(pad.net)}, key=net_rank)
    net_ids = {net: index for index, net in enumerate(nets, start=1)}
    grid = build_grid(pads, areas, net_ids)
    router = Router(grid, net_ids)
    seeded_pad, seed_segments, seed_vias = seed_copper()
    router.commit(seed_segments, seed_vias)
    failures = 0
    for net in nets:
        net_pads = [pad for pad in pads if pad.net == net]
        free_switch = {cell for pad in net_pads if pad.through
                       for cell in (router.split(state)[1]
                                    for state in router.pad_terminal(pad).states)}
        terminals = [router.pad_terminal(pad) for pad in net_pads
                     if (pad.reference, pad.number) != seeded_pad]
        terminals += [Terminal(f"{seeded_pad[0]}.{seeded_pad[1]} via", via.at, frozenset(
            router.state(side, grid.nearest(via.at)) for side in (TOP, BOTTOM)))
            for via in seed_vias if via.net == net]
        failures += router.route_net(net, terminals, free_switch)
        LOGGER.info("routed %s: %d terminals", net, len(terminals))
    return router.copper, failures


# ---------------------------------------------------------------- board writing


def segment_text(segment: Segment) -> str:
    return (f"\t(segment (start {gen_pcb.xy(segment.start)}) (end {gen_pcb.xy(segment.end)}) "
            f"(width {gen_pcb.number(segment.width)}) (layer \"{LAYERS[segment.layer]}\") "
            f"(net \"{segment.net}\") {gen_pcb.new_uuid()})")


def via_text(via: Via) -> str:
    return (f"\t(via (at {gen_pcb.xy(via.at)}) (size {gen_pcb.number(VIA_SIZE)}) "
            f"(drill {gen_pcb.number(VIA_DRILL)}) (layers \"F.Cu\" \"B.Cu\") (net \"{via.net}\") "
            f"{gen_pcb.new_uuid()})")


def strip_copper(text: str) -> str:
    """Remove earlier tracks and vias, so routing again starts from the placed board."""
    for opener in ("\t(segment", "\t(via"):
        while opener + "\n" in text or opener + " " in text:
            block = find_block(text, opener + ("\n" if opener + "\n" in text else " "))
            text = text.replace(block + "\n", "", 1)
    return text


def write_copper(text: str, copper: Copper) -> str:
    lines = [segment_text(segment) for segment in copper.segments]
    lines += [via_text(via) for via in copper.vias]
    marker = "\t(embedded_fonts"
    where = text.rindex(marker)
    return text[:where] + "\n".join(lines) + "\n" + text[where:]


def fill_ground(board: Path) -> None:
    """Have KiCad pour the ground fill around the new tracks and save it into the board."""
    report = gen_pcb.HERE / "exports" / "drc-fill.json"
    run_kicad("pcb", "drc", "--refill-zones", "--save-board", "--format", "json", "-o",
              str(report), str(board))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    text = strip_copper(gen_pcb.BOARD.read_text(encoding="utf-8"))
    copper, failures = route(parse(text))
    gen_pcb.BOARD.write_text(write_copper(text, copper), encoding="utf-8")
    run_kicad("pcb", "upgrade", "--force", str(gen_pcb.BOARD))
    saved = children(parse(gen_pcb.BOARD.read_text(encoding="utf-8")), "segment")
    if len(saved) != len(copper.segments):
        raise RuntimeError(f"KiCad kept {len(saved)} of {len(copper.segments)} segments")
    fill_ground(gen_pcb.BOARD)
    length = sum(math.dist(segment.start, segment.end) for segment in copper.segments)
    LOGGER.info("wrote %s: %d segments (%.0f mm), %d vias, %d connections failed",
                Path(gen_pcb.BOARD).name, len(copper.segments), length, len(copper.vias),
                failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
