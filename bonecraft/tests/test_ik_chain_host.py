"""Bforartists host checks for hand-built chains and custom FK widgets."""
from types import SimpleNamespace
from mathutils import Vector
import bpy
import boneforge
from test_joint_presets_host import RecordingLayout, select


def run():
    from boneforge.taskboard import ik_chain as rig
    ctx, op = bpy.context, bpy.ops.boneforge
    assert not op.create_ik_chain.poll()
    bpy.ops.object.armature_add(enter_editmode=True, location=(3, 1, -2))
    arm = ctx.object
    a = arm.data.edit_bones[0]
    a.head, a.tail = (0, 0, 0), (1, 0, 1)
    b = arm.data.edit_bones.new("Second")
    b.parent = a
    b.head, b.tail = a.tail, (2, 0, 0)
    b.use_connect = True
    other = arm.data.edit_bones.new("Other")
    other.head, other.tail = (0, 1, 2), (0, 1, 3)
    bpy.ops.object.mode_set(mode='POSE')
    select(arm, arm.pose.bones[0])
    assert not op.create_ik_chain.poll()
    arm.pose.bones["Other"].select = True
    assert not op.create_ik_chain.poll()
    arm.pose.bones["Other"].select = False
    arm.pose.bones["Second"].select = True
    assert op.create_ik_chain.poll()
    assert op.create_fk_controls() == {'FINISHED'}
    assert not op.custom_shape.poll()
    mesh = bpy.data.meshes.new("Template")
    mesh.from_pydata([(2, 3, 0), (2, 4, 0), (3, 4, 0)], [(0, 1), (1, 2), (2, 0)], [])
    obj = bpy.data.objects.new("Shape", mesh)
    ctx.scene.collection.objects.link(obj)
    ctx.window_manager.bc_handle_mesh = obj
    assert op.custom_shape() == {'FINISHED'}
    template = ctx.active_pose_bone.custom_shape
    assert not template.users_collection and template.data != mesh
    assert template.data.vertices[0].co == Vector((-1, -1, 0))
    assert op.edit_handle_shape() == {'FINISHED'}
    assert ctx.mode == 'EDIT_MESH' and ctx.object.hide_render
    bpy.ops.transform.translate(value=(.1, 0, 0))
    assert op.finish_shape() == {'FINISHED'}
    assert ctx.mode == 'POSE' and not ctx.active_pose_bone.custom_shape.users_collection
    handles = [p for p in arm.pose.bones if p.get(rig.fk._TAG)]
    assert len({p.custom_shape for p in handles}) == 2
    for p in handles:
        p.select = True
    assert op.share_shape() == {'FINISHED'}
    assert handles[0].custom_shape == handles[1].custom_shape
    assert mesh.vertices[0].co == Vector((2, 3, 0))
    print("PASS mesh template, independent in-place edit, shared custom shape")
    for suffix in ("", "_Prop"):
        for panel, button in (("BF_PT_sb_ik_chain", "boneforge.create_ik_chain"),
                              ("BF_PT_sb_control_rig", "boneforge.custom_shape")):
            layout = RecordingLayout()
            getattr(bpy.types, panel + suffix).draw(SimpleNamespace(layout=layout), ctx)
            assert button in layout.buttons
    assert op.create_ik_chain() == {'FINISHED'}
    assert not op.create_ik_chain.poll()
    uid = rig._active(ctx)
    chain, parts = rig._parts(arm, uid)
    assert all(not b.bone.use_deform for b in parts.values())
    assert all(not b.custom_shape.users_collection for b in parts.values() if b.custom_shape)
    layout = RecordingLayout()
    rig.BF_PT_sb_ik_chain.draw(SimpleNamespace(layout=layout), ctx)
    assert "boneforge.ik_chain_action" in layout.buttons

    def act(action):
        assert op.ik_chain_action(action=action) == {'FINISHED'}
        ctx.view_layer.update()

    def near(a, b):
        assert (a - b).length < .0001, (a, b)

    act('Match')
    elbow = chain[0].tail.copy()
    act('IK')
    near(chain[0].tail, elbow)
    act('Pole')
    act('Target')
    parts['Target'].location += Vector((-.32, 0, .33))
    ctx.view_layer.update()
    near(chain[-1].tail, parts['Target'].head)
    act('Slider')
    parts['Slider'].location.x = parts['Slider'][rig.WIDTH] * .5
    ctx.view_layer.update()
    assert all(abs(b.constraints[1].influence - .5) < .0001 for b in chain)
    act('FK')
    near(chain[0].tail, elbow)
    act('IK')
    act('Snap')
    near(chain[-1].tail, parts['Target'].head)
    act('Source')
    parts['Slider'].name = "My Slider"
    parts['Target'].name = "My Target"
    chain[0].name = "Root"
    act('IK')
    near(chain[-1].tail, parts['Target'].head)
    obj.parent, obj.parent_type, obj.parent_bone = arm, 'BONE', parts["Target"].name
    assert op.ik_chain_action(action='Remove') == {'CANCELLED'}
    obj.parent = None
    act('Remove')
    assert len(arm.pose.bones) == 5 and not arm.animation_data.drivers
    assert len(rig.fk._pairs(arm)) == 4
    assert op.remove_fk_controls() == {'FINISHED'}
    assert len(arm.pose.bones) == 3
    assert op.create_ik_chain() == {'FINISHED'}
    act('IK')
    act('Remove')
    assert len(arm.pose.bones) == 3 and not arm.animation_data.drivers
    print("PASS panel copies, invalid selections, FK and raw chains, target, pole, blend, match, renames, removal guards")


if __name__ == "__main__":
    boneforge.register()
    try:
        run()
    finally:
        boneforge.unregister()
