"""Generate the table remote KiCad project (schematic + project symbol library) from design.py.

Run from this folder: uv run --python 3.12 gen_schematic.py
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from design import NET_3V3, NET_GND, PARTS, Part
from sexpr import Node, child, children, find_block, parse, symbol_pins
from symbols import library_text

LOGGER = logging.getLogger("gen_schematic")

HERE = Path(__file__).resolve().parent
PROJECT = "table-remote"
PROJECT_LIB = "table_remote"
KICAD_SYMBOLS = Path.home() / "Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
SCH_VERSION = "20250114"
STUB_MM = 2.54
TITLE = "DUM-E table remote (Pocket Arcade + UWB tag)"
REVISION = "v1"

POWER_SYMBOLS = {NET_3V3: "power:+3V3", NET_GND: "power:GND"}
PWR_FLAG = "power:PWR_FLAG"

# Outward direction (sheet coordinates, Y down) of a pin for each library pin angle.
OUTWARD = {0: (-1.0, 0.0), 180: (1.0, 0.0), 90: (0.0, 1.0), 270: (0.0, -1.0)}
# Label angle so the label text reads away from the pin.
LABEL_ANGLE = {(-1.0, 0.0): 180, (1.0, 0.0): 0, (0.0, 1.0): 270, (0.0, -1.0): 90}
LABEL_JUSTIFY = {0: "left", 90: "left", 180: "right", 270: "right"}

NOTES: tuple[tuple[float, float, str], ...] = (
    (
        12.7,
        162.56,
        "This board is a shield on top of the Keyestudio ESP32 PLUS (KS5016, UNO shape).\\n"
        "Power: KS5016 USB-C (phone charger). Its 3V3 pin feeds the screen,\\n"
        "joystick and tag. No other regulator on this board.\\n"
        "Pins match the current Pocket Arcade firmware: no firmware change.\\n"
        "GPIO12 is a boot strapping pin: never add a pull-up to BTN_BACK.\\n"
        "Tag: power only (pin 1 GND, pin 16 3.3 V). Pins 2-15 stay unconnected.\\n"
        "Assumed before layout: TFT order GND VCC SCL SDA RST DC CS BL,\\n"
        "joystick order Y X B V G. Check against the real modules.",
    ),
)


UP = (0.0, -1.0)
DOWN = (0.0, 1.0)
LEFT = (-1.0, 0.0)
RIGHT = (1.0, 0.0)
POWER_NATURAL_DIRECTION = {"power:GND": DOWN, "power:+3V3": UP, PWR_FLAG: UP}
# Symbol rotation (counter-clockwise on the sheet) that turns a symbol drawn pointing
# 'natural' into one pointing 'wanted'.
ROTATION_FOR = {
    (DOWN, DOWN): 0, (DOWN, RIGHT): 90, (DOWN, UP): 180, (DOWN, LEFT): 270,
    (UP, UP): 0, (UP, LEFT): 90, (UP, DOWN): 180, (UP, RIGHT): 270,
}
VALUE_GAP_MM = 5.08
TEXT_LIFT_MM = 0.508
QUARTER_TURNS = frozenset({90, 270})
NOTE_FONT_MM = 1.27
TITLE_FONT_MM = 1.524
# Justify is applied before the quarter-turn field rotation, which flips it: "left" here
# makes the text grow leftward on the sheet, and "top" puts it above the anchor.
VALUE_JUSTIFY = {LEFT: "left", RIGHT: "right"}

FLAGS_ORIGIN = (20.32, 30.48)
FLAG_SPACING_MM = 33.02
FLAG_OFFSET_MM = 10.16
SECTION_TITLES: tuple[tuple[float, float, str], ...] = (
    (20.32, 20.32, "POWER FLAGS"),
    (22.86, 58.42, "ESP32 PLUS KS5016 (its USB-C powers the board)"),
    (114.3, 35.56, "2in SCREEN"),
    (114.3, 76.2, "JOYSTICK"),
    (114.3, 109.22, "BUTTONS (to GND, internal pull-ups)"),
    (195.58, 58.42, "UWB TAG (power only)"),
)


def _power_placement(
    lib_id: str, point: tuple[float, float], wanted: tuple[float, float]
) -> ValuePlacement:
    """Rotate the power symbol to point along wanted; put its value text beyond the graphic."""
    natural = POWER_NATURAL_DIRECTION[lib_id]
    rotation = ROTATION_FOR[(natural, wanted)]
    value_at = (point[0] + wanted[0] * VALUE_GAP_MM, point[1] + wanted[1] * VALUE_GAP_MM)
    if wanted in VALUE_JUSTIFY:
        # Sit the text just above its wire, like the net labels, so stacked rows don't collide.
        text_y = point[1] - TEXT_LIFT_MM
        return ValuePlacement(rotation, (value_at[0], text_y), f"{VALUE_JUSTIFY[wanted]} top")
    return ValuePlacement(rotation, value_at)


def new_uuid() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class ValuePlacement:
    """Rotation of a power symbol and where its value text goes (sheet coordinates)."""

    rotation: int
    value_at: tuple[float, float]
    justify: str = ""


@dataclass(frozen=True)
class LibSymbol:
    """A library symbol: its raw text (renamed to lib_id) and parsed tree."""

    lib_id: str
    text: str
    tree: Node


def _load_symbol_text(lib_id: str) -> str:
    library, name = lib_id.split(":")
    source = (
        HERE / f"{PROJECT_LIB}.kicad_sym"
        if library == PROJECT_LIB
        else KICAD_SYMBOLS / f"{library}.kicad_sym"
    )
    block = find_block(source.read_text(encoding="utf-8"), f'(symbol "{name}"')
    if "(extends " in block.split("\n", 2)[0] or children(parse(block), "extends"):
        raise ValueError(f"{lib_id} uses extends; pick a flat symbol")
    return block.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)


def load_symbols(lib_ids: set[str]) -> dict[str, LibSymbol]:
    loaded: dict[str, LibSymbol] = {}
    for lib_id in sorted(lib_ids):
        text = _load_symbol_text(lib_id)
        loaded[lib_id] = LibSymbol(lib_id, text, parse(text))
    return loaded


def _property_at(symbol: Node, name: str) -> tuple[float, float]:
    for prop in children(symbol, "property"):
        if prop[1] == name:
            at = child(prop, "at")
            return float(str(at[1])), float(str(at[2]))
    return 0.0, 0.0


def _property_justify(symbol: Node, name: str) -> str:
    """The library's justify words for a property, e.g. 'left', or '' when centered."""
    for prop in children(symbol, "property"):
        if prop[1] != name:
            continue
        for justify in children(child(prop, "effects"), "justify"):
            return " ".join(str(word) for word in justify[1:])
    return ""


def _symbol_instance(
    lib: LibSymbol,
    reference: str,
    value: str,
    footprint: str,
    position: tuple[float, float],
    root_uuid: str,
    hide_reference: bool = False,
    placement: ValuePlacement | None = None,
) -> str:
    x, y = position
    ref_x, ref_y = _property_at(lib.tree, "Reference")
    val_x, val_y = _property_at(lib.tree, "Value")
    hide = " (hide yes)" if hide_reference else ""
    rotation = placement.rotation if placement else 0
    value_at = placement.value_at if placement else (x + val_x, y - val_y)
    justify_words = placement.justify if placement else _property_justify(lib.tree, "Value")
    justify = f" (justify {justify_words})" if justify_words else ""
    ref_justify_words = _property_justify(lib.tree, "Reference")
    ref_justify = f" (justify {ref_justify_words})" if ref_justify_words else ""
    # Field angles are relative to the symbol: a quarter-turned symbol needs a quarter-turned
    # field for its text to read horizontally.
    value_angle = rotation if rotation in QUARTER_TURNS else 0
    pins = "\n    ".join(
        f'(pin "{number}" (uuid "{new_uuid()}"))' for number in symbol_pins(lib.tree)
    )
    return f"""  (symbol (lib_id "{lib.lib_id}") (at {x:.2f} {y:.2f} {rotation}) (unit 1)
    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "{new_uuid()}")
    (property "Reference" "{reference}" (at {x + ref_x:.2f} {y - ref_y:.2f} 0)
      (effects (font (size 1.27 1.27)){ref_justify}{hide}))
    (property "Value" "{value}" (at {value_at[0]:.2f} {value_at[1]:.2f} {value_angle})
      (effects (font (size 1.27 1.27)){justify}))
    (property "Footprint" "{footprint}" (at {x:.2f} {y:.2f} 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
    (property "Datasheet" "~" (at {x:.2f} {y:.2f} 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
    {pins}
    (instances (project "{PROJECT}" (path "/{root_uuid}" (reference "{reference}") (unit 1)))))"""


def _wire(start: tuple[float, float], end: tuple[float, float]) -> str:
    return (
        f"  (wire (pts (xy {start[0]:.2f} {start[1]:.2f}) (xy {end[0]:.2f} {end[1]:.2f}))\n"
        f'    (stroke (width 0) (type default)) (uuid "{new_uuid()}"))'
    )


def _label(net: str, point: tuple[float, float], angle: int) -> str:
    return (
        f'  (label "{net}" (at {point[0]:.2f} {point[1]:.2f} {angle})\n'
        f"    (effects (font (size 1.27 1.27)) (justify {LABEL_JUSTIFY[angle]} bottom))\n"
        f'    (uuid "{new_uuid()}"))'
    )


def _text(text: str, point: tuple[float, float], size_mm: float, bold: bool) -> str:
    weight = " (bold yes)" if bold else ""
    return (
        f'  (text "{text}" (exclude_from_sim no) (at {point[0]:.2f} {point[1]:.2f} 0)\n'
        f"    (effects (font (size {size_mm} {size_mm}){weight}) (justify left top))\n"
        f'    (uuid "{new_uuid()}"))'
    )


def _no_connect(point: tuple[float, float]) -> str:
    return f'  (no_connect (at {point[0]:.2f} {point[1]:.2f}) (uuid "{new_uuid()}"))'


class SheetBuilder:
    """Collects schematic items; power nets get power symbols, signals get labels."""

    def __init__(self, symbols: dict[str, LibSymbol], root_uuid: str) -> None:
        self.symbols = symbols
        self.root_uuid = root_uuid
        self.items: list[str] = []
        self.power_count = 0

    def add_part(self, part: Part) -> None:
        lib = self.symbols[part.lib_id]
        self.items.append(
            _symbol_instance(
                lib, part.reference, part.value, part.footprint, part.position_mm, self.root_uuid
            )
        )
        pins = symbol_pins(lib.tree)
        for number, net in part.pin_nets.items():
            self._connect_pin(part, pins[number].x, pins[number].y, pins[number].angle, net)
        for number in part.no_connect_pins:
            pin = pins[number]
            self.items.append(_no_connect(self._endpoint(part, pin.x, pin.y)))

    @staticmethod
    def _endpoint(part: Part, pin_x: float, pin_y: float) -> tuple[float, float]:
        return part.position_mm[0] + pin_x, part.position_mm[1] - pin_y

    def _connect_pin(self, part: Part, pin_x: float, pin_y: float, angle: int, net: str) -> None:
        start = self._endpoint(part, pin_x, pin_y)
        direction = OUTWARD[angle]
        end = (start[0] + direction[0] * STUB_MM, start[1] + direction[1] * STUB_MM)
        self.items.append(_wire(start, end))
        power_lib = POWER_SYMBOLS.get(net)
        if power_lib is None:
            self.items.append(_label(net, end, LABEL_ANGLE[direction]))
            return
        self.add_power(power_lib, end, direction)

    def add_power(
        self, lib_id: str, point: tuple[float, float], direction: tuple[float, float]
    ) -> None:
        """A power symbol at point, its graphic pointing away from the pin along direction."""
        self.power_count += 1
        value = lib_id.split(":")[1]
        self.items.append(
            _symbol_instance(
                self.symbols[lib_id],
                f"#PWR{self.power_count:02d}",
                value,
                "",
                point,
                self.root_uuid,
                hide_reference=True,
                placement=_power_placement(lib_id, point, direction),
            )
        )

    def add_flags(self) -> None:
        """PWR_FLAG on +3V3 and GND: the KS5016 board powers both nets from its USB-C."""
        for index, net in enumerate((NET_3V3, NET_GND)):
            point = (FLAGS_ORIGIN[0] + index * FLAG_SPACING_MM, FLAGS_ORIGIN[1])
            flag_point = (point[0] + FLAG_OFFSET_MM, point[1])
            natural = POWER_NATURAL_DIRECTION[POWER_SYMBOLS[net]]
            self.add_power(POWER_SYMBOLS[net], point, natural)
            self.items.append(_wire(point, flag_point))
            self.add_power(PWR_FLAG, flag_point, UP)

    def add_notes(self) -> None:
        for x, y, text in NOTES:
            self.items.append(_text(text, (x, y), NOTE_FONT_MM, bold=False))
        for x, y, text in SECTION_TITLES:
            self.items.append(_text(text, (x, y), TITLE_FONT_MM, bold=True))


def schematic_text() -> str:
    lib_ids = {part.lib_id for part in PARTS} | set(POWER_SYMBOLS.values())
    lib_ids |= {PWR_FLAG}
    symbols = load_symbols(lib_ids)
    root_uuid = new_uuid()
    sheet = SheetBuilder(symbols, root_uuid)
    for part in PARTS:
        sheet.add_part(part)
    sheet.add_flags()
    sheet.add_notes()
    lib_block = "\n".join(symbols[lib_id].text for lib_id in sorted(symbols))
    body = "\n".join(sheet.items)
    return f"""(kicad_sch (version {SCH_VERSION}) (generator "eeschema") (generator_version "10.0")
  (uuid "{root_uuid}")
  (paper "A4")
  (title_block (title "{TITLE}") (rev "{REVISION}") (company "DUM-E waiter robot")
    (comment 1 "Generated by gen_schematic.py from design.py: edit design.py, not this file"))
  (lib_symbols
{lib_block}
  )
{body}
  (sheet_instances (path "/" (page "1")))
  (embedded_fonts no)
)
"""


def project_json() -> str:
    return json.dumps({"meta": {"filename": f"{PROJECT}.kicad_pro", "version": 3}}, indent=2)


SYM_LIB_TABLE = f"""(sym_lib_table
  (version 7)
  (lib (name "{PROJECT_LIB}") (type "KiCad") (uri "${{KIPRJMOD}}/{PROJECT_LIB}.kicad_sym")
    (options "") (descr "DUM-E table remote symbols"))
)
"""


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    (HERE / f"{PROJECT_LIB}.kicad_sym").write_text(library_text(), encoding="utf-8")
    (HERE / f"{PROJECT}.kicad_sch").write_text(schematic_text(), encoding="utf-8")
    (HERE / f"{PROJECT}.kicad_pro").write_text(project_json(), encoding="utf-8")
    (HERE / "sym-lib-table").write_text(SYM_LIB_TABLE, encoding="utf-8")
    LOGGER.info("Wrote %s.kicad_sch with %d parts", PROJECT, len(PARTS))


if __name__ == "__main__":
    main()
