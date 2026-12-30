"""Wizard start controls and generated limb constraints on disposable mesh_17."""
import bpy


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import wizard as w, constants
    from boneforge.autorig.compact_layout import CompactLayout
    from test_rb_compact_draw_host import Rec, FakePanel
    c, ops = bpy.context, bpy.ops.boneforge
    s, mesh = c.scene.boneforge_autorig_session, c.active_object
    quick = c.scene.bc_quick_mode
    panel = w.BF_PT_WizardPanel
    modes = ['IK_ONLY', 'FK_ONLY', 'IK_FK']
    assert s.rig_mode == 'IK_FK'

    def check_start(button, compact=False):
        log = []
        layout = Rec(log)
        panel.draw(FakePanel(CompactLayout(layout) if compact else layout), c)
        choices = [(i, a[2]) for i,(kind,a,k) in enumerate(log)
                   if kind == 'prop_enum' and a[1]=='rig_mode']
        assert [mode for i,mode in choices] == modes, choices
        action = next(i for i,(kind,a,k) in enumerate(log) if kind=='operator' and a[0]==button)
        assert choices[-1][0] < action

    mesh.select_set(False)
    c.view_layer.objects.active = None
    s.rig_mode = 'FK_ONLY'
    check_start('boneforge.autorig_wizard_start', True)
    assert ops.autorig_wizard_start()=={'FINISHED'} and s.wizard_step==w.STEP_SELECT_MESH
    assert ops.autorig_select_mesh(mesh_name=mesh.name)=={'FINISHED'}
    assert ops.autorig_wizard_next()=={'FINISHED'} and s.wizard_step==w.STEP_RIG_TYPE
    check_start('boneforge.autorig_wizard_next')
    assert s.rig_mode=='FK_ONLY'
    assert ops.autorig_wizard_cancel()=={'FINISHED'}
    log = []
    panel._draw_generation_settings(FakePanel(Rec(log)), Rec(log), s)
    assert not any(k.startswith('prop') and a[1]=='rig_mode' for k,a,_ in log)
    print('PASS choose mesh, compact layout, rig type and no duplicate in generation settings')

    prefs = c.preferences.addons['boneforge'].preferences
    assert prefs.lock_in_front
    for mode in modes:
        prefs.lock_in_front = mode != 'FK_ONLY'
        target = mesh.copy()
        target.data = mesh.data.copy()
        c.scene.collection.objects.link(target)
        target.select_set(True)
        c.view_layer.objects.active = target
        s.rig_type, s.rig_mode = 'BODY_ONLY', mode
        check_start('boneforge.autorig_wizard_start')
        assert ops.autorig_wizard_start()=={'FINISHED'} and s.wizard_step==w.STEP_BODY_MARKERS
        assert s.rig_mode==mode
        assert ops.autorig_wizard_back()=={'FINISHED'} and s.wizard_step==w.STEP_RIG_TYPE
        assert ops.autorig_wizard_next()=={'FINISHED'} and s.rig_mode==mode
        assert ops.autorig_wizard_next()=={'FINISHED'} and s.wizard_step==w.STEP_FINGER_MARKERS
        assert ops.autorig_set_finger_count(finger_count=0)=={'FINISHED'}
        assert ops.autorig_wizard_next()=={'FINISHED'} and s.wizard_step==w.STEP_REVIEW
        assert s.rig_mode==mode and c.scene.bc_quick_mode==quick
        assert ops.autorig_generate()=={'FINISHED'}
        arm = target.find_armature()
        assert arm and arm.show_in_front == prefs.lock_in_front
        count = sum(con.type=='IK' for pb in arm.pose.bones for con in pb.constraints)
        assert count == (0 if mode=='FK_ONLY' else 4), (mode,count)
        collections = arm.data.collections_all
        assert (constants.BODY_IK_COLLECTION in collections)==(mode!='FK_ONLY')
        assert (constants.BODY_FK_COLLECTION in collections)==(mode!='IK_ONLY')
        assert ops.autorig_wizard_cancel()=={'FINISHED'}
        assert s.rig_mode=='IK_FK'
        print('PASS', mode, count, 'IK constraints, correct collections, skinning and reset')
