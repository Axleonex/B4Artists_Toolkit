"""Selection, visibility, roles and rename on a FK armature."""
from types import SimpleNamespace

import bpy
import boneforge
from test_joint_presets_host import RecordingLayout, select


def run():
    boneforge.register()
    try:
        check()
    finally:
        boneforge.unregister()


def check():
    from boneforge.taskboard import bone_management as bm
    c, op = bpy.context, bpy.ops.boneforge
    assert not op.manage_bones.poll()
    bpy.ops.object.armature_add(enter_editmode=True, location=(2, 3, 4))
    arm = c.object
    root = arm.data.edit_bones[0]
    root.name = 'Root'
    for i in range(2):
        b = arm.data.edit_bones.new('Part' + str(i))
        b.head, b.tail = root.tail, (i+1, 0, 2)
        b.parent = root
        b.use_connect = i == 0
    bpy.ops.object.mode_set(mode='POSE')
    select(arm, arm.pose.bones["Part0"])
    payload = bpy.data.objects.new("Payload", bpy.data.meshes.new("Payload"))
    c.collection.objects.link(payload)
    payload.parent, payload.parent_type, payload.parent_bone = arm, 'BONE', 'Part0'
    assert op.create_fk_controls() == {'FINISHED'}
    bones = arm.pose.bones

    def act(action, target=""):
        assert op.manage_bones(action=action, target=target) == {'FINISHED'}, action
        return set(p.name for p in c.selected_pose_bones or ())

    assert act("Control") == {"CTRL-Part0"}
    assert act("Select", "Part0") == {"Part0"}
    assert act("Linked") == {"Part0", "Root"}
    assert act("Chain") == {"Root", "Part0"}
    assert act("Parent") == {"Root"}
    assert act("Children") == {"Part0", "Part1", "CTRL-Part0"}
    assert act("Parent") == {"Root"}
    act("Select", "Part1")
    act("Assign", "Helper")
    assert bones['Part1'].bone.use_deform and act("Helper") == {"Part1"}
    assert op.new_bone_group(name="Helpers") == {'FINISHED'}
    assert arm.data.collections["Helpers"].bones.get("Part1")
    prev = bm.visibility(arm)
    act('Controls Only')
    assert 'Part0' in bm.visibility(arm)['hidden']
    act('Deform Only')
    act('Restore')
    assert bm.visibility(arm) == prev
    assert act('Deform') == {"Part0", "Root"}
    assert op.bone_names(base="Clash") == {'CANCELLED'}
    assert op.bone_names(base="Joint", prefix="A-", suffix="-L", number=True) == {'FINISHED'}
    assert payload.parent_bone == "A-Joint-L.002"
    act("Select", payload.parent_bone)
    assert op.bone_names(find='Joint', replacement='Arm') == {'FINISHED'}
    assert payload.parent_bone == 'A-Arm-L.002'
    assert op.switch_fk_selection() == {'FINISHED'} and c.active_pose_bone.name == "CTRL-Part0"
    act("Select", payload.parent_bone)
    for panel in ("BF_PT_sb_management", "BF_PT_bone_roles", "BF_PT_bone_names",
                  "BONEFORGE_PT_p2b_deform_control", "BONEFORGE_PT_bone_inspector"):
        getattr(bpy.types, panel).draw(SimpleNamespace(layout=RecordingLayout()), c)
    wm = c.window_manager
    wm.bc_find, wm.bc_role = "Arm", 'Deform'
    flags, _ = bm.BF_UL_managed.filter_items(SimpleNamespace(bitflag_filter_item=1), c, arm.pose, 'bones')
    assert sum(flags) == 1
    from pathlib import Path
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "arm.fbx"
        visibility = bm.visibility(arm)
        assert op.export_deform_only(filepath=str(path)) == {'FINISHED'}
        assert path.stat().st_size and bm.visibility(arm) == visibility
    assert op.manage_bones(action="Meshes") == {'FINISHED'}
    assert c.active_object == payload and c.mode == 'OBJECT'
    print("PASS selection, filters, roles, hierarchy, visibility, groups, rename, payload and FK links")
