# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["trimesh","numpy","manifold3d","networkx"]
# ///
"""Cut full-scale test pieces from the exported part meshes. No rebuild required."""

from pathlib import Path
import numpy as np
import trimesh as tm
import manifold3d as md

base = Path(__file__).resolve().parent / "exports"
dest = base / "fit-samples"
dest.mkdir(exist_ok=True)


def crop(name, source, center, size, flip):
    orig = tm.load_mesh(base / "assembly" / (source + ".stl"))
    solid = md.Manifold(
        md.Mesh(np.array(orig.vertices, np.float32), np.array(orig.faces, np.uint32))
    )
    box = md.Manifold.cube(size, center=True).translate(center)
    sliced = (solid ^ box).to_mesh()
    m = tm.Trimesh(sliced.vert_properties[:, :3], sliced.tri_verts)
    if flip:
        m.apply_transform(tm.transformations.rotation_matrix(np.pi, [1, 0, 0]))
    m.apply_translation([-m.bounds.mean(0)[0], -m.bounds.mean(0)[1], -m.bounds[0, 2]])
    path = dest / (name + ".stl")
    m.export(path)
    m = tm.load_mesh(path)
    print(name, m.extents, m.volume)
    assert m.is_volume and len(m.split()) == 1


crop("01_horn_socket", "turntable", (0, 56.5, 39.8), (39, 14, 6), False)
crop("02_guide_bore", "visor", (0, 56.5, 77), (26, 26, 5), True)
crop("03_guide_pin", "crown", (0, 56.5, 78), (23, 23, 11), True)
crop("04_board_mount", "turntable", (0, 67, 46), (31, 15, 19), False)
