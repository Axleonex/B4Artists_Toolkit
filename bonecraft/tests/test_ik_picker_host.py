"""Exercise the rig picker on an armature with two independent setups."""
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import boneforge
from test_ik_creator_host import Panel, select


def run():
    from boneforge.taskboard import ik_chain as ik, ik_picker, ik_preview
    ctx, op = bpy.context, bpy.ops.boneforge
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    arm.name = "Picker"
    bones = arm.data.edit_bones
    for i, key in enumerate(("Left", "Right", "Extra")):
        b = bones[0] if not i else bones.new(key)
        b.name = key
        b.head, b.tail = (0, i*3, 0), (1, i*3, 1)
        tip = bones.new(key + " tip")
        tip.head, tip.tail = b.tail, (2, i*3, 0)
        tip.parent, tip.use_connect = b, True
    bpy.ops.object.mode_set(mode='POSE')
    opts = ctx.window_manager.bc_ik_setup
    opts.parents = True
    select(arm, arm.pose.bones["Left tip"])
    from types import SimpleNamespace
    from boneforge.taskboard import control_bake
    assert "unused bones" in ik_picker.BF_OT_ik_tab.description(ctx, SimpleNamespace(edit=False))
    assert "pose or edit" in ik_picker.BF_OT_ik_tab.description(ctx, SimpleNamespace(edit=True))
    assert "only this rig" in control_bake.BF_OT_bake_handles.description(ctx, SimpleNamespace(chain_uid="one"))
    assert "Create IK/FK Rig" in Panel(ctx).text
    assert op.ik_tab(edit=True) == {'FINISHED'}
    assert "Create IK/FK Rig" not in Panel(ctx).text
    assert op.ik_tab(edit=False) == {'FINISHED'}
    assert op.highlight_ik_chain() == {'FINISHED'}
    assert ik_preview._current(ctx) == ("Left", "Left tip")
    bpy.ops.pose.select_all(action='DESELECT')
    assert ik_preview._current(ctx) == ("Left", "Left tip")
    assert "boneforge.highlight_ik_chain" in Panel(ctx).buttons
    assert op.highlight_ik_chain() == {'FINISHED'}
    assert not ik_preview.enabled(ctx) and ik_preview.stop not in bpy.app.handlers.load_pre
    select(arm, arm.pose.bones["Left tip"])
    assert op.highlight_ik_chain() == {'FINISHED'}
    assert op.create_ik_chain() == {'FINISHED'}
    assert ik_preview.enabled(ctx) and ik_preview._current(ctx) == ("Left", "Left tip")
    assert op.highlight_ik_chain(existing=True) == {'FINISHED'}
    assert not ik_preview.enabled(ctx)
    print("PASS highlight survives deselection and creation, turns off in either view")
    left = ik._active(ctx)
    assert "Rename Rig" in Panel(ctx).text
    assert "Create IK/FK Rig" not in Panel(ctx).text
    assert op.ik_tab(edit=False) == {'FINISHED'}
    assert not op.create_ik_chain.poll() and "Rename Rig" not in Panel(ctx).text
    assert op.ik_tab(edit=True) == {'FINISHED'}
    names = list(arm.pose.bones.keys())
    assert op.rename_ik_rig(name="  Left Arm  ") == {'FINISHED'}
    assert names == list(arm.pose.bones.keys())
    assert op.ik_tab(edit=False) == {'FINISHED'}
    select(arm, arm.pose.bones["Left"])
    assert "Rename Rig" in Panel(ctx).text
    select(arm, arm.pose.bones["Right tip"])
    assert "Create IK/FK Rig" in Panel(ctx).text
    opts.distance = 1.5
    assert op.create_ik_chain() == {'FINISHED'}
    right = ik._active(ctx)
    assert op.rename_ik_rig(name="left arm") == {'CANCELLED'}
    assert op.rename_ik_rig(name="Right Arm") == {'FINISHED'}
    assert {name for _, name, _ in ik_picker.rigs(arm)} == {"Left Arm", "Right Arm"}
    assert op.pick_ik_rig(uid="missing") == {'CANCELLED'}
    assert ik._active(ctx) == right
    bpy.ops.pose.select_all(action='DESELECT')
    assert op.ik_tab(edit=True) == {'FINISHED'}
    assert op.pick_ik_rig(uid=left) == {'FINISHED'}
    assert ik._active(ctx) == left
    print("PASS tabs, empty selection, dropdown, duplicate names, stale pick and auto navigation")
    chain, parts = ik._parts(arm, left)
    assert op.pick_ik_rig(select_all=True) == {'FINISHED'}
    selected = [b.name for b in ctx.selected_pose_bones]
    assert len(selected) == 5 and all(p.get(ik.ID) == left for p in ctx.selected_pose_bones)
    assert op.highlight_ik_chain(existing=True) == {'FINISHED'}
    assert selected == [b.name for b in ctx.selected_pose_bones]
    assert op.ik_tab(edit=False) == {'FINISHED'}
    assert "boneforge.highlight_ik_chain" in Panel(ctx).buttons
    assert op.ik_tab(edit=True) == {'FINISHED'}
    assert ik_preview.enabled(ctx)
    assert op.pick_ik_rig(uid=right) == {'FINISHED'}
    assert ik_preview._current(ctx) == ("Right", "Right tip")
    assert op.pick_ik_rig(uid=left) == {'FINISHED'}
    assert ik_preview._current(ctx) == ("Left", "Left tip")
    assert bpy.app.handlers.load_pre.count(ik_preview.stop) == 1
    assert ik._problem(ctx, chain) == ik.OVERLAP
    parts["Target"].bc_switch_style.distance = .82
    assert op.ik_chain_action(action="Recalc") == {'FINISHED'}
    assert abs(parts["Slider"]["_bc_dist"] - .82) < .0001
    assert opts.distance == 1.5 and ik._parts(arm, right)[1]["Slider"]["_bc_dist"] == 1.5
    del parts["Target"]["_bc_pole_settings"]
    assert op.ik_chain_action(action="LoadPole") == {'FINISHED'}
    assert abs(parts["Target"].bc_switch_style.distance - .82) < .0001
    parts["Slider"].bc_switch_style.target_shape = 'Box'
    assert op.ik_chain_action(action="Style") == {'FINISHED'}
    assert parts["Target"].custom_shape.get("_bc_fk_widget") == "Box"
    assert ik._parts(arm, right)[1]["Target"].custom_shape != parts["Target"].custom_shape
    print("PASS selection, highlight, overlapping chain, separate guide drafts and handle styles")
    with TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "picker.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        arm = bpy.data.objects["Picker"]
        assert not ik_picker._tabs
        assert not ik_preview.enabled(ctx) and ik_preview.stop not in bpy.app.handlers.load_pre
        print("PASS highlight follows picker and clears on file load")
        assert {name for _, name, _ in ik_picker.rigs(arm)} == {"Left Arm", "Right Arm"}
        assert op.pick_ik_rig(uid=right) == {'FINISHED'}
        assert op.rename_ik_rig(name="") == {'FINISHED'}
        assert op.bake_handles(chain_uid=left, start=1, end=2) == {'CANCELLED'}
        arm.pose.bones["Left"].select = True
        assert op.bake_handles(chain_uid=right, whole=True, start=1, end=2, backup=False) == {'FINISHED'}
        assert list(ik_picker.rigs(arm)) == [(left, "Left Arm", "Left → Left tip")]
        # The untouched setup still has blend drivers. Check the action itself.
        paths = {fc.data_path for layer in arm.animation_data.action.layers
                 for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves}
        assert paths and all(path.startswith('pose.bones["Right') for path in paths), paths
        assert all(any(path.startswith(arm.pose.bones[n].path_from_id()) for path in paths)
                   for n in ("Right", "Right tip"))
        assert op.pick_ik_rig(uid=left) == {'FINISHED'}
        assert op.ik_chain_action(action="Remove") == {'FINISHED'}
        assert not list(ik_picker.rigs(arm))
        assert "Create IK/FK Rig" in Panel(ctx).text
        select(arm, arm.pose.bones["Extra tip"])
        arm.pose.bones["Extra"].select = True
        assert op.add_ik_handle() == {'FINISHED'}
        assert "Rename Rig" in Panel(ctx).text and "FK · Rotate" not in Panel(ctx).text
        assert op.ik_chain_action(action="Remove") == {'FINISHED'}
        print("PASS saved names, scoped bake, removal, IK-only controls")


if __name__ == "__main__":
    boneforge.register()
    try:
        run()
    finally:
        boneforge.unregister()
