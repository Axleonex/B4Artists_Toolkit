"""Build, delete with the normal Object operator, reselect and rebuild."""
import bpy


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import simple_rig
    from test_custom_rig_host import _coords
    c = bpy.context
    mesh = c.active_object
    assert mesh and mesh.type == 'MESH' and not mesh.find_armature()
    original = list(mesh.vertex_groups.keys())
    n = len(original)

    def weights(limit):
        return [[(g.group,g.weight) for g in v.groups if g.group < limit]
                for v in mesh.data.vertices]

    initial = weights(n)
    rest = _coords(mesh)

    def select():
        c.view_layer.objects.active = mesh
        mesh.select_set(True)
        c.view_layer.update()

    def remove():
        bpy.ops.object.mode_set(mode='OBJECT')
        assert bpy.ops.object.delete() == {'FINISHED'}
        assert not mesh.find_armature()
        select()
        assert bpy.ops.boneforge.rig_humanoid.poll()

    def build(mode, variant='BODY'):
        c.scene.bc_quick_mode = mode
        if variant == 'BODY':
            result = bpy.ops.boneforge.rig_humanoid()
        else:
            result = bpy.ops.boneforge.custom_rig(variant=variant)
        assert result == {'FINISHED'}
        if c.scene.bc_simple_fit.is_active:
            assert bpy.ops.boneforge.body_fit_action(action='CONTINUE') == {'FINISHED'}
        rig = mesh.find_armature()
        assert c.mode == 'POSE' and rig and rig['bc_quick_mode'] == mode
        assert len([m for m in mesh.modifiers if m.type == 'ARMATURE' and m.object]) == 1
        assert list(mesh.vertex_groups.keys())[:n] == original and weights(n) == initial
        assert max((a-b).length for a,b in zip(rest,_coords(mesh))) < .001*mesh.dimensions.z
        p = rig.pose.bones['forearm.L' if mode == 'FK_ONLY' else 'hand_ik.L']
        if mode == 'FK_ONLY':
            p.rotation_mode = 'XYZ'
            p.rotation_euler.x = .55
        else:
            p.location.x = .03*mesh.dimensions.z
        assert max((a-b).length for a,b in zip(rest,_coords(mesh))) > .001*mesh.dimensions.z
        print('PASS', mode, variant, 'rest pose and deformation', len(mesh.vertex_groups))
        return rig

    select()
    rig = build('FK_ONLY')
    count = len(mesh.vertex_groups)
    slots = len(mesh.modifiers)
    remove()
    # Reproduce the original untagged 9.24.0 scene.
    del mesh['_bc_quick_bind']
    rig = build('IK_ONLY')
    assert len(mesh.vertex_groups) == count and len(mesh.modifiers) == slots
    bpy.ops.object.mode_set(mode='OBJECT')
    select()
    assert not bpy.ops.boneforge.rig_humanoid.poll()
    mesh.select_set(False)
    c.view_layer.objects.active = rig
    remove()
    # Alter an old weight, then force a late failure after the new bind.
    group = mesh.vertex_groups['spine']
    group.add([0], .375, 'REPLACE')
    before = weights(count)
    names = list(mesh.vertex_groups.keys())
    old = simple_rig._handles
    def fail(*args):
        raise RuntimeError('simulated late failure')
    simple_rig._handles = fail
    try:
        bpy.ops.boneforge.rig_humanoid()
        raise AssertionError('late failure expected')
    except RuntimeError as exc:
        assert 'simulated late failure' in str(exc), str(exc)
    finally:
        simple_rig._handles = old
    assert list(mesh.vertex_groups.keys()) == names and weights(count) == before
    assert not mesh.find_armature() and c.active_object == mesh
    build('FK_ONLY')
    assert weights(count) == before
    remove()
    for variant in ('HANDS', 'FACE', 'FULL', 'BODY'):
        build('IK_ONLY', variant)
        assert len(mesh.modifiers) == slots
        remove()
    total = len(mesh.vertex_groups)
    for variant in ('HANDS', 'FACE', 'FULL', 'BODY'):
        build('FK_ONLY', variant)
        assert len(mesh.vertex_groups) == total, list(mesh.vertex_groups.keys())[total:]
        remove()
    # Older Full rigs may be rebuilt as Body Only and then Full again.
    build('FK_ONLY', 'FULL')
    remove()
    del mesh['_bc_quick_bind']
    build('FK_ONLY')
    remove()
    build('IK_ONLY', 'FULL')
    remove()
    # New binds can be identified even after deleting the empty modifier.
    for mod in list(mesh.modifiers):
        if mod.type == 'ARMATURE':
            mesh.modifiers.remove(mod)
    build('FK_ONLY')
    assert len(mesh.modifiers) == slots
    print('PASS repeated deletion, variant changes, live rig guard, edited weights and rollback')
