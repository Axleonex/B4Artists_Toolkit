"""Bforartists background test on an unbound character. Never saves the scene."""
import bpy
from mathutils import Vector


def _check_size(arm, floor, height):
    bpy.context.view_layer.update()
    zs = [(arm.matrix_world @ p).z for b in arm.data.bones
          for p in (b.head_local, b.tail_local)]
    assert abs(min(zs) - floor) < 1e-5, (arm.name, min(zs), floor)
    assert abs(max(zs) - min(zs) - height) < 1e-5, (arm.name, max(zs), height)
    evaluated = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
    visible = [(evaluated.matrix_world @ p).z for b in evaluated.pose.bones
               for p in (b.head, b.tail)]
    assert abs(min(visible) - floor) < 1e-5
    assert abs(max(visible) - min(visible) - height) < 1e-5
    assert abs(evaluated.dimensions.z - height) < 1e-5
    assert tuple(arm.scale) == (1, 1, 1)


def _check_starters(ctx, entries, model):
    from boneforge.autorig import quick_human as qh
    assert len(entries) == 3
    cursor = ctx.scene.cursor.location.copy()
    ctx.scene.cursor.location = (1, -2, 3)
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.objects.active = None
    prefs = ctx.preferences.addons['boneforge'].preferences
    prefs.lock_in_front = False
    for entry in entries:
        assert bpy.ops.boneforge.add_quick_rig(
            rig_op_id=entry['op_id'], generate_control_rig=False,
            parent_with_auto_weights=False) == {'FINISHED'}
        _check_size(ctx.active_object, 3, 1.7)
        assert not ctx.active_object.show_in_front
    prefs.lock_in_front = True
    ctx.scene.cursor.location = cursor
    print('PASS common human height and cursor floor')
    # Wide mesh verifies height takes precedence over the longest axis.
    bpy.ops.mesh.primitive_cube_add(location=(1, -2, 4))
    mesh = ctx.active_object
    mesh.scale = (6, 1, 2)
    ctx.view_layer.update()
    for i, entry in enumerate(entries):
        if i == 1:
            result = bpy.ops.boneforge.add_starter_asset(
                relative_asset_identifier='Object/' + entry['asset_name'],
                generate_control_rig=False, parent_with_auto_weights=False)
        else:
            result = bpy.ops.boneforge.add_quick_rig(
                rig_op_id=entry['op_id'], generate_control_rig=False,
                parent_with_auto_weights=False)
        assert result == {'FINISHED'}
        arm = ctx.active_object
        assert arm.show_in_front and arm.bc_skin_mesh == mesh and not mesh.find_armature()
        _check_size(arm, 2, 4)
        qh.fit_armature_to_bbox(ctx, arm, *qh._mesh_world_bbox(mesh), entry['rig_name'])
        _check_size(arm, 2, 4)
    print('PASS consecutive buttons and shelf, wide target, repeated fit')
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.objects.active = model
    model.select_set(True)


def run():
    import addon_utils
    assert addon_utils.enable("boneforge", default_set=True)
    assert addon_utils.enable("rigify", default_set=True)
    from boneforge.autorig import quick_skin, simple_rig
    from test_custom_rig_host import _coords
    ctx = bpy.context
    model = ctx.active_object
    assert model.type == 'MESH'
    assert not bpy.ops.boneforge.quick_skin.poll()
    human_entries = [entry for entry in simple_rig._starters()
                     if entry['group'] == 'humans']

    _check_starters(ctx, human_entries, model)
    for entry in human_entries:
        bpy.ops.object.select_all(action='DESELECT')
        mesh = model.copy()
        mesh.data = model.data.copy()
        ctx.scene.collection.objects.link(mesh)
        mesh.scale *= 1.13
        mesh.select_set(True)
        ctx.view_layer.objects.active = mesh
        before = _coords(mesh)
        scale = mesh.scale.copy()
        names = list(mesh.vertex_groups.keys())
        def original_weights():
            return [[(g.group, g.weight) for g in v.groups if g.group < len(names)] for v in mesh.data.vertices]
        initial = original_weights()
        assert bpy.ops.boneforge.add_quick_rig(rig_op_id=entry['op_id'],rig_label=entry['label'],
               generate_control_rig=False,parent_with_auto_weights=False) == {'FINISHED'}
        arm = ctx.active_object
        ctx.view_layer.update()
        assert arm.type=='ARMATURE' and arm.bc_skin_mesh==mesh and arm.select_get()
        mesh_lo = min((mesh.matrix_world @ Vector(corner)).z
                      for corner in mesh.bound_box)
        mesh_hi = max((mesh.matrix_world @ Vector(corner)).z
                      for corner in mesh.bound_box)
        _check_size(arm, mesh_lo, mesh_hi - mesh_lo)
        assert mesh.scale == scale and not mesh.find_armature()
        assert bpy.ops.boneforge.quick_skin.poll(),quick_skin._problem(ctx,arm,mesh)
        if entry['rig_name']=='fallback':
            arm.bc_skin_mesh = None
            mesh.select_set(False)
            assert not bpy.ops.boneforge.quick_skin.poll()
            mesh.select_set(True)
            assert bpy.ops.boneforge.quick_skin.poll()
            arm.bc_skin_mesh = mesh
            mesh.select_set(False)
            conflict=mesh.vertex_groups.new(name="Hips")
            assert not bpy.ops.boneforge.quick_skin.poll()
            mesh.vertex_groups.remove(conflict)
            old = quick_skin.add_groups
            def fail(ob, rows, added):
                old(ob, rows[:3], added)
                raise ValueError('rollback test')
            quick_skin.add_groups = fail
            objects = set(bpy.data.objects.keys())
            try:
                quick_skin.bind(ctx,arm,mesh)
                assert False
            except ValueError as exc:
                assert str(exc)=='rollback test'
            finally:
                quick_skin.add_groups = old
            assert set(bpy.data.objects.keys())==objects and not mesh.find_armature()
            assert list(mesh.vertex_groups.keys())==names and original_weights()==initial
            print('PASS target, collision prevention and rollback')
        assert bpy.ops.boneforge.quick_skin()=={'FINISHED'}
        assert mesh.find_armature()==arm and ctx.active_object==arm
        assert not bpy.ops.boneforge.quick_skin.poll()
        assert list(mesh.vertex_groups.keys())[:len(names)]==names and original_weights()==initial
        rest = _coords(mesh)
        assert max((a-b).length for a,b in zip(rest,before)) < .0001*mesh.dimensions.z
        assert all(any(g.group>=len(names) and g.weight>0 for g in v.groups) for v in mesh.data.vertices)
        bone = arm.pose.bones.get('LeftUpperArm') or arm.pose.bones['upper_arm.L']
        bone.rotation_mode='XYZ'
        bone.rotation_euler.x=.7
        delta = max((a-b).length for a,b in zip(rest,_coords(mesh)))
        print('motion',entry['label'],delta)
        assert delta > .001*mesh.dimensions.z
        print('PASS',entry['label'],'mesh movement, rest pose, full coverage, old weights, no duplicate bind')
