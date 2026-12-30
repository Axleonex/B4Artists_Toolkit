"""Bforartists regression checks for IK/FK Creator, from preview through removal."""
import bpy
import boneforge
from test_joint_presets_host import RecordingLayout, select


class Panel(RecordingLayout):
    def __init__(self, ctx):
        from boneforge.taskboard import ik_panel
        super().__init__()
        self.props, self.text = [], []
        ik_panel.draw(self, ctx)

    def label(self, text="", **kwargs):
        self.text.append(text)

    def prop(self, obj, key, **kwargs):
        self.props.append(key)

    def operator(self, op, **kwargs):
        self.text.append(kwargs.get("text"))
        return super().operator(op, **kwargs)


def run():
    from boneforge.taskboard import ik_chain as rig
    ctx, op = bpy.context, bpy.ops.boneforge
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    bones = arm.data.edit_bones
    a = bones[0]
    a.tail = (1, 0, 1)
    for name, point in (("Second", (2, 0, 0)), ("Tip", (3, 0, 0))):
        b = bones.new(name)
        b.parent, b.head, b.tail = a, a.tail, point
        b.use_connect = True
        a = b
    bpy.ops.object.mode_set(mode='POSE')
    select(arm, arm.pose.bones["Tip"])
    opts = ctx.window_manager.bc_ik_setup
    opts.parents, opts.count = True, 4
    assert not op.create_ik_chain.poll()
    opts.count = 3
    assert len(rig._sources(ctx)) == 3
    assert "distance" not in Panel(ctx).props and "pole_shape" not in Panel(ctx).props
    opts.stretch = True
    assert "maximum" in Panel(ctx).props
    opts.stretch = False
    opts.endpoint = "HEAD"
    assert [b.name for b in rig._sources(ctx)] == ["Bone", "Second"]
    assert "distance" in Panel(ctx).props and "pole_shape" in Panel(ctx).props
    opts.count = 2
    assert not op.create_ik_chain.poll()
    opts.count = 3
    arm.pose.bones[0].lock_rotation[0] = True
    assert "distance" not in Panel(ctx).props
    opts.pole = "ON"
    assert "distance" in Panel(ctx).props
    arm.pose.bones[0].lock_rotation[0] = False
    opts.pole = "OFF"
    assert "distance" not in Panel(ctx).props
    opts.pole = "AUTO"
    assert op.highlight_ik_chain() == {'FINISHED'}
    assert [p.name for p in ctx.selected_pose_bones] == ["Tip"] and ctx.active_pose_bone.name == "Tip"
    print("PASS HEAD, parent count, preserved selection, pole prediction, stretch options")
    assert op.create_ik_chain() == {'FINISHED'}
    uid = rig._active(ctx)
    chain, parts = rig._parts(arm, uid)
    slider, target = parts["Slider"], parts["Target"]
    assert len(chain) == 2 and "Pole" in parts
    act = op.ik_chain_action
    assert "Match Tip → IK" in Panel(ctx).text and "Keep Pose → FK" not in Panel(ctx).text
    prefs = ctx.preferences.addons["boneforge"].preferences
    prefs.show_helpers = False
    quiet = Panel(ctx).text
    prefs.show_helpers = True
    assert "Match Tip → IK" in quiet and len(Panel(ctx).text) > len(quiet)
    target.location.z += .3
    ctx.view_layer.update()
    before = target.location.copy()
    tip = chain[-1].tail.copy()
    target.bone.hide_select = True
    assert act(action="MatchIK") == {'CANCELLED'}
    assert target.location == before and slider.location.x == 0
    target.bone.hide_select = False
    assert act(action="MatchIK") == {'FINISHED'}
    assert rig._mix(slider) == 1 and ctx.active_pose_bone == target
    assert (target.head - tip).length < .0001 and (chain[-1].tail - tip).length < .0001
    assert "Keep Pose → FK" in Panel(ctx).text and "Match Tip → IK" not in Panel(ctx).text
    assert act(action="Slider") == {'FINISHED'} and rig._mix(slider) == 1
    target.location.x -= .2
    ctx.view_layer.update()
    tip = chain[-1].tail.copy()
    assert act(action="Snap") == {'FINISHED'} and rig._mix(slider) == 0
    assert (chain[-1].tail - tip).length < .0001
    print("PASS Show Helpers, hidden target, one-click tip match, select only, IK to FK pose")
    slider.location.x = .6 * slider[rig.WIDTH]
    ctx.view_layer.update()
    assert not {"Match Tip → IK", "Keep Pose → FK"}.intersection(Panel(ctx).text)
    assert act(action="MatchIK") == {'CANCELLED'} and act(action="Snap") == {'CANCELLED'}
    slider.bc_switch_style.snap = True
    assert act(action="Style") == {'FINISHED'}
    slider.location.x = .6 * slider[rig.WIDTH]
    ctx.view_layer.update()
    assert rig._mix(slider) == 1 and act(action="Snap") == {'FINISHED'}
    assert act(action="Remove") == {'FINISHED'} and len(arm.pose.bones) == 3
    print("PASS blended and stepped switch, removal")


if __name__ == "__main__":
    boneforge.register()
    try:
        run()
    finally:
        boneforge.unregister()
