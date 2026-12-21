"""Run via studio.py web. Bake the evaluated scene in plate coordinates, grouped by function."""

from collections import defaultdict

import base64, gzip, json
import bpy
import numpy as np


def bundle(root, scene, M):
    groups = defaultdict(list)
    graph = bpy.context.evaluated_depsgraph_get()
    for ob in scene.objects:
        unit = ob.get("unit")
        if not unit:
            continue
        ev = ob.evaluated_get(graph)
        mesh = ev.to_mesh()
        mesh.transform(ob.matrix_world)
        mesh.calc_loop_triangles()
        count = len(mesh.loop_triangles)
        if not count:
            ev.to_mesh_clear()
            continue
        vertices = np.empty(len(mesh.vertices) * 3, "f")
        mesh.vertices.foreach_get("co", vertices)
        indices = np.empty(count * 3, np.int32)
        mesh.loop_triangles.foreach_get("vertices", indices)
        coords = vertices.reshape(-1, 3)[indices]
        normals = np.empty(len(mesh.loops) * 3, "f")
        mesh.corner_normals.foreach_get("vector", normals)
        mesh.loop_triangles.foreach_get("loops", indices)
        ns = normals.reshape(-1, 3)[indices]
        groups[(unit, ob.data.materials[0].name)].append(np.hstack((coords, ns)))
        ev.to_mesh_clear()
    stream = []
    manifest = []
    for (unit, m), chunks in groups.items():
        v = np.concatenate(chunks, axis=0)
        v[:, :3] *= 100
        v[:, 3:] *= 32767
        stream.append(np.rint(v).astype("<i2").tobytes())
        manifest.append([unit, m, len(v)])
    materials = {k: [v["hex"], v["rough"], v["metal"]] for k, v in M.items()}

    def compress(binary):
        return base64.b64encode(
            gzip.compress(binary, compresslevel=5, mtime=0)
        ).decode()

    vendor = root.parent / "anchor-scanner-simple/vendor"
    html = (root / "viewer.html").read_text()
    html = (
        html.replace("%%LIB%%", compress((vendor / "three.module.js").read_bytes()))
        .replace("%%CONTROL%%", compress((vendor / "OrbitControls.js").read_bytes()))
        .replace("%%LICENSE%%", (vendor / "LICENSE.three.txt").read_text())
    )
    html = (
        html.replace("%%DATA%%", compress(b"".join(stream)))
        .replace("%%MANIFEST%%", json.dumps(manifest))
        .replace("%%MATERIALS%%", json.dumps(materials))
    )
    (root / "Capsule-S.html").write_text(html)
    print("Bundled", len(html), "bytes")
