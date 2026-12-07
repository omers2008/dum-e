"""Check the generated board, then plot it 1:1 for the paper check.

1. KiCad DRC with schematic parity; findings reviewed by hand are listed in ACCEPTED.
2. Every drill hit KiCad exports is matched to a hole or pin that layout.py draws, or to a via
   route_pcb.py placed (and back). DRC must also find every connection routed.
3. Every pad's net is compared with design.py, and every numbered pin's position with layout.py,
   so a header turned end for end shows up here and not on the soldered board.
Run after route_pcb.py: uv run --python 3.12 check_pcb.py
"""

import json
import logging
import math
import re
import sys
from collections.abc import Iterator
from pathlib import Path

import gen_pcb
import layout
from check_netlist import run_kicad
from design import PARTS
from sexpr import Node, child, children, parse

LOGGER = logging.getLogger("check_pcb")

HERE = Path(__file__).resolve().parent
EXPORTS = HERE / "exports"
DRC_REPORT = EXPORTS / "drc.json"
DRILL_DIR = EXPORTS / "drill"
PRINT_PDF = EXPORTS / "table-remote-pcb-1to1.pdf"
PRINT_LAYERS = "F.Cu,F.SilkS,F.Fab,Edge.Cuts"
ROUTED_PDF = EXPORTS / "table-remote-routed.pdf"
ROUTED_LAYERS = "B.Cu,F.Cu,Edge.Cuts,F.Fab"  # colour view: top tracks red over the blue fill

PIN_TOLERANCE = 0.005
LEG_TOLERANCE = 0.06  # button legs: measured 5.11 mm apart, the footprint's pads 5.0
ACCEPTED = {
    ("courtyards_overlap", frozenset({"Footprint SW1", "Footprint SW2"})):
        "button courtyards only: the 12 mm bodies are 1.5 mm apart (layout.py clearance check)",
    ("courtyards_overlap", frozenset({"Footprint SW2", "Footprint SW3"})):
        "button courtyards only: the 12 mm bodies are 1.5 mm apart (layout.py clearance check)",
    ("net_conflict", frozenset({"Footprint U2"})):
        "tag symbol has 16 pins; the footprint has pads for the 2 power pins only, by design",
}
# About the machine's library tables, not the board: KiCad launched from a quarantined app runs
# from a temporary copy, and its global table points there only while it is open.
LIBRARY_SETUP_CHECKS = ("lib_footprint_issues",)
HIT_RE = re.compile(r"X(-?[\d.]+)Y(-?[\d.]+)")
TOOL_RE = re.compile(r"^T(\d+)C([\d.]+)", re.M)
SELECT_RE = re.compile(r"T(\d+)")

Point = tuple[float, float]


# ---------------------------------------------------------------- DRC


def drc_problems() -> list[str]:
    run_kicad("pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json",
              "-o", str(DRC_REPORT), str(gen_pcb.BOARD))
    report = json.loads(DRC_REPORT.read_text(encoding="utf-8"))
    unconnected = len(report["unconnected_items"])
    LOGGER.info("DRC: %d unconnected items", unconnected)
    findings = report["violations"] + report["schematic_parity"]
    setup = [finding for finding in findings if finding["type"] in LIBRARY_SETUP_CHECKS]
    if setup:
        LOGGER.info("DRC: %d library-table findings skipped", len(setup))
    problems = [f"DRC: {unconnected} connections not routed"] if unconnected else []
    for finding in (finding for finding in findings if finding not in setup):
        key = (finding["type"], frozenset(item["description"] for item in finding["items"]))
        reason = ACCEPTED.get(key)
        line = f"DRC {finding['type']}: {finding['description']} {sorted(key[1])}"
        problems += [] if reason else [line]
        LOGGER.debug("%s accepted: %s", line, reason)
    return problems


# ---------------------------------------------------------------- expected positions


def item_centre(items: list[layout.Item], name: str) -> Point:
    (centre,) = [item.shape.centre() for item in items if item.name == name]
    return centre


def expected_pads(items: list[layout.Item]) -> dict[tuple[str, str], Point]:
    """(reference, pad number) -> where layout.py puts that pin."""
    rows = [(layout.UNO_ROW_POWER, layout.UNO_ROW_Y[0]),
            (layout.UNO_ROW_DIGITAL, layout.UNO_ROW_Y[1])]
    uno_points = [layout.ks_point(fx, fy) for row, fy in rows for fx in row]
    pads = {("U1", str(index)): point for index, point in enumerate(uno_points, start=1)}
    pads |= {("J1", str(pin)): item_centre(items, f"J1 pin {pin}") for pin in range(1, 9)}
    pads |= {("J2", str(pin)): item_centre(items, f"J2 pin {pin}")
             for pin in range(1, layout.JOY_PIN_COUNT + 1)}
    tag_x, tag_y = layout.TAG_ORIGIN
    inset = gen_pcb.TAG_PAD_SIZE[0] / 2 - gen_pcb.TAG_PAD_OUTSIDE
    power_y = tag_y + layout.TAG_L - layout.TAG_PAD_LAST
    pads[("U2", "1")] = (tag_x + inset, power_y)
    pads[("U2", "16")] = (tag_x + layout.TAG_W - inset, power_y)
    return pads


def board_vias() -> list[tuple[Point, float, str]]:
    """Vias route_pcb.py wrote, read back from the board file."""
    board = parse(gen_pcb.BOARD.read_text(encoding="utf-8"))
    ox, oy = gen_pcb.BOARD_OFFSET
    points = [[float(str(value)) for value in child(via, "at")[1:3]]
              for via in children(board, "via")]
    return [((x - ox, y - oy), PIN_TOLERANCE, "via") for x, y in points]


def expected_holes(items: list[layout.Item]) -> list[tuple[Point, float, str]]:
    """(point, tolerance, what) for every hole the board should have."""
    pins = [(item.shape.centre(), PIN_TOLERANCE, item.name) for item in items
            if item.name == "UNO header pin" or item.name.startswith(("J1 pin", "J2 pin"))]
    legs = [(item.shape.centre(), LEG_TOLERANCE, item.name) for item in items
            if item.name.endswith(" leg")]
    holes = [(item.shape.centre(), PIN_TOLERANCE, item.name) for item in items
             if item.name in gen_pcb.HOLE_GROUPS]
    caps = []
    for name, (cx, cy), pitch in (("C1", layout.C1_CENTRE, gen_pcb.C1_PIN_PITCH),
                                  ("C2", layout.C2_CENTRE, gen_pcb.C2_PIN_PITCH)):
        caps += [((cx + side * pitch / 2, cy), PIN_TOLERANCE, f"{name} pin") for side in (-1, 1)]
    return pins + legs + holes + caps + board_vias()


# ---------------------------------------------------------------- drill file


def drill_hits() -> list[tuple[Point, float]]:
    """(shield point, diameter) for every hit in KiCad's Excellon export (its Y axis points up)."""
    DRILL_DIR.mkdir(parents=True, exist_ok=True)
    run_kicad("pcb", "export", "drill", "--excellon-units", "mm", "-o", f"{DRILL_DIR}/",
              str(gen_pcb.BOARD))
    hits: list[tuple[Point, float]] = []
    ox, oy = gen_pcb.BOARD_OFFSET
    for path in sorted(DRILL_DIR.glob("*.drl")):
        text = path.read_text(encoding="utf-8")
        sizes = {tool: float(size) for tool, size in TOOL_RE.findall(text)}
        tool = ""
        for line in text.splitlines():
            select, hit = SELECT_RE.fullmatch(line), HIT_RE.fullmatch(line)
            tool = select.group(1) if select else tool
            if hit:
                point = (float(hit.group(1)) - ox, -float(hit.group(2)) - oy)
                hits.append((point, sizes[tool]))
    return hits


def drill_problems(items: list[layout.Item]) -> list[str]:
    hits = drill_hits()
    unused = list(range(len(hits)))
    problems = []
    for point, tolerance, what in expected_holes(items):
        nearest = min(unused, key=lambda index: math.dist(hits[index][0], point), default=None)
        if nearest is None or math.dist(hits[nearest][0], point) > tolerance:
            problems.append(f"drill: no hole for {what} at ({point[0]:.2f}, {point[1]:.2f})")
            continue
        unused.remove(nearest)
    problems += [f"drill: extra hole at {hits[index][0]}" for index in unused]
    LOGGER.info("drill: %d hits, %d expected holes and pins", len(hits), len(expected_holes(items)))
    return problems


# ---------------------------------------------------------------- pads: nets and pin positions


def board_pads(board: Node) -> Iterator[tuple[str, str, Point, str]]:
    """(reference, pad number, shield point, net) for every numbered pad on the board."""
    for footprint in children(board, "footprint"):
        at = [float(str(value)) for value in child(footprint, "at")[1:]]
        x, y = at[0], at[1]
        angle = math.radians(at[2] if len(at) > 2 else 0.0)
        reference = next(str(prop[2]) for prop in children(footprint, "property")
                         if prop[1] == "Reference")
        for pad in children(footprint, "pad"):
            px, py = (float(str(value)) for value in child(pad, "at")[1:3])
            # KiCad turns a footprint counter-clockwise on screen, with the Y axis pointing down.
            point = (x + px * math.cos(angle) + py * math.sin(angle) - gen_pcb.BOARD_OFFSET[0],
                     y - px * math.sin(angle) + py * math.cos(angle) - gen_pcb.BOARD_OFFSET[1])
            nets = children(pad, "net")
            yield reference, str(pad[1]), point, str(nets[0][1]) if nets else ""


def pad_problems(items: list[layout.Item]) -> list[str]:
    board = parse(gen_pcb.BOARD.read_text(encoding="utf-8"))
    pads = {(ref, number): (point, net) for ref, number, point, net in board_pads(board) if number}
    wanted_nets = {(part.reference, pin): net for part in PARTS
                   for pin, net in part.pin_nets.items()}
    problems = [f"net: {ref} pad {pin} is on {pads.get((ref, pin), ((0, 0), 'nothing'))[1]}, "
                f"design.py says {net}"
                for (ref, pin), net in wanted_nets.items()
                if pads.get((ref, pin), ((0.0, 0.0), ""))[1].removeprefix("/") != net]
    wired = {key for key, (_, net) in pads.items() if net and not net.startswith("unconnected-")}
    problems += [f"net: {ref} pad {pin} is wired but not in design.py" for ref, pin in
                 sorted(wired - set(wanted_nets))]
    for key, point in expected_pads(items).items():
        actual = pads[key][0]
        if math.dist(actual, point) > PIN_TOLERANCE:
            problems.append(f"pin: {key[0]} pad {key[1]} at ({actual[0]:.2f}, {actual[1]:.2f}), "
                            f"layout.py has ({point[0]:.2f}, {point[1]:.2f})")
    LOGGER.info("pads: %d nets and %d pin positions checked", len(wanted_nets),
                len(expected_pads(items)))
    return problems


def plot_print() -> None:
    run_kicad("pcb", "export", "pdf", "--mode-single", "--scale", "1", "--sp", "--ibt",
              "--black-and-white",
              "--layers", PRINT_LAYERS, "-o", str(PRINT_PDF), str(gen_pcb.BOARD))
    LOGGER.info("1:1 print: %s", PRINT_PDF.relative_to(HERE))
    run_kicad("pcb", "export", "pdf", "--mode-single", "--scale", "0", "--layers",
              ROUTED_LAYERS, "-o", str(ROUTED_PDF), str(gen_pcb.BOARD))
    LOGGER.info("routed view: %s", ROUTED_PDF.relative_to(HERE))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    measurements = layout.load_measurements(layout.MEASUREMENTS)
    items = layout.all_items(measurements)
    problems = drc_problems() + drill_problems(items) + pad_problems(items)
    plot_print()
    for problem in problems:
        LOGGER.error(problem)
    LOGGER.info("%d problems (reviewed DRC findings excluded: %d kinds)", len(problems),
                len(ACCEPTED))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
