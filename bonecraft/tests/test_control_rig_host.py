"""Exercise FK creation, native controls and removal in a Bforartists host."""
from types import SimpleNamespace

import bpy
import boneforge
from test_joint_presets_host import RecordingLayout, close, select


def check():
    from boneforge.taskboard import control_rig as rig

    ctx, op = bpy.context, bpy.ops.boneforge
    assert not op.create_fk_controls.poll()
    bpy.ops.object.armature_add(enter_editmode=True, location=(3, -2, 1))
    arm = ctx.object
    root = arm.data.edit_bones[0]
    root.name = "Base"
    child = arm.data.edit_bones.new("Wrist")
    child.head, child.tail = root.tail, (1, 0, 2)
    child.parent = root
    child.use_connect = True
    child.roll = .3
    bpy.ops.object.mode_set(mode='POSE')
    src = arm.pose.bones["Wrist"]
    select(arm, src)
    src.rotation_mode = 'XYZ'
    s = src.bc_joint
    s.family, s.mechanical = "Mechanical Parts", "Hinge"
    s.armature_axes, s.axis, s.low, s.high = False, 'Z', -.25, .25
    assert op.joint_apply() == {'FINISHED'}
    src.rotation_euler.z = .18
    arm.pose.bones['Base'].location.x = .2
    ctx.view_layer.update()
    before = src.matrix.copy()
    limit = src.constraints[0].name
    arm.pose.bones["Base"].select = True
    for suffix in ("", "_Prop"):
        panel = getattr(bpy.types, "BF_PT_sb_control_rig" + suffix)
        assert panel.bl_parent_id == "BF_PT_sb_setup" + suffix
        layout = RecordingLayout()
        panel.draw(SimpleNamespace(layout=layout), ctx)
        assert "boneforge.create_fk_controls" in layout.buttons
    assert op.create_fk_controls() == {'FINISHED'}
    ctx.view_layer.update()
    src, ctrl, link = rig._pairs(arm)["Wrist"]
    close(before, src.matrix)
    assert not ctrl.bone.use_deform and ctrl.parent.name == 'Base'
    assert ctrl.lock_rotation[:] == src.lock_rotation[:]
    assert all(ctrl.lock_location) and src.constraints[1].name == limit
    assert len(ctx.selected_pose_bones) == 2
    assert op.create_fk_controls() == {'CANCELLED'}
    assert op.switch_fk_selection() == {'FINISHED'}
    assert ctx.active_pose_bone == src
    assert op.create_fk_controls() == {'CANCELLED'}
    for style in rig._SHAPES:
        assert op.control_shape(shape=style) == {'FINISHED'}
        assert ctrl.custom_shape["_bc_fk_widget"] == style
        assert not ctrl.custom_shape.users_collection
    assert op.switch_fk_selection() == {'FINISHED'}
    ctrl.rotation_euler.z = .9
    arm.pose.bones["CTRL-Base"].location.x = 1.2
    ctx.view_layer.update()
    assert abs(arm.pose.bones["Base"].matrix.translation.x - 1.2) < .0001
    local = arm.convert_space(pose_bone=src, matrix=src.matrix, from_space='POSE', to_space='LOCAL')
    assert abs(local.to_euler().z - .25) < .0001, local
    ctrl.name = "Wrist Handle"
    src.name = "Driven Wrist"
    assert rig._pairs(arm)[ctrl.name][0] == src
    group = arm.data.collections['BoneCraft FK']
    group.is_solo = True
    assert op.switch_fk_selection() == {'FINISHED'} and not group.is_solo
    layout = RecordingLayout()
    panel.draw(SimpleNamespace(layout=layout), ctx)
    assert "boneforge.remove_fk_controls" in layout.buttons
    extra = bpy.data.objects.new('Payload', None)
    ctx.collection.objects.link(extra)
    extra.parent, extra.parent_type, extra.parent_bone = arm, 'BONE', ctrl.name
    assert op.remove_fk_controls() == {'CANCELLED'} and len(arm.pose.bones) == 4
    extra.parent = None
    ctx.view_layer.update()
    pose = src.matrix.copy()
    assert op.remove_fk_controls() == {'FINISHED'}
    ctx.view_layer.update()
    src = arm.pose.bones["Driven Wrist"]
    close(pose, src.matrix)
    assert len(arm.pose.bones) == 2 and src.constraints[0].name == limit
    src.keyframe_insert(data_path="rotation_euler")
    assert op.create_fk_controls() == {'CANCELLED'}
    bpy.ops.pose.select_all(action='DESELECT')
    assert not op.create_fk_controls.poll()
    print("PASS FK batch, limits, posing, styles, selection, rename, removal, animation guards")


if __name__ == "__main__":
    boneforge.register()
    try:
        check()
    finally:
        boneforge.unregister()
