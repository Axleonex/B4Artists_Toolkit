"""Bforartists host regression for the custom joint editor and its on-disk library."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import boneforge
import bpy
from mathutils import Matrix

from test_joint_presets_host import close, select


def rejected(op, **kwargs):
    try:
        assert op(**kwargs) == {'CANCELLED'}
    except RuntimeError as exc:
        assert 'Error' in str(exc), str(exc)


def run():
    boneforge.register()
    try:
        from boneforge.taskboard import joint_library as lib
        original = lib.path
        try:
            with TemporaryDirectory() as directory:
                lib.path = lambda: Path(directory) / 'library.json'
                check(lib)
        finally:
            lib.path = original
    finally:
        boneforge.unregister()


def check(lib):
    from boneforge.taskboard import joint_presets as j, joint_settings as manual
    op = bpy.ops.boneforge
    ctx = bpy.context
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    root = arm.data.edit_bones[0]
    for name in ('first', 'second'):
        bone = arm.data.edit_bones.new(name)
        bone.parent = root
        bone.head, bone.tail = root.tail, (0, 1, 1.5)
        bone.use_connect = name == 'second'
    bpy.ops.object.mode_set(mode="POSE")
    pb, other = arm.pose.bones['first'], arm.pose.bones['second']
    select(arm, pb)
    other.select = True
    other.lock_rotation[0] = True
    pair = [pb, other]
    before = [j._locks(p) for p in pair]
    assert manual.lock_state(pair, 'rotation', 0) is None
    for state in (True, False):
        op.joint_lock(action='AXIS', channel='rotation', index=0)
        assert manual.lock_state(pair, 'rotation', 0) is state
    for cmd in ('LOCK', 'UNLOCK', 'ROT', 'LOC', 'X', 'Y', 'Z'):
        op.joint_lock(action=cmd)
        for p in pair:
            assert tuple(p.lock_rotation) == tuple(cmd not in ('UNLOCK', 'ROT', a) for a in 'XYZ')
            assert tuple(p.lock_location) == (cmd not in ('LOC', 'UNLOCK'),) * 3
            assert tuple(p.lock_scale) == (cmd != 'UNLOCK',) * 3
    op.joint_lock(action='RESTORE')
    assert [j._locks(p) for p in pair] == before
    select(arm, pb)
    op.joint_lock(action='Y')
    op.joint_save(name='Locks')
    assert not manual.moving(lib.read()['Locks']['settings'])
    op.joint_lock(action='RESTORE')
    s = pb.bc_joint
    s.family = 'Custom'
    r = s.ranges
    r.rotation_on = (True, True, True)
    r.rotation_min, r.rotation_max = (-.1, -.2, -.3), (.4, .5, .6)
    r.rotation_affect = False
    r.location_on, r.scale_on = (True, False, False), (False, False, True)
    other.select = True
    rejected(op.joint_apply)
    assert not pb.constraints and not other.constraints
    select(arm, pb)
    op.joint_apply()
    assert op.joint_test.poll() and len(pb.constraints) == 3
    assert not pb.constraints[0].use_transform_limit
    assert pb.constraints[1].use_transform_limit
    for i, axis in enumerate('XYZ'):
        pb.matrix_basis = Matrix.Rotation(1, 4, axis)
        ctx.view_layer.update()
        close(pb.matrix, pb.bone.matrix_local @ Matrix.Rotation(r.rotation_max[i], 4, axis))
    pb.matrix_basis = Matrix.Identity(4)
    pb.location.x, pb.scale.z = 2, 3
    ctx.view_layer.update()
    evaluated = pb.bone.matrix_local.inverted() @ pb.matrix
    assert abs(evaluated.translation.x - .25) < .0001 and abs(evaluated.to_scale().z - 1.5) < .0001
    state = json.loads(s.saved)
    for group, i in manual.moving(state['settings']):
        pb.matrix_basis = Matrix.Identity(4)
        j._sample(pb, dict(state, preview=(group, i)), 2/3)
        value = pb.rotation_quaternion.angle if group == 'rotation' else getattr(pb, group)[i]
        assert abs(value - getattr(r, group + '_max')[i]) < .0001
    pb.matrix_basis = Matrix.Identity(4)
    r.rotation_min[0] = .9
    assert not op.joint_test.poll()
    rejected(op.joint_apply)
    assert json.loads(s.saved) == state
    r.rotation_min[0] = -.1
    op.joint_save(name='Wrist')
    r.rotation_max[0] = .75
    op.joint_manage(name='Wrist', action='UPDATE')
    saved = lib.read()
    export = lib.path().with_name('portable.json')
    op.joint_export(filepath=str(export))
    op.joint_manage(name='Wrist', action='DELETE')
    rejected(op.joint_import, filepath=str(export))
    assert set(lib.read()) == {'Locks'}
    op.joint_manage(name='Locks', action='DELETE')
    op.joint_import(filepath=str(export))
    assert lib.read() == saved
    saved['Wrist']['locks']['lock_scale'][0] = 1
    export.write_text(json.dumps(dict(format=lib.FORMAT, presets=saved)), encoding='utf-8')
    rejected(op.joint_import, filepath=str(export))
    op.joint_remove()
    op.joint_recall(name='Wrist')
    assert r.rotation_max[0] == .75 and len(pb.constraints) == 3
    r.location_on[0] = False
    op.joint_copy()
    select(arm, other)
    op.joint_paste()
    assert len(other.constraints) == 2 and j._locks(other) == j._locks(pb)
    op.joint_recall(name='Locks')
    assert not other.constraints and tuple(other.lock_rotation) == (True, False, True)
    op.joint_remove()
    assert j._locks(other) == before[1]
    print('PASS mixed locks, restore, XYZ stops, previews, batch safety, clipboard and JSON library')


if __name__ == '__main__':
    run()
