"""Run inside a clean Bforartists process. All edits are on disposable data."""
import bpy
from mathutils import Vector
import boneforge
from test_rig_integrate_host import _box_humanoid, _centre, _moved, _refresh


def check_pose(mesh, regions):
    arm = mesh.find_armature()
    assert arm and bpy.context.mode == 'POSE'
    visible = [pb for pb in arm.pose.bones if not pb.bone.hide]
    assert len(visible) == 7 and all(pb.custom_shape for pb in visible)
    assert not bpy.ops.boneforge.rig_humanoid.poll()
    h = mesh.dimensions.z
    for part in ('hand', 'foot'):
        for side in ('L', 'R'):
            target = arm.pose.bones[part + '_ik.' + side]
            indices = [regions[part+'.'+s] for s in ('L','R')]
            start = [_centre(mesh, ids) for ids in indices]
            delta = Vector((0, 0, h*.09))
            target.location = target.bone.matrix_local.to_3x3().inverted() @ delta
            distances = [_moved(mesh, ids, pt)/h for ids,pt in zip(indices,start)]
            print('MOTION', target.name, distances)
            own = int(side == 'R')
            assert distances[own] > .025 and distances[1-own] < .01
            target.location = (0,0,0)
            _refresh()


def check_existing(mesh):
    """Optional test on a copy of an unbound Mixamo import."""
    groups = [g.name for g in mesh.vertex_groups]
    original = [[(g.group,g.weight) for g in v.groups] for v in mesh.data.vertices]
    regions = {}
    for side in ('Left','Right'):
        for part in ('Hand','Foot'):
            idx = groups.index('mixamorig:'+side+part)
            regions[part.lower()+'.'+side[0]] = [i for i,row in enumerate(original)
                                                  if any(g==idx and w>.5 for g,w in row)]
    rest = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    assert bpy.ops.boneforge.rig_humanoid() == {'FINISHED'}
    assert [g.name for g in mesh.vertex_groups][:len(groups)] == groups
    for v,values in zip(mesh.data.vertices, original):
        assert [(g.group,g.weight) for g in v.groups if g.group < len(groups)] == values
    _refresh()
    ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    error = max((ev.matrix_world @ v.co - pt).length for v,pt in zip(ev.data.vertices,rest))
    print("REST", error, "original groups", len(groups))
    assert error < mesh.dimensions.z*.001
    check_pose(mesh, regions)
    print('PASS imported body weights, rest pose and both sides')


def run():
    boneforge.register()
    from boneforge.autorig import simple_rig as simple
    ctx = bpy.context
    mesh, labels = _box_humanoid()
    ctx.view_layer.objects.active = mesh
    mesh.select_set(True)
    mesh.location.x += 1.7
    ctx.view_layer.update()
    draft = ctx.scene.bc_simple_fit
    saved = simple.inference.detect_landmarks

    def uncertain(*args):
        result = saved(*args)
        result.proposals['WRIST_LEFT'] = result.proposals['WRIST_LEFT'][0], .2
        return result

    simple.inference.detect_landmarks = uncertain
    try:
        # Manual placement is still available from Rigging Wizard.
        ctx.scene.bc_custom.hands = 'NONE'
        assert bpy.ops.boneforge.custom_rig(variant='CUSTOM') == {'FINISHED'}
        assert draft.is_active and 'WRIST_LEFT' in ctx.scene.bc_fit_issues
        assert bpy.ops.boneforge.body_fit_action(action='MANUAL') == {'FINISHED'}
        marker = simple.session.get_body_marker(draft,'ELBOW_LEFT')
        marker.position[0] += .01
        point = tuple(marker.position)
        bpy.ops.boneforge.body_fit_action(action='MANUAL')
        assert tuple(marker.position) == point
        assert bpy.ops.boneforge.body_fit_action(action='CANCEL') == {'FINISHED'}
        assert not draft.is_active and mesh.find_armature() is None
    finally:
        simple.inference.detect_landmarks = saved
    before = set(bpy.data.objects.keys())
    simple._detect(ctx, mesh, draft)
    original = simple._handles
    def fail(*args):
        raise RuntimeError('rollback probe')
    simple._handles = fail
    try:
        simple._build(ctx,mesh,draft)
        raise AssertionError("failed to exercise rollback")
    except RuntimeError as exc:
        assert str(exc) == 'rollback probe'
    finally:
        simple._handles = original
    assert before == set(bpy.data.objects.keys()) and not mesh.vertex_groups and not mesh.find_armature()
    simple.inference.detect_landmarks = uncertain
    try:
        assert bpy.ops.boneforge.rig_humanoid() == {'FINISHED'}
        assert not draft.is_active and ctx.mode == 'POSE'
    finally:
        simple.inference.detect_landmarks = saved
    check_pose(mesh,{lab:[i for i,name in enumerate(labels) if name==lab] for lab in set(labels)})
    print('PASS manual fit, cancel, failed fit rollback and body-only rig')
