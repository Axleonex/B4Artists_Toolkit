"""One Click Rig on a disposable human. Test the visible choices and their motion."""
import bpy


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import simple_rig, custom_rig
    from test_custom_rig_host import _coords
    from test_rb_compact_draw_host import Rec, FakePanel
    c = bpy.context
    s, mesh = c.scene, c.active_object
    assert mesh.type == 'MESH' and not mesh.find_armature()
    assert s.bc_quick_fingers == 'INDEX'
    opts = s.bc_custom
    opts.hands, opts.face, opts.preview = 'THUMB', True, True
    wizard = s.boneforge_autorig_session
    wizard.finger_count = 2
    choices = [('GRIP', 1), ('THUMB', 2), ('INDEX', 3), ('FULL', 5)]
    items = s.bl_rna.properties['bc_quick_fingers'].enum_items
    assert [(i.identifier, i.name, i.value) for i in items] == [(k, str(n), n) for k, n in choices]

    def select():
        c.view_layer.objects.active = mesh
        mesh.select_set(True)
        c.view_layer.update()

    def remove():
        bpy.ops.object.mode_set(mode='OBJECT')
        assert bpy.ops.object.delete() == {'FINISHED'}
        select()

    select()
    for mode in ('FK_ONLY', 'IK_ONLY'):
        s.bc_quick_mode = mode
        for key, n in choices:
            s.bc_quick_fingers = key
            log = []
            simple_rig.draw_body(Rec(log), c)
            assert any(op=='prop' and args[1]=='bc_quick_fingers' and kw.get('expand')
                       for op,args,kw in log)
            menu = []
            panel = FakePanel(Rec(menu))
            simple_rig._menu(panel, c)
            custom_rig._menu(panel, c)
            for records in (log, menu):
                assert all('face' not in kw.get('text','').lower() for op,args,kw in records
                           if isinstance(kw,dict))
                variants = [v for op,a,v in records if op=='set' and a=='variant']
                assert 'HANDS' in variants and not {'FACE','FULL'}.intersection(variants)
            assert bpy.ops.boneforge.custom_rig(variant='HANDS') == {'FINISHED'}
            assert not s.bc_simple_fit.is_active and not s.bc_custom.active and not s.bc_preset.active
            assert c.mode == 'POSE' and not s.bc_fit_issues and s.bc_fit_target is None
            rig = mesh.find_armature()
            assert rig and c.mode=='POSE' and rig['bc_quick_mode']==mode
            assert rig['bc_has_fingers'] and not rig['bc_has_face']
            assert not any(b in rig.pose.bones for b in ('lip_upper','jaw_root','eye.L'))
            assert opts.hands=='THUMB' and opts.face and opts.preview and wizard.finger_count==2
            for side in 'LR':
                bones = [p for p in rig.pose.bones if p.name.startswith(('f_', 'thumb.'))
                         and p.name.endswith('.'+side) and not p.bone.hide]
                assert len(bones)==n, [p.name for p in bones]
                for p in bones:
                    assert '.01.' in p.name
                    before = _coords(mesh)
                    p.rotation_mode = 'XYZ'
                    p.rotation_euler.x = .7
                    delta = max((a-b).length for a,b in zip(before,_coords(mesh)))
                    assert delta > .00001*mesh.dimensions.z, (key,p.name,delta)
                    p.rotation_euler.x = 0
            print('PASS', mode, n, 'controls per hand, motion both sides, no face, advanced unchanged')
            remove()
    assert bpy.ops.boneforge.rig_humanoid()=={'FINISHED'}
    rig = mesh.find_armature()
    assert rig and not any(p.name.startswith(('thumb.', 'f_')) for p in rig.pose.bones)
    print('PASS body only remains independent of the five-finger selection')
