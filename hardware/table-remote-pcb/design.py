"""Table remote board: parts and connections, the single source of truth.

Pin assignments come from the Pocket Arcade firmware and docs
(esp32-pocket-arcade: ESP32_Snake.ino, README "Hardware and setup", ESP32_Snake/README.md "Wiring")
and from the MaUWB_AOA Gen2 Tag datasheet (pin 1 GND, pin 16 VCC 3.3 V).
"""

from dataclasses import dataclass, field
from typing import NamedTuple

NET_3V3 = "+3V3"
NET_GND = "GND"


@dataclass(frozen=True)
class Part:
    """One schematic symbol: reference, value, library symbol and pin -> net map."""

    reference: str
    value: str
    lib_id: str
    footprint: str
    position_mm: tuple[float, float]
    pin_nets: dict[str, str]
    no_connect_pins: tuple[str, ...] = ()
    rotation_deg: int = 0
    solder_joints: int = 0
    note: str = ""
    extra_fields: dict[str, str] = field(default_factory=dict)


class HeaderPin(NamedTuple):
    """One pin of the ESP32 board's Arduino UNO headers: its ESP32 name and Arduino label."""

    gpio: str
    arduino: str = ""

    @property
    def label(self) -> str:
        return f"{self.gpio}/{self.arduino}" if self.arduino else self.gpio


# Keyestudio ESP32 PLUS (KS5016): an ESP32-WROOM-32 board in the Arduino UNO shape. Pin numbers
# follow KiCad's Module:Arduino_UNO_R3 footprint (1-8 power header, 9-14 A0-A5, 15-32 D0-D13,
# GND, AREF, SDA, SCL). ESP32 names are from the KS5016 schematic (headers JM1-JM4). On this
# board the IOREF and AREF positions carry 5V and the NC position carries IO0.
ESP32_BOARD_PINS: dict[str, HeaderPin] = {
    "1": HeaderPin("IO0"),
    "2": HeaderPin("5V", "IOREF"),
    "3": HeaderPin("RST"),
    "4": HeaderPin("3V3"),
    "5": HeaderPin("5V"),
    "6": HeaderPin("GND"),
    "7": HeaderPin("GND"),
    "8": HeaderPin("VIN"),
    "9": HeaderPin("IO32", "A0"),
    "10": HeaderPin("IO33", "A1"),
    "11": HeaderPin("IO34", "A2"),
    "12": HeaderPin("IO35", "A3"),
    "13": HeaderPin("IO36", "A4"),
    "14": HeaderPin("IO39", "A5"),
    "15": HeaderPin("RXD0", "D0"),
    "16": HeaderPin("TXD0", "D1"),
    "17": HeaderPin("IO26", "D2"),
    "18": HeaderPin("IO25", "D3"),
    "19": HeaderPin("IO17", "D4"),
    "20": HeaderPin("IO16", "D5"),
    "21": HeaderPin("IO27", "D6"),
    "22": HeaderPin("IO14", "D7"),
    "23": HeaderPin("IO12", "D8"),
    "24": HeaderPin("IO13", "D9"),
    "25": HeaderPin("IO5", "D10"),
    "26": HeaderPin("IO23", "D11"),
    "27": HeaderPin("IO19", "D12"),
    "28": HeaderPin("IO18", "D13"),
    "29": HeaderPin("GND"),
    "30": HeaderPin("5V", "AREF"),
    "31": HeaderPin("SDA"),
    "32": HeaderPin("SCL"),
}

ESP32_NETS: dict[str, str] = {
    "3V3": NET_3V3,
    "GND": NET_GND,
    "IO34": "JOY_X",
    "IO35": "JOY_Y",
    "IO12": "BTN_BACK",
    "IO13": "BTN_SELECT",
    "IO14": "BTN_ALT",
    "IO18": "TFT_SCL",
    "IO23": "TFT_SDA",
    "IO25": "TFT_RST",
    "IO26": "TFT_DC",
    "IO27": "TFT_CS",
}

# Pin names from the tag datasheet's pinout drawing (image3, re-read 2026-12-07).
TAG_PIN_NAMES: dict[str, str] = {
    "1": "GND",
    "2": "GND/TX",
    "3": "SWCLK",
    "4": "SWDIO",
    "5": "GLED_IO11",
    "6": "RLED_IO12",
    "7": "TXD_IO13",
    "8": "RXD_IO14",
    "9": "TDBY_IO10",
    "10": "CHG_IO9",
    "11": "IO0_TXD0",
    "12": "IO1_RXD0",
    "13": "~{RST}",
    "14": "ADC",
    "15": "3V3/RX",
    "16": "3V3",
}


def _esp32_pin_nets() -> dict[str, str]:
    """Map ESP32 board header pins to nets, by ESP32 name (all three GND pins are joined)."""
    return {
        number: ESP32_NETS[pin.gpio]
        for number, pin in ESP32_BOARD_PINS.items()
        if pin.gpio in ESP32_NETS
    }


def _esp32_unused_pins() -> tuple[str, ...]:
    used = _esp32_pin_nets()
    return tuple(number for number in ESP32_BOARD_PINS if number not in used)


PIN_SOCKET_FP = "Connector_PinSocket_2.54mm:PinSocket_1x{count:02d}_P2.54mm_Vertical"

PARTS: tuple[Part, ...] = (
    Part(
        reference="U1",
        value="Keyestudio ESP32 PLUS (KS5016)",
        lib_id="table_remote:KS5016_ESP32_Plus",
        footprint="table_remote:KS5016_Shield_Headers",
        position_mm=(45.72, 68.58),
        pin_nets=_esp32_pin_nets(),
        no_connect_pins=_esp32_unused_pins(),
        solder_joints=32,
        note="This board is a shield: its male pin headers plug into the KS5016 UNO headers; "
        "the KS5016 USB-C powers everything",
    ),
    Part(
        reference="J1",
        value="TFT 2in ST7789 (GMT020-02-8P)",
        lib_id="Connector:Conn_01x08_Socket",
        footprint=PIN_SOCKET_FP.format(count=8),
        position_mm=(139.7, 50.8),
        pin_nets={
            "1": NET_GND,
            "2": NET_3V3,
            "3": "TFT_SCL",
            "4": "TFT_SDA",
            "5": "TFT_RST",
            "6": "TFT_DC",
            "7": "TFT_CS",
            "8": NET_3V3,
        },
        solder_joints=8,
        note="Order GND VCC SCL SDA RST DC CS BL, pin 1 (square) is GND: checked on the module",
    ),
    Part(
        reference="J2",
        value="Joystick module",
        lib_id="Connector:Conn_01x05_Pin",
        footprint="Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
        position_mm=(139.7, 88.9),
        pin_nets={
            "1": "JOY_Y",
            "2": "JOY_X",
            "4": NET_3V3,
            "5": NET_GND,
        },
        no_connect_pins=("3",),
        solder_joints=5,
        note="Straight male header soldered through the module and the shield. Order Y X B V G "
        "as printed on the module, pin 1 = Y on the left; B (stick press) is unused",
    ),
    Part(
        reference="SW1",
        value="BACK (GPIO12)",
        lib_id="Switch:SW_Push",
        footprint="Button_Switch_THT:SW_PUSH-12mm",
        position_mm=(132.08, 119.38),
        pin_nets={"1": "BTN_BACK", "2": NET_GND},
        solder_joints=4,
        note="No external pull-up: GPIO12 is a boot strapping pin",
    ),
    Part(
        reference="SW2",
        value="SELECT (GPIO13)",
        lib_id="Switch:SW_Push",
        footprint="Button_Switch_THT:SW_PUSH-12mm",
        position_mm=(132.08, 132.08),
        pin_nets={"1": "BTN_SELECT", "2": NET_GND},
        solder_joints=4,
    ),
    Part(
        reference="SW3",
        value="ALT (GPIO14)",
        lib_id="Switch:SW_Push",
        footprint="Button_Switch_THT:SW_PUSH-12mm",
        position_mm=(132.08, 144.78),
        pin_nets={"1": "BTN_ALT", "2": NET_GND},
        solder_joints=4,
    ),
    Part(
        reference="U2",
        value="MaUWB_AOA Gen2 Tag",
        lib_id="table_remote:MaUWB_Gen2_Tag",
        footprint="table_remote:MaUWB_Gen2_Tag_PowerOnly",
        position_mm=(223.52, 68.58),
        pin_nets={"1": NET_GND, "16": NET_3V3},
        no_connect_pins=tuple(str(pin) for pin in range(2, 16)),
        solder_joints=4,
        note="Power only. Pads for pins 1 and 16, plus 2 unconnected pads that only hold it",
    ),
    Part(
        reference="C1",
        value="10uF",
        lib_id="Device:C_Polarized",
        footprint="Capacitor_THT:CP_Radial_D5.0mm_P2.00mm",
        position_mm=(213.36, 109.22),
        pin_nets={"1": NET_3V3, "2": NET_GND},
        solder_joints=2,
        note="Next to the tag: steadies its 3.3 V when the radio transmits",
    ),
    Part(
        reference="C2",
        value="100nF",
        lib_id="Device:C",
        footprint="Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
        position_mm=(231.14, 109.22),
        pin_nets={"1": NET_3V3, "2": NET_GND},
        solder_joints=2,
        note="Next to the tag pin 16",
    ),
)

# Screw holes are board-only footprints placed by gen_pcb.py from layout.py.


def expected_connections() -> dict[str, set[str]]:
    """Net name -> set of 'REF:pin' that must be on it (used by the netlist check)."""
    nets: dict[str, set[str]] = {}
    for part in PARTS:
        for pin, net in part.pin_nets.items():
            nets.setdefault(net, set()).add(f"{part.reference}:{pin}")
    return nets
