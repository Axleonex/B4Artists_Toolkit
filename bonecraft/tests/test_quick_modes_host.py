"""Run with an unbound human selected, in an isolated background process."""
import bpy


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import simple_rig, body_gen, custom_rig
    from boneforge.taskboard import sidebar
    from test_custom_rig_host import _coords
    from test_rb_compact_draw_host import Rec, FakePanel
    c = bpy.context
    s = c.scene
    model = c.active_object
    assert s.bc_quick_mode == 'IK_ONLY'
    wizard = s.boneforge_autorig_session
    wizard.rig_mode = 'IK_FK'
    opt = s.bc_custom
    opt.controls, opt.ik, opt.preview = 'DETAIL', True, True
    for mode in ('FK_ONLY','IK_ONLY'):
        c.view_layer.objects.active = model
        s.bc_quick_mode = mode
        log = []
        simple_rig.draw_body(Rec(log), c)
        assert any(n=='prop' and a[1]=='bc_quick_mode' and k.get('expand') and 'text' not in k for n,a,k in log)
        assert any(n=='label' and k.get('text')=='One Click Rig' for n,a,k in log)
        assert any(n=='label' and k.get('text')==('Rotate joints' if mode=='FK_ONLY' else 'Move hands & feet') for n,a,k in log)
        sidebar.BF_PT_sb_wizard.draw_header(FakePanel(Rec(log)),c)
        assert any(n=='label' and k.get('text')=='Rigging Wizard' for n,a,k in log)
        for variant in ('BODY','HANDS','FACE','FULL'):
            obj = model.copy()
            obj.data = model.data.copy()
            s.collection.objects.link(obj)
            c.view_layer.objects.active = obj
            obj.select_set(True)
            c.view_layer.update()
            start = _coords(obj)
            if variant=='BODY':
                result = bpy.ops.boneforge.rig_humanoid()
            else:
                result = bpy.ops.boneforge.custom_rig(variant=variant)
            assert result == {'FINISHED'}
            if s.bc_simple_fit.is_active:
                assert s.bc_simple_fit.rig_mode == mode
                # A later change to the scene choice must not alter a pending fit.
                s.bc_quick_mode = 'IK_ONLY' if mode=='FK_ONLY' else 'FK_ONLY'
                assert bpy.ops.boneforge.body_fit_action(action='CONTINUE') == {'FINISHED'}
                s.bc_quick_mode = mode
            arm = obj.find_armature()
            assert arm and c.mode=='POSE' and arm['bc_quick_mode']==mode
            assert not arm.get('bc_detailed') and wizard.rig_mode=='IK_FK'
            assert opt.controls=='DETAIL' and opt.ik and opt.preview
            bones = arm.pose.bones
            assert ('lip_upper' in bones)==(variant in ('FACE','FULL'))
            assert ('f_index.01.L' in bones)==(variant in ('HANDS','FULL'))
            ik = mode=='IK_ONLY'
            if not ik:
                assert arm.data.display_type=='OCTAHEDRAL' and not arm.data.show_bone_custom_shapes
                assert all(p.custom_shape is None for p in bones)
                assert not any(bones[n].bone.hide for n in ('spine','spine.001','neck','head','toe.L','toe.R'))
                assert not any(o.name.startswith('BC Body Handle') for o in bpy.data.objects)
            assert len([co for p in bones for co in p.constraints if co.type=='IK']) == (4 if ik else 0)
            assert set(bones.keys()) & body_gen.BODY_IK_BONE_NAMES == (body_gen.BODY_IK_BONE_NAMES if ik else set())
            rest = _coords(obj)
            assert max((a-b).length for a,b in zip(start,rest)) < .001*obj.dimensions.z
            for side in ('.L','.R'):
                for segment in ('upper_arm','forearm','hand','thigh','shin','foot'):
                    p = bones[segment+side]
                    assert p.bone.hide == ik
                    if hasattr(p, 'hide'):
                        assert p.hide == ik
                for segment in (('hand_ik','foot_ik') if ik else ('forearm','shin')):
                    p = bones[segment+side]
                    assert bool(p.custom_shape) == ik and not p.bone.hide
                    if ik:
                        p.location.x = .03*obj.dimensions.z
                    else:
                        p.rotation_mode = 'XYZ'
                        p.rotation_euler.x = .55
                    assert max((a-b).length for a,b in zip(rest,_coords(obj))) > .001*obj.dimensions.z, p.name
                    p.location = p.rotation_euler = (0,0,0)
                    c.view_layer.update()
            bpy.ops.object.mode_set(mode='OBJECT')
            arm.select_set(False)
            print('PASS',mode,variant,'both arms and legs, rest pose, targets, visibility and isolation')
    c.view_layer.objects.active = model
    s.bc_quick_mode = 'FK_ONLY'
    assert bpy.ops.boneforge.custom_rig(variant='CUSTOM') == {'FINISHED'}
    assert s.bc_simple_fit.is_active and s.bc_simple_fit.rig_mode == 'IK_FK'
    assert bpy.ops.boneforge.body_fit_action(action='CONTINUE') == {'FINISHED'}
    rig = model.find_armature()
    assert rig.get('bc_detailed') and 'bc_quick_mode' not in rig
    assert sum(co.type=='IK' and co.influence==1 for p in rig.pose.bones for co in p.constraints)==4
    print('PASS advanced custom independent of quick FK')
