# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["build123d==0.13.0", "trimesh", "manifold3d", "numpy"]
# ///
"""DUM-E Capsule S. Dimensions in mm. Plate top z=0. Motor end +Y."""

import importlib.util, json, os, math
from pathlib import Path
from build123d import (
    Axis,
    Compound,
    Pos,
    Rot,
    Plane,
    Polygon,
    export_step,
    export_stl,
    extrude,
    fillet,
)
import trimesh as tm

root = Path(__file__).resolve().parent
out = root / "exports"
os.environ["WAITER_FRONT_EDGE"] = "bottom"
spec = importlib.util.spec_from_file_location(
    "capsule", root.parent / "waiter-body-capsule/build_parts.py"
)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
b = c.B3
s = b.SCANNER
Y = 56.5
R = 38.5
rotor_z = 5 + s.HEAD_BOTTOM_Z
board_z = 44
posts = [(-23, -14), (23, -14)]
translate = Pos(0, Y, 0)
span = b.Span


def cyl(x, y, r, a, d):
    return b.vertical_cylinder(x, y, 2 * r, span(a, d))


def box(l, r, f, t, a, d, rad=0):
    args = span(l, r), span(f, t), span(a, d)
    return b.rounded_box(*args, rad) if rad else b.box_between(*args)


def drive():
    # Fixed cup, seated directly on the B3 floor. Counter clearance for M3 heads.
    p = cyl(0, 0, R, 5, 37) - cyl(0, 0, R - 2.1, 8, 38)
    p += box(-24, 14, -8, 8, 7.5, 5 + s.TAB_BOTTOM_Z, 2)
    p -= box(-16.42, 7.18, -6.5, 6.5, 7.99, 26)
    p -= box(-26, -16, -3.2, 3.2, 8, 18)
    for x in s.SERVO_TAB_HOLES_X:
        p -= cyl(x, 0, 0.85, 18.5, 25)
    for x, y in b.bracket_bolt_points():
        p -= cyl(x, y - Y, 2, 4, 10)
        p -= cyl(x, y - Y, 3.45, 8, 39)
    p -= box(-6, 6, -40, -33, 8, 15)
    return translate * p


def turntable():
    # Stock horn keys into the underside, installed before the PCB.
    p = cyl(0, 0, R, rotor_z, 42.8)
    p -= Pos(0, 0, rotor_z - 1) * extrude(s.horn_outline(0.3), amount=2.5)
    p -= cyl(0, 0, 2.9, 36, 44)
    for x in (-11.5, 11.5):
        p -= cyl(x, 0, 0.75, 39, 42.5)
    for x, y in posts:
        p += cyl(x, y, 4, 42, 75.9)
        p -= cyl(x, y, 0.87, 68, 77)
    # Saddle for a narrow tie around the four flexible wires.
    p += box(-18, -12, -7, -1, 42, 48.2, 1)
    p -= box(-16.4, -13.6, -8, 0, 44.8, 46.5)
    # M2 at original PCB holes. Two small ledges locate the bottom edge.
    for x in (-10.5, 10.5):
        p += box(x - 2.55, x + 2.55, 4, 13.2, 42, 50, 0.65)
        p += box(x - 2.55, x + 2.55, 12, 15.7, 42, 44)
        p -= b.horizontal_hole_y(x, span(6.2, 14), board_z + 2.2, 1.75)
    return translate * p


def visor():
    p = cyl(0, 0, R, 42.8, 78.5)
    p = fillet(p.edges().sort_by(Axis.Z)[-1:], 3.4)
    p -= cyl(0, 0, R - 2, 42, 76)
    p -= cyl(0, 0, 8.55, 74, 81)
    for x, y in posts:
        p -= Pos(x, y, 78.5) * b.countersink(3, 2.55, 4.8)
    return translate * p


# A straight skirt lifts the flare above the swept cylinder. The stationary
# journal and cable bridge are part of the inverted crown, printed together.
c.CROWN_Z = span(80, 112)
c.PLATTER_Z = span(112, 115)
c.LIDAR_CENTER = (0, 82)
c.LIDAR_Z = 128
c.LIDAR_SCAN_Z = 157.8


def crown():
    p = c.crown_shape(80, 68, 6, c.CROWN_Z, 65) - c.crown_cavity()
    p += box(-40, 40, -53.9, 14.1, 72, 80, 6) - box(-37, 37, -50.9, 11.1, 71, 81, 3)
    p += c.insert_bosses()
    for x, y in b.MOUNT_POINTS:
        p += cyl(x, y, 5.5, 72, 110)
        p -= cyl(x, y, 1.85, 71, 77)
        p -= cyl(x, y, 4, 76, 113)
    for x, y in c.platter_screw_points():
        p -= cyl(x, y, 2.1, 105, 113)
    # Two paths share a covered channel. Wires enter from opposite sides.
    p += box(-14, 14, 13, 76, 81, 112, 11)
    p += cyl(0, Y, 8, 74.5, 84)
    p -= box(-7.5, 7.5, 3, 71, 84, 109, 2)
    p -= cyl(0, Y, 5.8, 73, 86)
    p -= box(-7, 7, 60.5, 69.5, 108, 114, 2)
    return p


def platter():
    # 11.9 mm forward of the column. Raised rear edge transitions continuously.
    p = cyl(0, -8, 90, 112, 143) - cyl(0, -8, 87.5, 115, 145)
    # Smooth half-cosine rise from 12 to 28 mm over the back half.
    samples = [
        (-98 + i * 90 / 32, 135 + 8 * math.cos(math.pi * i / 32)) for i in range(33)
    ]
    profile = [(-105, 143), *samples, (90, 127), (90, 150), (-105, 150)]
    p -= extrude(Plane.YZ * Polygon(*profile, align=None), amount=105, both=True)
    pod = box(-29, 29, 53, 111, 112, 128, 8)
    return p + pod - c.platter_cuts()


def acrylic():
    p = b.build_acrylic()
    for hole in b.PLATE.HOLES:
        p -= cyl(*b.hole_position(hole.hole_id), hole.radius, -5, 1)
    return p


def hardware():
    shift = Pos(0, Y + 14, board_z - s.BOARD_BOTTOM_Z)
    parts = {
        k: shift * getattr(s, "build_" + k)()
        for k in (
            "anchor_pcb",
            "anchor_shield",
            "antenna_patches",
            "anchor_connector",
            "plug",
        )
    }
    parts.update(
        acrylic=acrylic(),
        servo=Pos(0, Y, 5) * s.build_servo(),
        horn=Pos(0, Y, 5)
        * (s.build_horn() - cyl(0, 0, 2.43, s.HORN_BOTTOM_Z - 1, s.SPLINE_TOP_Z)),
        lidar=c.build_lidar(),
    )
    return parts


def main():
    for folder in ("assembly", "print"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    parts = {}
    labels = {}
    for k, fn in dict(
        drive=drive,
        turntable=turntable,
        visor=visor,
        crown=crown,
        platter=platter,
        body=b.build_body,
        door=b.build_door,
        drawer_upper=b.build_drawer_upper,
        drawer_lower=b.build_drawer_lower,
    ).items():
        print(k, flush=True)
        p = fn()
        assert p.is_valid and len(p.solids()) == 1, (k, p.is_valid, len(p.solids()))
        parts[k] = p
        rx = {"crown": 180, "visor": 180, "door": 90}.get(k, 0)
        bed = b.to_bed(Rot(X=rx) * p)
        f = out / "print" / f"{k}.stl"
        export_stl(bed, str(f), tolerance=0.025, angular_tolerance=0.1)
        m = tm.load_mesh(f)
        print(m.extents, m.is_volume, flush=True)
        labels[k] = dict(
            size_mm=m.extents.round(2).tolist(),
            volume_cm3=round(p.volume / 1000, 2),
            watertight=bool(m.is_watertight),
            solid=bool(m.is_volume),
        )
    parts.update(hardware())
    for k, p in parts.items():
        p.label = k
        export_stl(
            p,
            str(out / "assembly" / f"{k}.stl"),
            tolerance=0.025,
            angular_tolerance=0.1,
        )
    export_step(Compound(children=list(parts.values())), str(out / "Capsule-S.step"))
    (out / "layout.json").write_text(
        json.dumps(
            dict(
                parts=labels,
                axis=[0, Y],
                mounts={
                    i: b.hole_position(i)
                    for i in ["P1", "P2", "P5", "P6", "P7", "P8", "B3", "B6"]
                },
                tray=c.platter_screw_points(),
                lidar=c.lidar_hole_points(),
            ),
            indent=2,
        )
    )
    print("done")


if __name__ == "__main__":
    main()
