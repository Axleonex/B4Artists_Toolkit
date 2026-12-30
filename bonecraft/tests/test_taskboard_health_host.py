"""Host regression for Overview recommendations and the detailed Health Check.

Run in a factory-startup Blender/Bforartists process with --python-exit-code 1.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
if not any((Path(path) / "boneforge" / "__init__.py").is_file() for path in sys.path):
    sys.path.insert(0, str(ROOT))


def run():
    import addon_utils
    import bpy
    assert addon_utils.enable("boneforge", default_set=True) is not None
    from boneforge.taskboard import analyzer, panel
    from boneforge.advanced_rigging import rig_validator
    from boneforge.core.tool_toggle_operator import BF_OT_ToggleTool
    from boneforge.core.prefs import addon_prefs
    prefs = addon_prefs(bpy.context)
    prefs.language = "en"
    bpy.ops.object.armature_add()
    arm = bpy.context.object
    arm.name = "Health Check Target"
    cls = panel.BF_OT_OpenHealthCheck
    seen = []
    rig_validator.register_custom_check("test_health_target", lambda obj: seen.append(obj.name) or [])
    try:
        analyzer.get_tasks(arm)
        assert arm.name in analyzer._cache
        assert bpy.ops.boneforge.open_health_check.poll()
        assert bpy.ops.boneforge.open_health_check() == {'FINISHED'}
        assert seen[-1] == arm.name
        assert len(bpy.context.window_manager.boneforge_validation_results) > 0
        assert arm.name not in analyzer._cache, "health results invalidate stale tasks"
        bpy.ops.mesh.primitive_cube_add()
        mesh = bpy.context.object
        assert not bpy.ops.boneforge.open_health_check.poll()
        mesh.parent = arm
        assert bpy.ops.boneforge.open_health_check.poll()
        assert bpy.ops.boneforge.open_health_check() == {'FINISHED'}
        assert seen[-1] == arm.name and bpy.context.active_object == mesh
        mesh.parent = None
        modifier = mesh.modifiers.new("Avatar Rig", 'ARMATURE')
        modifier.object = arm
        assert bpy.ops.boneforge.open_health_check.poll()
        assert bpy.ops.boneforge.open_health_check() == {'FINISHED'}
        assert seen[-1] == arm.name and bpy.context.active_object == mesh
        bpy.context.view_layer.objects.active = None
        assert not bpy.ops.boneforge.open_health_check.poll()
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
        assert bpy.ops.boneforge.open_health_check() == {'FINISHED'}
        assert bpy.context.mode == 'POSE' and seen[-1] == arm.name
        bpy.ops.object.mode_set(mode='OBJECT')
    finally:
        rig_validator._custom_checks.pop("test_health_target", None)

    reports = []
    target = SimpleNamespace(report=lambda level, message: reports.append((level, message)))
    target.execute = lambda ctx: cls.execute(target, ctx)
    class PopupWM:
        calls = []
        def invoke_popup(self, op, **kwargs):
            self.calls.append(kwargs)
            assert len(bpy.context.window_manager.boneforge_validation_results) > 0
            return {'RUNNING_MODAL'}
    class PopupContext:
        window_manager = PopupWM()
        def __getattr__(self, name):
            return getattr(bpy.context, name)
    context = PopupContext()
    assert cls.invoke(target, context, None) == {'RUNNING_MODAL'}
    assert context.window_manager.calls == [{'width': 480}]

    # Enabled package with a missing operator must report registration failure.
    validator_cls = rig_validator.BF_OT_RunValidation
    bpy.utils.unregister_class(validator_cls)
    try:
        assert cls.execute(target, bpy.context) == {'CANCELLED'}
        assert 'failed to register' in reports[-1][1]
    finally:
        bpy.utils.register_class(validator_cls)
    BF_OT_ToggleTool._deferred_work({'tool_id': 'phase2c_advanced'})
    try:
        calls = len(context.window_manager.calls)
        assert cls.invoke(target, context, None) == {'CANCELLED'}
        assert 'Enable Advanced Rigging Systems' in reports[-1][1]
        assert len(context.window_manager.calls) == calls
    finally:
        BF_OT_ToggleTool._deferred_work({'tool_id': 'phase2c_advanced'})
    assert bpy.ops.boneforge.open_health_check() == {'FINISHED'}

    class Layout:
        def __init__(self, log):
            self.log = log
        def __getattr__(self, name):
            def call(*args, **kwargs):
                self.log.append((name, args, kwargs))
                if name == 'panel':
                    return Layout(self.log), Layout(self.log)
                return Layout(self.log)
            return call
    def labels(log):
        return [kwargs.get('text', '') for name, args, kwargs in log if name == 'label']
    # The popup draws the actual result collection and a refresh action.
    log = []
    target.layout = Layout(log)
    cls.draw(target, bpy.context)
    assert any(name == 'template_list' and args[0] == 'BONEFORGE_UL_ValidationResults'
               for name, args, kwargs in log)
    assert any(name == 'operator' and args[0] == 'boneforge.open_health_check'
               for name, args, kwargs in log)
    assert target.layout.operator_context == 'EXEC_DEFAULT'

    # The Overview dashboard and menu share the same per-rig results.
    from boneforge.taskboard import overview as ov
    ctx, ops = bpy.context, bpy.ops.boneforge
    arm.name = "Rig A"
    mesh.parent = None
    modifier.object = arm
    ctx.view_layer.objects.active = mesh
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert ctx.object == mesh and ctx.mode == 'OBJECT'
    def items():
        return ov._results(arm, ctx.scene)
    def find(key):
        return next(i for i in items() if i.key == key)
    def act(action, item):
        return ops.overview_action(action=action, signature=item.signature)
    def draw(cls):
        log = []
        cls.draw(SimpleNamespace(layout=Layout(log)), ctx)
        return log
    def operators(log):
        return [a[0] for n,a,k in log if n == "operator"]
    for suffix in ("", "_Prop"):
        log = draw(getattr(bpy.types, "BF_PT_sb_overview" + suffix))
        assert "boneforge.taskboard_refresh" in operators(log)
        assert "boneforge.open_health_check" not in operators(log)
        assert not any("Excellent" in v or "Good" in v for v in labels(log))
        log = draw(getattr(bpy.types, "BONEFORGE_PT_taskboard" + suffix))
        assert "boneforge.overview_action" in operators(log)
        assert "Quick Wins" not in labels(log)
    assert "boneforge.taskboard_refresh" in operators(draw(ov.BF_MT_Overview))
    assert act("VERTS", find("weights:" + mesh.name)) == {'FINISHED'}
    assert ctx.mode == 'EDIT_MESH' and mesh.data.total_vert_sel == 8
    bpy.ops.object.mode_set(mode='OBJECT')
    assert ops.overview_action(action="POSE") == {'FINISHED'}
    assert ctx.object == arm and ctx.mode == 'POSE'
    bpy.ops.object.mode_set(mode='OBJECT')
    mesh.modifiers.remove(modifier)
    mesh.parent, mesh.parent_type, mesh.parent_bone = arm, 'BONE', arm.pose.bones[0].name
    assert ov.detect(arm) == "Mechanical"
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert not any(i.key.startswith('weights:') for i in items())
    print("PASS Overview, menu, Properties, weight selection, mesh context and Pose Mode")

    # An intentional mechanical bend restriction should not generate a pole warning.
    bone = arm.pose.bones[0]
    ik = bone.constraints.new('IK')
    target_empty = bpy.data.objects.new("Independent IK target", None)
    ctx.scene.collection.objects.link(target_empty)
    ik.target = target_empty
    ik.chain_count = 2
    bone.lock_rotation = (True, True, False)
    arm.data.bones[0].name = "head"
    mesh.parent_bone = "head"
    for coll in list(arm.data.collections_all):
        coll.unassign(arm.data.bones[0])
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert not any(i.key in {"poles", "face"} for i in items())
    arm.bc_rig_type = "Humanoid"
    assert items() is None
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert find("face")
    for profile in ("VRChat Avatar", "Creature", "Custom", "Automatic"):
        arm.bc_rig_type = profile
        assert ops.taskboard_refresh() == {'FINISHED'}
        assert ov.detect(arm) == ("Mechanical" if profile == "Automatic" else profile)
    bone.constraints.remove(ik)
    assert ops.taskboard_refresh() == {'FINISHED'}
    group = find("collections")
    assert group.bones == ("head",)
    assert act("DISMISS", group) == {'FINISHED'}
    assert group in ov._split(arm, items())[1]
    assert act("RESTORE", group) == {'FINISHED'}
    assert group in ov._split(arm, items())[0]
    assert act("BONES", group) == {'FINISHED'}
    assert ctx.active_pose_bone.name == "head"
    assert act("GROUP", group) == {'FINISHED'}
    assert not any(i.key == "collections" for i in items())
    assert act("GROUP", group) == {'CANCELLED'}
    assert len(arm.data.bones["head"].collections) == 1
    print("PASS automatic and explicit profiles, grouped fixes, dismissal, restore, stale action guard")

    broken = bone.constraints.new("COPY_ROTATION")
    broken.target, broken.subtarget = arm, "missing"
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert find("links").critical
    assert act("DISMISS", find("links")) == {'CANCELLED'}
    bone.constraints.remove(broken)
    bpy.ops.object.mode_set(mode='OBJECT')
    mesh.parent_bone = "missing"
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert find("binding").critical
    assert act("MESH", find("binding")) == {'FINISHED'}
    assert ctx.object == mesh
    mesh.parent_bone = "head"
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert not any(i.critical for i in items())
    assert items() == [] and not panel.BONEFORGE_PT_taskboard.poll(ctx)
    bpy.ops.object.armature_add()
    second = ctx.object
    assert ov._results(second, ctx.scene) is None
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert "boneforge.select_object" in operators(draw(ov.BF_MT_OverviewRigs))
    assert ops.select_object(name=arm.name) == {'FINISHED'}
    assert ctx.object == arm
    print("PASS critical findings, missing parent, mesh selection and per-rig isolation")
    bpy.ops.object.armature_add(enter_editmode=True)
    flexible = ctx.object
    root = flexible.data.edit_bones[0]
    tip = flexible.data.edit_bones.new("tip")
    tip.head, tip.tail, tip.parent = root.tail, (1, 0, 2), root
    bpy.ops.object.mode_set(mode='POSE')
    pole_check = flexible.pose.bones["tip"].constraints.new("IK")
    pole_check.target, pole_check.chain_count = target_empty, 2
    flexible.bc_rig_type = "Mechanical"
    assert ops.taskboard_refresh() == {'FINISHED'}
    report = ov._results(flexible, ctx.scene)
    assert sum(i.key == "poles" for i in report) == 1
    assert not any(i.key == "validator:structure:warn" for i in report)
    for p in flexible.pose.bones:
        p.lock_rotation = (True, True, False)
    assert ops.taskboard_refresh() == {'FINISHED'}
    assert not any(i.key == "poles" for i in ov._results(flexible, ctx.scene))
    print("PASS one bend recommendation for a free chain, none for restricted mechanical hinges")

    for language in ('en', 'es', 'fr', 'pt', 'ja', 'ko', 'zh'):
        from boneforge.i18n import _load_lang
        if language != 'en':
            strings = _load_lang(language)
            for key in ('Recommendations', 'Check Rig', 'Organize Collections', 'Refresh Results', 'Select an armature or a mesh bound to one.',
                        'Enable Advanced Rigging Systems in add-on preferences.',
                        'Rig Validator failed to register. Check the console for details.',
                        'Failed checks: {count}', 'Warnings: {count}'):
                assert strings.get(key), (language, key)
    addon_utils.disable('boneforge', default_set=True)
    print('PASS Task Board: Overview checks and actions; armature, parented/modifier mesh and Pose checks; invalid selection; disabled/missing validator; popup dispatch/results/refresh; seven languages')


if __name__ == '__main__':
    run()
