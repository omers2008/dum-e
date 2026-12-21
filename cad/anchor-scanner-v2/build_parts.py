# /// script
# requires-python = ">=3.12"
# dependencies = ["build123d==0.13.0"]
# ///
"""Car-mounted UWB anchor scanner v2: open slide-in frame on an SG90, small bracket.

Assembly frame: Z up, Z=0 is the top of the car plate, the servo spline is on the Z axis
and the anchor's antenna face points at +Y (the car's forward direction). The head
(frame, horn adapter and hanger clip, one part) turns with the servo; the bracket holds
the servo by its tabs and screws to the car plate.

Anchor numbers: MaUWB_AOA Gen2 Anchor datasheet (39 x 30 x 5 including the back shield,
2 mm holes 2.2 mm up at 9 and 30 mm) and the user's photos (two patches on the front,
T-shaped shield and a side-entry 4-pin connector on the back). Servo and horn numbers
reuse ../elevator-base-v2/servo_parts.py. The car is a stand-in shaped after the user's
reference photo, only for the viewer and the clearance checks.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    Cone,
    Cylinder,
    Part,
    Pos,
    Rot,
    Sketch,
    export_stl,
    extrude,
    fillet,
)
from build123d import Circle as SketchCircle
from build123d import Polygon as SketchPolygon

logger = logging.getLogger(__name__)

EXPORT_DIR = Path(__file__).parent / "exports"
BOTTOM_ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)
CUT_MARGIN = 1.0

# Anchor (datasheet + photos).
ANCHOR_WIDTH = 39.0
ANCHOR_HEIGHT = 30.0
ANCHOR_THICKNESS = 5.0
ANCHOR_HOLE_DIAMETER = 2.0
ANCHOR_HOLE_UP = 2.2
ANCHOR_HOLES_FROM_LEFT = (9.0, 30.0)
# Not dimensioned in the datasheet: assumed PCB thickness, the rest of the 5 mm is the shield.
PCB_THICKNESS = 1.6
# Back-view footprints (x from the back-view left edge, t from the top edge), in mm.
SHIELD_TOP_X = (3.2, 33.6)
SHIELD_TOP_T = (5.6, 18.6)
SHIELD_STEM_X = (12.0, 25.8)
SHIELD_STEM_T = (18.6, 29.4)
CONNECTOR_X = (0.0, 4.6)
CONNECTOR_T = (21.7, 30.0)
PATCH_CENTERS_FROM_LEFT = (11.1, 27.9)
PATCH_CENTER_T = 11.0
PATCH_WIDTH = 7.8
PATCH_HEIGHT = 10.7
PATCH_THICKNESS = 0.1
# Assumed 4-pin 1.25 mm plug (GH / MX1.25 class), entering sideways from the board edge.
PLUG_LENGTH = 7.0
PLUG_WIDTH = 6.6
PLUG_HEIGHT = 4.0

# SG90 (user measurements in elevator-base-v2, MCAD Tower Pro SG90 for the rest).
# Scanning needs the 180 deg positional type; the dimensions are the same.
SERVO_TOTAL_HEIGHT = 30.0
SERVO_TAB_UNDERSIDE = 15.46
SERVO_TAB_THICKNESS = 2.5
SERVO_SHAFT_FROM_END = 6.78
SERVO_BODY_LENGTH = 22.8
SERVO_BODY_WIDTH = 12.2
SERVO_BODY_HEIGHT = 22.7
SERVO_TAB_SPAN = 32.2
SERVO_TAB_HOLE_INSET = 2.35
SERVO_CAP_DIAMETER = 11.8
SERVO_CAP_HEIGHT = 4.0
SERVO_BUMP_REACH = 8.8
SERVO_BUMP_DIAMETER = 5.0
SERVO_SPLINE_DIAMETER = 4.8
# Assumed: the SG90 wire leaves the far end low, below this height over the servo bottom.
SERVO_WIRE_EXIT_HEIGHT = 9.0

# Stock double-arm horn (user measurements; the top height is an assumption).
HORN_LENGTH = 31.96
HORN_TIP_WIDTH = 3.9
HORN_ROOT_WIDTH = 5.22
HORN_HUB_DIAMETER = 6.86
HORN_ARM_THICKNESS = 1.5
HORN_HEIGHT = 3.79
HORN_TOP_ABOVE_SPLINE = 0.8

# Frame fits and walls.
GROOVE_CLEARANCE = 0.15
EDGE_CLEARANCE = 0.2
GRIP = 1.5
LIP_THICKNESS = 1.2
SIDE_WALL = 2.0
BOARD_ABOVE_RAILS = 2.0
PLUG_CLEARANCE = 0.3
WALL_BEHIND_PLUG = 1.0
# Plug top sits 7.45 mm above the board bottom; 0.55 mm over that lets it in sideways but
# blocks the plugged board from lifting.
PLUG_WINDOW_HEIGHT = 8.0
BACK_LIP_CLEARANCE = 0.4

# Horn adapter (the slab under the frame).
HORN_POCKET_CLEARANCE = 0.3
HORN_SCREW_ACCESS = 5.2
ADAPTER_ABOVE_HORN = 2.5
ADAPTER_WALL = 1.6

# Hanger clip, top view: a round ring split at the back by a gap narrower than a wire, its
# bore flared at both ends so the cable slides through without a sharp edge. Far enough
# behind the axis that the hanging cable clears the servo's top bump.
CLIP_CENTER_Y = -10.5
RING_BORE = 4.0
RING_WALL = 1.6
RING_FLARE = 0.6
CLIP_LIP_GAP = 1.0

# Anchor cable stand-in: a 2.6 mm bundle of the 4 wires.
CABLE_BUNDLE = 2.6
CABLE_PAST_PLUG = 1.5
CABLE_ABOVE_CLIP = 1.5
CABLE_TAIL_Y = -45.0

# Strain relief: a rib on the back of the servo table. Its ring catches the slack loop
# from the head clip low enough to stay under the turning head and horn; below it a zip tie
# clamps the cable to the rib, so pulls from the car side stop there. Placed a little to -X
# so the loop clears the servo's gear bump at -90 deg.
RELIEF_CENTER_X = -5.0
RELIEF_CHANNEL_Y = -15.5
RELIEF_TOP_Z = 28.0
RELIEF_CHANNEL_HEIGHT = 8.0
RELIEF_WALL_OVERLAP = 1.0
ZIP_SLOT_WALL = 2.0
ZIP_SLOT_DEPTH = 2.0
ZIP_SLOT_HEIGHT = 3.5
ZIP_SLOT_Z = 10.0
# Cable left free between the head clip and the relief clip (covers the +-90 deg swing).
CABLE_LOOP_LENGTH = 25.0

# Bracket.
FOOT_LENGTH = 70.0
FOOT_WIDTH = 20.0
FOOT_THICKNESS = 3.0
FOOT_CORNER_RADIUS = 4.0
SLOT_SPACING = 54.0
SLOT_TRAVEL = 8.0
M3_CLEARANCE = 3.4
SERVO_ABOVE_FOOT = 0.5
TABLE_MARGIN = 1.0
TABLE_SIDE_WALL = 2.5
SERVO_POCKET_CLEARANCE = 0.3
WIRE_SLOT_WIDTH = 5.0
M2_PILOT = 1.6
M2_PILOT_DEPTH = 6.0

# Car stand-in (shaped after the reference photo, not measured).
CAR_PLATE_WIDTH = 130.0
CAR_PLATE_LENGTH = 230.0
CAR_PLATE_THICKNESS = 2.0
CAR_PLATE_CORNER = 12.0
CAR_FRONT_MARGIN = 30.0
WHEEL_DIAMETER = 65.0
WHEEL_WIDTH = 26.0
WHEEL_GAP = 3.0
WHEEL_Y = (-10.0, -160.0)
MOTOR_HEIGHT = 18.0
MOTOR_WIDTH = 22.0
MOTOR_INNER_X = 4.0
CONTROLLER_SIZE = (90.0, 60.0)
CONTROLLER_CENTER_Y = -80.0
CONTROLLER_STANDOFF = 8.0
CONTROLLER_BOARD_THICKNESS = 1.6
CONTROLLER_PARTS = (60.0, 45.0, 12.0)
BATTERY_SIZE = (36.0, 72.0, 36.0)
BATTERY_CENTER_Y = -160.0


@dataclass(frozen=True)
class Span:
    """Closed interval on one axis."""

    low: float
    high: float

    @property
    def size(self) -> float:
        return self.high - self.low

    @property
    def middle(self) -> float:
        return (self.low + self.high) / 2


def centered(width: float, middle: float = 0.0) -> Span:
    return Span(middle - width / 2, middle + width / 2)


def span_between(first: float, second: float) -> Span:
    return Span(min(first, second), max(first, second))


def box_between(x_span: Span, y_span: Span, z_span: Span) -> Part:
    return Pos(x_span.middle, y_span.middle, z_span.middle) * Box(
        x_span.size, y_span.size, z_span.size
    )


def vertical_cylinder(x_pos: float, y_pos: float, diameter: float, z_span: Span) -> Part:
    return Pos(x_pos, y_pos, z_span.low) * Cylinder(diameter / 2, z_span.size, align=BOTTOM_ALIGN)


def union(parts: list[Part]) -> Part:
    result = parts[0]
    for part in parts[1:]:
        result += part
    return result


# Servo stack (assembly frame): the servo hangs by its tabs on the bracket table.
SERVO_BOTTOM_Z = FOOT_THICKNESS + SERVO_ABOVE_FOOT
TAB_BOTTOM_Z = SERVO_BOTTOM_Z + SERVO_TAB_UNDERSIDE
TAB_TOP_Z = TAB_BOTTOM_Z + SERVO_TAB_THICKNESS
SERVO_BODY_TOP_Z = SERVO_BOTTOM_Z + SERVO_BODY_HEIGHT
CAP_TOP_Z = SERVO_BODY_TOP_Z + SERVO_CAP_HEIGHT
SPLINE_TOP_Z = SERVO_BOTTOM_Z + SERVO_TOTAL_HEIGHT
HORN_TOP_Z = SPLINE_TOP_Z + HORN_TOP_ABOVE_SPLINE
HORN_BOTTOM_Z = HORN_TOP_Z - HORN_HEIGHT
# Body runs toward -X from the spline; the wire leaves at that far end.
SERVO_NEAR_END_X = SERVO_SHAFT_FROM_END
SERVO_FAR_END_X = SERVO_NEAR_END_X - SERVO_BODY_LENGTH
SERVO_BODY_CENTER_X = (SERVO_NEAR_END_X + SERVO_FAR_END_X) / 2
TAB_OVERHANG = (SERVO_TAB_SPAN - SERVO_BODY_LENGTH) / 2
SERVO_TAB_HOLES_X = (
    SERVO_FAR_END_X - TAB_OVERHANG + SERVO_TAB_HOLE_INSET,
    SERVO_NEAR_END_X + TAB_OVERHANG - SERVO_TAB_HOLE_INSET,
)
BUMP_CENTER_X = -(SERVO_BUMP_REACH - SERVO_BUMP_DIAMETER / 2)

# Head stack: the horn arm sits flush with the head underside, the board on the slab.
HEAD_BOTTOM_Z = HORN_TOP_Z - HORN_ARM_THICKNESS
BOARD_BOTTOM_Z = HORN_TOP_Z + ADAPTER_ABOVE_HORN
BOARD_TOP_Z = BOARD_BOTTOM_Z + ANCHOR_HEIGHT
RAIL_TOP_Z = BOARD_TOP_Z - BOARD_ABOVE_RAILS
SLAB_Z = Span(HEAD_BOTTOM_Z, BOARD_BOTTOM_Z)
RAIL_Z = Span(BOARD_BOTTOM_Z, RAIL_TOP_Z)
BOARD_Z = Span(BOARD_BOTTOM_Z, BOARD_TOP_Z)

# Board placement: the PCB is centered on the axis, shield and connector sit behind it.
BOARD_HALF_WIDTH = ANCHOR_WIDTH / 2
PCB_Y = centered(PCB_THICKNESS)
BACK_PARTS_Y = Span(PCB_Y.high - ANCHOR_THICKNESS, PCB_Y.low)
GROOVE_FLOOR_X = BOARD_HALF_WIDTH + EDGE_CLEARANCE
LIP_INNER_X = BOARD_HALF_WIDTH - GRIP
FRAME_HALF_WIDTH = GROOVE_FLOOR_X + SIDE_WALL
FRONT_LIP_Y = Span(PCB_Y.high + GROOVE_CLEARANCE, PCB_Y.high + GROOVE_CLEARANCE + LIP_THICKNESS)
BACK_LIP_Y = Span(PCB_Y.low - GROOVE_CLEARANCE - LIP_THICKNESS, PCB_Y.low - GROOVE_CLEARANCE)
CONNECTOR_Z_MIDDLE = BOARD_TOP_Z - (CONNECTOR_T[0] + CONNECTOR_T[1]) / 2
PLUG_X = Span(-BOARD_HALF_WIDTH - PLUG_LENGTH, -BOARD_HALF_WIDTH)
PLUG_Y = centered(PLUG_HEIGHT, BACK_PARTS_Y.middle)
PLUG_Z = centered(PLUG_WIDTH, CONNECTOR_Z_MIDDLE)
FRAME_Y = Span(PLUG_Y.low - PLUG_CLEARANCE - WALL_BEHIND_PLUG, FRONT_LIP_Y.high)
HORN_POCKET_HALF = HORN_HUB_DIAMETER / 2 + HORN_POCKET_CLEARANCE
SLAB_Y = Span(FRAME_Y.low, max(FRAME_Y.high, HORN_POCKET_HALF + ADAPTER_WALL))

# Bracket footprint, centered on the servo body.
TABLE_X = Span(
    SERVO_FAR_END_X - TAB_OVERHANG - TABLE_MARGIN, SERVO_NEAR_END_X + TAB_OVERHANG + TABLE_MARGIN
)
TABLE_Y = centered(SERVO_BODY_WIDTH + 2 * TABLE_SIDE_WALL)

# Slack loop ends: under the head clip (turns with the head) and on top of the relief clip.
LOOP_START = (0.0, CLIP_CENTER_Y, HEAD_BOTTOM_Z - CABLE_BUNDLE / 2)
LOOP_END = (RELIEF_CENTER_X, RELIEF_CHANNEL_Y, RELIEF_TOP_Z + CABLE_BUNDLE / 2)

# Car stand-in layout.
CAR_PLATE_Y = Span(CAR_FRONT_MARGIN - CAR_PLATE_LENGTH, CAR_FRONT_MARGIN)
WHEEL_CENTER_X = CAR_PLATE_WIDTH / 2 + WHEEL_GAP + WHEEL_WIDTH / 2
WHEEL_AXLE_Z = -CAR_PLATE_THICKNESS - MOTOR_HEIGHT / 2
GROUND_Z = WHEEL_AXLE_Z - WHEEL_DIAMETER / 2


def back_view_x(x_back: float) -> float:
    """Back-view left edge is -X in the model (the front faces +Y)."""
    return -BOARD_HALF_WIDTH + x_back


def from_top_z(t_from_top: float) -> float:
    return BOARD_TOP_Z - t_from_top


def back_footprint(x_back: tuple[float, float], t_from_top: tuple[float, float]) -> Part:
    x_span = Span(back_view_x(x_back[0]), back_view_x(x_back[1]))
    z_span = Span(from_top_z(t_from_top[1]), from_top_z(t_from_top[0]))
    return box_between(x_span, BACK_PARTS_Y, z_span)


def horn_outline(growth: float) -> Sketch:
    """Top view of the double-arm horn: hub circle plus two tapered, round-tipped arms."""
    hub_radius = HORN_HUB_DIAMETER / 2 + growth
    root_half = HORN_ROOT_WIDTH / 2 + growth
    tip_radius = HORN_TIP_WIDTH / 2 + growth
    tip_center = HORN_LENGTH / 2 - HORN_TIP_WIDTH / 2
    # Counter-clockwise so the face normal is +Z and fuses with the circles.
    arms = SketchPolygon(
        (-tip_center, -tip_radius),
        (-hub_radius, -root_half),
        (hub_radius, -root_half),
        (tip_center, -tip_radius),
        (tip_center, tip_radius),
        (hub_radius, root_half),
        (-hub_radius, root_half),
        (-tip_center, tip_radius),
        align=None,
    )
    outline = arms + SketchCircle(hub_radius)
    for side in (1, -1):
        outline += Pos(side * tip_center, 0) * SketchCircle(tip_radius)
    return outline


def build_rails() -> Part:
    """Side walls with front lips on both edges; only +X gets a back lip, since the
    connector on the -X back corner has to slide down past that edge."""
    rails = []
    for side in (1, -1):
        rails.append(
            box_between(
                span_between(side * GROOVE_FLOOR_X, side * FRAME_HALF_WIDTH), FRAME_Y, RAIL_Z
            )
        )
        rails.append(
            box_between(
                span_between(side * LIP_INNER_X, side * GROOVE_FLOOR_X), FRONT_LIP_Y, RAIL_Z
            )
        )
    rails.append(box_between(Span(LIP_INNER_X, GROOVE_FLOOR_X), BACK_LIP_Y, RAIL_Z))
    return union(rails)


def build_bottom_lips() -> Part:
    """Front lip along the whole bottom edge; back lip only where the shield stem and the
    connector leave room."""
    lip_z = Span(BOARD_BOTTOM_Z, BOARD_BOTTOM_Z + GRIP)
    back_segments = (
        Span(
            back_view_x(CONNECTOR_X[1] + BACK_LIP_CLEARANCE),
            back_view_x(SHIELD_STEM_X[0] - BACK_LIP_CLEARANCE),
        ),
        Span(back_view_x(SHIELD_STEM_X[1] + BACK_LIP_CLEARANCE), GROOVE_FLOOR_X),
    )
    lips = [box_between(centered(2 * GROOVE_FLOOR_X), FRONT_LIP_Y, lip_z)]
    lips.extend(box_between(segment, BACK_LIP_Y, lip_z) for segment in back_segments)
    return union(lips)


RING_OUTER = RING_BORE + 2 * RING_WALL


def bore_flares(center_x: float, center_y: float, z_span: Span) -> Part:
    """45 deg countersinks at both ends of a ring bore."""
    bore_radius = RING_BORE / 2
    flare_radius = bore_radius + RING_FLARE + CUT_MARGIN
    height = RING_FLARE + CUT_MARGIN
    cone = Cone(bore_radius, flare_radius, height, align=BOTTOM_ALIGN)
    top = Pos(center_x, center_y, z_span.high - RING_FLARE) * cone
    bottom = Pos(center_x, center_y, z_span.low + RING_FLARE) * Rot(X=180) * cone
    return top + bottom


def ring_clip(center_x: float, center_y: float, z_span: Span, attach_y: float) -> Part:
    """Vertical round ring split at the back (-Y), on a neck reaching forward to attach_y."""
    through = Span(z_span.low - CUT_MARGIN, z_span.high + CUT_MARGIN)
    ring = vertical_cylinder(center_x, center_y, RING_OUTER, z_span)
    ring += box_between(centered(RING_OUTER, center_x), Span(center_y, attach_y), z_span)
    ring -= vertical_cylinder(center_x, center_y, RING_BORE, through)
    ring -= bore_flares(center_x, center_y, z_span)
    gap_y = Span(center_y - RING_OUTER / 2 - CUT_MARGIN, center_y)
    return ring - box_between(centered(CLIP_LIP_GAP, center_x), gap_y, through)


def build_clip() -> Part:
    """Hanger ring on the back of the slab, centered on the rotation axis."""
    return ring_clip(0, CLIP_CENTER_Y, SLAB_Z, FRAME_Y.low + CUT_MARGIN)


def build_head() -> Part:
    """Horn adapter slab, open slide-in frame and hanger clip in one part."""
    head = box_between(centered(2 * FRAME_HALF_WIDTH), SLAB_Y, SLAB_Z)
    head += build_rails() + build_bottom_lips() + build_clip()
    # Plug window in the -X side wall: the plug goes in sideways after the board is
    # seated, and then stops the board from lifting out.
    window_x = Span(-FRAME_HALF_WIDTH - CUT_MARGIN, -GROOVE_FLOOR_X + CUT_MARGIN)
    window_y = Span(PLUG_Y.low - PLUG_CLEARANCE, PLUG_Y.high + PLUG_CLEARANCE)
    head -= box_between(
        window_x, window_y, Span(BOARD_BOTTOM_Z, BOARD_BOTTOM_Z + PLUG_WINDOW_HEIGHT)
    )
    horn_pocket = extrude(horn_outline(HORN_POCKET_CLEARANCE), HORN_ARM_THICKNESS + CUT_MARGIN)
    head -= Pos(0, 0, HEAD_BOTTOM_Z - CUT_MARGIN) * horn_pocket
    # Screw access straight down the axis, also notching the bottom front lip.
    access_z = Span(HEAD_BOTTOM_Z - CUT_MARGIN, BOARD_BOTTOM_Z + GRIP + CUT_MARGIN)
    return head - vertical_cylinder(0, 0, HORN_SCREW_ACCESS, access_z)


def slot_cut(center_x: float) -> Part:
    """M3 slot along X, so the bracket can follow the car plate's hole spacing."""
    z_span = Span(-CUT_MARGIN, FOOT_THICKNESS + CUT_MARGIN)
    half_travel = SLOT_TRAVEL / 2
    slot = box_between(centered(SLOT_TRAVEL, center_x), centered(M3_CLEARANCE), z_span)
    for end_x in (center_x - half_travel, center_x + half_travel):
        slot += vertical_cylinder(end_x, 0, M3_CLEARANCE, z_span)
    return slot


def build_servo_table() -> Part:
    """Table the servo hangs in by its tabs, with a body pocket, wire slot and M2 pilots."""
    table = box_between(TABLE_X, TABLE_Y, Span(0, TAB_BOTTOM_Z))
    pocket_x = Span(
        SERVO_FAR_END_X - SERVO_POCKET_CLEARANCE, SERVO_NEAR_END_X + SERVO_POCKET_CLEARANCE
    )
    pocket_y = centered(SERVO_BODY_WIDTH + 2 * SERVO_POCKET_CLEARANCE)
    table -= box_between(pocket_x, pocket_y, Span(FOOT_THICKNESS, TAB_BOTTOM_Z + CUT_MARGIN))
    wire_slot_z = Span(FOOT_THICKNESS, SERVO_BOTTOM_Z + SERVO_WIRE_EXIT_HEIGHT)
    table -= box_between(
        Span(TABLE_X.low - CUT_MARGIN, pocket_x.low + CUT_MARGIN),
        centered(WIRE_SLOT_WIDTH),
        wire_slot_z,
    )
    for hole_x in SERVO_TAB_HOLES_X:
        table -= vertical_cylinder(
            hole_x, 0, M2_PILOT, Span(TAB_BOTTOM_Z - M2_PILOT_DEPTH, TAB_BOTTOM_Z + CUT_MARGIN)
        )
    return table


def build_strain_relief() -> Part:
    """Rib on the table's back: ring on top, zip-tie slot below where the cable runs down
    the rib's back face to the car plate."""
    channel_z = Span(RELIEF_TOP_Z - RELIEF_CHANNEL_HEIGHT, RELIEF_TOP_Z)
    attach_y = TABLE_Y.low + RELIEF_WALL_OVERLAP
    relief = ring_clip(RELIEF_CENTER_X, RELIEF_CHANNEL_Y, channel_z, attach_y)
    rib_x = centered(RING_OUTER, RELIEF_CENTER_X)
    rib_face_y = RELIEF_CHANNEL_Y + RING_BORE / 2
    relief += box_between(rib_x, Span(rib_face_y, attach_y), Span(0, channel_z.low))
    zip_y = Span(rib_face_y + ZIP_SLOT_WALL, rib_face_y + ZIP_SLOT_WALL + ZIP_SLOT_DEPTH)
    zip_x = Span(rib_x.low - CUT_MARGIN, rib_x.high + CUT_MARGIN)
    return relief - box_between(zip_x, zip_y, centered(ZIP_SLOT_HEIGHT, ZIP_SLOT_Z))


def build_bracket() -> Part:
    """Foot with two M3 slots under the servo table, strain-relief rib behind it."""
    foot = box_between(
        centered(FOOT_LENGTH, SERVO_BODY_CENTER_X), centered(FOOT_WIDTH), Span(0, FOOT_THICKNESS)
    )
    bracket = fillet(foot.edges().filter_by(Axis.Z), FOOT_CORNER_RADIUS) + build_servo_table()
    bracket += build_strain_relief()
    for side in (1, -1):
        bracket -= slot_cut(SERVO_BODY_CENTER_X + side * SLOT_SPACING / 2)
    return bracket


def build_anchor_pcb() -> Part:
    pcb = box_between(centered(ANCHOR_WIDTH), PCB_Y, BOARD_Z)
    for from_left in ANCHOR_HOLES_FROM_LEFT:
        hole_x = back_view_x(from_left)
        pcb -= (
            Pos(hole_x, 0, BOARD_BOTTOM_Z + ANCHOR_HOLE_UP)
            * Rot(X=90)
            * Cylinder(ANCHOR_HOLE_DIAMETER / 2, PCB_THICKNESS + 2 * CUT_MARGIN)
        )
    return pcb


def build_anchor_shield() -> Part:
    return back_footprint(SHIELD_TOP_X, SHIELD_TOP_T) + back_footprint(SHIELD_STEM_X, SHIELD_STEM_T)


def build_anchor_connector() -> Part:
    return back_footprint(CONNECTOR_X, CONNECTOR_T)


def build_antenna_patches() -> Part:
    patch_z = centered(PATCH_HEIGHT, from_top_z(PATCH_CENTER_T))
    patch_y = Span(PCB_Y.high, PCB_Y.high + PATCH_THICKNESS)
    return union(
        [
            box_between(centered(PATCH_WIDTH, back_view_x(center)), patch_y, patch_z)
            for center in PATCH_CENTERS_FROM_LEFT
        ]
    )


def build_plug() -> Part:
    """Stand-in plug on the connector, sticking out past the -X board edge."""
    return box_between(PLUG_X, PLUG_Y, PLUG_Z)


def build_cable() -> Part:
    """Anchor cable: out of the plug, down, back to the clip, along the slab's back and
    down through the clip, ending where the slack loop starts."""
    half = CABLE_BUNDLE / 2
    bend_x = PLUG_X.low - CABLE_PAST_PLUG
    route_z = BOARD_BOTTOM_Z + CABLE_ABOVE_CLIP + half
    plug_y = PLUG_Y.middle
    return union(
        [
            box_between(
                Span(bend_x - half, PLUG_X.low),
                centered(CABLE_BUNDLE, plug_y),
                centered(CABLE_BUNDLE, PLUG_Z.middle),
            ),
            box_between(
                centered(CABLE_BUNDLE, bend_x),
                centered(CABLE_BUNDLE, plug_y),
                Span(route_z - half, PLUG_Z.middle + half),
            ),
            box_between(
                centered(CABLE_BUNDLE, bend_x),
                Span(CLIP_CENTER_Y - half, plug_y + half),
                centered(CABLE_BUNDLE, route_z),
            ),
            box_between(
                Span(bend_x - half, half),
                centered(CABLE_BUNDLE, CLIP_CENTER_Y),
                centered(CABLE_BUNDLE, route_z),
            ),
            box_between(
                centered(CABLE_BUNDLE),
                centered(CABLE_BUNDLE, CLIP_CENTER_Y),
                Span(LOOP_START[2], route_z + half),
            ),
        ]
    )


def build_tied_cable() -> Part:
    """From the relief clip down the rib's back face (zip-tied) and back along the plate."""
    half = CABLE_BUNDLE / 2
    loop_x, loop_y, loop_z = LOOP_END
    return box_between(
        centered(CABLE_BUNDLE, loop_x), centered(CABLE_BUNDLE, loop_y), Span(0, loop_z)
    ) + box_between(
        centered(CABLE_BUNDLE, loop_x), Span(CABLE_TAIL_Y, loop_y + half), Span(0, CABLE_BUNDLE)
    )


def build_servo() -> Part:
    body_y = centered(SERVO_BODY_WIDTH)
    servo = box_between(
        Span(SERVO_FAR_END_X, SERVO_NEAR_END_X), body_y, Span(SERVO_BOTTOM_Z, SERVO_BODY_TOP_Z)
    )
    servo += box_between(
        Span(SERVO_FAR_END_X - TAB_OVERHANG, SERVO_NEAR_END_X + TAB_OVERHANG),
        body_y,
        Span(TAB_BOTTOM_Z, TAB_TOP_Z),
    )
    for hole_x in SERVO_TAB_HOLES_X:
        servo -= vertical_cylinder(
            hole_x, 0, ANCHOR_HOLE_DIAMETER, Span(TAB_BOTTOM_Z - CUT_MARGIN, TAB_TOP_Z + CUT_MARGIN)
        )
    top = Span(SERVO_BODY_TOP_Z, CAP_TOP_Z)
    servo += vertical_cylinder(0, 0, SERVO_CAP_DIAMETER, top)
    servo += vertical_cylinder(BUMP_CENTER_X, 0, SERVO_BUMP_DIAMETER, top)
    return servo + vertical_cylinder(0, 0, SERVO_SPLINE_DIAMETER, Span(CAP_TOP_Z, SPLINE_TOP_Z))


def build_horn() -> Part:
    arm_bottom = HORN_TOP_Z - HORN_ARM_THICKNESS
    horn = vertical_cylinder(0, 0, HORN_HUB_DIAMETER, Span(HORN_BOTTOM_Z, HORN_TOP_Z))
    return horn + Pos(0, 0, arm_bottom) * extrude(horn_outline(0), HORN_ARM_THICKNESS)


def build_car_plate() -> Part:
    plate = box_between(centered(CAR_PLATE_WIDTH), CAR_PLATE_Y, Span(-CAR_PLATE_THICKNESS, 0))
    return fillet(plate.edges().filter_by(Axis.Z), CAR_PLATE_CORNER)


def build_car_wheels() -> Part:
    return union(
        [
            Pos(side * WHEEL_CENTER_X, wheel_y, WHEEL_AXLE_Z)
            * Rot(Y=90)
            * Cylinder(WHEEL_DIAMETER / 2, WHEEL_WIDTH)
            for side in (1, -1)
            for wheel_y in WHEEL_Y
        ]
    )


def build_car_motors() -> Part:
    motor_z = Span(-CAR_PLATE_THICKNESS - MOTOR_HEIGHT, -CAR_PLATE_THICKNESS)
    outer_x = CAR_PLATE_WIDTH / 2 + WHEEL_GAP
    return union(
        [
            box_between(
                span_between(side * MOTOR_INNER_X, side * outer_x),
                centered(MOTOR_WIDTH, wheel_y),
                motor_z,
            )
            for side in (1, -1)
            for wheel_y in WHEEL_Y
        ]
    )


def build_car_controller() -> Part:
    board_z = Span(CONTROLLER_STANDOFF, CONTROLLER_STANDOFF + CONTROLLER_BOARD_THICKNESS)
    width, length = CONTROLLER_SIZE
    board = box_between(centered(width), centered(length, CONTROLLER_CENTER_Y), board_z)
    parts_width, parts_length, parts_height = CONTROLLER_PARTS
    parts = box_between(
        centered(parts_width),
        centered(parts_length, CONTROLLER_CENTER_Y),
        Span(board_z.high, board_z.high + parts_height),
    )
    return board + parts


def build_car_battery() -> Part:
    width, length, height = BATTERY_SIZE
    return box_between(centered(width), centered(length, BATTERY_CENTER_Y), Span(0, height))


def to_bed(part: Part) -> Part:
    return Pos(0, 0, -part.bounding_box().min.Z) * part


PRINTED_PARTS = {"head": build_head, "bracket": build_bracket}
STAND_INS = {
    "anchor_pcb": build_anchor_pcb,
    "anchor_shield": build_anchor_shield,
    "anchor_connector": build_anchor_connector,
    "antenna_patches": build_antenna_patches,
    "plug": build_plug,
    "cable": build_cable,
    "tied_cable": build_tied_cable,
    "servo": build_servo,
    "horn": build_horn,
    "car_plate": build_car_plate,
    "car_wheels": build_car_wheels,
    "car_motors": build_car_motors,
    "car_controller": build_car_controller,
    "car_battery": build_car_battery,
}


def export_part(part: Part, name: str) -> None:
    export_stl(part, str(EXPORT_DIR / f"{name}.stl"))
    size = part.bounding_box().size
    logger.info("%s: %.1f x %.1f x %.1f mm", name, size.X, size.Y, size.Z)


def log_layout() -> None:
    logger.info("servo bottom z=%.2f, tabs z=%.2f..%.2f", SERVO_BOTTOM_Z, TAB_BOTTOM_Z, TAB_TOP_Z)
    logger.info("cap top z=%.2f, spline top z=%.2f", CAP_TOP_Z, SPLINE_TOP_Z)
    logger.info("horn z=%.2f..%.2f", HORN_BOTTOM_Z, HORN_TOP_Z)
    logger.info(
        "head z=%.2f..%.2f, board z=%.2f..%.2f",
        HEAD_BOTTOM_Z,
        RAIL_TOP_Z,
        BOARD_Z.low,
        BOARD_Z.high,
    )
    logger.info(
        "frame y=%.2f..%.2f, slab y=%.2f..%.2f", FRAME_Y.low, FRAME_Y.high, SLAB_Y.low, SLAB_Y.high
    )
    logger.info("ground z=%.2f", GROUND_Z)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    (EXPORT_DIR / "assembly").mkdir(parents=True, exist_ok=True)
    log_layout()
    for name, builder in {**PRINTED_PARTS, **STAND_INS}.items():
        export_stl(builder(), str(EXPORT_DIR / "assembly" / f"{name}.stl"))
    for name, builder in PRINTED_PARTS.items():
        export_part(to_bed(builder()), f"{name}_print")


if __name__ == "__main__":
    main()
