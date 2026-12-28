"""Set up the existing picker and visibility tools for generated rigs."""
import json
import logging
import re

import bpy

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from boneforge.control_ui import layout, picker
from boneforge.ui_panels import bookmarks

PROPS = ("IK_FK", "IK_Stretch", "IK_parent", "neck_follow", "head_follow")
VIEWS = {"Full Rig": None, "IK Body": "IK", "FK Body": "FK", "Face Controls": "Face",
         "Deform Only": "Deform"}


def compatible(arm):
    if not arm or arm.type != 'ARMATURE':
        return False
    from boneforge.autorig.quick_human import _is_generated_rigify_control_rig
    return bool(arm.get("bonecraft_animation_setup") or arm.data.get("rig_id")
                or _is_generated_rigify_control_rig(arm)
                or any('IK_FK' in p for p in arm.pose.bones))


def group_for(name):
    words = set(re.findall(r"[A-Z]+", name.upper()))
    if words & {"DEF", "DEFORM"}:
        return "Deform"
    if words & {"MCH", "ORG", "HELPER", "MECHANISM"}:
        return "Helper"
    for group in ("IK", "FK", "Root", "Face", "Fingers", "Tail", "Spline"):
        if group.upper() in words:
            return group
    return "Controls"


def rig_layout(arm):
    groups = {}
    seen = set()
    for coll in getattr(arm.data, 'collections_all', arm.data.collections):
        group = group_for(coll.name)
        if group not in layout.PICKER_GROUPS:
            continue
        for b in coll.bones:
            if b.name in seen or b.name.startswith(('DEF-', 'ORG-', 'MCH-')) or b.hide_select:
                continue
            groups.setdefault(group, []).append(b.name)
            seen.add(b.name)
    return layout.auto_generate_layout(groups)


def _populate_picker(arm):
    current = picker.get_layout(arm)
    if current and current.get("controls"):
        return False
    if current is None and arm.get(picker._LAYOUT_PROP):
        return False  # Preserve unknown or newer layouts.
    data = rig_layout(arm)
    if not data['controls']:
        return False
    picker.set_layout(arm, data)
    return True


def _populate_bookmarks(arm):
    if not hasattr(arm, 'boneforge_bookmark_settings'):
        return 0
    settings = bookmarks._bookmark_settings(arm)
    if not settings.bookmarks:
        if arm.get("boneforge_bookmarks"):
            try:
                raw = json.loads(arm["boneforge_bookmarks"])
            except (ValueError, TypeError):
                return 0
            if not isinstance(raw, list) or any(not isinstance(entry, dict) for entry in raw):
                return 0
        bookmarks._load_from_custom_prop(arm)
    groups = list(getattr(arm.data, "collections_all", arm.data.collections))
    count = 0
    for name, wanted in VIEWS.items():
        slot = next((b for b in settings.bookmarks if b.bm_name == name), None)
        if slot and slot.is_set:
            continue
        visible = set()
        for g in groups:
            if wanted is None or group_for(g.name) == wanted:
                while g:
                    visible.add(g.name)
                    g = getattr(g, "parent", None)
        if not visible:
            continue
        if slot is None:
            slot = settings.bookmarks.add()
            slot.bm_name = name
        slot.state_json = json.dumps({g.name: g.name in visible for g in groups})
        slot.is_set = True
        count += 1
    if count:
        bookmarks._persist_to_custom_prop(arm)
    return count


def setup(arm):
    created = _populate_picker(arm)
    count = _populate_bookmarks(arm)
    if created or count or picker.get_layout(arm):
        arm["bonecraft_animation_setup"] = True
    return created, count


def after_generation(arm):
    """Optional setup failures should never discard a newly built armature."""
    try:
        return setup(arm)
    except Exception:
        logging.getLogger(__name__).exception("BoneCraft animation setup failed for %s", arm.name)
        return False, 0


class BF_OT_RigifyAutoEnhance(bpy.types.Operator):
    bl_idname = "boneforge.rigify_auto_enhance"
    bl_label = "Set Up Animation Controls"
    bl_description = "Fill missing picker controls and visibility bookmarks without replacing custom layouts"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = context.active_object
        if not compatible(arm) or not arm.is_editable:
            cls.poll_message_set(T("Select an editable generated rig."))
            return False
        return True

    def execute(self, context):
        created, count = setup(context.active_object)
        if created or count:
            self.report({'INFO'}, f"{T('New pickers')} +{int(created)} · {T('Visibility Bookmarks')} +{count}")
        else:
            self.report({'INFO'}, T("No missing controls or bookmarks found."))
        return {'FINISHED'}


class BF_OT_RigifyReEnhance(bpy.types.Operator):
    """Compatibility for old keymaps."""
    bl_idname = "boneforge.rigify_re_enhance"
    bl_options = {'REGISTER', 'UNDO'}
    poll = classmethod(BF_OT_RigifyAutoEnhance.poll.__func__)
    execute = BF_OT_RigifyAutoEnhance.execute
    bl_label = "Set Up Animation Controls"


def draw_setup(ui, context):
    arm = context.active_object
    if not compatible(arm):
        draw_wrapped(ui, context, T("Select an editable generated rig."), icon='INFO')
        return
    draw_wrapped(ui, context, arm.name, icon='ARMATURE_DATA')
    if BF_OT_RigifyAutoEnhance.is_registered:
        ui.operator("boneforge.rigify_auto_enhance", text=T("Set Up Animation Controls"))
    if hasattr(bpy.types, "BONEFORGE_OT_picker_popup"):
        ui.operator("boneforge.picker_popup", text=T("Animation Picker"), icon='BONE_DATA')
    if hasattr(arm, "boneforge_bookmark_settings"):
        head, body = ui.panel("bc_generated_views", default_closed=True)
        head.label(text=T("Visibility Bookmarks"))
        if body:
            for index, slot in enumerate(arm.boneforge_bookmark_settings.bookmarks):
                if slot.is_set:
                    op = body.operator("boneforge.restore_bookmark", text=slot.bm_name)
                    op.slot_index = index
                    op.use_active_rig = True
    head, body = ui.panel("bc_generated_properties", default_closed=True)
    head.label(text=T("IK/FK Properties"))
    if body:
        found = False
        for pb in arm.pose.bones:
            keys = [k for k in PROPS if k in pb]
            if keys:
                found = True
                box = body.box()
                draw_wrapped(box, context, pb.name)
                for key in keys:
                    box.prop(pb, f'["{key}"]', text=key.replace("_", " "), slider=True)
        if not found:
            draw_wrapped(body, context, T("No IK/FK properties found."))


def _menu(self, context):
    if compatible(context.active_object):
        self.layout.operator("boneforge.rigify_auto_enhance", text=T("Set Up Animation Controls"))


classes = (BF_OT_RigifyAutoEnhance, BF_OT_RigifyReEnhance)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_pose.append(_menu)
    bpy.types.VIEW3D_MT_object.append(_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_menu)
    bpy.types.VIEW3D_MT_pose.remove(_menu)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
