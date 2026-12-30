"""Exercise the five-finger review case and the two failure paths on disposable data."""
import bpy


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import simple_rig as body, custom_rig as custom
    from test_rb_compact_draw_host import Rec, FakePanel
    c = bpy.context
    s, mesh = c.scene, c.active_object
    s.bc_quick_mode, s.bc_quick_fingers = 'FK_ONLY', 'FULL'
    s.bc_custom.preview, s.bc_custom.face = True, True

    def idle():
        assert not (s.bc_simple_fit.is_active or s.bc_custom.active or s.bc_preset.active)
        assert not s.bc_fit_issues and not s.bc_fit_target
        assert not bpy.ops.boneforge.body_fit_action.poll()
        assert s.bc_custom.preview and s.bc_custom.face

    for draw in (lambda rec: body.draw_body(rec,c), lambda rec: body._menu(FakePanel(rec),c)):
        log = []
        draw(Rec(log))
        labels = [kw.get('text') for k,a,kw in log if k=='label']
        assert 'One Click Rig' in labels and 'Quick Rigs' not in labels

    # Simulate a low-confidence hand even when all five branches were traced.
    seen = []
    hands = custom._hands
    def record(obj,draft):
        issues = hands(obj,draft)
        issues = issues or ['FINGER_MIDDLE_TIP_L']
        seen.extend(issues)
        return issues
    custom._hands = record
    try:
        assert bpy.ops.boneforge.custom_rig(variant='HANDS') == {'FINISHED'}
    finally:
        custom._hands = hands
    assert seen and c.mode == 'POSE'
    idle()
    rig = mesh.find_armature()
    assert rig and rig['bc_quick_mode']=='FK_ONLY' and not rig['bc_has_face']
    for side in 'LR':
        assert len([p for p in rig.pose.bones if p.name.endswith('.01.'+side)
                    and p.name.startswith(('thumb.','f_')) and not p.bone.hide])==5
    print('PASS',mesh.name,len(seen),'uncertain finger points directly to Pose Mode',seen)

    bpy.ops.object.mode_set(mode='OBJECT')
    assert bpy.ops.object.delete()=={'FINISHED'}
    c.view_layer.objects.active = mesh
    mesh.select_set(True)
    c.view_layer.update()
    def state():
        return (set(bpy.data.objects.keys()),list(mesh.vertex_groups.keys()),
                [[(i.group,i.weight) for i in v.groups] for v in mesh.data.vertices],
                [(m.name,m.type) for m in mesh.modifiers])
    before = state()

    def fails_cleanly(fn, reason):
        try:
            fn()
            raise AssertionError('Expected an operator error')
        except RuntimeError as exc:
            assert reason in str(exc),str(exc)
        idle()
        assert c.mode=='OBJECT' and c.active_object==mesh and not mesh.find_armature()
        assert state()==before
        assert bpy.ops.boneforge.rig_humanoid.poll()

    old = custom.customize
    def no_fingers(*args):
        raise ValueError('No mesh near the index finger.')
    custom.customize = no_fingers
    try:
        fails_cleanly(lambda: bpy.ops.boneforge.custom_rig(variant='HANDS'), 'fewer controls')
    finally:
        custom.customize = old
    detect, mix = body.inference.detect_landmarks, body._mixamo
    def no_wrist(*args):
        result = detect(*args)
        result.proposals.pop('WRIST_LEFT',None)
        return result
    body.inference.detect_landmarks = no_wrist
    body._mixamo = lambda obj: ({},None)
    try:
        fails_cleanly(bpy.ops.boneforge.rig_humanoid, 'Rigging Wizard')
    finally:
        body.inference.detect_landmarks, body._mixamo = detect, mix
    print('PASS invalid hands and missing body points leave mesh and weights intact')

    assert bpy.ops.boneforge.custom_rig(variant='CUSTOM') == {'FINISHED'}
    assert s.bc_simple_fit.is_active and s.bc_custom.active and s.bc_fit_target==mesh
    assert bpy.ops.boneforge.body_fit_action(action='CANCEL')=={'FINISHED'}
    idle()
    assert state()==before
    print('PASS advanced review and cancel remain available')
