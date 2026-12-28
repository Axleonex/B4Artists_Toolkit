"""Run with Bforartists --factory-startup --background and bonecraft on sys.path."""
import json
from types import SimpleNamespace

import bpy
import boneforge
from mathutils import Matrix, Quaternion


class RecordingLayout:
    def __init__(self):
        self.buttons = []

    def operator(self, op, **kw):
        self.buttons.append(op)
        return self

    def panel(self, *args, **kw):
        return self, self

    def __getattr__(self, name):
        return lambda *args, **kw: self


def select(arm, pb):
    bpy.ops.pose.select_all(action="DESELECT")
    arm.data.bones.active = pb.bone
    pb.select = True


def close(m, n):
    assert max(abs(x - y) for u, v in zip(m, n) for x, y in zip(u, v)) < 1e-4, (m, n)


def check_panels():
    ctx = bpy.context
    roots = {c.bl_idname for c in bpy.types.Panel.__subclasses__()
             if getattr(c, "is_registered", False) and getattr(c, "bl_category", "") == "BoneCraft"
             and not getattr(c, "bl_parent_id", "") and (not hasattr(c, "poll") or c.poll(ctx))}
    assert roots == {"BF_PT_sb_overview", "BF_PT_sb_setup", "BF_PT_sb_skin", "BF_PT_mech", "BF_PT_sb_animate"}, roots
    for name, parent in (("BF_PT_sb_joints", "BF_PT_sb_setup"),
                         ("BF_PT_sb_management", "BF_PT_sb_setup"),
                         ("BONEFORGE_PT_p2b_deform_control", "BF_PT_sb_management"),
                         ("BONEFORGE_PT_bone_inspector", "BF_PT_sb_management"),
                         ("BF_PT_sb_collections", "BF_PT_sb_management"),
                         ("BF_PT_sb_rig_readme", "BF_PT_sb_rig_notes")):
        for suffix in ("", "_Prop"):
            cls = getattr(bpy.types, name + suffix)
            assert cls.bl_parent_id == parent + suffix and 'DEFAULT_CLOSED' in cls.bl_options
            if name in ("BF_PT_sb_joints", "BF_PT_sb_management", "BONEFORGE_PT_p2b_deform_control"):
                layout = RecordingLayout()
                cls.draw(SimpleNamespace(layout=layout), ctx)
                if name == "BF_PT_sb_joints":
                    assert "boneforge.joint_apply" in layout.buttons


def run():
    boneforge.register()
    try:
        from boneforge.taskboard import joint_presets as j
        ctx = bpy.context
        op = bpy.ops.boneforge
        assert not op.joint_apply.poll()
        bpy.ops.object.armature_add(enter_editmode=True)
        arm = ctx.object
        root = arm.data.edit_bones[0]
        for i in range(2):
            b = arm.data.edit_bones.new("angled" + str(i))
            b.parent = root
            b.head = root.tail
            b.tail = (0, 1, 1.5)
            b.use_connect = bool(i)
        bpy.ops.object.mode_set(mode="POSE")
        pb, other = arm.pose.bones["angled0"], arm.pose.bones["angled1"]
        select(arm, pb)
        check_panels()
        assert not op.joint_test.poll()
        user = pb.constraints.new("LIMIT_SCALE")
        user.name = "BC Hinge user constraint"
        user.mute = True
        pb.lock_scale = (True, False, True)
        before = j._locks(pb)
        s = pb.bc_joint
        for kind in (*j.MECH, *j.HUMAN):
            s.family = "Mechanical Parts" if kind in j.MECH else "Human Anatomy"
            setattr(s, "mechanical" if kind in j.MECH else "human", kind)
            assert op.joint_apply() == {'FINISHED'}
            count = len(pb.constraints)
            assert op.joint_apply() == {'FINISHED'} and len(pb.constraints) == count
            state = json.loads(s.saved)
            assert state["kind"] == kind and op.joint_test.poll() == (kind != "Fixed")
            if kind != "Fixed":
                j._sample(pb, state, 2/3)
            else:
                pb.location.x = 1
                pb.scale.z = 2
                pb.rotation_quaternion = Quaternion((0, 1, 0), .7)
            ctx.view_layer.update()
            assert all(c.is_valid for c in pb.constraints if c != user)
            local = pb.bone.matrix_local.inverted() @ pb.matrix
            if kind == "Fixed":
                close(local, Matrix.Identity(4))
            elif kind == "Slider":
                assert abs(local.translation.y - .25) < .0001
            else:
                close(local.to_3x3(), Quaternion(j._vector(pb, state["settings"]), s.high).to_matrix())
            pb.matrix_basis = Matrix.Identity(4)
            assert op.joint_remove() == {'FINISHED'} and list(pb.constraints) == [user]
            assert j._locks(pb) == before

        s.family = "Mechanical Parts"
        s.mechanical = "Slider"
        other.select = True
        try:
            j._apply([pb, other], j._draft(s))
            raise AssertionError("connected slider accepted")
        except ValueError:
            assert not s.saved and not other.bc_joint.saved
        s.mechanical = "Hinge"
        s.reverse = True
        s.low, s.high = 0, .6
        assert op.joint_apply() == {'FINISHED'} and other.bc_joint.saved
        assert op.joint_copy() == {'FINISHED'}
        arm.pose.bones[0].rotation_quaternion = Quaternion((1, 0, 0), .4)
        pb.rotation_quaternion = Quaternion(j._vector(pb, j._draft(s)), -1.1)
        ctx.view_layer.update()
        parent_motion = pb.parent.matrix @ pb.parent.bone.matrix_local.inverted()
        actual = parent_motion.inverted() @ pb.matrix @ pb.bone.matrix_local.inverted()
        close(actual.to_3x3(), Matrix.Rotation(-.6, 3, 'Y'))
        assert op.joint_remove() == {'FINISHED'}
        select(arm, other)
        assert op.joint_paste() == {'FINISHED'} and other.bc_joint.reverse
        assert op.joint_remove() == {'FINISHED'}
        bpy.ops.pose.select_all(action="DESELECT")
        assert not op.joint_apply.poll()
        print("PASS eight presets, ownership, batch, paste, parent-relative clamp and sidebar")
    finally:
        boneforge.unregister()


if __name__ == "__main__":
    run()
