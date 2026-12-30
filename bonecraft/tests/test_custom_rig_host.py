"""Host regressions for the single-panel build. Run against disposable scenes only."""
import bpy
import boneforge
from mathutils import Vector
from test_rig_integrate_host import _box_humanoid


def _coords(obj):
    ctx = bpy.context
    ctx.view_layer.update()
    ev = obj.evaluated_get(ctx.evaluated_depsgraph_get())
    return [ev.matrix_world @ v.co for v in ev.data.vertices]


def exercise(mesh, style, full=False):
    ctx = bpy.context
    s, o = ctx.scene,ctx.scene.bc_custom
    bpy.ops.boneforge.reset_custom_rig()
    o.hands = style
    if full:
        o.controls, o.face, o.skirt, o.twist = 'DETAIL',True,True,True
        o.spine, o.neck, o.correctives, o.ik = 5,2,True,False
    base = _coords(mesh)
    groups = [g.name for g in mesh.vertex_groups]
    weights = [[(w.group,w.weight) for w in v.groups] for v in mesh.data.vertices]
    assert bpy.ops.boneforge.custom_rig()=={'FINISHED'}
    if s.bc_simple_fit.is_active:
        print('Review',s.bc_fit_issues)
        assert not mesh.find_armature()
        assert bpy.ops.boneforge.body_fit_action(action='CONTINUE')=={'FINISHED'}
    arm = mesh.find_armature()
    assert arm and ctx.mode=='POSE' and not o.active
    assert [g.name for g in mesh.vertex_groups][:len(groups)]==groups
    for v,orig in zip(mesh.data.vertices,weights):
        assert [(w.group,w.weight) for w in v.groups if w.group<len(groups)]==orig
        new = [w.weight for w in v.groups if w.group>=len(groups)]
        assert 1<=len(new)<=4 and abs(sum(new)-1)<.0001
    rest = _coords(mesh)
    err = max((a-b).length for a,b in zip(rest,base))
    print('Rest error',err)
    assert err < mesh.dimensions.z*.001
    bones = arm.pose.bones
    n = {'NONE':0,'GRIP':1,'THUMB':2,'INDEX':3,'FULL':5}[style]
    assert len([p for p in bones if p.name.endswith('.01.L') and not p.bone.hide])==n
    if full:
        assert 'spine.004' in bones and 'neck.001' in bones
        assert 'forearm.twist.02-R' in bones
        assert len(mesh.data.shape_keys.key_blocks)>=5
        assert bones['shin.L'].constraints['BoneCraft IK'].influence==0
        for p in bones:
            for con in p.constraints:
                if getattr(con,'subtarget',''):
                    assert con.subtarget in bones,con.subtarget
    for name in (['f_index.01.L'] if n else []) + (['lip_upper','forearm.L'] if full else []):
        pb = bones[name]
        if name=='lip_upper':
            pb.location.y=.02*mesh.dimensions.z
        else:
            pb.rotation_mode='XYZ'
            pb.rotation_euler.x=.8
        coords = _coords(mesh)
        shift = max((a-b).length for a,b in zip(rest,coords))
        print('Displacement',name,shift)
        assert shift > .0001*mesh.dimensions.z
        if name=='forearm.L':
            assert mesh.data.shape_keys.key_blocks['BC Elbow Bend.L'].value>0
        pb.location=(0,0,0)
        pb.rotation_euler=(0,0,0)
        ctx.view_layer.update()
    print('PASS custom',style,full)


def run():
    boneforge.register()
    from boneforge.autorig import custom_rig as cr
    ctx = bpy.context
    s, o = ctx.scene,ctx.scene.bc_custom
    mesh,_ = _box_humanoid()
    ctx.view_layer.objects.active=mesh
    mesh.select_set(True)
    ctx.view_layer.update()
    o.preview,o.face,o.mirror,o.hands = True,True,True,'FULL'
    assert bpy.ops.boneforge.custom_rig()=={'FINISHED'}
    assert o.active and s.bc_fit_all and s.bc_fit_target==mesh
    assert not bpy.ops.boneforge.rig_humanoid.poll()
    assert not bpy.ops.boneforge.autorig_wizard_start.poll()
    draft=s.bc_simple_fit
    right=cr._pos(draft,'FINGER_RING_TIP_R')
    cr.move(s,'FINGER_RING_TIP_L',cr._pos(draft,'FINGER_RING_TIP_L')+Vector((0,0,.01)))
    assert abs(cr._pos(draft,'FINGER_RING_TIP_R').z-right.z-.01)<1e-5
    for what in ['HANDS','FACE']:
        bpy.ops.boneforge.skip_custom(feature=what)
    assert not list(cr._keys(draft))
    bpy.ops.boneforge.body_fit_action(action='CANCEL')
    assert not draft.is_active and not o.active and not mesh.find_armature()
    assert o.face and o.hands=='FULL'
    bpy.ops.boneforge.reset_custom_rig()
    assert o.hands=='INDEX' and not o.preview and not o.face
    o.preview,o.correctives,o.hands=True,True,'NONE'
    bpy.ops.boneforge.custom_rig()
    before = set(bpy.data.objects.keys()),list(mesh.vertex_groups.keys())
    orig=cr.finish
    def fail(*args):
        raise RuntimeError("forced failure")
    cr.finish=fail
    try:
        try:
            bpy.ops.boneforge.body_fit_action(action='CONTINUE')
            assert False
        except RuntimeError as exc:
            assert 'forced failure' in str(exc),str(exc)
        assert before==(set(bpy.data.objects.keys()),list(mesh.vertex_groups.keys()))
        assert not mesh.data.shape_keys and not mesh.find_armature()
        assert o.active and s.bc_fit_target==mesh
    finally:
        cr.finish=orig
    bpy.ops.boneforge.body_fit_action(action='CANCEL')
    exercise(mesh,'INDEX')
    print('PASS manual preview, mirror, skips, defaults and rollback')
