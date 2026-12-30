"""Verify mode guidance, persistent tools and operator guards in Bforartists."""
import bpy
from test_rb_compact_draw_host import Rec, FakePanel


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.taskboard import sidebar as ui
    from boneforge.autorig import builder_access, simple_rig
    from boneforge.i18n import T
    ctx = bpy.context
    scene = ctx.scene
    mesh = ctx.active_object
    assert mesh and mesh.type == 'MESH'
    def panel(cls):
        assert cls.poll(ctx), cls.__name__
        log = []
        fake = FakePanel(Rec(log))
        cls.draw_header(fake, ctx)
        cls.draw(fake, ctx)
        labels = [kw.get('text') for n,a,kw in log if n=='label']
        assert 'Draw error -- see console' not in labels, (cls, labels)
        return (labels, [a[0] for n,a,k in log if n=='operator'],
                [kw['text'] for n,a,kw in log if n=='operator' and 'text' in kw],
                any(n=='set' and a=='enabled' and k is False for n,a,k in log))

    def check(reason=''):
        assert builder_access.start_reason(ctx)==reason
        for cls in ui.RB_CLASSES[1:]:
            assert cls.poll(ctx), cls
        labels, ops, buttons, disabled = panel(ui.BF_PT_sb_quick_rig)
        assert 'Premade Rigs' in labels and 'Animal Rigs' in labels and 'Human Skeletons' in labels
        assert not hasattr(bpy.types,'BF_PT_rb_mannequin')
        starters = [op for op in ops if op in ('boneforge.add_quick_rig','boneforge.add_starter_asset')]
        assert len(starters) == 9 and 'boneforge.quick_skin' in ops
        animals = ['Quadruped','Cat','Horse','Wolf','Bird','Shark']
        assert [button for button in buttons if button in animals] == animals
        if reason:
            assert disabled and labels.count(T(reason)) == 1, labels
        quick, qops, qbuttons, _ = panel(ui.BF_PT_rb_setup)
        assert 'One Click Rig' in quick and 'boneforge.rig_humanoid' in qops and qops.count('boneforge.custom_rig')==1
        advanced, aops, _, _ = panel(ui.BF_PT_sb_wizard)
        assert 'Rigging Wizard' in advanced and 'boneforge.custom_rig' in aops
        tools, tops, _, _ = panel(ui.BF_PT_rb_tools)
        assert 'Rig Tools' in tools and 'boneforge.generate_rigify_control_rig' in tops
        if reason:
            assert T(reason) in quick and T(reason) in labels
            assert not bpy.ops.boneforge.quick_skin.poll()
            assert not bpy.ops.boneforge.rig_humanoid.poll()
        for op in (bpy.ops.boneforge.add_quick_rig,bpy.ops.boneforge.add_starter_asset,bpy.ops.boneforge.autorig_wizard_start):
            assert op.poll()==(not reason), (op.idname(), reason)
        print('PASS',ctx.mode,reason or 'starters available',len(animals),'animals, three human starters')
        return qops, aops

    mode = 'Switch to Object Mode.'
    check()
    bpy.ops.object.mode_set(mode='EDIT')
    check(mode)
    bpy.ops.object.mode_set(mode='OBJECT')
    scene.bc_custom.preview = True
    assert bpy.ops.boneforge.custom_rig(variant='CUSTOM')=={'FINISHED'}
    qops,_ = check('Finish or cancel the current fit.')
    assert 'boneforge.body_fit_action' in qops and bpy.ops.boneforge.body_fit_action.poll()
    assert bpy.ops.boneforge.body_fit_action(action='CANCEL')=={'FINISHED'}
    assert bpy.ops.boneforge.autorig_wizard_start()=={'FINISHED'}
    _, aops = check('Finish or cancel the wizard first.')
    assert 'boneforge.autorig_wizard_cancel' in aops
    assert bpy.ops.boneforge.autorig_wizard_cancel()=={'FINISHED'}
    check()
    scene.bc_quick_mode = 'FK_ONLY'
    assert bpy.ops.boneforge.rig_humanoid()=={'FINISHED'} and ctx.mode=='POSE'
    check(mode)
    bpy.ops.object.mode_set(mode='EDIT')
    check(mode)
    bpy.ops.object.mode_set(mode='OBJECT')
    check()
    assert addon_utils.enable("rigify",default_set=True)
    check()
    bpy.ops.object.mode_set(mode='POSE')
    check(mode)
    print('PASS Object, mesh edit, armature edit, Pose, active fit and wizard, both starter paths')
