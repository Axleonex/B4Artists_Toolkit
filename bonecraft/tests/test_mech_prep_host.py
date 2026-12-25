"""Bforartists host coverage for rigid parts, origin placement and hinge setup."""
import math

import addon_utils
import bmesh
import bpy
from mathutils import Vector

from boneforge.mechanisms import build, parts, records, validate


def _pick(*objs):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def _positions(objects):
    return sorted(tuple(round(float(component), 4) for component in obj.matrix_world @ v.co)
                  for obj in objects for v in obj.data.vertices)


def _near(left, right):
    return (Vector(left) - Vector(right)).length < 1e-4


def run():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("boneforge", default_set=True)
    context = bpy.context
    vertices = [(1, 0, 0), (2, 0, 0), (1, 2, 0),
                (2, 4, 0), (3, 4, 0), (3, 5, 0),
                (-2, 0, 0), (-1, 0, 0), (-2, 1, 0)]
    # A circular pin rim on the left acts as the moving part.
    ring = [(4.0, 1 + math.cos(a * math.tau / 12), 1 + math.sin(a * math.tau / 12))
            for a in range(12)]
    vertices += ring
    edges = [(9 + a, 9 + (a + 1) % 12) for a in range(12)]
    mesh = bpy.data.meshes.new("Robot mesh")
    mesh.from_pydata(vertices, edges, [(0, 1, 2), (3, 4, 5), (6, 7, 8)])
    source = bpy.data.objects.new("Robot", mesh)
    context.scene.collection.objects.link(source)
    source.location = (2.5, -3.0, 6.0)
    source.rotation_euler.x = math.pi / 4
    source.scale = (2.0, 1.0, 1.0)
    _pick(source)
    context.view_layer.update()
    before = _positions([source])
    ring_pivot = source.matrix_world @ Vector((4, 1, 1))
    static_center = source.matrix_world @ Vector((-1.5, 0.5, 0))

    assert bpy.ops.boneforge.mech_scan_parts() == {'FINISHED'}
    plan = context.window_manager.bonecraft_mech_prep
    assert plan.count == 4 and len(plan.rows) == 4
    plan.rows[0].name = "Base Assembly"
    plan.rows[2].name = "Spare Cover"
    plan.rows[3].name = "Pin"
    assert bpy.ops.boneforge.mech_prep_select() == {'FINISHED'}
    bm = bmesh.from_edit_mesh(source.data)
    bm.verts.ensure_lookup_table()
    assert {v.index for v in bm.verts if v.select} == {0, 1, 2}
    bm.verts[3].select_set(True)
    bmesh.update_edit_mesh(source.data, loop_triangles=False, destructive=False)
    assert bpy.ops.boneforge.mech_prep_group() == {'FINISHED'}
    assert plan.rows[0].islands == "0,1"
    assert bpy.ops.boneforge.mech_prep_ungroup() == {'FINISHED'}
    assert len(plan.rows) == 4
    assert bpy.ops.boneforge.mech_prep_group() == {'FINISHED'}
    plan.rows[0].name = "Base Assembly"
    context.scene.cursor.location = (0.9, -0.3, 0.5)
    assert bpy.ops.boneforge.mech_prep_origin() == {'FINISHED'}
    assert bpy.ops.boneforge.mech_separate_parts() == {'FINISHED'}
    context.view_layer.update()
    base, spare, pin = [bpy.data.objects[name] for name in ("Base Assembly", "Spare Cover", "Pin")]
    assert source.hide_get() and source.hide_render
    assert all(obj.get(parts.PREPARED_SOURCE) == source for obj in (base, spare, pin))
    assert _positions([base, spare, pin]) == before
    assert _near(base.matrix_world.translation, context.scene.cursor.location)
    assert _near(spare.matrix_world.translation, static_center)
    assert _near(pin.matrix_world.translation, ring_pivot)
    assert len(parts.islands(base.data)) == 2

    _pick(base)
    assert bpy.ops.boneforge.mech_add_parts() == {'FINISHED'}
    arm = base.parent
    assert len(arm.data.bonecraft_mech.parts) == 1, "Grouped islands must stay one part when added alone"
    assert set(validate._coverage(context, arm)[0]) == {spare, pin}

    _pick(arm, pin)
    assert bpy.ops.boneforge.mech_add_parts() == {'FINISHED'}
    assert validate._coverage(context, arm)[0] == [spare]
    rec = arm.data.bonecraft_mech
    assert len(rec.parts) == 2
    _pick(pin)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='SELECT')
    assert bpy.ops.boneforge.mech_quick_hinge(moving=rec.parts[1].name, parent=rec.parts[0].name,
                                            placement='RIM', minimum=-20, maximum=65,
                                            preview=False) == {'FINISHED'}
    if context.mode == 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='OBJECT')
    context.view_layer.update()
    hinge = rec.mechanisms[0]
    assert rec.parts[1].parent == rec.parts[0].id
    assert _near(arm.matrix_world @ Vector(rec.parts[1].pivot), ring_pivot)
    assert abs(abs(hinge.axis[0]) - 1) < 1e-4
    assert _positions([base, spare, pin]) == before
    rig = records.to_model(arm)
    old_point = pin.matrix_world @ pin.data.vertices[0].co
    build.set_value(arm, rig, hinge.id, 45)
    context.view_layer.update()
    assert not _near(pin.matrix_world @ pin.data.vertices[0].co, old_point)
    assert bpy.ops.boneforge.mech_test(target=hinge.id) == {'FINISHED'}
    assert abs(build.get_value(arm, rig, hinge.id) - 45) < 1e-3
    assert bpy.ops.boneforge.mech_review() == {'FINISHED'}
    print("PASS: Mechanical part preparation, placement, rigid grouping, rim hinge and review", flush=True)


if __name__ == "__main__":
    run()
