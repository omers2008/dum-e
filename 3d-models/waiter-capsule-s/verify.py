# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["trimesh","numpy","manifold3d"]
# ///
"""Checks against the actual STL files. Each name is a rigid part, no cable physics."""

import itertools as it, json
from pathlib import Path
import numpy as np
import trimesh as tm
import manifold3d as md

out = Path(__file__).parent / "exports"
layout = json.loads((out / "layout.json").read_text())
checks = {}


def test(name, v, ok):
    checks[name] = {"result": v, "pass": bool(ok)}
    if not ok:
        print("FAIL", name, v)


def read(path):
    m = tm.load_mesh(path)
    test(str(path.relative_to(out)) + " volume", round(float(m.volume), 2), m.is_volume)
    return m


for f in (out / "print").glob("*.stl"):
    mesh = read(f)
    test(
        f.stem + " bed",
        mesh.extents.round(2).tolist(),
        max(mesh.extents[:2]) <= 220 and abs(mesh.bounds[0, 2]) < 0.001,
    )
meshes = {p.stem: read(p) for p in (out / "assembly").glob("*.stl")}


def solid(m):
    return md.Manifold(
        md.Mesh(np.array(m.vertices, np.float32), np.array(m.faces, np.uint32))
    )


parts = {k: solid(m) for k, m in meshes.items()}
for k, p in parts.items():
    assert not p.is_empty(), k


def volume(a, b):
    return round(abs((a ^ b).volume()), 5)


for a, b in it.combinations(parts, 2):
    v = volume(parts[a], parts[b])
    test(f"{a} / {b} mm3", v, v < 0.001)
Y = layout["axis"][1]
spin = [
    "horn",
    "turntable",
    "visor",
    "anchor_pcb",
    "anchor_shield",
    "anchor_connector",
    "antenna_patches",
    "plug",
]


# Enclose ALL angles in conservative cylindrical shells by height.
# Sweep solid for the head. The upper hole surrounds a stationary hollow spigot.
def tube(r, z, h, inside=0):
    a = md.Manifold.cylinder(h, r, quality=192)
    if inside:
        a -= md.Manifold.cylinder(h + 2, inside, quality=192).translate((0, 0, -1))
    return a.translate((0, Y, z))


for k in spin[3:]:
    pts = meshes[k].vertices - [0, Y, 0]
    r = np.linalg.norm(pts[:, :2], axis=1).max()
    test(
        k + " enclosed radius mm",
        round(r, 3),
        r < 36.5 and pts[:, 2].min() > 42 and pts[:, 2].max() < 74.5,
    )
# The spline enters the keyed horn through z=38.5. Bound the rotating
# material around that socket, including the solid horn above its blind end.
sweep = (
    tube(38.55, 37.8, 0.70, 2.42)
    + tube(38.55, 38.5, 35.99)
    + tube(38.55, 74.49, 4.01, 8.49)
)
for k in set(parts) - set(spin):
    v = volume(sweep, parts[k])
    test("360 envelope / " + k, v, v < 0.001)
# Horn arm is above the servo. Hub and spline are coaxial.
hub = tube(3.45, 35.51, 2.29, 2.42)
test(
    "hub sweep vs servo",
    volume(hub, parts["servo"]),
    volume(hub, parts["servo"]) < 0.001,
)
for k in ["drawer_upper", "drawer_lower"]:
    for other in ["body", "crown", "drive"]:
        worst = max(
            volume(parts[k].translate((0, -mm, 0)), parts[other])
            for mm in np.linspace(0, 64.6, 34)
        )
        test(k + " travel / " + other, worst, worst < 0.001)
for k in ("body", "drive", "acrylic"):
    for name, xy in layout["mounts"].items():
        if (k == "drive" and not name.startswith("B")) or (
            k != "acrylic" and name in ("P7", "P8")
        ):
            continue
        pin = md.Manifold.cylinder(12, 1.5, quality=48).translate((*xy, -3.9))
        v = volume(pin, parts[k])
        test(k + " M3 shank " + name, v, v < 0.001)


# Hardware access at assembly time, before the next part goes on.
def access(name, xy, r, z1, z2, k):
    tool = md.Manifold.cylinder(z2 - z1, r, quality=64).translate((*xy, z1))
    v = volume(tool, parts[k])
    test(name, v, v < 0.001)


for k in ("B3", "B6"):
    access(k + " driver access", layout["mounts"][k], 3.23, 8.02, 60, "drive")
for i, point in enumerate(layout["tray"]):
    access("tray M3 " + str(i), point, 1.5, 111.95, 116, "platter")
for i, point in enumerate(layout["lidar"]):
    access("pod M2.5 " + str(i), point, 1.25, 110, 129, "platter")
    access("pod tool " + str(i), point, 3.4, 90, 124.98, "platter")
access("horn driver before PCB", (0, Y), 2.7, 39.31, 90, "turntable")
access("guide axial bore", (0, Y), 5.5, 74, 90, "crown")
for x in (-23, 23):
    access("cover M2 " + str(x), (x, Y - 14), 1, 75.98, 80, "visor")
# Conservative elevation bound for the tray at all azimuths.
m = meshes["platter"]
d = np.linalg.norm(m.vertices[:, :2] - [0, 82], axis=1)
clear = 157.8 - m.vertices[:, 2].max() - d.max() * np.tan(np.deg2rad(1.5))
test("tray below tilted scan mm", round(float(clear), 2), clear > 0)
report = dict(
    passed=sum(c["pass"] for c in checks.values()), count=len(checks), checks=checks
)
(out / "checks.json").write_text(json.dumps(report, indent=2))
print(report["passed"], report["count"])
assert report["passed"] == len(checks)
