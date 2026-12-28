"""Exercise all three handle methods in Bforartists, including reset and reruns."""
from types import SimpleNamespace
from mathutils import Vector
import bpy
import boneforge
from test_joint_presets_host import RecordingLayout, select


def run():
    from boneforge.taskboard import auto_handles as auto, control_rig as fk
    ctx, op = bpy.context, bpy.ops.boneforge
    assert not op.auto_handles.poll()
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    arm.data.edit_bones[0].name = "Hinge"
    for i, name in enumerate(("Slide", "Fixed", "Free", "Native", "Weighted", "Other"), 1):
        b = arm.data.edit_bones.new(name)
        b.head, b.tail = (i, 0, 0), (i, 1, 0)
    bpy.ops.object.mode_set(mode='POSE')
    bones = arm.pose.bones
    opts = ctx.window_manager.bc_handles
    assert all(getattr(opts, key) for key, _, _ in auto.OPTIONS)
    assert opts.method == "Create Control Bones" and opts.target == "Entire Armature"

    opts.method = "Shape Existing Bones"
    select(arm, bones["Free"])
    assert op.control_shape(shape="Box") == {'FINISHED'}
    assert not bones["Free"].constraints and len(bones) == 7
    assert op.edit_handle_shape() == {'FINISHED'}
    assert op.finish_shape() == {'FINISHED'}
    assert not bones["Free"].custom_shape.users_collection
    assert op.clear_shape() == {'FINISHED'}
    assert not bones["Free"].custom_shape
    print("PASS shape-only editing and clearing without a new bone or constraint")

    for name, preset in (("Hinge", "Hinge"), ("Slide", "Slider"), ("Fixed", "Fixed")):
        b = bones[name]
        select(arm, b)
        s = b.bc_joint
        s.family, s.mechanical = "Mechanical Parts", preset
        s.armature_axes, s.axis = False, 'Y' if name == "Slide" else 'X'
        assert op.joint_apply() == {'FINISHED'}
    bones["Hinge"].bc_joint.axis = 'Z'  # unapplied draft
    c = bones["Native"].constraints.new('LIMIT_ROTATION')
    c.owner_space = 'LOCAL'
    c.use_limit_x = c.use_limit_z = True
    bones["Other"].keyframe_insert(data_path="rotation_euler")
    data = bpy.data.meshes.new("Skin")
    data.from_pydata([(x+5,y,z) for x in (-.4,.4) for y in (0,1) for z in (-.4,.4)], [], [])
    skin = bpy.data.objects.new(data.name, data)
    ctx.scene.collection.objects.link(skin)
    skin.modifiers.new(name="Skin", type='ARMATURE').object = arm
    skin.vertex_groups.new(name="Weighted").add(list(range(8)), 1, 'REPLACE')
    ctx.view_layer.update()
    opts.method, opts.target = "Auto Control Rig", "Selected Bones"
    bpy.ops.pose.select_all(action='DESELECT')
    assert not op.auto_handles.poll()
    select(arm, bones["Hinge"])
    opts.organize = False
    original = arm.data.collections.new("Source")
    original.assign(bones["Hinge"].bone)
    for suffix in ("", "_Prop"):
        layout = RecordingLayout()
        panel = getattr(bpy.types, "BF_PT_sb_control_rig" + suffix)
        panel.draw(SimpleNamespace(layout=layout), ctx)
        assert "boneforge.auto_handles" in layout.buttons
    assert op.auto_handles() == {'FINISHED'}
    assert len(bones) == 8
    ctrl = fk._pairs(arm)["Hinge"][1]
    assert arm.data.collections["Source"] in list(ctrl.bone.collections)
    assert "BoneCraft FK" not in arm.data.collections
    def oriented(pb, axis, desired):
        v = pb.custom_shape_rotation_euler.to_matrix() @ Vector(axis)
        assert (v - Vector(desired)).length < .0001, v
    oriented(ctrl, (0,0,1), (1,0,0))
    ctrl.custom_shape = fk._widget("Diamond")
    custom = ctrl.custom_shape
    opts.organize = True
    opts.target = "Entire Armature"
    bpy.ops.pose.select_all(action='DESELECT')
    assert op.auto_handles() == {'FINISHED'}
    pairs = fk._pairs(arm)
    def handle(name):
        return fk._pairs(arm)[name][1]
    def shape(name):
        return handle(name).custom_shape["_bc_fk_widget"]
    assert len(pairs) == 10 and "Fixed" not in pairs and "Other" not in pairs
    assert handle("Hinge").custom_shape == custom
    assert shape("Slide") == "Arrow" and shape("Free") == "Globe"
    assert shape("Native") == "Swivel"
    oriented(handle("Slide"), (1,0,0), (0,1,0))
    assert handle("Weighted").custom_shape_scale_xyz[0] > .45
    assert arm.data.collections["BoneCraft FK"] in list(handle("Slide").bone.collections)
    assert handle("Slide").color.custom.normal[:] != handle("Native").color.custom.normal[:]
    assert op.auto_handles() == {'CANCELLED'}
    opts.skip_fixed = False
    assert op.auto_handles() == {'FINISHED'}
    assert shape("Fixed") == "Box"
    assert len(bones) == 13
    print("PASS selections, applied axes, slider arrow, native swivel, weighted fit, colors, fixed joints, collection settings and idempotence")
    opts.preserve = opts.detect = opts.fit = opts.align = opts.color = False
    previous = handle("Slide").color.custom.normal[:]
    assert op.auto_handles() == {'FINISHED'}
    assert len(bones) == 13 and len(fk._pairs(arm)) == 12
    for n in ("Hinge","Slide","Native","Fixed","Weighted","Free"):
        assert shape(n) == "Ring"
        assert abs(handle(n).custom_shape_scale_xyz.x-.21) < 1e-5
        oriented(handle(n), (0,0,1), (0,0,1))
    assert handle("Slide").color.custom.normal[:] == previous
    assert op.remove_fk_controls() == {'FINISHED'}
    assert len(bones) == 7 and bones["Hinge"].constraints[0].type == 'LIMIT_ROTATION'
    print("PASS restyling without duplicate links, all options off and safe removal")


if __name__ == "__main__":
    boneforge.register()
    try:
        run()
    finally:
        boneforge.unregister()
