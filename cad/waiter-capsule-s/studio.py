# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = ["bpy==4.5.3", "numpy"]
# ///
"""Studio and offline viewer geometry from the same exported assembly."""

import bpy, json, os, sys
from math import cos, sin, pi, radians
from mathutils import Vector, Euler
from pathlib import Path

root = Path(__file__).resolve().parent
data = root / "exports"
layout = json.loads((data / "layout.json").read_text())
renders = root / "renders"
renders.mkdir(exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 0.001
M = {}
group = "chassis"


def lin(h):
    return [
        ((x / 255 + 0.055) / 1.055) ** 2.4 if x > 10 else x / 3294.6
        for x in bytes.fromhex(h)
    ] + [1]


def mat(name, h, rough=0.39, metal=0, grain=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = lin(h)
    m["hex"] = h
    m["metal"] = metal
    m["rough"] = rough
    m.roughness = rough
    m.metallic = metal
    n = m.node_tree.nodes
    bs = n.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = lin(h)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    if grain:
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 5.7
        noise.inputs["Detail"].default_value = 2.5
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = grain
        bump.inputs["Distance"].default_value = 0.024
        tex = n.new("ShaderNodeTexCoord")
        for output, input in [
            (tex.outputs["Object"], noise.inputs[0]),
            (noise.outputs[0], bump.inputs["Height"]),
            (bump.outputs[0], bs.inputs["Normal"]),
        ]:
            m.node_tree.links.new(output, input)
    M[name] = m
    return bs


mat("porcelain", "F2F0E9", 0.34, 0, 0.18)
mat("paper", "FEFCF4", 0.5, 0, 0.24)
mat("ink", "252930", 0.36, 0.18, 0.15)
mat("smoke", "141D25", 0.23, 0.24, 0.07)
mat("graphite", "363D44", 0.39, 0.32, 0.23)
mat("satin", "ECECE6", 0.28, 0.14)
mat("steel", "C3CDD0", 0.26, 0.84)
mat("brass", "D59A49", 0.26, 0.73)
mat("blue", "0096B7", 0.29, 0.65, 0.13)
mat("rubber", "202226", 0.63, 0, 0.42)
mat("black", "101215", 0.44, 0, 0.12)
mat("dark", "171C21", 0.27, 0.17)
mat("liner", "627077", 0.62, 0, 0.36)
mat("orange", "FA6B20", 0.33, 0.1)
mat("white", "FFF7E3", 0.33)
mat("copper", "DFA345", 0.25, 0.6)
mat("pcb", "105A4D", 0.34)
mat("cell", "2658BA", 0.38, 0.17)
mat("red", "C73722", 0.45)
mat("coffee", "733714", 0.21)
mat("latte", "C9874C", 0.42)
mat("foam", "FFF0CD", 0.49, 0, 0.08)
mat("ceramic", "FDF9ED", 0.22)
mat("pistachio", "ABC083", 0.42, 0, 0.2)
mat("choc", "633328", 0.42, 0, 0.2)
mat("cream", "F9D8B4", 0.36)
mat("rose", "CC694D", 0.41, 0, 0.2)
bs = mat("acrylic", "C2E6EC", 0.14)
bs.inputs["Transmission Weight"].default_value = 0.94
bs.inputs["IOR"].default_value = 1.49
mat("studio", "D9DDDF", 0.75)


def finish(obj, material, bevel=0, smooth=True, g=None):
    obj["unit"] = g or group
    obj.data.materials.append(M[material])
    if obj.type == "MESH":
        if smooth:
            obj.data.shade_smooth()
            obj.data.set_sharp_from_angle(angle=radians(38))
        if bevel:
            mod = obj.modifiers.new("Soft edge", "BEVEL")
            mod.width = bevel
            mod.segments = 3
            mod.harden_normals = True
            mod.limit_method = "ANGLE"
            mod.angle_limit = 0.64
            mod.use_clamp_overlap = True
            mod = obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
            mod.keep_sharp = True
    return obj


def obj(name, d, pos, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = rot
    return o


def geo(name, verts, faces, pos, material, bevel=0, rot=(0, 0, 0), smooth=True):
    m = bpy.data.meshes.new(name)
    m.from_pydata(verts, [], faces)
    m.update()
    return finish(obj(name, m, pos, rot), material, bevel, smooth)


def box(p, d, m, b=0, rot=(0, 0, 0)):
    x, y, z = [i / 2 for i in d]
    verts = [
        (-x, -y, -z),
        (x, -y, -z),
        (x, y, -z),
        (-x, y, -z),
        (-x, -y, z),
        (x, -y, z),
        (x, y, z),
        (-x, y, z),
    ]
    return geo(
        "Panel",
        verts,
        [(3, 2, 1, 0), (4, 5, 6, 7)]
        + [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        p,
        m,
        b,
        rot,
    )


def lathe(p, profile, m, b=0, n=80, rot=(0, 0, 0), closed=False):
    v = [
        (r * cos(2 * pi * i / n), r * sin(2 * pi * i / n), z)
        for r, z in profile
        for i in range(n)
    ]
    faces = []
    for j in range(len(profile) - 1 + int(closed)):
        a = j * n
        c = ((j + 1) % len(profile)) * n
        faces.extend((a + i, a + (i + 1) % n, c + (i + 1) % n, c + i) for i in range(n))
    if not closed:
        faces += [tuple(reversed(range(n))), tuple(range(len(v) - n, len(v)))]
    return geo("Turned", v, faces, p, m, b, rot, n > 8)


def cyl(p, r, h, m, b=0, n=64, rot=(0, 0, 0)):
    return lathe(p, [(r, -h / 2), (r, h / 2)], m, b, n, rot)


def ring(p, r, t, h, m, b=0, n=80, rot=(0, 0, 0)):
    return lathe(
        p,
        [(r, -h / 2), (r, h / 2), (r - t, h / 2), (r - t, -h / 2)],
        m,
        b,
        n,
        rot,
        True,
    )


def wire(points, r, m):
    curve = bpy.data.curves.new("Cable", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = r
    curve.bevel_resolution = 3
    sp = curve.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for pt, p in zip(sp.bezier_points, points):
        pt.co = p
        pt.handle_left_type = pt.handle_right_type = "AUTO"
    return finish(obj("Cable", curve, (0, 0, 0)), m)


font = bpy.data.fonts.load(str(root.parent / "anchor-scanner-simple/vendor/font-5.ttf"))


def label(txt, p, size, m, rot=(0, 0, 0), space=1.1):
    f = bpy.data.curves.new("Mark", "FONT")
    f.body = txt
    f.font = font
    f.size = size
    f.space_character = space
    f.align_x = "CENTER"
    f.align_y = "CENTER"
    f.extrude = 0.016
    f.resolution_u = 5
    return finish(obj(txt, f, p, rot), m)


def screw(p, r=2.7, h=1.5, rot=(0, 0, 0), m="steel"):
    cyl(p, r, h, m, min(0.32, h / 3), 32, rot)
    cyl(
        Vector(p) + Euler(rot).to_matrix() @ Vector((0, 0, h / 2 + 0.015)),
        r * 0.52,
        0.06,
        "black",
        0,
        6,
        rot,
    )


def cad(k, m, g, b=0.22):
    bpy.ops.wm.stl_import(filepath=str(data / "assembly" / (k + ".stl")))
    o = bpy.context.object
    return finish(
        o,
        m,
        0
        if k
        in (
            "anchor_pcb",
            "acrylic",
            "turntable",
            "platter",
            "body",
            "crown",
            "drawer_lower",
            "drawer_upper",
        )
        else b,
        g=g,
    )


for k, m, g in [
    ("body", "porcelain", "body"),
    ("acrylic", "acrylic", "chassis"),
    ("crown", "ink", "crown"),
    ("platter", "porcelain", "tray"),
    ("door", "porcelain", "door"),
    ("drive", "porcelain", "drive"),
    ("turntable", "graphite", "spin"),
    ("visor", "smoke", "visor"),
    ("anchor_pcb", "pcb", "spin"),
    ("anchor_shield", "steel", "spin"),
    ("anchor_connector", "white", "spin"),
    ("antenna_patches", "copper", "spin"),
    ("plug", "white", "spin"),
    ("servo", "cell", "servo"),
    ("horn", "white", "spin"),
    ("drawer_lower", "graphite", "lower"),
    ("drawer_upper", "graphite", "upper"),
]:
    cad(k, m, g, 0.12 if g == "spin" else 0.36)
Y = 56.5
side = (0, pi / 2, 0)
front = (pi / 2, 0, pi)
group = "chassis"
# The axle distance and track gauge are estimates from the plate-scaled photo.
# Belt follows a tangent racetrack. All grousers follow the tangent, including the return.
ground = -88.8
z0 = ground + 26
cy = 6
span = 68
rad = 23


def tread(u):
    if u < span:
        return (cy - span / 2 + u, z0 + rad, 0)
    u -= span
    if u < pi * rad:
        a = u / rad
        return cy + span / 2 + rad * sin(a), z0 + rad * cos(a), -a
    u -= pi * rad
    if u < span:
        return cy + span / 2 - u, z0 - rad, -pi
    a = (u - span) / rad
    return cy - span / 2 - rad * sin(a), z0 - rad * cos(a), -pi - a


for sign in (1, -1):
    x = sign * 59.5
    for i in range(44):
        y, z, a = tread(i * (span + pi * rad) * 2 / 44)

        def link(dx, v, w, sz, mat):
            box(
                (x + dx, y + v * cos(a) - w * sin(a), z + v * sin(a) + w * cos(a)),
                sz,
                mat,
                0.18,
                (a, 0, 0),
            )

        link(0, 0, 0, (41.4, 5.96, 2.5), "black")
        link(0, -1.55, 2, (42, 1.8, 2), "rubber")
        for q in [-17, -6, 0, 6, 15, 19]:
            # Chamfered, tapered raised pads mirror the stock rubber tread.
            w = 2.32 if q != 19 else 1.25
            poly = [(-w, -1.72), (w, -1.72), (0.65 * w, 1.72), (-0.65 * w, 1.72)]
            v = [(q + u, vv + 1.08, h) for h in (1.12, 2.55) for u, vv in poly]
            faces = [(3, 2, 1, 0), (4, 5, 6, 7)] + [
                (k, (k + 1) % 4, (k + 1) % 4 + 4, k + 4) for k in range(4)
            ]
            geo("Pad", v, faces, (x, y, z), "rubber", 0.15, (a, 0, 0))
        link(-11, 1.3, 1.65, (4.5, 1.7, 1.2), "graphite")
        for q in (-20, 20):
            cyl((x + q, y, z), 0.92, 2.1, "graphite", 0.12, 12, side)
    for y in (cy - 34, cy + 34):
        cyl((x, y, z0), 21.35, 37, "black", 0.6, 72, side)
        ring((x + sign * 18.6, y, z0), 20.7, 2.5, 1.6, "rubber", 0.35, 64, side)
        face = "satin" if y > 0 else "graphite"
        cyl((x + sign * 18.8, y, z0), 17.65, 1.25, face, 0.45, 64, side)
        ring((x + sign * 19.5, y, z0), 16.2, 1.05, 0.8, face, 0.16, 64, side)
        cyl((x + sign * 19.8, y, z0), 6.1, 1.9, "ink", 0.3, 48, side)
        screw((x + sign * 21.1, y, z0), 3.7, 1.4, (0, sign * pi / 2, 0))
        for i in range(8):
            a = i * pi / 4
            cyl(
                (x + sign * 19.48, y + 11 * cos(a), z0 + 11 * sin(a)),
                2.4,
                0.35,
                "black",
                0.12,
                24,
                side,
            )
        cyl((sign * 34, y, z0), 5.5, 13, "brass", 0.15, 32, side)
    box((sign * 34, 5, z0), (3, 94, 20), "blue", 1.2)
    cyl((sign * 16, 40, z0), 11.1, 31, "steel", 0.65, 48, side)
    cyl((sign * 26, 40, z0), 11.55, 10, "graphite", 0.45, 56, side)
    for y in [6, 21, 37, 49, -7, -25]:
        screw((sign * 35.8, y, z0 + 4), 2.4, 1, (0, sign * pi / 2, 0))
    box((sign * 18, 6.7, z0), (9, 27, 26), "ink", 1.5)
for z in (-50, -76):
    box((0, 11, z), (29, 87, 2.4), "blue", 1.15)
    for y in range(-25, 54, 8):
        for x in (-10, 0, 10):
            cyl((x, y, z + 1.205), 1.9, 0.04, "black", 0, 16)
    box((0, 6.7, z), (55, 26, 2.4), "blue", 1)
for k in ("P5", "P6", "P7", "P8"):
    x, y = layout["mounts"][k]
    cyl((x, y, -26.3), 3.2, 45, "brass", 0.16, 6)
    cyl((x, y, -47), 3.42, 0.8, "steel", 0.1, 30)
    screw((x, y, -52.1), 2.8, 2, (pi, 0, 0))
    if k in ["P7", "P8"]:
        screw((x, y, 1), 2.8, 2)
box((0, -32, -46), (73, 42, 5), "black", 1.8)
for x in [-35, 35]:
    box((x, -32, -36), (2, 41, 20), "black", 0.85)
for y in [-42, -22]:
    cyl((0, y, -34), 9.2, 66, "cell", 0.85, 64, side)
    for x in (-32, 32):
        ring((x, y, -34), 9.28, 0.35, 1.6, "dark", 0.1, 36, side)
wire(
    [(-31, -46, -32), (-33, -20, -20), (-29, 0, -20), (-7, 7, -14), (-3, 7, 1)],
    0.89,
    "red",
)
wire(
    [(-31, -44, -35), (-31, -23, -27), (-26, 0, -23), (-4, 7, -15), (0, 7, 1)],
    0.92,
    "black",
)
for x in (-1, 1):
    wire(
        [(x * 10, 40, -52), (x * 14, 33, -35), (x * 10, 14, -22), (x * 4, 7, 0)],
        1.65,
        "rubber",
    )
group = "body"
for sign in (-1, 1):
    # Printed graphic on the side. All decoration is optional.
    rot = (pi / 2, 0, sign * pi / 2)
    label("DUM-E", (sign * 40.04, -19.9, 44), 10.8, "ink", rot, 1.13)
    label("C A P S U L E    /    S", (sign * 40.04, -19.9, 35), 2.7, "ink", rot)
    for i in range(13):
        box(
            (sign * 40.04, -39 + i * 3.2, 16),
            (0.12, 1.3, 6 if i % 4 == 0 else 3.1),
            "orange" if i == 12 else "graphite",
            0.04,
        )
group = "drive"
ring((0, Y, 34.6), 38.58, 0.25, 1.6, "orange", 0.08, 128)
for i in range(-10, 11):
    a = radians(9 * i)
    box(
        (38.52 * sin(a), Y + 38.52 * cos(a), 28),
        (0.64, 0.14, 4 if i % 5 == 0 else 1.8),
        "ink",
        0.03,
        (0, 0, -a),
    )
for k in ("B3", "B6"):
    x, y = layout["mounts"][k]
    screw((x, y, 9.1), 2.75, 2.2)
    cyl((x, y, -4.3), 4.8, 1, "steel")
    cyl((x, y, -6.1), 3.25, 2.6, "steel", 0.15, 6)
for x in (-18.37, 9.13):
    screw((x, Y, 27.2), 1.9, 1.4)
group = "spin"
for x in [-10.5, 10.5]:
    screw((x, Y + 15.55, 46.2), 1.8, 1.4, (-pi / 2, 0, 0))
screw((0, Y, 39.86), 2.1, 1.1)
for x in [-16, -4, 4, 16]:
    for z in (51, 53, 55):
        box((x, Y + 14.9, z), (0.9, 0.28, 0.54), "steel", 0.08)
label("UWB   /   AOA", (0, Y + 14.94, 70.6), 2.5, "white", front)
wire(
    [
        (-26.5, Y + 11.5, 48.15),
        (-30, Y + 10, 48.2),
        (-30, Y + 3, 48.9),
        (-23, Y - 3, 49.4),
        (-15, Y - 4, 49.6),
        (-5, Y - 3, 51),
        (-0.3, Y, 58),
        (0, Y, 74.5),
    ],
    1.3,
    "rubber",
)
group = "visor"
for x, y in [(-23, -14), (23, -14)]:
    screw((x, Y + y, 78.35), 2.2, 0.28)
# Twin amber registration marks are non-metallic decals on the rotating shell.
for q in (-1, 1):
    a = q * 0.293
    v = Vector((sin(a), cos(a), 0))
    p = Vector((0, Y, 60.5)) + v * 38.59
    outline = [
        (2.12 * cos(t), 5 * q0 + 2.12 * sin(t))
        for q0, start in [(1, 0), (-1, pi)]
        for t in [start + j * pi / 16 for j in range(17)]
    ]
    k = len(outline)
    verts = [(u, w, h) for w in (-0.17, 0.17) for u, h in outline]
    faces = [tuple(range(k)), tuple(reversed(range(k, 2 * k)))] + [
        (j, j + k, (j + 1) % k + k, (j + 1) % k) for j in range(k)
    ]
    geo("Heading", verts, faces, p, "orange", 0.06, (0, 0, -a))
box((0, Y + 38.54, 45.5), (1.6, 0.2, 4.6), "orange", 0.08)
group = "crown"
wire(
    [(0, Y, 74.5), (0, Y, 86), (0, Y - 4, 92), (0, 42, 94), (0, 10, 95), (0, -14, 81)],
    1.3,
    "black",
)
group = "upper"
box((0, -19, 65.3), (28, 55, 1.6), "pcb", 0.6)
box((0, -3, 67.5), (17, 18, 2.8), "steel", 0.5)
box((0, -47.5, 67.6), (9, 7, 3), "steel", 0.45)
for sign in (-1, 1):
    for i in range(19):
        cyl((sign * 12, -42 + i * 2.54, 60), 0.52, 13, "brass", 0, 8)
    box((sign * 23.5, -25, 46), (17, 22, 1.4), "cell", 0.45)
    box((sign * 23.5, -25, 49), (9, 9, 5), "ink", 0.56)
group = "lower"
box((0, -25, 13.3), (43, 43, 1.6), "red", 0.45)
box((0, -30, 20), (28, 13, 12), "ink", 0.65)
for i in range(-4, 5):
    box((i * 3, -30, 30), (1, 13, 10), "ink", 0.22)
group = "tray"
for x, y in layout["tray"]:
    screw((x, y, 114.87), 3, 0.22)
cyl((0, -8, 115.72), 60.35, 1.44, "liner", 0.55, 144)
ring((0, -8, 116.45), 57.5, 0.43, 0.12, "graphite", 0.04, 144)
ring((0, -8, 115.4), 90.08, 0.24, 1.1, "graphite", 0.06, 192)
# A stylised C1 housing within the 55.6 square footprint.
box((0, 82, 139.55), (55.6, 55.6, 23.1), "dark", 4)
box((0, 82, 131.7), (55.65, 55.65, 1.25), "graphite", 0.6)
for x, y in layout["lidar"]:
    screw((x, y, 151.12), 1.9, 0.3, m="graphite")
cyl((0, 82, 152), 25, 1.8, "ink", 0.45, 96)
cyl((0, 82, 158.1), 24.3, 11.4, "smoke", 0.8, 96)
cyl((0, 82, 166.25), 24.98, 6.1, "black", 1.35, 96)
ring((0, 82, 164), 25, 0.38, 0.82, "orange", 0.14, 96)
ring((0, 82, 169.27), 20.6, 0.5, 0.14, "graphite", 0.06, 96)
label("RPLIDAR", (0, 82, 169.37), 5.2, "satin", (0, 0, pi))
label("C1", (0, 76, 169.37), 3.1, "orange", (0, 0, pi))
group = "service"
# Reference café load. Flat white, paper cup and ceramic tasting plate.
x, y = -30, -30
lathe(
    (x, y, 116.45),
    [
        (20, 0),
        (21, 0.5),
        (21.4, 1.4),
        (29, 69),
        (28.7, 69.8),
        (27.4, 69.8),
        (26.9, 68),
        (20, 4),
    ],
    "paper",
    0.28,
    120,
)
ring((x, y, 186), 30.05, 3.1, 3, "white", 1.4, 128)
lathe(
    (x, y, 116.45),
    [(23, 15), (23.6, 15.4), (27.6, 50), (27.2, 50.5), (26.5, 50.5), (22.55, 15)],
    "liner",
    0.12,
    96,
    closed=True,
)
cyl((x, y, 182.9), 27, 1, "latte", 0.35, 112)
ring((x, y, 183.4), 26.85, 1.4, 0.18, "coffee", 0.08, 96)
for i in range(7):
    for q in [-1, 1]:
        s = 10 - i * 0.85
        a = 0.35 * q
        p = (x + q * (s * 0.61), y - 10 + i * 3.6, 183.54)
        o = cyl(p, 1, 0.12, "foam", 0, 36, (0, 0, a))
        o.scale = (s * 0.86, 2.05, 1)
wire([(x, y - 17, 183.56), (x + 0.3, y, 183.6), (x, y + 17, 183.6)], 0.68, "foam")
x, y = 29, 2
lathe(
    (x, y, 116.45),
    [
        (21, 0),
        (22, 0.3),
        (23, 1.3),
        (30, 3.1),
        (34, 6),
        (33.9, 7),
        (33, 7.6),
        (31.8, 7.4),
        (28, 5.4),
        (23, 4),
        (18, 3.8),
    ],
    "ceramic",
    0.28,
    100,
)
for i, m in enumerate(["pistachio", "rose", "choc"]):
    a = 2 * pi * i / 3 + 0.42
    p = (x + 16 * cos(a), y + 16 * sin(a), 120.45)
    for dz in (0, 7.5):
        lathe(
            (p[0], p[1], p[2] + dz),
            [
                (10, 0),
                (12, 1),
                (12.55, 2.6),
                (12.7, 4.1),
                (11.8, 5.4),
                (9, 6.7),
                (5, 7.2),
            ],
            m,
            0.3,
            48,
        )
    cyl((p[0], p[1], p[2] + 6.7), 12.25, 3.3, "cream", 0.8, 48)
print("geometry ready", len(scene.objects), flush=True)
bpy.context.view_layer.update()
if "web" in sys.argv:
    from pack import bundle

    bundle(root, scene, M)
    sys.exit(0)
group = "studio"
box((0, 0, ground - 0.54), (20000, 20000, 1), "studio")
scene.render.engine = "CYCLES"
scene.cycles.samples = int(os.getenv("SAMPLES", "6"))
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.04
scene.render.threads_mode = "FIXED"
scene.render.threads = 10
if os.getenv("METAL"):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    for device in prefs.get_devices_for_type("METAL"):
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
world = bpy.data.worlds.new("Gallery")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.84, 1, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.25


def aim(o, t):
    o.rotation_euler = (Vector(t) - o.location).to_track_quat("-Z", "Y").to_euler()


def light(p, t, w, h, l, c):
    lamp = bpy.data.lights.new("Softbox", "AREA")
    lamp.energy = l * 495
    lamp.shape = "RECTANGLE"
    lamp.size = w
    lamp.size_y = h
    lamp.color = c
    o = obj("Softbox", lamp, p)
    aim(o, t)


light((-215, 240, 420), (0, 0, 54), 330, 340, 4400, (1, 0.94, 0.86))
light((300, 92, 240), (0, 0, 30), 155, 335, 2300, (0.82, 0.91, 1))
light((85, -340, 305), (0, 0, 55), 190, 360, 4300, (1, 0.96, 0.9))
light((-190, 280, 20), (0, 40, 42), 38, 155, 440, (0.9, 0.95, 1))
camera = bpy.data.cameras.new("Camera")
cam = obj("Camera", camera, (360, 575, 322))
scene.camera = cam
camera.clip_end = 20000
camera.lens = 76
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"
scene.render.resolution_percentage = 100


def render(name, location, target, lens, width, height):
    cam.location = location
    aim(cam, target)
    camera.lens = lens
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.filepath = str(renders / (name + ".png"))
    bpy.ops.render.render(write_still=True)


n = int(os.getenv("SIZE", "600"))
if "set" in sys.argv:
    render("hero", (345, 596, 366), (0, 4, 47), 74, n, int(n * 1.14))
    for o in scene.objects:
        k = o.get("unit")
        if k == "door" or k == "service":
            o.hide_render = True
        if k == "upper":
            o.location.y -= 61
        if k == "lower":
            o.location.y -= 41
    render("back", (-375, -560, 285), (0, -10, 40), 74, n, n)
    for o in scene.objects:
        k = o.get("unit")
        if k in ("visor", "tray", "service", "crown", "drive", "upper", "lower"):
            o.hide_render = True
    render("inside", (117, 321, 118), (0, 55, 39), 84, n, n)
elif "open" in sys.argv:
    for o in scene.objects:
        if o.get("unit") in ("visor", "tray", "service", "crown", "drive"):
            o.hide_render = True
    render("inside", (117, 321, 118), (0, 55, 39), 84, n, n)
elif "back" in sys.argv:
    for o in scene.objects:
        k = o.get("unit")
        if k == "door" or k == "service":
            o.hide_render = True
        if k == "upper":
            o.location.y -= 61
        if k == "lower":
            o.location.y -= 41
    render("back", (-375, -560, 285), (0, -10, 40), 74, n, n)
else:
    render("hero", (345, 596, 366), (0, 4, 47), 74, n, int(n * 1.14))
