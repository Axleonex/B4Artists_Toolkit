"""Check Rig Builder on a generated Rigify human and a generic target."""
import json
from types import SimpleNamespace

import addon_utils
import bpy
import boneforge
from test_joint_presets_host import RecordingLayout


def run():
    addon_utils.enable("rigify", default_set=True)
    boneforge.register()
    from boneforge.control_ui import picker
    from boneforge.animation import rigify_enhance as setup
    from boneforge.autorig import quick_human as q
    c, op = bpy.context, bpy.ops.boneforge
    bpy.ops.object.armature_add()
    assert not op.rigify_auto_enhance.poll()
    for name in ("BF_PT_sb_retarget", "BF_PT_rb_import", "BF_PT_rig_preparation",
                 "BONEFORGE_PT_retarget_mapping", "BF_PT_rb_preview", "BF_PT_sb_rigify"):
        for suffix in ("", "_Shelf"):
            panel = getattr(bpy.types, name + suffix)
            assert panel.bl_space_type == ("VIEW_3D" if suffix else "PROPERTIES")
            assert panel.bl_parent_id == ("BF_PT_rb_setup" if name.startswith('BF_PT_sb') else
                                          "BF_PT_sb_retarget") + suffix
            assert panel.poll(c)
            panel.draw(SimpleNamespace(layout=RecordingLayout()), c)
    settings = c.scene.boneforge_retarget_settings
    settings.clips.add().clip_name = "Walk"
    settings.active_clip_index = 0
    for name, action in (("BF_PT_rb_import", "retarget_select_clip"),
                         ("BONEFORGE_PT_retarget_mapping", "retarget_auto_match"),
                         ("BF_PT_rb_preview", "retarget_preview")):
        layout = RecordingLayout()
        getattr(bpy.types, name + "_Shelf").draw(SimpleNamespace(layout=layout), c)
        assert "boneforge." + action in layout.buttons, layout.buttons
    print("PASS generic target with Retarget folds on both surfaces")
    bpy.ops.object.armature_human_metarig_add()
    arm = q._generate_rigify_control_rig(c, c.object)
    assert op.rigify_auto_enhance.poll()
    data = picker.get_layout(arm)
    assert data and len(data['controls']) > 20
    assert not setup.layout.validate_layout(data)
    assert all(arm.pose.bones.get(item['bone']) for item in data['controls'])
    assert op.picker_select_group(group='FK') == {'FINISHED'}
    assert c.active_pose_bone and 'fk' in c.active_pose_bone.name.lower()
    slots = arm.boneforge_bookmark_settings.bookmarks
    indices = {b.bm_name:i for i,b in enumerate(slots)}
    assert set(setup.VIEWS) <= set(indices)
    for view, visible in (('IK Body', 'IK'), ('FK Body', 'FK'), ('Face Controls', 'Face'),
                          ('Deform Only', 'Deform'), ('Full Rig', None)):
        assert op.restore_bookmark(slot_index=indices[view], use_active_rig=True) == {'FINISHED'}
        groups = {setup.group_for(g.name) for g in arm.data.collections if g.is_visible}
        assert groups == {visible} if visible else len(groups) > 1, groups
    data['controls'][0]['rect'][0] = 97
    picker.set_layout(arm, data)
    assert op.save_bookmark(slot_index=indices['IK Body'], bookmark_name="IK Body") == {'FINISHED'}
    saved = (arm["bf_picker_layout"], arm["boneforge_bookmarks"])
    assert op.rigify_auto_enhance() == {'FINISHED'}
    assert saved == (arm["bf_picker_layout"], arm["boneforge_bookmarks"])
    assert all("state" in item for item in json.loads(saved[1]))
    rec = RecordingLayout()
    setup.draw_setup(rec, c)
    assert "boneforge.rigify_auto_enhance" in rec.buttons and "boneforge.picker_popup" in rec.buttons, rec.buttons
    del arm["bf_picker_layout"]
    assert op.rigify_auto_enhance() == {'FINISHED'} and picker.get_layout(arm)['controls']
    slots.clear()
    arm["boneforge_bookmarks"] = json.dumps([
        dict(name="IK Body", state_json=json.dumps({g.name: True for g in arm.data.collections}), is_set=True),
        dict(name="Custom", state={"Face": False}, is_set=True)])
    setup.setup(arm)
    assert json.loads(slots[0].state_json)["Arm.L (IK)"]
    assert not json.loads(slots[0].state_json)["Arm.L (FK)"]
    assert json.loads(slots[1].state_json) == {"Face": False}
    print("PASS legacy bookmark repair preserves custom slots")
    print("PASS real Rigify setup, picker selection, five distinct views, custom data and repair")
