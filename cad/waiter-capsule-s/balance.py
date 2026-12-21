# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["numpy", "trimesh"]
# ///
"""Static sensitivity scenarios for the short track footprint. All masses are estimates."""

from pathlib import Path
import json
import numpy as np
import trimesh as tm

out = Path(__file__).resolve().parent / "exports"
floor = -88.8
# Grams, millimetres. Chassis includes acrylic, standoffs and cells.
weights = [
    (650, [0, 6, floor + 32]),
    (85, [0, -20, 40]),
    (9, [0, 54, 22]),
    (15, [0, 68, 59]),
    (110, [0, 82, 145]),
    (30, [0, -8, 116]),
]
for f in (out / "print").glob("*.stl"):
    part = tm.load_mesh(out / "assembly" / f.name)
    weights.append((part.volume * 0.001 * 1.27 * 0.8, part.center_mass))


def scenario(items):
    m, p = zip(*(weights + items))
    x, y, z = np.average(p, axis=0, weights=m)
    contact = [40 - y, y + 28, 80.5 - abs(x)]
    return dict(
        estimated_mass_g=round(sum(m)),
        cg_mm=np.round([x, y, z - floor], 1).tolist(),
        margin_front_rear_side_mm=np.round(contact, 1).tolist(),
        tilt_front_rear_side_deg=np.round(
            np.degrees(np.arctan(np.array(contact) / (z - floor))), 1
        ).tolist(),
    )


report = {
    "empty": scenario([]),
    "small_cup_and_plate": scenario([(180, [-30, -30, 150]), (100, [29, 2, 126])]),
    "legacy_payload_on_center": scenario([(650, [0, -8, 150])]),
    "rear_load_stress_case": scenario([(650, [0, -68, 150])]),
}
print(report)
(out / "balance.json").write_text(json.dumps(report, indent=2))
