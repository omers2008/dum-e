"""Project symbols drawn in code: the KS5016 ESP32 board and the MaUWB_AOA Gen2 tag."""

from dataclasses import dataclass

from design import ESP32_BOARD_PINS, TAG_PIN_NAMES

GRID_MM = 2.54
PIN_LENGTH_MM = 2.54
FONT = "(effects (font (size 1.27 1.27)))"
HIDDEN_FONT = "(effects (font (size 1.27 1.27)) (hide yes))"

NC_TYPE_NAMES = frozenset({"NC"})
POWER_PIN_NAMES = frozenset({"3V3", "5V", "GND", "VCC", "VIN"})
LABEL_SEPARATOR = "/"


@dataclass(frozen=True)
class PinSpec:
    """A symbol pin: number, name, side and row (0 = top)."""

    number: str
    name: str
    on_left: bool
    row: int


def _pin_type(name: str) -> str:
    electrical_name = name.split(LABEL_SEPARATOR)[0]
    if electrical_name in NC_TYPE_NAMES:
        return "no_connect"
    if electrical_name in POWER_PIN_NAMES:
        return "passive"
    return "bidirectional"


def _pin_sexpr(pin: PinSpec, half_width: float) -> str:
    y = -pin.row * GRID_MM
    x = -(half_width + PIN_LENGTH_MM) if pin.on_left else half_width + PIN_LENGTH_MM
    angle = 0 if pin.on_left else 180
    return (
        f'(pin {_pin_type(pin.name)} line (at {x:.2f} {y:.2f} {angle}) '
        f"(length {PIN_LENGTH_MM}) "
        f'(name "{pin.name}" {FONT}) (number "{pin.number}" {FONT}))'
    )


def _symbol_sexpr(
    name: str,
    reference: str,
    value: str,
    description: str,
    pins: list[PinSpec],
    half_width: float,
) -> str:
    rows = max(pin.row for pin in pins) + 1
    top = GRID_MM
    bottom = -rows * GRID_MM
    pin_text = "\n      ".join(_pin_sexpr(pin, half_width) for pin in pins)
    return f"""  (symbol "{name}"
    (exclude_from_sim no) (in_bom yes) (on_board yes)
    (property "Reference" "{reference}" (at {-half_width:.2f} {top + 1.27:.2f} 0)
      (effects (font (size 1.27 1.27)) (justify left)))
    (property "Value" "{value}" (at {-half_width:.2f} {bottom - 1.27:.2f} 0)
      (effects (font (size 1.27 1.27)) (justify left)))
    (property "Footprint" "" (at 0 0 0) {HIDDEN_FONT})
    (property "Datasheet" "~" (at 0 0 0) {HIDDEN_FONT})
    (property "Description" "{description}" (at 0 0 0) {HIDDEN_FONT})
    (symbol "{name}_0_1"
      (rectangle (start {-half_width:.2f} {top:.2f}) (end {half_width:.2f} {bottom:.2f})
        (stroke (width 0.254) (type default)) (fill (type background))))
    (symbol "{name}_1_1"
      {pin_text})
    (embedded_fonts no))"""


# Symbol rows: each Arduino header is a block, with an empty row between blocks.
LEFT_BLOCKS = (range(1, 9), range(9, 15))  # power header, A0-A5
RIGHT_BLOCKS = (range(15, 23), range(23, 33))  # D0-D7, D8-SCL


def _block_rows(blocks: tuple[range, ...]) -> dict[int, int]:
    rows: dict[int, int] = {}
    next_row = 0
    for block in blocks:
        for number in block:
            rows[number] = next_row
            next_row += 1
        next_row += 1
    return rows


def esp32_board_symbol() -> str:
    """KS5016: power and analog headers on the left, digital headers on the right."""
    left_rows = _block_rows(LEFT_BLOCKS)
    rows = left_rows | _block_rows(RIGHT_BLOCKS)
    pins = [
        PinSpec(number, pin.label, int(number) in left_rows, rows[int(number)])
        for number, pin in ESP32_BOARD_PINS.items()
    ]
    return _symbol_sexpr(
        "KS5016_ESP32_Plus",
        "U",
        "KS5016_ESP32_Plus",
        "Keyestudio ESP32 PLUS (ESP32-WROOM-32, Arduino UNO shape), used through its headers",
        pins,
        half_width=10.16,
    )


def tag_symbol() -> str:
    """Gen2 tag as seen from the top: pins 1-8 down the left, 16-9 down the right."""
    pins = [
        PinSpec(number, pin_name, int(number) <= 8, _tag_row(int(number)))
        for number, pin_name in TAG_PIN_NAMES.items()
    ]
    return _symbol_sexpr(
        "MaUWB_Gen2_Tag",
        "U",
        "MaUWB_Gen2_Tag",
        "Makerfabs MaUWB_AOA Gen2 tag module, 16 edge pads, 1.27 mm pitch",
        pins,
        half_width=7.62,
    )


def _tag_row(number: int) -> int:
    return number - 1 if number <= 8 else 16 - number


def library_text() -> str:
    """The project symbol library file."""
    return (
        '(kicad_symbol_lib (version 20241209) (generator "table_remote_gen") '
        '(generator_version "1.0")\n'
        f"{esp32_board_symbol()}\n{tag_symbol()}\n)\n"
    )
