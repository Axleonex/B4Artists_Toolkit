"""Run in a disposable Bforartists scene with an unbound human mesh."""
import bpy
from types import SimpleNamespace


def check_layout():
    from boneforge.autorig import simple_rig, custom_rig
    from boneforge.taskboard import sidebar
    from boneforge.i18n.rig_builder import strings
    from test_rb_compact_draw_host import Rec
    for width in (132, 220, 390):
        log = []
        ctx = SimpleNamespace(scene=bpy.context.scene, active_object=bpy.context.active_object,
                              region=SimpleNamespace(width=width),preferences=bpy.context.preferences)
        simple_rig.draw_body(Rec(log),ctx)
        actions = [a[0] for n,a,k in log if n=='operator']
        assert actions==['boneforge.rig_humanoid','boneforge.custom_rig'],actions
        assert [k for n,a,k in log if n=='set' and a=='variant']==['HANDS']
        assert any(n=='prop' and a[1]=='bc_quick_fingers' and k.get('expand') for n,a,k in log)
        assert not any('Face' in k.get('text','') for n,a,k in log if n in ('label','operator'))
    for lang in ('es','pt','fr','ja','ko','zh'):
        assert all(strings(lang)[title] for title in ('Human Rig', 'Human Rig + Fingers',
                   'Fingers per hand', 'With Fingers', *simple_rig._FINGER_HINTS.values()))
    order=[p.bl_order for p in sidebar.RB_CLASSES[1:6]]
    assert order==[1,2,4,5,6],order
    print('PASS layout, panel order, translations, preset actions')


def run():
    import addon_utils
    assert addon_utils.enable('boneforge',default_set=True)
    from boneforge.autorig import custom_rig as cr
    from test_custom_rig_host import _coords
    ctx=bpy.context
    s=ctx.scene
    obj=ctx.active_object
    assert obj and obj.type=='MESH' and not obj.find_armature()
    check_layout()
    ctx.view_layer.objects.active=None
    assert not bpy.ops.boneforge.custom_rig.poll()
    ctx.view_layer.objects.active=obj
    opt=s.bc_custom
    opt.hands,opt.preview,opt.face,opt.spine,opt.controls='THUMB',True,True,6,'DETAIL'
    opt.skirt,opt.mirror=True,True

    def unchanged():
        assert (opt.hands,opt.preview,opt.face,opt.spine,opt.controls,opt.skirt,opt.mirror)==(
            'THUMB',True,True,6,'DETAIL',True,True)
    for mode in ('FULL','FACE','CUSTOM'):
        assert bpy.ops.boneforge.custom_rig(variant=mode)=={'FINISHED'}
        assert s.bc_simple_fit.is_active and not bpy.ops.boneforge.custom_rig.poll()
        assert s.bc_simple_fit.finger_count=={'FULL':5,'FACE':0,'CUSTOM':2}[mode]
        assert s.bc_fit_all==(mode=='CUSTOM')
        if mode=='FULL':
            bpy.ops.boneforge.skip_custom(feature='FACE')
            assert s.bc_simple_fit.rig_type=='BODY_ONLY'
            assert cr._options(s).skip_face and not opt.skip_face
        bpy.ops.boneforge.body_fit_action(action='CANCEL')
        assert not s.bc_preset.active and not obj.find_armature()
        unchanged()
    print('PASS cancel, skip, reentry guard and custom isolation')
    for mode,count,face in [('HANDS',3,False),('FACE',0,True),('FULL',5,True),('BODY',0,False)]:
        mesh=obj.copy()
        mesh.data=obj.data.copy()
        ctx.scene.collection.objects.link(mesh)
        ctx.view_layer.objects.active=mesh
        mesh.select_set(True)
        ctx.view_layer.update()
        start=_coords(mesh)
        groups=list(mesh.vertex_groups.keys())
        if mode=='BODY':
            assert bpy.ops.boneforge.rig_humanoid()=={'FINISHED'}
        else:
            assert bpy.ops.boneforge.custom_rig(variant=mode)=={'FINISHED'}
        if face:
            assert s.bc_simple_fit.is_active and s.bc_simple_fit.rig_type=='BODY_AND_FACE'
            assert bpy.ops.boneforge.body_fit_action(action='CONTINUE')=={'FINISHED'}
        arm=mesh.find_armature()
        assert arm and ctx.mode=='POSE'
        assert not bpy.ops.boneforge.custom_rig.poll()
        assert not s.bc_preset.active and not opt.active
        unchanged()
        assert list(mesh.vertex_groups.keys())[:len(groups)]==groups
        rest=_coords(mesh)
        assert max((a-b).length for a,b in zip(start,rest)) < .001*mesh.dimensions.z
        bones=arm.pose.bones
        assert 'spine.005' not in bones and not arm.get('bc_detailed')
        assert ('lip_upper' in bones)==face
        assert len([p for p in bones if p.name.endswith('.01.L') and not p.bone.hide])==count
        if mode=='BODY':
            assert sum(not b.hide for b in arm.data.bones)==7
        for key in (['f_index.01.L'] if count else [])+(['lip_upper'] if face else [])+['hand_ik.R']:
            pb=bones[key]
            if key.startswith('f_'):
                pb.rotation_mode='XYZ'
                pb.rotation_euler.x=.6
            else:
                pb.location.z=.04*mesh.dimensions.z
            assert max((a-b).length for a,b in zip(_coords(mesh),rest))>.0001*mesh.dimensions.z,key
            pb.rotation_euler=(0,0,0)
            pb.location=(0,0,0)
            ctx.view_layer.update()
        bpy.ops.object.mode_set(mode='OBJECT')
        arm.select_set(False)
        ctx.view_layer.objects.active=mesh
        assert not bpy.ops.boneforge.custom_rig.poll()
        print('PASS',mode,'digit chains per hand',count,'face',face,'deformation and original groups')
