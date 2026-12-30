"""Make the endpoint lettering part of the guide's non-rendering wire mesh."""

from math import cos, sin

import bpy


def _outline(text, font):
    if not text.strip():
        return [], []
    curve = bpy.data.curves.new("BC label outline", 'FONT')
    obj = None
    try:
        if font:
            curve.font = font
        curve.dimensions = '2D'
        curve.fill_mode = 'NONE'
        curve.resolution_u = 6
        curve.body = text
        obj = bpy.data.objects.new(curve.name, curve)
        mesh = obj.to_mesh()
        return ([(v.co.x, v.co.y) for v in mesh.vertices],
                [tuple(e.vertices) for e in mesh.edges])
    finally:
        if obj:
            obj.to_mesh_clear()
            bpy.data.objects.remove(obj)
        bpy.data.curves.remove(curve)


def rail(opts, angle):
    """Keep text upright relative to the armature, even on a vertical track."""
    left, right = (opts.fk_label, opts.ik_label) if opts.labels else ("", "")
    size = .18 * opts.label_size
    gap = .04 + .12 * opts.knob_size
    font = opts.label_font
    # Loaded fonts can be edited or replaced, so only cache the built-in font.
    key = repr((left, right, size, gap, angle))
    if not font:
        for obj in bpy.data.objects:
            if obj.type == 'MESH' and obj.get("_bc_switch_text") == key:
                return obj

    verts = [(0, 0, 0), (1, 0, 0), (0, 0, -.055), (0, 0, .055),
             (1, 0, -.055), (1, 0, .055)]
    edges = [(0, 1), (2, 3), (4, 5)]
    c, s = cos(angle), sin(angle)
    for end, text in enumerate((left, right)):
        points, lines = _outline(text, font)
        if not lines:
            continue
        xs, zs = zip(*points)
        mx, mz = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2
        # Project the bounding box onto the rail so neither label covers the knob.
        half = size * (abs(c) * (max(xs) - min(xs)) + abs(s) * (max(zs) - min(zs))) / 2
        center = end + (1 if end else -1) * (half + gap)
        base = len(verts)
        for x, z in points:
            x, z = (x - mx) * size, (z - mz) * size
            verts.append((center + c*x - s*z, 0, s*x + c*z))
        edges.extend((base + a, base + b) for a, b in lines)
    mesh = bpy.data.meshes.new("WGT-BC-Switch")
    mesh.from_pydata(verts, edges, [])
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    obj["_bc_switch_text"] = key
    obj["_bc_labels"] = opts.labels
    return obj
