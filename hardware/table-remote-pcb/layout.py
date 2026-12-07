"""Shield floorplan: where every part sits, checked for clearance, drawn 1:1 as floorplan.svg.

Coordinates are millimetres on the shield, seen from above: x to the right, y towards the
user (the back edge, with the KS5016's USB-C, is y = 0). Every size comes from
measurements.json; the placement choices are the constants below.
Run: uv run --python 3.12 layout.py
"""

import json
import logging
import math
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

LOGGER = logging.getLogger("layout")
HERE = Path(__file__).resolve().parent
MEASUREMENTS = HERE / "measurements.json"
OUTPUT = HERE / "floorplan.svg"

PITCH = 2.54
SHIELD_W, SHIELD_D, CORNER_R = 137.0, 72.0, 3.0
DEFAULT_CLEARANCE = 1.0
TALL_CLEARANCE = 1.5  # joystick dome and button caps: the lid needs a web between holes
ANTENNA_CLEARANCE = 8.0  # metal near the tag antenna detunes it
FULL_HEIGHT = (0.0, 60.0)

# KS5016 under the shield, USB end at the back edge. Positions come from KiCad's
# Module:Arduino_UNO_R3 footprint, but the real KS5016 (photo on the 1:1 print, 2026-12-07) is
# that footprint's mirror image: power/analog header on the left, digital on the right.
KS_ORIGIN = (36.89, 27.94)  # where footprint (0, 0), header pin 1, lands
UNO_BOARD = (-27.94, -2.54, 40.64, 50.8)  # footprint outline: x0, y0, x1, y1
UNO_ROW_POWER = [0.0, 2.54, 5.08, 7.62, 10.16, 12.7, 15.24, 17.78, 22.86, 25.4, 27.94, 30.48,
                 33.02, 35.56]
UNO_ROW_DIGITAL = [35.56, 33.02, 30.48, 27.94, 25.4, 22.86, 20.32, 17.78, 13.72, 11.18, 8.64,
                   6.1, 3.56, 1.02, -1.52, -4.06, -6.6, -9.14]
UNO_ROW_Y = (0.0, 48.26)
# Unused UNO holes: (-13.97, 0), an M3 head would sit on the DC-jack notch corner; and
# (-12.7, 48.26), the KS5016's female header ends 2.29 mm from it, too close for a standoff.
UNO_HOLES_USED = [(38.1, 5.08), (38.1, 33.02)]
# DC jack depth from the back edge comes from the UNO footprint; its side-to-side position was
# measured on the KS5016 (the UNO footprint put it about 4 mm too far toward the power header).
UNO_DC_JACK_DEPTH = (-29.84, -16.51)
DC_JACK_MARGIN = 1.5
ESP32_MODULE_FP = (13.56, 10.46, 39.06, 28.46)  # estimated from photos, antenna at high x

M3_DRILL, M3_HEAD_R = 3.6, 2.75
M2_DRILL, M2_STANDOFF_R = 2.9, 2.5
SCREW_HEAD_H = 3.0

SCREEN_ORIGIN = (30.0, 17.36)  # top-left corner of the screen board
SCREEN_PIN_SIDE = 1  # +1: pin edge on the right, by the digital header; -1: on the left
FEMALE_HEADER_H = 8.5
JOY_ORIGIN = (3.0, 21.75)  # left end of the joystick's pin edge; the pin edge faces the back
JOY_SPACER_H = 4.0
JOY_PIN_COUNT = 5  # top view, pins at the back, left to right: Y, X, B, V, G (photo 2026-12-07)
BUTTONS = {"SW1 BACK": (101.5, 60.0), "SW2 SELECT": (115.0, 46.5), "SW3 ALT": (128.5, 33.0)}
TAG_ORIGIN = (122.0, 0.0)  # tag's antenna end lies on the back edge
TAG_W, TAG_L, TAG_ANTENNA_L = 13.0, 23.0, 12.0
# The power pads (pins 1, 16) start 12.11 from the antenna end, so the notch stops short of
# the antenna's full length; the strip of board left under the antenna is a copper keep-out.
TAG_NOTCH_DEPTH = 10.5
TAG_PAD_FIRST, TAG_PAD_LAST, TAG_PITCH, TAG_PADS = 2.0, 10.89, 1.27, 8
C1_CENTRE, C1_R, C1_H = (116.0, 27.0), 2.5, 11.0
C2_CENTRE, C2_SIZE, C2_H = (116.0, 21.0), (5.0, 2.5), 5.0
CASE_HOLES = [(4.0, 4.0), (98.5, 31.0), (133.5, 68.5)]


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    def svg(self, style: str) -> str:
        return (f'<rect x="{self.x0:.2f}" y="{self.y0:.2f}" width="{self.x1 - self.x0:.2f}" '
                f'height="{self.y1 - self.y0:.2f}" {style}/>')

    def centre(self) -> tuple[float, float]:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2


@dataclass(frozen=True)
class Circle:
    cx: float
    cy: float
    r: float

    def svg(self, style: str) -> str:
        return f'<circle cx="{self.cx:.2f}" cy="{self.cy:.2f}" r="{self.r:.2f}" {style}/>'

    def centre(self) -> tuple[float, float]:
        return self.cx, self.cy


Shape = Rect | Circle


def rect_gap(a: Rect, b: Rect) -> float:
    overlap = a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1
    dx = max(a.x0 - b.x1, b.x0 - a.x1, 0.0)
    dy = max(a.y0 - b.y1, b.y0 - a.y1, 0.0)
    return -1.0 if overlap else math.hypot(dx, dy)


def circle_rect_gap(c: Circle, r: Rect) -> float:
    nearest_x = min(max(c.cx, r.x0), r.x1)
    nearest_y = min(max(c.cy, r.y0), r.y1)
    return math.hypot(c.cx - nearest_x, c.cy - nearest_y) - c.r


def gap(a: Shape, b: Shape) -> float:
    """Shortest distance between two outlines; negative when they overlap."""
    match a, b:
        case Rect(), Rect():
            return rect_gap(a, b)
        case Circle(), Circle():
            return math.hypot(a.cx - b.cx, a.cy - b.cy) - a.r - b.r
        case Circle(), Rect():
            return circle_rect_gap(a, b)
        case Rect(), Circle():
            return circle_rect_gap(b, a)
    raise TypeError(f"unknown shapes {a!r}, {b!r}")


@dataclass(frozen=True)
class Item:
    """One part outline. Parts clash only when their height bands overlap too."""

    name: str
    shape: Shape
    z: tuple[float, float]
    style: str
    clearance: float = DEFAULT_CLEARANCE
    checked: bool = True
    label: str = ""
    label_dy: float = 0.0


STYLE = {
    "ks": 'fill="none" stroke="#888" stroke-width="0.3" stroke-dasharray="2 1.2"',
    "ks_pad": 'fill="#f2c21b" stroke="#7a6410" stroke-width="0.15"',
    "esp": 'fill="none" stroke="#b07a00" stroke-width="0.3" stroke-dasharray="1 1"',
    "screen": 'fill="none" stroke="#1d4fa0" stroke-width="0.35" stroke-dasharray="3 1.2"',
    "glass": 'fill="#1d4fa0" fill-opacity="0.08" stroke="#1d4fa0" stroke-width="0.2"',
    "header": 'fill="#222" fill-opacity="0.15" stroke="#222" stroke-width="0.3"',
    "pin": 'fill="#d4a63a" stroke="#6d5212" stroke-width="0.15"',
    "pin1": 'fill="#d8322b" stroke="#6d1212" stroke-width="0.2"',
    "joy": 'fill="none" stroke="#333" stroke-width="0.35" stroke-dasharray="3 1.2"',
    "dome": 'fill="#333" fill-opacity="0.08" stroke="#333" stroke-width="0.3"',
    "pad": 'fill="none" stroke="#333" stroke-width="0.25" stroke-dasharray="1 0.8"',
    "button": 'fill="#eee" stroke="#333" stroke-width="0.3"',
    "cap": 'fill="none" stroke="#c49a00" stroke-width="0.35"',
    "tag": 'fill="#2b6b3a" fill-opacity="0.25" stroke="#2b6b3a" stroke-width="0.3"',
    "antenna": 'fill="url(#hatch)" stroke="#2b6b3a" stroke-width="0.3" stroke-dasharray="1 0.6"',
    "cap_part": 'fill="#ddd" stroke="#333" stroke-width="0.3"',
    "hole": 'fill="#fff" stroke="#000" stroke-width="0.3"',
    "head": 'fill="none" stroke="#777" stroke-width="0.2" stroke-dasharray="0.8 0.6"',
}


def load_measurements(path: Path) -> dict[str, float]:
    data = json.loads(path.read_text(encoding="utf-8"))
    groups = ("ks5016", "screen", "joystick", "button")
    return {key: float(value) for group in groups for key, value in data[group].items()}


def ks_point(fx: float, fy: float) -> tuple[float, float]:
    """KiCad UNO footprint point -> shield point: +x runs to the front, mirrored across."""
    return KS_ORIGIN[0] + fy, KS_ORIGIN[1] + fx


def ks_rect(fx0: float, fy0: float, fx1: float, fy1: float) -> Rect:
    (ax, ay), (bx, by) = ks_point(fx0, fy0), ks_point(fx1, fy1)
    return Rect(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


def dc_jack_notch(m: dict[str, float]) -> Rect:
    near_fy = UNO_BOARD[1] + m["ks_jack_from_power_edge"]
    far_fy = UNO_BOARD[3] - m["ks_jack_from_digital_edge"]
    jack = ks_rect(UNO_DC_JACK_DEPTH[0], near_fy, UNO_DC_JACK_DEPTH[1], far_fy)
    return Rect(jack.x0 - DC_JACK_MARGIN, 0.0, jack.x1 + DC_JACK_MARGIN, jack.y1 + DC_JACK_MARGIN)


def tag_notch() -> Rect:
    return Rect(TAG_ORIGIN[0] - DEFAULT_CLEARANCE, 0.0, SHIELD_W, TAG_NOTCH_DEPTH)


def ks_items() -> Iterator[Item]:
    yield Item("KS5016 (below)", ks_rect(*UNO_BOARD), (-20.0, -9.0), STYLE["ks"], checked=False,
               label="KS5016 below", label_dy=31.0)
    yield Item("ESP32 module (estimate)", ks_rect(*ESP32_MODULE_FP), (-9.0, -8.0), STYLE["esp"],
               checked=False, label="ESP32 antenna")
    power = [(fx, UNO_ROW_Y[0]) for fx in UNO_ROW_POWER]
    digital = [(fx, UNO_ROW_Y[1]) for fx in UNO_ROW_DIGITAL]
    for fx, fy in power + digital:
        yield Item("UNO header pin", Circle(*ks_point(fx, fy), 0.8), (0.0, 0.0), STYLE["ks_pad"],
                   checked=False)
    for fx, fy in UNO_HOLES_USED:
        yield from screw("H KS", ks_point(fx, fy), M3_DRILL, M3_HEAD_R)


def screw(name: str, at: tuple[float, float], drill: float, head_r: float) -> Iterator[Item]:
    yield Item(name, Circle(*at, drill / 2), (0.0, 0.0), STYLE["hole"], checked=False)
    yield Item(f"{name} head", Circle(*at, head_r), (0.0, SCREW_HEAD_H), STYLE["head"])


def screen_items(m: dict[str, float]) -> Iterator[Item]:
    x0, y0 = SCREEN_ORIGIN
    back_h = FEMALE_HEADER_H + m["tft_plastic"]
    top_h = back_h + m["tft_pcb_t"] + m["tft_glass_t"]
    board = Rect(x0, y0, x0 + m["tft_len"], y0 + m["tft_w"])
    yield Item("Screen board", board, (back_h, top_h), STYLE["screen"], label="J1 screen",
               label_dy=-13.0)
    pin_edge_x = x0 + m["tft_len"] * (1 + SCREEN_PIN_SIDE) / 2
    inward = -SCREEN_PIN_SIDE
    pin_x, pin1_y = pin_edge_x + inward * m["tft_pin_ex"], y0 + m["tft_pin1_ez"]
    glass_near = pin_x + inward * m["tft_glass_off"]
    glass_far = glass_near + inward * m["tft_glass_l"]
    glass_y = y0 + (m["tft_w"] - m["tft_glass_w"]) / 2
    glass = Rect(min(glass_near, glass_far), glass_y, max(glass_near, glass_far),
                 glass_y + m["tft_glass_w"])
    yield Item("Screen glass", glass, (back_h, top_h), STYLE["glass"], checked=False)
    yield Item("J1 female header", Rect(pin_x - PITCH / 2, pin1_y - PITCH / 2, pin_x + PITCH / 2,
                                        pin1_y + 7.5 * PITCH), (0.0, FEMALE_HEADER_H),
               STYLE["header"])
    yield from pin_row("J1", pin_x, pin1_y, 0.0, PITCH, 8)
    hole_d = m["tft_hole_d"]
    hx = x0 + m["tft_hole_ex_e"] + hole_d / 2
    hy = y0 + m["tft_hole_ez_e"] + hole_d / 2
    span_x = m["tft_hole_dx_out"] - hole_d
    span_y = m["tft_hole_dz_out"] - hole_d
    for dx in (0.0, span_x):
        for dy in (0.0, span_y):
            yield Item("Screen standoff", Circle(hx + dx, hy + dy, M2_STANDOFF_R), (0.0, back_h),
                       STYLE["head"])
            yield Item("Screen standoff hole", Circle(hx + dx, hy + dy, M2_DRILL / 2), (0.0, 0.0),
                       STYLE["hole"], checked=False)


def pin_row(ref: str, x: float, y: float, step_x: float, step_y: float, count: int
            ) -> Iterator[Item]:
    for index in range(count):
        style = STYLE["pin1"] if index == 0 else STYLE["pin"]
        yield Item(f"{ref} pin {index + 1}", Circle(x + index * step_x, y + index * step_y, 0.55),
                   (0.0, 0.0), style, checked=False)


def joystick_items(m: dict[str, float]) -> Iterator[Item]:
    x0, y0 = JOY_ORIGIN
    width, length = m["joy_w"], m["joy_len"]
    board_top = JOY_SPACER_H + m["joy_pcb_t"]
    yield Item("Joystick module", Rect(x0, y0, x0 + width, y0 + length), (0.0, board_top),
               STYLE["joy"], label="J2 joystick", label_dy=-20.0)
    centre_x = x0 + width / 2
    stick_y = y0 + m["joy_stick_ex_e"] + m["joy_cap_d"] / 2
    yield Item("Joystick dome", Circle(centre_x, stick_y, m["joy_cap_d"] / 2),
               (board_top + m["joy_rim_h"], board_top + m["joy_stick_h"]), STYLE["dome"],
               clearance=TALL_CLEARANCE)
    yield Item("Joystick top pad", Circle(centre_x, stick_y, m["joy_pad_d"] / 2), (0.0, 0.0),
               STYLE["pad"], checked=False)
    hole_y = y0 + m["joy_hole_ex_e"] + m["joy_hole_d"] / 2
    # Lego-compatible module: 4.8 mm holes on the 8 mm Lego grid, so 16.0 mm centres
    # (caliper gave 15.84).
    half_span = m["joy_hole_centres"] / 2
    for hole_x in (centre_x - half_span, centre_x + half_span):
        yield Item("H joystick", Circle(hole_x, hole_y, M3_DRILL / 2), (0.0, 0.0), STYLE["hole"],
                   checked=False)
    # joy_pin_ez locates Y, the left pin and pin 1 (red); the row runs right to G.
    yield from pin_row("J2", x0 + m["joy_pin_ez"], y0 + m["joy_pin_ex"], PITCH, 0.0,
                       JOY_PIN_COUNT)


def button_items(m: dict[str, float]) -> Iterator[Item]:
    half_body, half_legs = m["btn_body"] / 2, m["btn_leg_x"] / 2
    leg_pitch = m["btn_gap"] + m["btn_leg_w"]
    for name, (cx, cy) in BUTTONS.items():
        body = Rect(cx - half_body, cy - half_body, cx + half_body, cy + half_body)
        yield Item(name, body, (0.0, m["btn_body_h"]), STYLE["button"], label=name)
        yield Item(f"{name} cap", Circle(cx, cy, m["btn_flange_d"] / 2),
                   (m["btn_body_h"], m["btn_total_h"]), STYLE["cap"], clearance=TALL_CLEARANCE)
        for sx in (-1, 1):
            for sy in (-1, 1):
                yield Item(f"{name} leg", Circle(cx + sx * half_legs, cy + sy * leg_pitch / 2, 0.9),
                           (0.0, 0.0), STYLE["pin"], checked=False)


def tag_items() -> Iterator[Item]:
    x0, y0 = TAG_ORIGIN
    antenna = Rect(x0, y0, x0 + TAG_W, y0 + TAG_ANTENNA_L)
    yield Item("Tag antenna", antenna, FULL_HEIGHT, STYLE["antenna"], clearance=ANTENNA_CLEARANCE)
    yield Item("U2 tag", Rect(x0, y0 + TAG_ANTENNA_L, x0 + TAG_W, y0 + TAG_L), (0.0, 2.0),
               STYLE["tag"], label="U2 tag")
    end = y0 + TAG_L
    for column_x in (x0, x0 + TAG_W):
        for index in range(TAG_PADS):
            y = end - TAG_PAD_LAST + index * TAG_PITCH
            is_power = index == 0
            style = STYLE["pin1"] if is_power else STYLE["pin"]
            yield Item("Tag pad", Circle(column_x, y, 0.45), (0.0, 0.0), style, checked=False)
    yield Item("C1 10uF", Circle(*C1_CENTRE, C1_R), (0.0, C1_H), STYLE["cap_part"], label="C1")
    cx, cy = C2_CENTRE
    w, h = C2_SIZE
    yield Item("C2 100nF", Rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), (0.0, C2_H),
               STYLE["cap_part"], label="C2")


def case_items() -> Iterator[Item]:
    for at in CASE_HOLES:
        yield from screw("H case", at, M3_DRILL, M3_HEAD_R)


def all_items(m: dict[str, float]) -> list[Item]:
    builders = (ks_items(), screen_items(m), joystick_items(m), button_items(m), tag_items(),
                case_items())
    return [item for builder in builders for item in builder]


def bands_meet(a: Item, b: Item) -> bool:
    return a.z[0] < b.z[1] + DEFAULT_CLEARANCE and b.z[0] < a.z[1] + DEFAULT_CLEARANCE


ALLOWED = {
    frozenset({"Tag antenna", "U2 tag"}),
    frozenset({"Joystick dome", "Joystick module"}),
    frozenset({"Screen board", "Screen standoff"}),
}


def clashes(items: list[Item]) -> list[str]:
    checked = [item for item in items if item.checked]
    found = []
    for a, b in combinations(checked, 2):
        same_part = a.name.split()[0] == b.name.split()[0]
        if same_part or frozenset({a.name, b.name}) in ALLOWED or not bands_meet(a, b):
            continue
        distance = gap(a.shape, b.shape)
        need = max(a.clearance, b.clearance)
        if distance < need:
            found.append(f"{a.name} / {b.name}: {distance:.2f} mm, need {need:.1f}")
    return found


def notch_clashes(items: list[Item], notches: list[Rect]) -> list[str]:
    on_board = [item for item in items if item.checked and item.name != "Tag antenna"]
    return [f"{item.name} sits on a notch" for item in on_board for notch in notches
            if gap(item.shape, notch) < 0]


def outline_path(notches: list[Rect]) -> str:
    """Shield outline with the two back-edge notches cut in (corner notch on the right)."""
    jack, tag = notches
    r = CORNER_R
    points = [(r, 0.0), (jack.x0, 0.0), (jack.x0, jack.y1), (jack.x1, jack.y1), (jack.x1, 0.0),
              (tag.x0, 0.0), (tag.x0, tag.y1), (SHIELD_W, tag.y1)]
    path = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in points)
    path += (f" L{SHIELD_W:.2f} {SHIELD_D - r:.2f} A{r} {r} 0 0 1 {SHIELD_W - r:.2f} {SHIELD_D:.2f}"
             f" L{r:.2f} {SHIELD_D:.2f} A{r} {r} 0 0 1 0 {SHIELD_D - r:.2f} L0 {r:.2f}"
             f" A{r} {r} 0 0 1 {r:.2f} 0 Z")
    return f'<path d="{path}" fill="#dfe9f7" stroke="#0b2d63" stroke-width="0.5"/>'


PAGE_W, PAGE_H, OFFSET = 297.0, 210.0, (20.0, 40.0)
TITLE = "DUM-E table remote shield, floorplan v3 (top view, 1:1)"
PRINT_NOTE = ("Print at 100% (no fit to page): the bar below must measure 50 mm. "
              "Back edge (USB-C) at the top.")
LEGEND = ("Red = pin 1 (screen GND at the back, joystick Y on the left, "
          "tag pins 1, 16). "
          "Hatched = tag antenna, no copper. Dashed circles = screw heads and standoffs.")


def text_svg(x: float, y: float, words: str, size: float) -> str:
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" font-family="Arial" '
            f'fill="#111">{words}</text>')


def label_svg(item: Item) -> str:
    x, y = item.shape.centre()
    y += item.label_dy
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="3" text-anchor="middle" '
            f'font-family="Arial" fill="#111">{item.label}</text>')


def render(items: list[Item], notches: list[Rect], problems: list[str]) -> str:
    ordered = sorted(items, key=lambda item: item.z[0])
    body = [outline_path(notches)] + [item.shape.svg(item.style) for item in ordered]
    body += [label_svg(item) for item in items if item.label]
    status = "clearance check: OK" if not problems else f"clearance check: {len(problems)} problems"
    ox, oy = OFFSET
    lines = [(14.0, 6.0, TITLE), (21.0, 3.4, f"{PRINT_NOTE} {status}"), (26.0, 3.4, LEGEND)]
    header = "\n".join(text_svg(ox, y, words, size) for y, size, words in lines)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{PAGE_W}mm" height="{PAGE_H}mm"
 viewBox="0 0 {PAGE_W} {PAGE_H}">
<defs><pattern id="hatch" width="1.5" height="1.5" patternUnits="userSpaceOnUse"
 patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="1.5" stroke="#2b6b3a"
 stroke-width="0.3"/></pattern></defs>
<rect width="{PAGE_W}" height="{PAGE_H}" fill="#fff"/>
{header}
<g transform="translate({ox} {oy})">
{chr(10).join(body)}
</g>
<g transform="translate({ox} {PAGE_H - 22})"><rect width="50" height="2" fill="#000"/>
{text_svg(0.0, 7.0, "0", 3.4)}{text_svg(50.0, 7.0, "50 mm", 3.4)}</g>
</svg>
"""


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    measurements = load_measurements(MEASUREMENTS)
    items = all_items(measurements)
    notches = [dc_jack_notch(measurements), tag_notch()]
    problems = clashes(items) + notch_clashes(items, notches)
    OUTPUT.write_text(render(items, notches, problems), encoding="utf-8")
    for problem in problems:
        LOGGER.warning("clash: %s", problem)
    LOGGER.info("wrote %s (%d parts, %d problems)", OUTPUT.name, len(items), len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
