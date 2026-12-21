# /// script
# requires-python = ">=3.12"
# dependencies = ["build123d==0.13.0"]
# ///
"""Waiter body, capsule variation: the B3 core with a crown, a serving platter and a lidar pod.

A variation on the usual serving robot: white body, dark crown band, one round platter on top.
The B3 column, drawers, door, floor and scanner are reused as they are (loaded from
../waiter-body-b3/build_parts.py, not copied). New here:

- crown: replaces the B3 lid. A hollow dark band that flares at about 45 deg from the column
  top to a 130 mm deck. Four screws down tubes inside it go into the B3 corbel inserts.
- platter: a 180 mm serving plate screwed to the crown deck, with a low rim and a higher
  backrest at the rear, which stops cups sliding back when the robot pulls away.
- lidar pod: a small block on the platter's front rim. The RPLIDAR C1 sits on it, with its
  scan plane just above the rim. Food is behind the lidar, so the front half of the scan
  stays clear; tall items on the platter hide part of the rear half.

Same frame as B3: Z up, Z=0 is the top of the acrylic plate, origin at the plate center,
+Y is the tank's front. Numbers marked ASSUMED are not measured yet; README.md lists them.
"""

import importlib.util
import json
import logging
import math
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Protocol

from build123d import (
    Circle,
    Cone,
    Part,
    Plane,
    Polygon,
    Pos,
    RectangleRounded,
    Rot,
    export_stl,
    extrude,
    loft,
)

logger = logging.getLogger(__name__)

HERE = Path(__file__).parent
EXPORT_DIR = HERE / "exports"
CAD_DIR = HERE.parent


def load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


B3 = load_module("waiter_b3_parts", CAD_DIR / "waiter-body-b3" / "build_parts.py")
Span = B3.Span


class SpanLike(Protocol):
    """Type of B3's Span, which mypy cannot see through the dynamic import."""

    @property
    def low(self) -> float: ...

    @property
    def high(self) -> float: ...

    @property
    def size(self) -> float: ...

    @property
    def middle(self) -> float: ...


CUT = B3.CUT
CENTER_X, CENTER_Y = B3.COLUMN_CENTER

# Crown (replaces the B3 lid; sits on the column wall top).
CROWN_Z = Span(B3.COLUMN_HEIGHT, B3.COLUMN_HEIGHT + 32.0)
CROWN_RADIUS = 65.0
CROWN_DECK = 3.0
CROWN_INNER_RADIUS = 58.0  # cavity under the deck: about a 3 mm wall on the flare
CROWN_TUBE = 11.0  # screw tubes down to the corbel inserts
CROWN_SCREW_BORE = 8.0  # room for an M3 pan head and the screwdriver
CROWN_SCREW_SEAT = 4.0  # material under the head, above the corbel
PLATTER_SCREW_RADIUS = 50.0
PLATTER_SCREW_ANGLES = (45.0, 135.0, 225.0, 315.0)
INSERT_BOSS = 8.5
INSERT_BOSS_DROP = 8.0  # below the deck
CABLE_WINDOW = (14.0, 9.0)  # front of the crown flare; the lidar plug passes through it

# Platter.
PLATTER_RADIUS = 90.0
PLATTER_FLOOR = 3.0
PLATTER_WALL = 2.5
PLATTER_RIM = 12.0  # above the floor top
BACKREST_HEIGHT = 28.0  # above the floor top; stays under the tilted scan plane
BACKREST_ARC = 100.0  # degrees, centered on the rear
PLATTER_Z = Span(CROWN_Z.high, CROWN_Z.high + PLATTER_FLOOR)

# Lidar pod: a block on the front rim, the lidar centered over the rim.
POD_SIZE = 58.0
POD_CORNER = 5.0
POD_ABOVE_RIM = 1.0
POD_SKIN = 3.0  # under the lidar; the M2.5 screws pass through it from below
POD_SCREW_BORE = 8.0  # counterbore from below: M2.5 pan head plus the screwdriver
POD_CABLE_SLOT = (14.0, 9.0)
POD_CABLE_SLOT_OFFSET = -17.0  # ASSUMED: where the C1's cable leaves its base, towards the crown
LIDAR_SCREW_LENGTH = 6.0  # M2.5 x 6 pan head: 3 mm of thread in the lidar
LIDAR_CENTER = (CENTER_X, CENTER_Y + PLATTER_RADIUS)
LIDAR_Z = PLATTER_Z.high + PLATTER_RIM + POD_ABOVE_RIM
LIDAR_SCAN_Z = LIDAR_Z + B3.LIDAR_SCAN_HEIGHT

# Food stand-ins, same as the lidar-top study.
CUP = (48.0, 60.0, 80.0)  # base diameter, top diameter, height
DISH = (68.0, 3.0)  # diameter, thickness
FOOD_BALL = 28.0
FOOD_ZONE_HEIGHT = 86.0  # 80 mm cup plus room to lift it out
CUP_AT = (-30.0, -35.0)  # from the platter center, for the viewer
DISH_AT = (30.0, 10.0)

PLATE_TOP_ABOVE_FLOOR = 81.8  # ASSUMED, from the lidar-top tank model: plate top above ground


def as_part(shape: object) -> Part:
    """B3's builders come through a dynamic import, so mypy sees what they return as Any."""
    if not isinstance(shape, Part):
        raise TypeError(f"expected a Part, got {type(shape).__name__}")
    return shape


def polar(radius: float, angle_deg: float) -> tuple[float, float]:
    angle = math.radians(angle_deg)
    return CENTER_X + radius * math.cos(angle), CENTER_Y + radius * math.sin(angle)


def platter_screw_points() -> list[tuple[float, float]]:
    return [polar(PLATTER_SCREW_RADIUS, angle) for angle in PLATTER_SCREW_ANGLES]


def lidar_hole_points() -> list[tuple[float, float]]:
    half = B3.LIDAR_HOLE_SPACING / 2
    cx, cy = LIDAR_CENTER
    return [(cx + sx * half, cy + sy * half) for sx in (-1, 1) for sy in (-1, 1)]


def disc(radius: float, z_span: SpanLike) -> Part:
    return as_part(B3.vertical_cylinder(CENTER_X, CENTER_Y, 2 * radius, z_span))


# ---------------- crown ----------------
def crown_shape(width: float, depth: float, corner: float, z_span: SpanLike, radius: float) -> Part:
    bottom = Pos(CENTER_X, CENTER_Y, z_span.low) * RectangleRounded(width, depth, corner)
    top = Pos(CENTER_X, CENTER_Y, z_span.high) * Circle(radius)
    return loft([bottom, top])


def crown_cavity() -> Part:
    deck_low = CROWN_Z.high - CROWN_DECK
    corner = B3.COLUMN_CORNER - B3.WALL
    flare = crown_shape(
        B3.INTERIOR_X.size,
        B3.INTERIOR_Y.size,
        corner,
        Span(CROWN_Z.low, deck_low),
        CROWN_INNER_RADIUS,
    )
    # Carries the cavity out through the bottom face, so the cut leaves no zero-thickness skin.
    through = B3.rounded_box(
        B3.INTERIOR_X, B3.INTERIOR_Y, Span(CROWN_Z.low - CUT, CROWN_Z.low + CUT), corner
    )
    return as_part(flare + through)


def crown_tubes() -> Part:
    tube_z = Span(CROWN_Z.low, CROWN_Z.high - CROWN_DECK / 2)
    return Part(
        children=[
            B3.vertical_cylinder(x_pos, y_pos, CROWN_TUBE, tube_z)
            for x_pos, y_pos in B3.MOUNT_POINTS
        ]
    )


def insert_bosses() -> Part:
    deck_low = CROWN_Z.high - CROWN_DECK
    boss_z = Span(deck_low - INSERT_BOSS_DROP, deck_low + CUT / 2)
    return Part(
        children=[
            B3.vertical_cylinder(x_pos, y_pos, INSERT_BOSS, boss_z)
            for x_pos, y_pos in platter_screw_points()
        ]
    )


def crown_cuts() -> Part:
    seat_top = CROWN_Z.low + CROWN_SCREW_SEAT
    cuts = []
    for x_pos, y_pos in B3.MOUNT_POINTS:
        cuts.append(
            B3.vertical_cylinder(x_pos, y_pos, B3.M3_CLEARANCE, Span(CROWN_Z.low - CUT, seat_top))
        )
        cuts.append(
            B3.vertical_cylinder(x_pos, y_pos, CROWN_SCREW_BORE, Span(seat_top, CROWN_Z.high + CUT))
        )
    insert_z = Span(CROWN_Z.high - B3.M3_INSERT_DEPTH, CROWN_Z.high + CUT)
    cuts.extend(
        B3.vertical_cylinder(x_pos, y_pos, B3.M3_INSERT_HOLE, insert_z)
        for x_pos, y_pos in platter_screw_points()
    )
    cuts.append(
        B3.box_between(
            B3.centered(CABLE_WINDOW[0], CENTER_X),
            Span(B3.COLUMN_Y.high, CENTER_Y + CROWN_RADIUS + CUT),
            cable_window_z(),
        )
    )
    return Part(children=cuts)


def build_crown() -> Part:
    outer = crown_shape(B3.COLUMN_WIDTH, B3.COLUMN_DEPTH, B3.COLUMN_CORNER, CROWN_Z, CROWN_RADIUS)
    crown = outer - crown_cavity() + crown_tubes() + insert_bosses()
    return crown - crown_cuts()


# ---------------- platter ----------------
def rear_wedge(z_span: SpanLike) -> Part:
    reach = 3 * PLATTER_RADIUS
    angles = (270.0 - BACKREST_ARC / 2, 270.0, 270.0 + BACKREST_ARC / 2)
    points = [(CENTER_X, CENTER_Y), *(polar(reach, angle) for angle in angles)]
    return Pos(0, 0, z_span.low) * extrude(Plane.XY * Polygon(*points, align=None), z_span.size)


def rim_wall(height: float) -> Part:
    z_span = Span(PLATTER_Z.high - CUT / 2, PLATTER_Z.high + height)
    hollow = Span(z_span.low - CUT, z_span.high + CUT)
    return disc(PLATTER_RADIUS, z_span) - disc(PLATTER_RADIUS - PLATTER_WALL, hollow)


def pod_block() -> Part:
    cx, cy = LIDAR_CENTER
    return as_part(
        B3.rounded_box(
            B3.centered(POD_SIZE, cx),
            B3.centered(POD_SIZE, cy),
            Span(PLATTER_Z.low, LIDAR_Z),
            POD_CORNER,
        )
    )


def pod_cable_slot() -> Part:
    slot_w, slot_d = POD_CABLE_SLOT
    cx, cy = LIDAR_CENTER
    return as_part(
        B3.rounded_box(
            B3.centered(slot_w, cx),
            B3.centered(slot_d, cy + POD_CABLE_SLOT_OFFSET),
            Span(PLATTER_Z.low - CUT, LIDAR_Z + CUT),
            2.0,
        )
    )


def platter_cuts() -> Part:
    cuts = [pod_cable_slot()]
    platter_screw = B3.countersink(PLATTER_FLOOR, B3.M3_CLEARANCE, B3.M3_FLAT_HEAD)
    cuts.extend(
        Pos(x_pos, y_pos, PLATTER_Z.high) * platter_screw for x_pos, y_pos in platter_screw_points()
    )
    skin_low = LIDAR_Z - POD_SKIN
    for x_pos, y_pos in lidar_hole_points():
        cuts.append(
            B3.vertical_cylinder(
                x_pos, y_pos, B3.M25_CLEARANCE, Span(skin_low - CUT, LIDAR_Z + CUT)
            )
        )
        cuts.append(
            B3.vertical_cylinder(x_pos, y_pos, POD_SCREW_BORE, Span(PLATTER_Z.low - CUT, skin_low))
        )
    return Part(children=cuts)


def build_platter() -> Part:
    backrest_z = Span(PLATTER_Z.high - CUT, PLATTER_Z.high + BACKREST_HEIGHT + CUT)
    platter = disc(PLATTER_RADIUS, PLATTER_Z) + rim_wall(PLATTER_RIM)
    platter += rim_wall(BACKREST_HEIGHT) & rear_wedge(backrest_z)
    return platter + pod_block() - platter_cuts()


# ---------------- stand-ins (not printed) ----------------
def build_lidar() -> Part:
    cx, cy = LIDAR_CENTER
    base_z = Span(LIDAR_Z, LIDAR_Z + B3.LIDAR_BASE_HEIGHT)
    base = B3.rounded_box(
        B3.centered(B3.LIDAR_BASE, cx),
        B3.centered(B3.LIDAR_BASE, cy),
        base_z,
        B3.LIDAR_BASE_CORNER,
    )
    enclosure_z = Span(base_z.high, LIDAR_Z + B3.LIDAR_HEIGHT)
    return as_part(base + B3.vertical_cylinder(cx, cy, B3.LIDAR_ENCLOSURE_DIAMETER, enclosure_z))


def food_floor_point(offset: tuple[float, float]) -> tuple[float, float]:
    return CENTER_X + offset[0], CENTER_Y + offset[1]


def build_cup() -> Part:
    base, top, height = CUP
    x_pos, y_pos = food_floor_point(CUP_AT)
    return Pos(x_pos, y_pos, PLATTER_Z.high) * Cone(
        base / 2, top / 2, height, align=B3.BOTTOM_ALIGN
    )


def build_dish() -> Part:
    diameter, thickness = DISH
    x_pos, y_pos = food_floor_point(DISH_AT)
    dish_z = Span(PLATTER_Z.high, PLATTER_Z.high + thickness)
    ball_z = Span(dish_z.high, dish_z.high + FOOD_BALL / 2)
    dish = B3.vertical_cylinder(x_pos, y_pos, diameter, dish_z)
    return as_part(dish + B3.vertical_cylinder(x_pos, y_pos, FOOD_BALL, ball_z))


def cable_window_z() -> SpanLike:
    window_top = CROWN_Z.high - CROWN_DECK - 1.0
    window: SpanLike = Span(window_top - CABLE_WINDOW[1], window_top)
    return window


def build_lidar_cable_top() -> Part:
    """Lidar cable from the pod slot, under the platter, in through the crown window."""
    cx, cy = LIDAR_CENTER
    slot_y = cy + POD_CABLE_SLOT_OFFSET
    run_z = cable_window_z().middle
    radius = B3.LIDAR_CABLE_DIAMETER / 2
    drop = B3.vertical_cylinder(cx, slot_y, B3.LIDAR_CABLE_DIAMETER, Span(run_z - radius, LIDAR_Z))
    run_y = Span(B3.COLUMN_Y.high + 2.0, slot_y)
    run = B3.horizontal_hole_y(cx, run_y, run_z, B3.LIDAR_CABLE_DIAMETER)
    return as_part(drop + run)


def build_food_zone() -> Part:
    """Everywhere food may stand: the platter's inside, up to the cup height, minus the pod."""
    zone_z = Span(PLATTER_Z.high, PLATTER_Z.high + FOOD_ZONE_HEIGHT)
    cx, cy = LIDAR_CENTER
    pod_room = B3.box_between(
        B3.centered(POD_SIZE + 2, cx),
        B3.centered(POD_SIZE + 2, cy),
        Span(zone_z.low - CUT, zone_z.high + CUT),
    )
    return as_part(disc(PLATTER_RADIUS - PLATTER_WALL, zone_z) - pod_room)


# ---------------- export ----------------
PRINTED_PARTS: dict[str, Callable[[], Part]] = {
    "body": B3.build_body,
    "crown": build_crown,
    "platter": build_platter,
    "drawer_lower": B3.build_drawer_lower,
    "drawer_upper": B3.build_drawer_upper,
    "door": B3.build_door,
}
# The crown prints deck down, so its flare and cavity both narrow going up.
PRINT_ROTATIONS: dict[str, Rot] = {"door": Rot(90, 0, 0), "crown": Rot(180, 0, 0)}


def print_pose(name: str) -> Part:
    part = PRINTED_PARTS[name]()
    rotation = PRINT_ROTATIONS.get(name)
    return as_part(B3.to_bed(rotation * part if rotation else part))


def export(part: Part, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    export_stl(part, str(path))


def assembly_pieces() -> dict[str, Part]:
    pieces: dict[str, Part] = {name: builder() for name, builder in PRINTED_PARTS.items()}
    pieces["lidar"] = build_lidar()
    pieces["acrylic"] = B3.build_acrylic()
    pieces["tank_cable"] = B3.build_tank_cable()
    pieces["usb_plug"] = B3.build_usb_plug()
    pieces["lidar_cable"] = B3.build_lidar_cable()
    pieces["lidar_cable_top"] = build_lidar_cable_top()
    pieces["cup"] = build_cup()
    pieces["dish"] = build_dish()
    pieces["food_zone"] = build_food_zone()
    for name in B3.COMPONENTS:
        pieces[name] = B3.build_component(name)
    for name, builder in B3.scanner_builders().items():
        pieces[f"scanner_{name}"] = B3.place_scanner_part(name, builder())
    return pieces


def export_assembly() -> None:
    folder = EXPORT_DIR / "assembly"
    for stale in folder.glob("*.stl"):
        stale.unlink()
    for name, part in assembly_pieces().items():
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


def key_heights() -> dict[str, float]:
    lidar_top = LIDAR_Z + B3.LIDAR_HEIGHT
    return {
        "crown_top": CROWN_Z.high,
        "platter_floor_top": PLATTER_Z.high,
        "rim_top": PLATTER_Z.high + PLATTER_RIM,
        "backrest_top": PLATTER_Z.high + BACKREST_HEIGHT,
        "lidar_scan": LIDAR_SCAN_Z,
        "lidar_top": lidar_top,
        "robot_height_from_floor": lidar_top + PLATE_TOP_ABOVE_FLOOR,
        "scan_height_from_floor": LIDAR_SCAN_Z + PLATE_TOP_ABOVE_FLOOR,
    }


def write_layout() -> None:
    """Numbers the viewer needs, so it never hard-codes them."""
    layout = {
        "front_edge": str(B3.FRONT_EDGE),
        "scanner_axis": [B3.SCANNER_PLACEMENT.x, B3.SCANNER_PLACEMENT.y, B3.FLOOR_TOP],
        "lidar_center": [*LIDAR_CENTER, LIDAR_Z],
        "lidar_scan_z": LIDAR_SCAN_Z,
        "drawer_travel": B3.DRAWER_TRAVEL,
        "drawer_of": {name: component.drawer for name, component in B3.COMPONENTS.items()},
        "heights": key_heights(),
    }
    (EXPORT_DIR / "layout.json").write_text(json.dumps(layout, indent=2) + "\n")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("build123d").setLevel(logging.WARNING)
    logger.info("front edge: %s", B3.FRONT_EDGE)
    for name, height in key_heights().items():
        logger.info("%s: %.1f", name, height)
    export_print_parts()
    export_assembly()
    write_layout()


if __name__ == "__main__":
    main()
