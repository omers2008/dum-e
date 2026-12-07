"""Shield PCB generator: parts placed from layout.py, nets read from the schematic's netlist.

Writes the project footprints (table_remote.pretty), fp-lib-table and table-remote.kicad_pcb,
then has kicad-cli re-save the board in KiCad's own format. route_pcb.py adds the tracks.
Run after gen_schematic.py and check_netlist.py: uv run --python 3.12 gen_pcb.py
"""

import logging
import math
import re
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import layout
from check_netlist import run_kicad
from design import ESP32_BOARD_PINS
from sexpr import Node, child, children, find_block, parse

LOGGER = logging.getLogger("gen_pcb")

HERE = Path(__file__).resolve().parent
PROJECT = "table-remote"
BOARD = HERE / f"{PROJECT}.kicad_pcb"
NETLIST = HERE / "exports" / f"{PROJECT}.net"
LIBRARY = "table_remote"
PRETTY = HERE / f"{LIBRARY}.pretty"
KICAD_FOOTPRINTS = Path.home() / "Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
FORMAT_VERSION = "20260206"
BOARD_OFFSET = (80.0, 70.0)  # where shield (0, 0) lands on the KiCad page: board mid-sheet

KS_FOOTPRINT = "KS5016_Shield_Headers"
KS_SOURCE = ("Module", "Arduino_UNO_R3")
TAG_FOOTPRINT = "MaUWB_Gen2_Tag_PowerOnly"
TAG_PAD_SIZE = (2.0, 0.8)  # 0.8 tall leaves 0.47 to the neighbour pin's castellation
TAG_PAD_OUTSIDE = 1.3  # how far a tag pad reaches out past the module edge, for the iron
SW_PIN_PITCH = 5.0  # Button_Switch_THT:SW_PUSH-12mm: pin 1 at y 0, pin 2 at y 5
C1_PIN_PITCH, C2_PIN_PITCH = 2.0, 5.0
J2_ROTATION = 90.0  # turns the header's +y pin row to +x, so pins run Y, X, B, V, G rightwards
HOLE_GROUPS = {  # layout item name -> head or standoff radius (drawn as the courtyard)
    "H KS": layout.M3_HEAD_R,
    "Screen standoff hole": layout.M2_STANDOFF_R,
    "H joystick": layout.M3_HEAD_R,
    "H case": layout.M3_HEAD_R,
}
FAB_OUTLINES = ("Screen board", "Joystick module")
COURTYARD_MARGIN = 0.25
FAB_WIDTH, SILK_WIDTH, EDGE_WIDTH, COURTYARD_WIDTH = 0.1, 0.12, 0.1, 0.05
KEEPOUT_PAD_GAP = 0.2  # tag keep-out stops this far short of its power pads
ESP32_ANTENNA_L, ESP32_KEEPOUT_MARGIN = 6.5, 2.0  # WROOM-32 antenna end of the 25.5 mm module
COPPER_LAYERS = ("F.Cu", "B.Cu")
HOLE_KEEPOUT_GAP = 0.2  # copper keeps this far outside a screw head, standoff or spacer
CIRCLE_SIDES = 16  # hole keep-outs are polygons; 16 sides stay within 2 % of the circle
TAG_VIA_INSET = 1.6  # pad 16 via, from the tag's right edge: 0.5 mm clear of the pad
GROUND_POUR = ("GND", "B.Cu")  # net and layer of the copper fill route_pcb.py has KiCad pour
POUR_CLEARANCE, POUR_MIN_WIDTH, POUR_SPOKE_WIDTH = 0.5, 0.25, 0.5
TAG_VIA_WINDOW = 0.8  # half-size of the tag-body keep-out gap the via and its stub sit in
TAG_EDGE_GAP = 0.5  # keep-out strip past the tag's castellated edges, beyond the pad overhang
# Pin names as printed on each module, pin 1 first: the paper check compares them by eye.
J1_LABELS = ("GND", "VCC", "SCL", "SDA", "RST", "DC", "CS", "BL")
J2_LABELS = ("Y", "X", "B", "V", "G")
LABEL_SIZE, LABEL_GAP = 0.8, 1.4  # label text height; pad centre to the label's near end

UUID_RE = re.compile(r'\(uuid "[^"]*"\)')
AT_RE = re.compile(r"\(at (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)")
HEADER_LINE_RE = re.compile(r"^\t\((?:version|generator|generator_version) [^\n]*\n", re.M)
PAD_RE = re.compile(r'\(pad "([^"]*)"')

Point = tuple[float, float]


def number(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def new_uuid() -> str:
    return f'(uuid "{uuid.uuid4()}")'


def stroke(width: float) -> str:
    return f"(stroke (width {number(width)}) (type solid))"


def font(size: float, justify: str = "") -> str:
    thickness = number(size * 0.15)
    aligned = f" (justify {justify})" if justify else ""
    return (f"(effects (font (size {number(size)} {number(size)}) (thickness {thickness}))"
            f"{aligned})")


# ---------------------------------------------------------------- netlist


@dataclass(frozen=True)
class Component:
    reference: str
    value: str
    footprint: str
    symbol_uuid: str


def _field(node: Node, head: str) -> str:
    return str(child(node, head)[1])


def read_components(netlist: Node) -> dict[str, Component]:
    return {
        _field(comp, "ref"): Component(_field(comp, "ref"), _field(comp, "value"),
                                       _field(comp, "footprint"), _field(comp, "tstamps"))
        for comp in children(child(netlist, "components"), "comp")
    }


def read_pad_nets(netlist: Node) -> dict[str, dict[str, str]]:
    """Reference -> {pad number -> net name}, net names exactly as the schematic names them."""
    pads: dict[str, dict[str, str]] = {}
    for net in children(child(netlist, "nets"), "net"):
        for node in children(net, "node"):
            pads.setdefault(_field(node, "ref"), {})[_field(node, "pin")] = _field(net, "name")
    return pads


# ---------------------------------------------------------------- project footprints


def fp_property(name: str, value: str, at: Point, layer: str, hidden: bool = False) -> str:
    hide = " (hide yes)" if hidden else ""
    return (f'\t(property "{name}" "{value}" (at {number(at[0])} {number(at[1])} 0) '
            f'(layer "{layer}"){hide} {new_uuid()} {font(1.0)})')


def fp_rect(start: Point, end: Point, layer: str, width: float) -> str:
    return (f"\t(fp_rect (start {number(start[0])} {number(start[1])}) "
            f"(end {number(end[0])} {number(end[1])}) {stroke(width)} (fill no) "
            f'(layer "{layer}") {new_uuid()})')


def fp_circle(centre: Point, radius: float, layer: str, width: float) -> str:
    cx, cy = centre
    return (f"\t(fp_circle (center {number(cx)} {number(cy)}) (end {number(cx + radius)} "
            f'{number(cy)}) {stroke(width)} (fill no) (layer "{layer}") {new_uuid()})')


def fp_text(text: str, at: Point, layer: str, size: float, justify: str = "") -> str:
    return (f'\t(fp_text user "{text}" (at {number(at[0])} {number(at[1])} 0) '
            f'(layer "{layer}") {new_uuid()} {font(size, justify)})')


def kicad_mod(name: str, descr: str, attr: str, body: list[str], label_y: float,
              label_layer: str = "F.SilkS") -> str:
    lines = [
        f'(footprint "{name}"',
        f"\t(version {FORMAT_VERSION})",
        '\t(generator "gen_pcb")',
        '\t(layer "F.Cu")',
        f'\t(descr "{descr}")',
        fp_property("Reference", "REF**", (0.0, label_y), label_layer),
        fp_property("Value", name, (0.0, label_y + 1.5), "F.Fab", hidden=True),
        f"\t(attr {attr})",
        *body,
        ")",
    ]
    return "\n".join(lines) + "\n"


def tht_pad(pad_number: str, shape: str, at: Point, size: float, drill: float) -> str:
    return (f'\t(pad "{pad_number}" thru_hole {shape} (at {number(at[0])} {number(at[1])}) '
            f'(size {number(size)} {number(size)}) (drill {number(drill)}) '
            f'(layers "*.Cu" "*.Mask") {new_uuid()})')


def ks_footprint() -> str:
    """KiCad's UNO pads, transposed: the KS5016 is that footprint's mirror (paper-checked)."""
    library, name = KS_SOURCE
    source = parse((KICAD_FOOTPRINTS / f"{library}.pretty" / f"{name}.kicad_mod").read_text())
    pads = []
    for pad in children(source, "pad"):
        fx, fy = (float(str(value)) for value in child(pad, "at")[1:3])
        size = float(str(child(pad, "size")[1]))
        drill = float(str(child(pad, "drill")[1]))
        pads.append(tht_pad(str(pad[1]), str(pad[3]), (fy, fx), size, drill))
    x0, y0, x1, y1 = layout.UNO_BOARD
    rows = [((0.0, 0.0), (0.0, 35.56)), ((48.26, -9.14), (48.26, 35.56))]
    margin = layout.PITCH / 2 + COURTYARD_MARGIN
    courtyards = [fp_rect((ax - margin, ay - margin), (bx + margin, by + margin), "F.CrtYd",
                          COURTYARD_WIDTH) for (ax, ay), (bx, by) in rows]
    body = [fp_rect((y0, x0), (y1, x1), "F.Fab", FAB_WIDTH),
            fp_text("KS5016 below", (24.0, 0.0), "F.Fab", 1.5), *courtyards, *pads]
    return kicad_mod(KS_FOOTPRINT, "Shield male headers onto a Keyestudio ESP32 PLUS (KS5016)",
                     "through_hole", body, -2.5)


def tag_footprint() -> str:
    """MaUWB Gen2 tag, origin at its antenna-end left corner, antenna towards -y (board back)."""
    pad_w, pad_h = TAG_PAD_SIZE
    inset = pad_w / 2 - TAG_PAD_OUTSIDE
    top_y = layout.TAG_L - layout.TAG_PAD_LAST
    bottom_y = layout.TAG_L - layout.TAG_PAD_FIRST
    left_x, right_x = inset, layout.TAG_W - inset
    pads = [("1", left_x, top_y), ("16", right_x, top_y), ("", left_x, bottom_y),
            ("", right_x, bottom_y)]
    pad_lines = [
        f'\t(pad "{pad_number}" smd rect (at {number(x)} {number(y)}) '
        f'(size {number(pad_w)} {number(pad_h)}) (layers "F.Cu" "F.Paste" "F.Mask") {new_uuid()})'
        for pad_number, x, y in pads
    ]
    reach = TAG_PAD_OUTSIDE + COURTYARD_MARGIN
    body = [
        fp_rect((0.0, 0.0), (layout.TAG_W, layout.TAG_L), "F.Fab", FAB_WIDTH),
        fp_rect((0.0, 0.0), (layout.TAG_W, layout.TAG_ANTENNA_L), "F.Fab", FAB_WIDTH),
        fp_text("ANTENNA", (layout.TAG_W / 2, layout.TAG_ANTENNA_L / 2), "F.Fab", 1.0),
        fp_text("1 GND", (1.2, top_y), "F.Fab", LABEL_SIZE, "left"),
        fp_text("16 3V3", (layout.TAG_W - 1.2, top_y), "F.Fab", LABEL_SIZE, "right"),
        fp_circle((-reach - 0.4, top_y), 0.3, "F.SilkS", SILK_WIDTH),
        fp_rect((-reach, -COURTYARD_MARGIN),
                (layout.TAG_W + reach, layout.TAG_L + COURTYARD_MARGIN), "F.CrtYd",
                COURTYARD_WIDTH),
        *pad_lines,
    ]
    return kicad_mod(TAG_FOOTPRINT, "MaUWB_AOA Gen2 tag, power pads 1 and 16 plus 2 holding pads",
                     "smd", body, layout.TAG_L + 1.5)


def hole_name(drill: float) -> str:
    return f"Hole_NPTH_{drill:.1f}mm"


def hole_footprint(drill: float, head_r: float) -> str:
    body = [
        fp_circle((0.0, 0.0), head_r, "F.CrtYd", COURTYARD_WIDTH),
        fp_circle((0.0, 0.0), head_r, "F.Fab", FAB_WIDTH),
        f'\t(pad "" np_thru_hole circle (at 0 0) (size {number(drill)} {number(drill)}) '
        f'(drill {number(drill)}) (layers "*.Cu" "*.Mask") {new_uuid()})',
    ]
    return kicad_mod(hole_name(drill), f"Screw hole, {drill} mm, no copper",
                     "board_only exclude_from_pos_files exclude_from_bom", body, head_r + 1.0,
                     label_layer="F.Fab")  # no silkscreen: a screw head covers it


# ---------------------------------------------------------------- placement


@dataclass(frozen=True)
class Placement:
    reference: str
    footprint: str  # "Library:Name"
    at: Point
    rotation: float = 0.0
    value: str = ""


def item_centres(items: list[layout.Item], name: str) -> list[Point]:
    return [item.shape.centre() for item in items if item.name == name]


def hole_placements(items: list[layout.Item]) -> Iterator[tuple[Placement, float]]:
    holes = [(item, HOLE_GROUPS[item.name]) for item in items if item.name in HOLE_GROUPS]
    for index, (item, head_r) in enumerate(holes, start=1):
        assert isinstance(item.shape, layout.Circle)
        drill = round(item.shape.r * 2, 2)
        value = "M2" if drill < layout.M3_DRILL else "M3"
        placement = Placement(f"H{index}", f"{LIBRARY}:{hole_name(drill)}", item.shape.centre(),
                              value=value)
        yield placement, head_r


def part_placements(items: list[layout.Item], m: dict[str, float]) -> list[Placement]:
    (j1_x, j1_y), = item_centres(items, "J1 pin 1")
    (j2_x, j2_y), = item_centres(items, "J2 pin 1")
    half_legs = m["btn_leg_x"] / 2
    buttons = [
        Placement(name.split()[0], "Button_Switch_THT:SW_PUSH-12mm",
                  (cx - half_legs, cy - SW_PIN_PITCH / 2))
        for name, (cx, cy) in layout.BUTTONS.items()
    ]
    c1_x, c1_y = layout.C1_CENTRE
    c2_x, c2_y = layout.C2_CENTRE
    return [
        Placement("U1", f"{LIBRARY}:{KS_FOOTPRINT}", layout.KS_ORIGIN),
        Placement("J1", "Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical",
                  (j1_x, j1_y)),
        Placement("J2", "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
                  (j2_x, j2_y), J2_ROTATION),
        *buttons,
        Placement("U2", f"{LIBRARY}:{TAG_FOOTPRINT}", layout.TAG_ORIGIN),
        Placement("C1", "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm", (c1_x - C1_PIN_PITCH / 2, c1_y)),
        Placement("C2", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
                  (c2_x - C2_PIN_PITCH / 2, c2_y)),
    ]


# ---------------------------------------------------------------- board text


def footprint_source(lib_id: str) -> str:
    library, name = lib_id.split(":")
    folder = PRETTY if library == LIBRARY else KICAD_FOOTPRINTS / f"{library}.pretty"
    return (folder / f"{name}.kicad_mod").read_text(encoding="utf-8")


def rotate_angles(text: str, rotation: float) -> str:
    """Pad and text angles in a board file are absolute, so the part's rotation is added."""

    def turn(match: re.Match[str]) -> str:
        angle = float(match.group(3) or 0.0) + rotation
        return f"(at {match.group(1)} {match.group(2)} {number(angle)})"

    return AT_RE.sub(turn, text) if rotation else text


def add_pad_nets(text: str, nets: Mapping[str, str]) -> str:
    pieces: list[str] = []
    cursor = 0
    for match in PAD_RE.finditer(text):
        net = nets.get(match.group(1))
        if net is None:
            continue
        close = match.start() + len(find_block(text[match.start():], "(pad ")) - 1
        pieces += [text[cursor:close], f' (net "{net}")']
        cursor = close
    return "".join(pieces) + text[cursor:]


def link_lines(component: Component | None) -> str:
    if component is None:
        return ""
    return (f'\t(path "/{component.symbol_uuid}")\n\t(sheetname "/")\n'
            f'\t(sheetfile "{PROJECT}.kicad_sch")\n')


def board_footprint(placement: Placement, component: Component | None,
                    nets: Mapping[str, str]) -> str:
    name = placement.footprint.split(":")[1]
    text = HEADER_LINE_RE.sub("", footprint_source(placement.footprint))
    text = rotate_angles(text, placement.rotation)
    text = text.replace(f'(footprint "{name}"', f'(footprint "{placement.footprint}"', 1)
    value = component.value if component else placement.value
    reference = f'(property "Reference" "{placement.reference}"'
    text = re.sub(r'\(property "Reference" "[^"]*"', reference, text, count=1)
    text = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{value}"', text, count=1)
    x, y = shield_to_page(placement.at)
    layer_line = '\t(layer "F.Cu")\n'
    where = text.index(layer_line) + len(layer_line)
    placed = f"\t(at {number(x)} {number(y)} {number(placement.rotation)})\n"
    text = text[:where] + placed + link_lines(component) + text[where:]
    return UUID_RE.sub(lambda _: new_uuid(), add_pad_nets(text, nets))


def shield_to_page(point: Point) -> Point:
    return point[0] + BOARD_OFFSET[0], point[1] + BOARD_OFFSET[1]


def xy(point: Point) -> str:
    x, y = shield_to_page(point)
    return f"{number(x)} {number(y)}"


def edge_line(start: Point, end: Point) -> str:
    return (f"\t(gr_line (start {xy(start)}) (end {xy(end)}) {stroke(EDGE_WIDTH)} "
            f'(layer "Edge.Cuts") {new_uuid()})')


def edge_arc(start: Point, centre: Point, end: Point) -> str:
    """Quarter-circle corner; its middle point lies on the diagonal away from the board."""
    mid_angle = math.atan2(start[1] + end[1] - 2 * centre[1], start[0] + end[0] - 2 * centre[0])
    radius = math.dist(start, centre)
    mid = (centre[0] + radius * math.cos(mid_angle), centre[1] + radius * math.sin(mid_angle))
    return (f"\t(gr_arc (start {xy(start)}) (mid {xy(mid)}) (end {xy(end)}) "
            f'{stroke(EDGE_WIDTH)} (layer "Edge.Cuts") {new_uuid()})')


def outline(notches: list[layout.Rect]) -> list[str]:
    """Same outline as layout.outline_path: notches on the back edge, three rounded corners."""
    jack, tag = notches
    r, w, d = layout.CORNER_R, layout.SHIELD_W, layout.SHIELD_D
    straight = [(r, 0.0), (jack.x0, 0.0), (jack.x0, jack.y1), (jack.x1, jack.y1), (jack.x1, 0.0),
                (tag.x0, 0.0), (tag.x0, tag.y1), (w, tag.y1), (w, d - r)]
    lines = [edge_line(a, b) for a, b in pairwise(straight)]
    lines += [
        edge_arc((w, d - r), (w - r, d - r), (w - r, d)),
        edge_line((w - r, d), (r, d)),
        edge_arc((r, d), (r, d - r), (0.0, d - r)),
        edge_line((0.0, d - r), (0.0, r)),
        edge_arc((0.0, r), (r, r), (r, 0.0)),
    ]
    return lines


@dataclass(frozen=True)
class Keepout:
    """A rule area: no tracks, vias or pour inside the polygon, on the given copper layers."""

    name: str
    polygon: list[Point]
    layers: tuple[str, ...] = COPPER_LAYERS


def keepout_zone(keepout: Keepout) -> str:
    points = " ".join(f"(xy {xy(point)})" for point in keepout.polygon)
    layers = " ".join(f'"{layer}"' for layer in keepout.layers)
    return (f'\t(zone (layers {layers}) {new_uuid()} (name "{keepout.name}") (hatch edge 0.5) '
            "(connect_pads (clearance 0)) (min_thickness 0.25) "
            "(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) "
            "(copperpour not_allowed) (footprints allowed)) "
            '(placement (enabled no) (sheetname "")) '
            "(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) "
            f"(polygon (pts {points})))")


def ground_pour() -> str:
    """Bottom-layer ground fill over the whole board; KiCad trims it to the edge and keep-outs.
    route_pcb.py fills it once the tracks are in."""
    net, layer = GROUND_POUR
    area = layout.Rect(0.0, 0.0, layout.SHIELD_W, layout.SHIELD_D)
    points = " ".join(f"(xy {xy(point)})" for point in corners(area))
    return (f'\t(zone (net "{net}") (layer "{layer}") {new_uuid()} (name "Ground pour") '
            f"(hatch edge 0.5) (connect_pads (clearance {number(POUR_CLEARANCE)})) "
            f"(min_thickness {number(POUR_MIN_WIDTH)}) "
            f"(fill (thermal_gap {number(POUR_CLEARANCE)}) "
            f"(thermal_bridge_width {number(POUR_SPOKE_WIDTH)})) (polygon (pts {points})))")


def corners(rect: layout.Rect) -> list[Point]:
    return [(rect.x0, rect.y0), (rect.x1, rect.y0), (rect.x1, rect.y1), (rect.x0, rect.y1)]


def tag_power_y() -> float:
    """Shield y of the tag's power pads (pins 1 and 16)."""
    return layout.TAG_ORIGIN[1] + layout.TAG_L - layout.TAG_PAD_LAST


def tag_power_via() -> Point:
    """Pad 16 is boxed in (board edge, antenna, pin 15), so it drops to the bottom layer through a
    tented via just inside the tag body, at the end of a short top-layer stub."""
    return layout.TAG_ORIGIN[0] + layout.TAG_W - TAG_VIA_INSET, tag_power_y()


def circle_polygon(centre: Point, radius: float) -> list[Point]:
    cx, cy = centre
    steps = [2 * math.pi * index / CIRCLE_SIDES for index in range(CIRCLE_SIDES)]
    return [(cx + radius * math.cos(angle), cy + radius * math.sin(angle)) for angle in steps]


def tag_antenna_bottom() -> float:
    """Where the antenna keep-out stops: just short of the power pads."""
    return tag_power_y() - TAG_PAD_SIZE[1] / 2 - KEEPOUT_PAD_GAP


def tag_body_polygon() -> list[Point]:
    """Top copper under the tag body and along both long edges, where its unused castellations
    sit, less a window for the pad 16 via and its stub. Pad 1 leaves to the left between this
    and the antenna area."""
    x0, y0 = layout.TAG_ORIGIN[0], tag_antenna_bottom()
    x1, y1 = x0 + layout.TAG_W, layout.TAG_ORIGIN[1] + layout.TAG_L
    via_x, via_y = tag_power_via()
    window_x, window_y = via_x - TAG_VIA_WINDOW, via_y + TAG_VIA_WINDOW
    reach = TAG_PAD_OUTSIDE + TAG_EDGE_GAP
    return [(x0, y0), (window_x, y0), (window_x, window_y), (x1 + reach, window_y),
            (x1 + reach, y1), (x0 - reach, y1), (x0 - reach, window_y), (x0, window_y)]


def keepouts(items: list[layout.Item]) -> list[Keepout]:
    """No tracks, vias or pour: by the tag antenna (and the 8 mm the floorplan keeps metal away
    from it), over the ESP32 module's own antenna 10 mm below the shield, under every screw head,
    standoff and spacer (both sides), and on top copper under the tag body."""
    antenna = layout.Rect(layout.TAG_ORIGIN[0] - layout.ANTENNA_CLEARANCE, 0.0, layout.SHIELD_W,
                          tag_antenna_bottom())
    fx0, fy0, fx1, fy1 = layout.ESP32_MODULE_FP
    esp = layout.ks_rect(fx1 - ESP32_ANTENNA_L, fy0, fx1, fy1)
    margin = ESP32_KEEPOUT_MARGIN
    esp_area = layout.Rect(esp.x0 - margin, esp.y0 - margin, esp.x1 + margin, esp.y1 + margin)
    holes = [Keepout(f"Hardware keep-out {index}",
                     circle_polygon(item.shape.centre(), HOLE_GROUPS[item.name] + HOLE_KEEPOUT_GAP))
             for index, item in enumerate(
                 (item for item in items if item.name in HOLE_GROUPS), start=1)]
    return [
        Keepout("Tag antenna keep-out", corners(antenna)),
        Keepout("ESP32 antenna keep-out", corners(esp_area)),
        Keepout("Tag body keep-out", tag_body_polygon(), ("F.Cu",)),
        *holes,
    ]


def fab_label(text: str, at: Point, justify: str) -> str:
    return (f'\t(gr_text "{text}" (at {xy(at)} 0) (layer "F.Fab") {new_uuid()} '
            f"{font(LABEL_SIZE, justify)})")


def pin_labels(items: list[layout.Item]) -> list[str]:
    """Pin names beside the header pads, so the print can be laid against the real modules."""
    rows = [(layout.UNO_ROW_POWER, layout.UNO_ROW_Y[0]),
            (layout.UNO_ROW_DIGITAL, layout.UNO_ROW_Y[1])]
    uno = [layout.ks_point(fx, fy) for row, fy in rows for fx in row]
    labels = [fab_label(ESP32_BOARD_PINS[str(pin)].gpio, (x - LABEL_GAP, y), "right")
              for pin, (x, y) in enumerate(uno, start=1)]
    centres = {item.name: item.shape.centre() for item in items}
    labels += [fab_label(name, (x + LABEL_GAP, y), "left") for name, (x, y) in
               ((name, centres[f"J1 pin {pin}"]) for pin, name in enumerate(J1_LABELS, start=1))]
    labels += [fab_label(name, (x, y - LABEL_GAP), "") for name, (x, y) in
               ((name, centres[f"J2 pin {pin}"]) for pin, name in enumerate(J2_LABELS, start=1))]
    return labels


def fab_outline(rect: layout.Rect, label: str) -> str:
    text_at = xy(rect.centre())
    return (f"\t(gr_rect (start {xy((rect.x0, rect.y0))}) (end {xy((rect.x1, rect.y1))}) "
            f'{stroke(FAB_WIDTH)} (fill no) (layer "F.Fab") {new_uuid()})\n'
            f'\t(gr_text "{label}" (at {text_at} 0) (layer "F.Fab") {new_uuid()} {font(1.5)})')


LAYERS = """\t(layers
\t\t(0 "F.Cu" signal) (2 "B.Cu" signal) (9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive") (13 "F.Paste" user) (15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen") (7 "B.SilkS" user "B.Silkscreen") (1 "F.Mask" user)
\t\t(3 "B.Mask" user) (17 "Dwgs.User" user "User.Drawings") (19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1") (23 "Eco2.User" user "User.Eco2") (25 "Edge.Cuts" user)
\t\t(27 "Margin" user) (31 "F.CrtYd" user "F.Courtyard") (29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user) (33 "B.Fab" user)
\t)"""


def board_text(footprints: list[str], drawings: list[str]) -> str:
    header = [
        "(kicad_pcb",
        f"\t(version {FORMAT_VERSION})",
        '\t(generator "gen_pcb")',
        "\t(general (thickness 1.6))",
        '\t(paper "A4")',
        '\t(title_block (title "DUM-E table remote shield") (rev "v1") '
        '(comment 1 "Generated by gen_pcb.py from layout.py and the schematic netlist"))',
        LAYERS,
        "\t(setup (pad_to_mask_clearance 0) (allow_soldermask_bridges_in_footprints no) "
        "(tenting front back))",
    ]
    return "\n".join([*header, *footprints, *drawings, "\t(embedded_fonts no)", ")"]) + "\n"


# ---------------------------------------------------------------- main


def write_library(hole_heads: dict[float, float]) -> None:
    PRETTY.mkdir(exist_ok=True)
    (PRETTY / f"{KS_FOOTPRINT}.kicad_mod").write_text(ks_footprint(), encoding="utf-8")
    (PRETTY / f"{TAG_FOOTPRINT}.kicad_mod").write_text(tag_footprint(), encoding="utf-8")
    for drill, head_r in hole_heads.items():
        (PRETTY / f"{hole_name(drill)}.kicad_mod").write_text(hole_footprint(drill, head_r),
                                                               encoding="utf-8")
    (HERE / "fp-lib-table").write_text(
        f'(fp_lib_table\n  (version 7)\n  (lib (name "{LIBRARY}") (type "KiCad") '
        f'(uri "${{KIPRJMOD}}/{LIBRARY}.pretty") (options "") (descr "DUM-E table remote"))\n)\n',
        encoding="utf-8",
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    measurements = layout.load_measurements(layout.MEASUREMENTS)
    items = layout.all_items(measurements)
    holes = list(hole_placements(items))
    write_library({float(p.footprint.split("_")[-1].removesuffix("mm")): head_r
                   for p, head_r in holes})
    netlist = parse(NETLIST.read_text(encoding="utf-8"))
    components = read_components(netlist)
    pad_nets = read_pad_nets(netlist)
    parts = part_placements(items, measurements)
    missing = set(components) - {p.reference for p in parts}
    if missing:
        raise ValueError(f"netlist parts with no placement: {sorted(missing)}")
    footprints = [board_footprint(p, components[p.reference], pad_nets.get(p.reference, {}))
                  for p in parts]
    footprints += [board_footprint(p, None, {}) for p, _ in holes]
    notches = [layout.dc_jack_notch(measurements), layout.tag_notch()]
    drawings = outline(notches) + [keepout_zone(keepout) for keepout in keepouts(items)]
    drawings.append(ground_pour())
    drawings += pin_labels(items)
    drawings += [fab_outline(item.shape, item.name) for item in items
                 if item.name in FAB_OUTLINES and isinstance(item.shape, layout.Rect)]
    BOARD.write_text(board_text(footprints, drawings), encoding="utf-8")
    run_kicad("pcb", "upgrade", "--force", str(BOARD))
    LOGGER.info("wrote %s: %d parts, %d holes", BOARD.name, len(parts), len(holes))


if __name__ == "__main__":
    main()
