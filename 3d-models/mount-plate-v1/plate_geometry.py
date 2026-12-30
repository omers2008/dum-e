"""Mount plate v1: single source of truth for the plate outline and hole table.

Frame: origin at the plate's top-left corner, X to the right, Y down (as in the scan), mm.
Diameters, overall size and the medium-hole gap are caliper values. Hole positions come
from the user's flatbed scan (fixed-radius circle fit, ruler-calibrated) and are good to
about +/-0.3 mm until checked with a caliper.
"""

from dataclasses import dataclass, replace
from enum import StrEnum


class Source(StrEnum):
    CALIPER = "caliper"
    SCAN = "scan"


@dataclass(frozen=True)
class HoleClass:
    name: str
    diameter: float
    color: str


@dataclass(frozen=True)
class Hole:
    hole_id: str
    x: float
    y: float
    hole_class: HoleClass
    position_source: Source = Source.SCAN

    @property
    def radius(self) -> float:
        return self.hole_class.diameter / 2


PLATE_WIDTH = 80.0
PLATE_HEIGHT = 107.8
PLATE_THICKNESS = 3.8
CORNER_RADIUS = 10.5  # scan estimate, confirm
CORNER_RADIUS_SOURCE = Source.SCAN

CENTER_BORE = HoleClass("center bore", 20.1, "#d9480f")
MEDIUM = HoleClass("medium", 10.16, "#1971c2")
BOTTOM_COLUMN = HoleClass("bottom column", 6.18, "#2f9e44")
SMALL = HoleClass("small", 3.65, "#7048e8")
TOP_SIX = HoleClass("top six", 3.45, "#c2255c")

# Medium holes: caliper gap 48.50 between inner rims -> 58.66 center to center.
MEDIUM_CENTER_DISTANCE = 48.50 + MEDIUM.diameter
MEDIUM_X_LEFT = (PLATE_WIDTH - MEDIUM_CENTER_DISTANCE) / 2

# Scan positions before datum correction (see SCAN_OFFSET_Y below).
SCAN_HOLES: tuple[Hole, ...] = (
    Hole("T1", 26.43, 3.32, SMALL),
    Hole("T2", 53.57, 3.32, SMALL),
    Hole("S1", 9.83, 10.10, TOP_SIX),
    Hole("S2", 9.83, 15.05, TOP_SIX),
    Hole("S3", 9.83, 20.15, TOP_SIX),
    Hole("S4", 70.17, 10.10, TOP_SIX),
    Hole("S5", 70.17, 15.05, TOP_SIX),
    Hole("S6", 70.17, 20.15, TOP_SIX),
    Hole("M1", MEDIUM_X_LEFT, 35.83, MEDIUM),
    Hole("M2", MEDIUM_X_LEFT + MEDIUM_CENTER_DISTANCE, 35.83, MEDIUM),
    Hole("P1", 26.43, 34.37, SMALL),
    Hole("P2", 53.57, 34.37, SMALL),
    Hole("P3", 30.08, 43.00, SMALL),
    Hole("P4", 58.14, 43.00, SMALL),
    Hole("P5", 21.91, 51.80, SMALL),
    Hole("P6", 58.09, 51.80, SMALL),
    Hole("C1", 40.00, 60.75, CENTER_BORE, Source.CALIPER),
    Hole("P7", 21.91, 69.70, SMALL),
    Hole("P8", 58.09, 69.70, SMALL),
    Hole("B1", 8.34, 78.00, BOTTOM_COLUMN),
    Hole("B2", 8.34, 88.45, BOTTOM_COLUMN),
    Hole("B3", 8.34, 98.98, BOTTOM_COLUMN),
    Hole("B4", 70.29, 78.00, BOTTOM_COLUMN),
    Hole("B5", 70.29, 88.45, BOTTOM_COLUMN),
    Hole("B6", 70.29, 98.98, BOTTOM_COLUMN),
    Hole("L1", 15.12, 92.72, SMALL),
    Hole("L2", 63.36, 94.95, SMALL),
)

# Caliper: top edge to the top rim of C1 = 50.57, so C1 sits at 50.57 + 10.05. The scan's
# top edge is blurred by shadow, so this one caliper value sets the Y datum for every hole.
C1_TOP_RIM_FROM_TOP_EDGE = 50.57
SCAN_C1_Y = 60.75
SCAN_OFFSET_Y = C1_TOP_RIM_FROM_TOP_EDGE + CENTER_BORE.diameter / 2 - SCAN_C1_Y

HOLES: tuple[Hole, ...] = tuple(replace(hole, y=hole.y + SCAN_OFFSET_Y) for hole in SCAN_HOLES)

HOLE_CLASSES: tuple[HoleClass, ...] = (CENTER_BORE, MEDIUM, BOTTOM_COLUMN, SMALL, TOP_SIX)
