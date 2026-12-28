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
    wm = ctx.window_manager
    assert wm.bc_live_locks
    op.joint_lock(action='AXIS', channel='rotation', index=0)
    assert all(p.lock_rotation[0] and not p.bc_joint.lock_draft for p in pair)
    op.joint_lock(action='Z')
    assert all(tuple(p.lock_rotation) == (True, True, False) and not p.constraints for p in pair)
    op.joint_lock(action='RESTORE')
    assert [j._locks(p) for p in pair] == before
    wm.bc_live_locks = False
    assert manual.lock_state(pair, 'rotation', 0) is None
    for state in (True, False):
        op.joint_lock(action='AXIS', channel='rotation', index=0)
        assert manual.lock_state(pair, 'rotation', 0) is state
    assert [j._locks(p) for p in pair] == before
    assert op.joint_cancel_locks() == {'FINISHED'}
    assert not op.joint_apply_locks.poll()
    assert manual.lock_state(pair, 'rotation', 0) is None
    op.joint_lock(action='AXIS', channel='rotation', index=0)
    assert not op.joint_apply.poll() and not op.joint_save.poll()
    assert not op.joint_copy.poll() and not op.joint_recall.poll()
    assert op.joint_apply_locks() == {'FINISHED'}
    assert pb.lock_rotation[0] and other.lock_rotation[0]
    assert not pb.constraints and not pb.bc_joint.saved
    for cmd in ('LOCK', 'UNLOCK', 'ROT', 'LOC', 'X', 'Y', 'Z'):
        prev = [j._locks(p) for p in pair]
        op.joint_lock(action=cmd)
        assert [j._locks(p) for p in pair] == prev
        assert op.joint_apply_locks() == {'FINISHED'}
        for p in pair:
            assert tuple(p.lock_rotation) == tuple(cmd not in ('UNLOCK', 'ROT', a) for a in 'XYZ')
            assert tuple(p.lock_location) == (cmd not in ('LOC', 'UNLOCK'),) * 3
            assert tuple(p.lock_scale) == (cmd != 'UNLOCK',) * 3
    op.joint_lock(action='RESTORE')
    op.joint_apply_locks()
    assert [j._locks(p) for p in pair] == before
    select(arm, pb)
    op.joint_lock(action='Y')
    assert not op.joint_save.poll()
    op.joint_apply_locks()
    op.joint_save(name='Locks')
    assert not manual.moving(lib.read()['Locks']['settings'])
    op.joint_lock(action='RESTORE')
    op.joint_apply_locks()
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
    saved_state = s.saved
    matrix = pb.matrix_basis.copy()
    op.joint_lock(action='AXIS', channel='location', index=1)
    pb.lock_scale[2] = True
    assert manual.lock_state([pb], 'scale', 2)
    select(arm, other)
    assert not op.joint_apply_locks.poll()
    select(arm, pb)
    assert op.joint_apply_locks() == {'FINISHED'}
    assert pb.lock_location[1] and pb.lock_scale[2]
    assert s.saved == saved_state and len(pb.constraints) == 3
    close(matrix, pb.matrix_basis)
    op.joint_lock(action='UNLOCK')
    assert not op.joint_remove.poll()
    op.joint_cancel_locks()
    assert pb.lock_location[1] and pb.lock_scale[2]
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
    select(arm, pb)
    op.joint_remove()
    original = j._locks(pb)
    assert s.section == 'Custom Joints'
    s.section = 'Preset Joints'
    s.category = 'Mechanical Parts'
    s.mechanical = 'Hinge'
    s.low, s.high = -.21, .67
    s.reverse = True
    initial = j._draft(s)
    assert j._status(pb, [pb], {}) == ('', 'Hinge')
    assert op.joint_customize() == {'FINISHED'}
    assert s.section == 'Custom Joints' and s.source == 'Hinge'
    assert manual._effective(pb) == j._preset_locks(pb, initial)
    assert not pb.constraints and j._locks(pb) == original
    assert tuple(r.rotation_on) == (True, True, True)
    assert abs(r.rotation_min[1] + .67) < 1e-5
    assert abs(r.rotation_max[1] - .21) < 1e-5
    r.rotation_min[1] = -.43
    edited = j._draft(s)
    assert op.joint_save(name="Pending") == {'FINISHED'}
    assert lib.read()["Pending"]["locks"] == manual._effective(pb)
    assert lib.read()["Pending"]["settings"] == edited
    assert not pb.constraints and j._locks(pb) == original
    s.section = 'Preset Joints'
    assert j._draft(s) == initial and not op.joint_apply.poll()
    s.section = 'Custom Joints'
    assert j._draft(s) == edited and not pb.constraints and j._locks(pb) == original
    r.rotation_min[1] = 1.2
    rejected(op.joint_apply_all)
    assert not pb.constraints and j._locks(pb) == original and s.lock_draft
    r.rotation_min[1] = -.43
    assert op.joint_apply_all() == {'FINISHED'}
    assert j._locks(pb) == j._preset_locks(pb, initial)
    assert j._status(pb, [pb], json.loads(s.saved)) == ('Custom', '')
    assert not s.lock_draft and op.joint_test.poll()
    r.rotation_min[1] = -.1
    op.joint_lock(action='UNLOCK')
    assert j._status(pb, [pb], json.loads(s.saved)) == ('Custom', 'Custom')
    op.joint_restore()
    assert not s.lock_draft and j._draft(s) == edited
    op.joint_remove()
    assert not pb.constraints and j._locks(pb) == original
    for kind in (*j.MECH, *j.HUMAN):
        s.section = 'Preset Joints'
        s.category = "Mechanical Parts" if kind in j.MECH else "Human Anatomy"
        setattr(s, "mechanical" if kind in j.MECH else "human", kind)
        if kind == 'Wrist':
            s.wrist_min[1], s.wrist_max[2] = -.2, .4
        draft = j._draft(s)
        op.joint_apply()
        locks = j._locks(pb)
        assert j._status(pb, [pb], json.loads(s.saved)) == (kind, '')
        if kind == 'Wrist':
            assert abs(pb.constraints[0].min_y + .2) < 1e-5 and abs(pb.constraints[0].max_z - .4) < 1e-5
        op.joint_remove()
        op.joint_customize()
        assert not pb.constraints and manual._effective(pb) == locks
        assert manual.same_ranges(manual.read(s), manual.from_template(draft))
        op.joint_apply_all()
        assert j._locks(pb) == locks and not s.lock_draft
        op.joint_remove()
        assert not pb.constraints and j._locks(pb) == original
    wm.bc_live_locks = True
    s.section = 'Preset Joints'
    s.category = 'Mechanical Parts'
    s.mechanical = 'Hinge'
    s.armature_axes = False
    external = pb.constraints.new('LIMIT_SCALE')
    external.mute = True
    op.joint_customize()
    draft = s.lock_draft
    assert draft and j._locks(pb) == original
    op.joint_apply()
    assert len(pb.constraints) == 2 and s.lock_draft == draft and j._locks(pb) == original
    op.joint_cancel_locks()
    op.joint_lock(action='X')
    live = j._locks(pb)
    assert live != original and not s.lock_draft
    r.rotation_max[1] = .37
    op.joint_apply()
    assert len(pb.constraints) == 2 and j._locks(pb) == live
    op.joint_clear_constraints()
    assert list(pb.constraints) == [external] and j._locks(pb) == live and not s.saved
    assert not op.joint_apply.poll() and not op.joint_clear_constraints.poll()
    op.joint_lock(action='RESTORE')
    assert j._locks(pb) == original
    pb.constraints.remove(external)
    print('PASS immediate locks, separate draft, independent constraints and external ownership')
    print('PASS two sections, all eight draft conversions, wrist ranges, transactional apply and restore')
    print('PASS staged locks, cancel, conflicts, mixed locks, restore, XYZ stops, previews, batch safety, clipboard and JSON library')


if __name__ == '__main__':
    run()
