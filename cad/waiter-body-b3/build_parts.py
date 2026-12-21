# /// script
# requires-python = ">=3.12"
# dependencies = ["build123d==0.13.0"]
# ///
"""Waiter body B3: square column on the tank's acrylic plate, optional lidar ring, round tray.

Assembly frame: Z up, Z=0 is the top of the existing acrylic plate, origin at the plate's
center, +Y is the tank's forward direction, X to the right (same frame as scanner v2).

The column (electronics) stands on the rear of the plate; the printed scanner v2 bolts to
the free front of the plate, through the body floor and the acrylic. The electronics sit
on two drawers that pull out through the open back once a magnetic door is off. The lid
closes the column. With the lidar, four M3 x 50 metal standoffs on the lid carry the tray
and the RPLIDAR C1 sits on its own adapter plate on the lid between them. Without the
lidar, the tray bolts to the same four holes straight on the lid.

Numbers marked ASSUMED are not measured yet; README.md lists them.
"""

import importlib.util
import json
import logging
import math
import os
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from types import ModuleType

from build123d import (
    Align,
    Axis,
    Box,
    Cone,
    Cylinder,
    Part,
    Plane,
    Polygon,
    Pos,
    RegularPolygon,
    Rot,
    export_stl,
    extrude,
    fillet,
)

logger = logging.getLogger(__name__)

HERE = Path(__file__).parent
EXPORT_DIR = HERE / "exports"
CAD_DIR = HERE.parent


def load_module(name: str, path: Path) -> ModuleType:
    """Load a sibling CAD project's module by file path (they are scripts, not packages)."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PLATE = load_module("plate_geometry", CAD_DIR / "mount-plate-v1" / "plate_geometry.py")
SCANNER = load_module("scanner_v2_parts", CAD_DIR / "anchor-scanner-v2" / "build_parts.py")

BOTTOM_ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)
CUT = 1.0


@dataclass(frozen=True)
class Span:
    low: float
    high: float

    @property
    def size(self) -> float:
        return self.high - self.low

    @property
    def middle(self) -> float:
        return (self.low + self.high) / 2


class PlateEdge(StrEnum):
    TOP = "top"  # edge with the T1/T2 and S1-S6 holes
    BOTTOM = "bottom"  # edge with the B1-B6 holes


# ASSUMED: which plate edge faces the tank's front. Default TOP; run with
# WAITER_FRONT_EDGE=bottom for the other way round (verify_fit.py checks both).
FRONT_EDGE = PlateEdge(os.environ.get("WAITER_FRONT_EDGE", PlateEdge.TOP))

PLATE_TO_BODY: dict[PlateEdge, Callable[[float, float], tuple[float, float]]] = {
    PlateEdge.TOP: lambda x, y: (x - PLATE.PLATE_WIDTH / 2, PLATE.PLATE_HEIGHT / 2 - y),
    PlateEdge.BOTTOM: lambda x, y: (PLATE.PLATE_WIDTH / 2 - x, y - PLATE.PLATE_HEIGHT / 2),
}
# Scanner bracket bolts through a plate hole pair near the front edge.
BRACKET_HOLE_IDS = {PlateEdge.TOP: ("S1", "S4"), PlateEdge.BOTTOM: ("B3", "B6")}
# Floor bolts inside the column (nuts go under the acrylic before it goes back on the tank).
FLOOR_BOLT_IDS = {
    PlateEdge.TOP: ("P7", "P8", "L1", "L2"),
    PlateEdge.BOTTOM: ("P1", "P2", "P5", "P6"),
}
CABLE_BORE_ID = "C1"

PRINT_SHRINK = 0.3  # printed holes come out about this much small on the Ender-3 V3 SE
M3_CLEARANCE = 3.4 + PRINT_SHRINK
PLATE_BOLT_HOLE = 4.0  # extra room: plate hole positions are +/-0.3 from the scan
M25_CLEARANCE = 2.7 + PRINT_SHRINK
M3_INSERT_HOLE = 4.2  # M3 x 5.7 heat-set insert
M3_INSERT_DEPTH = 7.0
M3_FLAT_HEAD = 6.5

# Floor: full plate footprint, solid. Every plate hole the body does not use gets a small
# counterbore underneath, so whatever screws hold the acrylic to the tank have room for
# their heads. Small counterbores bridge cleanly, so the body prints without supports.
FLOOR_TOP = 5.0
COUNTERBORE_MARGIN = 4.0  # counterbore diameter = plate hole + this
COUNTERBORE_DEPTH = 2.5
CABLE_BORE = 18.0

# Column: open at the back, closed by a tool-free door.
COLUMN_WIDTH = PLATE.PLATE_WIDTH
COLUMN_DEPTH = 68.0  # leaves the plate front free for the scanner and its swing
COLUMN_HEIGHT = 72.0  # wall top above the acrylic
WALL = 3.0
COLUMN_CORNER = 6.0
COLUMN_Y = Span(-PLATE.PLATE_HEIGHT / 2, -PLATE.PLATE_HEIGHT / 2 + COLUMN_DEPTH)
COLUMN_X = Span(-COLUMN_WIDTH / 2, COLUMN_WIDTH / 2)
INTERIOR_X = Span(COLUMN_X.low + WALL, COLUMN_X.high - WALL)
INTERIOR_Y = Span(COLUMN_Y.low + WALL, COLUMN_Y.high - WALL)
# Lid, standoff and tray screws go into inserts in the corbels (same four holes in every
# mode); two more inserts hold the lidar adapter.
MOUNT_X = 34.0
MOUNT_Y = 23.0
ADAPTER_SCREW_X = 33.0
# Arch in the front wall at floor level, where scanner v2's tied cable runs back along the
# plate (about 5 mm left of the servo axis, up to 2.6 mm above the floor).
SCANNER_CABLE_ARCH = (12.0, 10.0)
SCANNER_CABLE_X_OFFSET = -5.0

# Corbels: strips along the top of both side walls that carry the inserts. Their underside
# slopes at 45 deg, so they print without support and leave the column open below.
CORBEL_REACH = 8.0
CORBEL_FLAT = 10.0

# Rear door: stands in a floor groove, held at the top by two 6 x 2 mm disc magnets that
# meet two more in the corbel ends. Its inner face rests on the corbel ends.
DOOR_THICKNESS = 3.0
DOOR_INSET = 1.5  # door outer face sits this far inside the column's back face
DOOR_Y = Span(COLUMN_Y.low + DOOR_INSET, COLUMN_Y.low + DOOR_INSET + DOOR_THICKNESS)
DOOR_SIDE_CLEARANCE = 0.3
DOOR_TOP_CLEARANCE = 0.3
DOOR_GROOVE_DEPTH = 1.5
DOOR_GROOVE_CLEARANCE = 0.2
MAGNET_DIAMETER = 6.0
MAGNET_THICKNESS = 2.0
MAGNET_POCKET_CLEARANCE = 0.2
MAGNET_X = 33.0
MAGNET_Z = COLUMN_HEIGHT - 5.0
USB_NOTCH_WIDTH = 14.0
USB_NOTCH_BELOW_PORT = 6.0

# Drawers: the lower one slides on the floor, the upper one on two side ledges. Both pull
# out through the back. Cables pass through a notch at the front of each drawer floor, open
# towards the front, so a drawer slides back off the cables that come up the bore.
UPPER_LEDGE_TOP = 42.0
LEDGE_REACH = 2.5
LEDGE_DROP = 4.0
LEDGE_FLAT = 1.5
DRAWER_SIDE_CLEARANCE = 0.4
DRAWER_END_CLEARANCE = 0.4
DRAWER_FLOOR = 2.5
DRAWER_WALL = 2.0
DRAWER_LIP = 6.0
DRAWER_PULL = 10.0  # rear lip, the handle
DRAWER_CORNER = 3.5
DRAWER_X = Span(INTERIOR_X.low + DRAWER_SIDE_CLEARANCE, INTERIOR_X.high - DRAWER_SIDE_CLEARANCE)
DRAWER_Y = Span(DOOR_Y.high + DRAWER_END_CLEARANCE, INTERIOR_Y.high - DRAWER_END_CLEARANCE)
DRAWER_LEVELS = {"drawer_lower": FLOOR_TOP, "drawer_upper": UPPER_LEDGE_TOP}
DRAWER_TRAVEL = DRAWER_Y.high - COLUMN_Y.low  # front of the drawer reaches the back face
DRAWER_GRID_PITCH = 10.0  # M3 holes for board standoffs, until the boards are chosen
DRAWER_GRID_INSET = 6.0
CABLE_NOTCH_WIDTH = 24.0
CABLE_NOTCH_MARGIN = 2.0  # notch reaches this far behind the floor bore
COMPONENT_REAR_GAP = 0.5


@dataclass(frozen=True)
class Component:
    """ASSUMED electronics envelope on a drawer (box incl. wires), until the boards are known."""

    drawer: str
    size: tuple[float, float, float]  # x, y, z
    x_center: float
    lift: float  # bottom above the drawer floor top (standoffs)


ESP32_BOARD_LIFT = 20.0  # DevKit pins point down; DuPont wires take the space underneath
ESP32_PCB = 1.6
USB_PORT_ABOVE_PCB = 1.5
USB_PLUG = (12.0, 8.0)  # overmold width and height
COMPONENTS = {
    "motor_driver": Component("drawer_lower", (43.0, 43.0, 28.0), 0.0, 5.0),  # L298N size
    "esp32": Component("drawer_upper", (28.0, 55.0, 25.0), 0.0, 0.0),  # 38-pin DevKit
    "buck_5v": Component("drawer_upper", (17.0, 22.0, 8.0), -23.5, 0.0),  # MP1584 size
    "buck_3v3": Component("drawer_upper", (17.0, 22.0, 8.0), 23.5, 0.0),
}
TANK_CABLE_DIAMETER = 14.0  # motor, encoder and battery wires coming up the bore
TANK_CABLE_RISE = 5.0  # they turn towards the driver this far above the floor

# Lid.
LID_THICKNESS = 3.0
LID_Z = Span(COLUMN_HEIGHT, COLUMN_HEIGHT + LID_THICKNESS)
LIDAR_CABLE_SLOT = (14.0, 9.0)
LIDAR_CABLE_SLOT_X = -20.0  # off to the side, clear of the ESP32 and its USB plug
LIDAR_CABLE_DIAMETER = 5.0
LIDAR_CABLE_DROP = 12.0  # stand-in: how far it hangs below the lid before turning

# Lidar adapter: the lidar is screwed to it on the bench; two M3 screws from above hold it
# (and the lid) to the corbel inserts, so the lidar comes off with the tray removed.
ADAPTER_THICKNESS = 3.0
ADAPTER_BAR_WIDTH = 16.0
ADAPTER_EDGE = 4.0

# Slamtec RPLIDAR C1 (datasheet v1.1, figure 4-1).
LIDAR_BASE = 55.6
LIDAR_BASE_HEIGHT = 23.1
LIDAR_HEIGHT = 41.3
LIDAR_SCAN_HEIGHT = 29.8
LIDAR_HOLE_SPACING = 43.0
LIDAR_THREAD_DEPTH_MAX = 4.0
LIDAR_SCREW_LENGTH = 6.0  # M2.5 x 6 flat head from under the adapter
LIDAR_PITCH_MAX_DEG = 1.5
LIDAR_ENCLOSURE_DIAMETER = 50.0  # ASSUMED: not dimensioned on the drawing
LIDAR_BASE_CORNER = 4.0  # ASSUMED
M25_FLAT_HEAD = 4.7

# M3 x 50 hex standoffs (5.5 mm across flats), male end through the lid into the insert.
STANDOFF_LENGTH = 50.0
STANDOFF_ACROSS_FLATS = 5.5

# Tray: round, centered on the column, removable (four flat-head M3 screws).
TRAY_RADIUS = 95.0
TRAY_FLOOR = 3.0
TRAY_RIM_HEIGHT = 14.0
TRAY_WALL = 2.5

PRINT_BED = 220.0


def centered(width: float, middle: float = 0.0) -> Span:
    return Span(middle - width / 2, middle + width / 2)


def box_between(x_span: Span, y_span: Span, z_span: Span) -> Part:
    return Pos(x_span.middle, y_span.middle, z_span.low) * Box(
        x_span.size, y_span.size, z_span.size, align=BOTTOM_ALIGN
    )


def rounded_box(x_span: Span, y_span: Span, z_span: Span, radius: float) -> Part:
    return fillet(box_between(x_span, y_span, z_span).edges().filter_by(Axis.Z), radius)


def vertical_cylinder(x_pos: float, y_pos: float, diameter: float, z_span: Span) -> Part:
    return Pos(x_pos, y_pos, z_span.low) * Cylinder(diameter / 2, z_span.size, align=BOTTOM_ALIGN)


# ---------------- derived layout ----------------
def hole_position(hole_id: str) -> tuple[float, float]:
    hole = next(h for h in PLATE.HOLES if h.hole_id == hole_id)
    return PLATE_TO_BODY[FRONT_EDGE](hole.x, hole.y)


COLUMN_CENTER = (0.0, COLUMN_Y.middle)
MOUNT_POINTS = tuple(
    (sx * MOUNT_X, COLUMN_CENTER[1] + sy * MOUNT_Y) for sx in (-1, 1) for sy in (-1, 1)
)
ADAPTER_SCREW_POINTS = tuple((sx * ADAPTER_SCREW_X, COLUMN_CENTER[1]) for sx in (-1, 1))
INSERT_POINTS = (*MOUNT_POINTS, *ADAPTER_SCREW_POINTS)
LIDAR_CENTER = COLUMN_CENTER
LIDAR_Z = LID_Z.high + ADAPTER_THICKNESS
LIDAR_SCAN_Z = LIDAR_Z + LIDAR_SCAN_HEIGHT
TRAY_Z_WITH_LIDAR = LID_Z.high + STANDOFF_LENGTH
TRAY_Z_WITHOUT_LIDAR = LID_Z.high
BORE_MARGIN = 2.0  # keeps the bore off the wall cuts (tangent faces break the boolean)
COMPONENT_REAR_Y = DRAWER_Y.low + DRAWER_WALL + COMPONENT_REAR_GAP
USB_PORT_Z = UPPER_LEDGE_TOP + DRAWER_FLOOR + ESP32_BOARD_LIFT + ESP32_PCB + USB_PORT_ABOVE_PCB


def cable_bore_center() -> tuple[float, float]:
    """Over the plate's center bore, pulled back if needed so it stays inside the column."""
    x_pos, y_pos = hole_position(CABLE_BORE_ID)
    front_limit = COLUMN_Y.high - WALL - CABLE_BORE / 2 - BORE_MARGIN
    back_limit = COLUMN_Y.low + WALL + CABLE_BORE / 2 + BORE_MARGIN
    return x_pos, min(max(y_pos, back_limit), front_limit)


@dataclass(frozen=True)
class ScannerPlacement:
    x: float
    y: float
    slot_offsets: tuple[float, float]  # bolt center minus slot center, each must be <= travel/2


def place_scanner() -> ScannerPlacement:
    """Slide the scanner along X so both bracket slots reach the chosen plate hole pair."""
    holes = sorted((hole_position(h) for h in BRACKET_HOLE_IDS[FRONT_EDGE]), key=lambda p: p[0])
    half = SCANNER.SLOT_SPACING / 2
    slots = (SCANNER.SERVO_BODY_CENTER_X - half, SCANNER.SERVO_BODY_CENTER_X + half)
    shift = sum(hole[0] - slot for hole, slot in zip(holes, slots, strict=True)) / 2
    offsets = tuple(hole[0] - (slot + shift) for hole, slot in zip(holes, slots, strict=True))
    y_mid = sum(hole[1] for hole in holes) / 2
    return ScannerPlacement(shift, y_mid, (offsets[0], offsets[1]))


SCANNER_PLACEMENT = place_scanner()


def countersink(thickness: float, clearance: float, head: float) -> Part:
    """Flat-head screw hole at the origin: face at z=0, going down through `thickness`."""
    sink_depth = (head - clearance) / 2  # 90 deg countersink
    shaft = vertical_cylinder(0, 0, clearance, Span(-thickness - CUT, CUT))
    sink = Pos(0, 0, -sink_depth) * Cone(clearance / 2, head / 2, sink_depth, align=BOTTOM_ALIGN)
    return shaft + sink + vertical_cylinder(0, 0, head, Span(0, CUT))


def horizontal_hole_y(x_pos: float, y_span: Span, z_pos: float, diameter: float) -> Part:
    """Round hole along Y, for the magnet pockets."""
    return Pos(x_pos, y_span.middle, z_pos) * Cylinder(
        diameter / 2, y_span.size, rotation=(90, 0, 0)
    )


# ---------------- body ----------------
def plate_outline(z_span: Span) -> Part:
    return rounded_box(
        centered(PLATE.PLATE_WIDTH), centered(PLATE.PLATE_HEIGHT), z_span, PLATE.CORNER_RADIUS
    )


def floor_bolt_points() -> list[tuple[float, float]]:
    return [hole_position(hole_id) for hole_id in FLOOR_BOLT_IDS[FRONT_EDGE]]


def bracket_bolt_points() -> list[tuple[float, float]]:
    return [hole_position(hole_id) for hole_id in BRACKET_HOLE_IDS[FRONT_EDGE]]


def counterbore_holes() -> list[tuple[float, float, float]]:
    """x, y, counterbore diameter for every plate hole the body does not bolt through."""
    used = {*FLOOR_BOLT_IDS[FRONT_EDGE], *BRACKET_HOLE_IDS[FRONT_EDGE], CABLE_BORE_ID}
    return [
        (*hole_position(hole.hole_id), hole.hole_class.diameter + COUNTERBORE_MARGIN)
        for hole in PLATE.HOLES
        if hole.hole_id not in used
    ]


def column_shell() -> Part:
    outer = rounded_box(COLUMN_X, COLUMN_Y, Span(0, COLUMN_HEIGHT), COLUMN_CORNER)
    inner = rounded_box(
        INTERIOR_X, INTERIOR_Y, Span(FLOOR_TOP, COLUMN_HEIGHT + CUT), COLUMN_CORNER - WALL
    )
    return outer - inner


def side_strip(side: int, top_z: float, reach: float, flat: float) -> Part:
    """Strip along a side wall, from the door to the front wall, with a 45 deg underside."""
    wall_x = side * INTERIOR_X.high
    buried_x = wall_x + side * CUT / 2  # overlaps the wall, so the union has no tangent face
    tip_x = wall_x - side * reach
    drop = flat + reach
    profile = Polygon(
        (buried_x, top_z),
        (tip_x, top_z),
        (tip_x, top_z - flat),
        (wall_x, top_z - drop),
        (buried_x, top_z - drop),
        align=None,
    )
    y_span = Span(DOOR_Y.high, INTERIOR_Y.high + CUT)
    return Pos(0, y_span.middle, 0) * extrude(Plane.XZ * profile, y_span.size / 2, both=True)


def ledge(side: int) -> Part:
    return side_strip(side, UPPER_LEDGE_TOP, LEDGE_REACH, LEDGE_FLAT)


def corbel(side: int) -> Part:
    return side_strip(side, COLUMN_HEIGHT, CORBEL_REACH, CORBEL_FLAT)


def rear_opening() -> Part:
    """Takes out the back wall and the inner back corners, so the drawers pull straight out."""
    y_span = Span(COLUMN_Y.low - CUT, INTERIOR_Y.low + COLUMN_CORNER - WALL + CUT)
    return box_between(INTERIOR_X, y_span, Span(FLOOR_TOP, COLUMN_HEIGHT + CUT))


def door_groove() -> Part:
    x_half = INTERIOR_X.high - DOOR_SIDE_CLEARANCE + DOOR_GROOVE_CLEARANCE
    y_span = Span(DOOR_Y.low - DOOR_GROOVE_CLEARANCE, DOOR_Y.high + DOOR_GROOVE_CLEARANCE)
    return box_between(
        centered(2 * x_half), y_span, Span(FLOOR_TOP - DOOR_GROOVE_DEPTH, FLOOR_TOP + CUT)
    )


def magnet_pockets(face_y: float, direction: int) -> Part:
    """Two magnet pockets drilled from `face_y` into +Y (direction 1) or -Y (direction -1)."""
    depth = MAGNET_THICKNESS + MAGNET_POCKET_CLEARANCE
    y_span = Span(*sorted((face_y - direction * CUT, face_y + direction * depth)))
    diameter = MAGNET_DIAMETER + MAGNET_POCKET_CLEARANCE
    return Part(
        children=[horizontal_hole_y(sx * MAGNET_X, y_span, MAGNET_Z, diameter) for sx in (-1, 1)]
    )


def scanner_cable_arch() -> Part:
    arch_w, arch_h = SCANNER_CABLE_ARCH
    arch_x = centered(arch_w, SCANNER_PLACEMENT.x + SCANNER_CABLE_X_OFFSET)
    arch_y = centered(WALL + 2 * CUT, COLUMN_Y.high - WALL / 2)
    arch = box_between(arch_x, arch_y, Span(FLOOR_TOP, FLOOR_TOP + arch_h - arch_w / 2))
    arch_top = Cylinder(arch_w / 2, WALL + 2 * CUT, rotation=(90, 0, 0))
    return arch + Pos(arch_x.middle, arch_y.middle, FLOOR_TOP + arch_h - arch_w / 2) * arch_top


def body_cuts() -> Part:
    cuts = door_groove() + scanner_cable_arch()
    for x_pos, y_pos, diameter in counterbore_holes():
        cuts += vertical_cylinder(x_pos, y_pos, diameter, Span(-CUT, COUNTERBORE_DEPTH))
    for x_pos, y_pos in floor_bolt_points():
        cuts += Pos(x_pos, y_pos, FLOOR_TOP) * countersink(FLOOR_TOP, PLATE_BOLT_HOLE, M3_FLAT_HEAD)
    for x_pos, y_pos in bracket_bolt_points():
        cuts += vertical_cylinder(x_pos, y_pos, PLATE_BOLT_HOLE, Span(-CUT, FLOOR_TOP + CUT))
    bore_x, bore_y = cable_bore_center()
    cuts += vertical_cylinder(bore_x, bore_y, CABLE_BORE, Span(-CUT, FLOOR_TOP + CUT))
    insert_z = Span(COLUMN_HEIGHT - M3_INSERT_DEPTH, COLUMN_HEIGHT + CUT)
    for x_pos, y_pos in INSERT_POINTS:
        cuts += vertical_cylinder(x_pos, y_pos, M3_INSERT_HOLE, insert_z)
    return cuts + magnet_pockets(DOOR_Y.high, 1)


def build_body() -> Part:
    # Open the back before adding the strips, so the corbel ends stay whole: the door rests on
    # them and their magnets hold it.
    body = plate_outline(Span(0, FLOOR_TOP)) + column_shell() - rear_opening()
    for side in (-1, 1):
        body += corbel(side) + ledge(side)
    return body - body_cuts()


# ---------------- door, drawers ----------------
def build_door() -> Part:
    x_half = INTERIOR_X.high - DOOR_SIDE_CLEARANCE
    z_span = Span(
        FLOOR_TOP - DOOR_GROOVE_DEPTH + DOOR_TOP_CLEARANCE, COLUMN_HEIGHT - DOOR_TOP_CLEARANCE
    )
    door = box_between(centered(2 * x_half), DOOR_Y, z_span)
    notch_z = Span(USB_PORT_Z - USB_NOTCH_BELOW_PORT, z_span.high + CUT)
    door -= box_between(
        centered(USB_NOTCH_WIDTH), centered(DOOR_THICKNESS + 2 * CUT, DOOR_Y.middle), notch_z
    )
    return door - magnet_pockets(DOOR_Y.high, -1)


def cable_notch(level: float, grow: float) -> Part:
    bore_x, bore_y = cable_bore_center()
    y_span = Span(bore_y - CABLE_BORE / 2 - CABLE_NOTCH_MARGIN + grow, DRAWER_Y.high + CUT)
    z_span = Span(level - CUT, level + DRAWER_FLOOR + DRAWER_PULL + 2 * CUT)
    return box_between(centered(CABLE_NOTCH_WIDTH - 2 * grow, bore_x), y_span, z_span)


def build_drawer(level: float, grow: float = 0.0) -> Part:
    """Open box with a tall rear lip as the handle. `grow` enlarges it for clearance checks."""
    x_span = Span(DRAWER_X.low - grow, DRAWER_X.high + grow)
    y_span = Span(DRAWER_Y.low - grow, DRAWER_Y.high + grow)
    floor_top = level + DRAWER_FLOOR
    lip_top = floor_top + DRAWER_LIP + grow
    drawer = rounded_box(x_span, y_span, Span(level, lip_top), DRAWER_CORNER)
    drawer -= rounded_box(
        Span(x_span.low + DRAWER_WALL, x_span.high - DRAWER_WALL),
        Span(y_span.low + DRAWER_WALL, y_span.high - DRAWER_WALL),
        Span(floor_top, lip_top + CUT),
        DRAWER_CORNER - DRAWER_WALL,
    )
    pull_x = Span(x_span.low + DRAWER_CORNER, x_span.high - DRAWER_CORNER)
    pull_y = Span(y_span.low, y_span.low + DRAWER_WALL)
    drawer += box_between(pull_x, pull_y, Span(level, floor_top + DRAWER_PULL + grow))
    return drawer - cable_notch(level, grow) - drawer_grid(level)


def drawer_grid(level: float) -> Part:
    x_span = Span(DRAWER_X.low + DRAWER_GRID_INSET, DRAWER_X.high - DRAWER_GRID_INSET)
    y_span = Span(DRAWER_Y.low + DRAWER_GRID_INSET, DRAWER_Y.high - DRAWER_GRID_INSET)
    columns = int(x_span.size // DRAWER_GRID_PITCH) + 1
    rows = int(y_span.size // DRAWER_GRID_PITCH) + 1
    z_span = Span(level - CUT, level + DRAWER_FLOOR + CUT)
    return Part(
        children=[
            vertical_cylinder(
                x_span.middle + (column - (columns - 1) / 2) * DRAWER_GRID_PITCH,
                y_span.middle + (row - (rows - 1) / 2) * DRAWER_GRID_PITCH,
                M3_CLEARANCE,
                z_span,
            )
            for column in range(columns)
            for row in range(rows)
        ]
    )


def build_component(name: str, pulled: float = 0.0, grow: float = 0.0) -> Part:
    """Electronics envelope on its drawer, `pulled` mm out of the column."""
    component = COMPONENTS[name]
    size_x, size_y, size_z = component.size
    bottom = DRAWER_LEVELS[component.drawer] + DRAWER_FLOOR + component.lift
    rear = COMPONENT_REAR_Y - pulled
    return box_between(
        centered(size_x + 2 * grow, component.x_center),
        Span(rear - grow, rear + size_y + grow),
        Span(bottom, bottom + size_z + grow),
    )


def drawer_load(drawer: str, pulled: float = 0.0, grow: float = 0.0) -> Part:
    """A drawer with everything on it, `pulled` mm out of the column."""
    pieces = [Pos(0, -pulled, 0) * build_drawer(DRAWER_LEVELS[drawer], grow)]
    pieces += [
        build_component(name, pulled, grow)
        for name, component in COMPONENTS.items()
        if component.drawer == drawer
    ]
    return Part(children=pieces)


def build_drawer_lower() -> Part:
    return build_drawer(DRAWER_LEVELS["drawer_lower"])


def build_drawer_upper() -> Part:
    return build_drawer(DRAWER_LEVELS["drawer_upper"])


# ---------------- lid, lidar adapter, tray ----------------
def lidar_cable_slot(z_span: Span) -> Part:
    slot_w, slot_d = LIDAR_CABLE_SLOT
    slot_y = Span(DOOR_Y.high, DOOR_Y.high + slot_d)
    return rounded_box(
        centered(slot_w, LIDAR_CABLE_SLOT_X), slot_y, Span(z_span.low - CUT, z_span.high + CUT), 2.0
    )


def lidar_hole_points() -> list[tuple[float, float]]:
    half = LIDAR_HOLE_SPACING / 2
    return [
        (LIDAR_CENTER[0] + sx * half, LIDAR_CENTER[1] + sy * half)
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]


def build_lid() -> Part:
    lid = rounded_box(COLUMN_X, COLUMN_Y, LID_Z, COLUMN_CORNER)
    cut_z = Span(LID_Z.low - CUT, LID_Z.high + CUT)
    for x_pos, y_pos in INSERT_POINTS:
        lid -= vertical_cylinder(x_pos, y_pos, M3_CLEARANCE, cut_z)
    return lid - lidar_cable_slot(LID_Z)


def build_lidar_adapter() -> Part:
    z_span = Span(LID_Z.high, LIDAR_Z)
    cx, cy = LIDAR_CENTER
    adapter = rounded_box(
        centered(LIDAR_BASE, cx), centered(LIDAR_BASE, cy), z_span, LIDAR_BASE_CORNER
    )
    bar_x = centered(2 * (ADAPTER_SCREW_X + ADAPTER_EDGE), cx)
    adapter += rounded_box(bar_x, centered(ADAPTER_BAR_WIDTH, cy), z_span, ADAPTER_EDGE)
    lidar_screw = Rot(180, 0, 0) * countersink(ADAPTER_THICKNESS, M25_CLEARANCE, M25_FLAT_HEAD)
    for x_pos, y_pos in lidar_hole_points():
        adapter -= Pos(x_pos, y_pos, z_span.low) * lidar_screw
    cut_z = Span(z_span.low - CUT, z_span.high + CUT)
    for x_pos, y_pos in ADAPTER_SCREW_POINTS:
        adapter -= vertical_cylinder(x_pos, y_pos, M3_CLEARANCE, cut_z)
    return adapter - lidar_cable_slot(z_span)


def build_tray(base_z: float = TRAY_Z_WITH_LIDAR) -> Part:
    cx, cy = COLUMN_CENTER
    floor_z = Span(base_z, base_z + TRAY_FLOOR)
    tray = vertical_cylinder(cx, cy, 2 * TRAY_RADIUS, floor_z)
    rim_z = Span(floor_z.high - CUT / 2, floor_z.high + TRAY_RIM_HEIGHT)
    tray += vertical_cylinder(cx, cy, 2 * TRAY_RADIUS, rim_z) - vertical_cylinder(
        cx, cy, 2 * (TRAY_RADIUS - TRAY_WALL), Span(rim_z.low - CUT, rim_z.high + CUT)
    )
    tray_screw = countersink(TRAY_FLOOR, M3_CLEARANCE, M3_FLAT_HEAD)
    for x_pos, y_pos in MOUNT_POINTS:
        tray -= Pos(x_pos, y_pos, floor_z.high) * tray_screw
    return tray


# ---------------- stand-ins (not printed) ----------------
def build_lidar() -> Part:
    base_z = Span(LIDAR_Z, LIDAR_Z + LIDAR_BASE_HEIGHT)
    base = rounded_box(
        centered(LIDAR_BASE, LIDAR_CENTER[0]),
        centered(LIDAR_BASE, LIDAR_CENTER[1]),
        base_z,
        LIDAR_BASE_CORNER,
    )
    enclosure_z = Span(base_z.high, LIDAR_Z + LIDAR_HEIGHT)
    return base + vertical_cylinder(*LIDAR_CENTER, LIDAR_ENCLOSURE_DIAMETER, enclosure_z)


def build_standoff(x_pos: float, y_pos: float) -> Part:
    corner_radius = STANDOFF_ACROSS_FLATS / math.sqrt(3)
    hexagon = extrude(RegularPolygon(corner_radius, 6), STANDOFF_LENGTH)
    return Pos(x_pos, y_pos, LID_Z.high) * hexagon


def build_standoffs() -> list[Part]:
    return [build_standoff(x_pos, y_pos) for x_pos, y_pos in MOUNT_POINTS]


def build_acrylic() -> Part:
    return plate_outline(Span(-PLATE.PLATE_THICKNESS, 0))


def build_tank_cable() -> Part:
    return vertical_cylinder(
        *cable_bore_center(), TANK_CABLE_DIAMETER, Span(-CUT, FLOOR_TOP + TANK_CABLE_RISE)
    )


def build_lidar_cable() -> Part:
    """Lidar cable coming down through the lid slot (stand-in, it then runs to the ESP32)."""
    slot_y = DOOR_Y.high + LIDAR_CABLE_SLOT[1] / 2
    z_span = Span(LID_Z.low - LIDAR_CABLE_DROP, LIDAR_Z)
    return vertical_cylinder(LIDAR_CABLE_SLOT_X, slot_y, LIDAR_CABLE_DIAMETER, z_span)


def build_usb_plug() -> Part:
    """USB cable plugged into the ESP32, out through the door notch."""
    width, height = USB_PLUG
    component = COMPONENTS["esp32"]
    y_span = Span(COLUMN_Y.low - 2 * USB_PLUG[0], COMPONENT_REAR_Y)
    return box_between(centered(width, component.x_center), y_span, centered(height, USB_PORT_Z))


SCANNER_FIXED = ("bracket", "servo", "tied_cable")
SCANNER_TURNING = (
    "head",
    "horn",
    "anchor_pcb",
    "anchor_shield",
    "anchor_connector",
    "antenna_patches",
    "plug",
    "cable",
)


def scanner_builders() -> dict[str, Callable[[], Part]]:
    every = {**SCANNER.PRINTED_PARTS, **SCANNER.STAND_INS}
    return {name: every[name] for name in (*SCANNER_FIXED, *SCANNER_TURNING)}


def place_scanner_part(name: str, part: Part, swing_deg: float = 0.0) -> Part:
    turned = Rot(0, 0, swing_deg) * part if name in SCANNER_TURNING else part
    return Pos(SCANNER_PLACEMENT.x, SCANNER_PLACEMENT.y, FLOOR_TOP) * turned


# ---------------- export ----------------
PRINTED_PARTS: dict[str, Callable[[], Part]] = {
    "body": build_body,
    "lid": build_lid,
    "lidar_adapter": build_lidar_adapter,
    "tray": build_tray,
    "drawer_lower": build_drawer_lower,
    "drawer_upper": build_drawer_upper,
    "door": build_door,
}
# Print orientation, where it is not the assembly orientation: the door lies flat on its
# outer face, magnet pockets up.
PRINT_ROTATIONS: dict[str, Rot] = {"door": Rot(90, 0, 0)}


def to_bed(part: Part) -> Part:
    box = part.bounding_box()
    return Pos(-box.center().X, -box.center().Y, -box.min.Z) * part


def print_pose(name: str) -> Part:
    part = PRINTED_PARTS[name]()
    rotation = PRINT_ROTATIONS.get(name)
    return to_bed(rotation * part if rotation else part)


def export(part: Part, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    export_stl(part, str(path))


def export_assembly() -> None:
    folder = EXPORT_DIR / "assembly"
    for stale in folder.glob("*.stl"):
        stale.unlink()
    pieces: dict[str, Part] = {name: builder() for name, builder in PRINTED_PARTS.items()}
    pieces["tray_no_lidar"] = build_tray(TRAY_Z_WITHOUT_LIDAR)
    pieces["lidar"] = build_lidar()
    pieces["standoffs"] = Part(children=build_standoffs())
    pieces["acrylic"] = build_acrylic()
    pieces["tank_cable"] = build_tank_cable()
    pieces["usb_plug"] = build_usb_plug()
    pieces["lidar_cable"] = build_lidar_cable()
    for name in COMPONENTS:
        pieces[name] = build_component(name)
    for name, builder in scanner_builders().items():
        pieces[f"scanner_{name}"] = place_scanner_part(name, builder())
    for name, part in pieces.items():
        export(part, folder / f"{name}.stl")


def export_print_parts() -> None:
    folder = EXPORT_DIR / "print"
    for stale in folder.glob("*.stl"):
        stale.unlink()
    for name in PRINTED_PARTS:
        part = print_pose(name)
        export(part, folder / f"{name}.stl")
        size = part.bounding_box().size
        logger.info("%s: %.1f x %.1f x %.1f mm", name, size.X, size.Y, size.Z)


def log_layout() -> None:
    placement = SCANNER_PLACEMENT
    logger.info("front edge: %s", FRONT_EDGE)
    logger.info(
        "scanner axis x=%.2f y=%.2f, slot offsets %.2f / %.2f (max %.1f)",
        placement.x,
        placement.y,
        *placement.slot_offsets,
        SCANNER.SLOT_TRAVEL / 2,
    )
    logger.info("column y=%.2f..%.2f, lid top z=%.2f", COLUMN_Y.low, COLUMN_Y.high, LID_Z.high)
    logger.info(
        "lidar scan plane z=%.2f, tray z=%.2f (no lidar %.2f)",
        LIDAR_SCAN_Z,
        TRAY_Z_WITH_LIDAR,
        TRAY_Z_WITHOUT_LIDAR,
    )


def write_layout() -> None:
    """Numbers the viewer needs, so it never hard-codes them."""
    layout = {
        "front_edge": str(FRONT_EDGE),
        "scanner_axis": [SCANNER_PLACEMENT.x, SCANNER_PLACEMENT.y, FLOOR_TOP],
        "lidar_scan_z": LIDAR_SCAN_Z,
        "standoff_length": STANDOFF_LENGTH,
        "tray_rim_top_with_lidar": TRAY_Z_WITH_LIDAR + TRAY_FLOOR + TRAY_RIM_HEIGHT,
        "tray_rim_top_without_lidar": TRAY_Z_WITHOUT_LIDAR + TRAY_FLOOR + TRAY_RIM_HEIGHT,
        "drawer_travel": DRAWER_TRAVEL,
        "drawer_of": {name: component.drawer for name, component in COMPONENTS.items()},
    }
    (EXPORT_DIR / "layout.json").write_text(json.dumps(layout, indent=2) + "\n")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("build123d").setLevel(logging.WARNING)
    log_layout()
    export_print_parts()
    export_assembly()
    write_layout()


if __name__ == "__main__":
    main()
