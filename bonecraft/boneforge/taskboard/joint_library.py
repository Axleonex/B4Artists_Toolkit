"""Versioned, data-only joint presets shared across .blend files."""
import json
import os
from pathlib import Path
import tempfile

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Menu, Operator
from bpy_extras.io_utils import ExportHelper, ImportHelper

from boneforge.i18n import T
from . import joint_presets as joint
from . import joint_settings as manual

FORMAT = "bonecraft.joints.v1"
MAX_SIZE = 2_000_000


def path():
    return Path(bpy.utils.user_resource('CONFIG', path="bonecraft", create=True)) / "joints.json"


def _name(name):
    if (not isinstance(name, str) or not name.strip() or len(name) > 64 or
            not name.isprintable() or name != name.strip()):
        raise ValueError(T("Invalid preset"))
    return name


def validate(entry):
    if not isinstance(entry, dict) or set(entry) != {"locks", "settings"}:
        raise ValueError(T("Invalid preset"))
    locks = entry["locks"]
    if not isinstance(locks, dict) or set(locks) != set(joint.LOCKS):
        raise ValueError(T("Invalid preset"))
    for k, v in locks.items():
        if k in {"lock_rotation_w", "lock_rotations_4d"}:
            valid = type(v) is bool
        else:
            valid = isinstance(v, list) and len(v) == 3 and all(type(x) is bool for x in v)
        if not valid:
            raise ValueError(T("Invalid preset"))
    manual.validate(entry["settings"])


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError(T("Duplicate preset"))
    return data


def read(file=None):
    if file is None:
        file = path()
        if not file.exists():
            return {}
    with file.open('rb') as stream:
        data = stream.read(MAX_SIZE + 1)
    if len(data) > MAX_SIZE:
        raise ValueError(T("Invalid preset"))
    raw = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique)
    if not isinstance(raw, dict) or raw.get("format") != FORMAT or not isinstance(raw.get("presets"), dict):
        raise ValueError(T("Invalid preset"))
    for key, entry in raw["presets"].items():
        _name(key)
        validate(entry)
    return raw["presets"]


def write(entries, file=None):
    file = file or path()
    for key, entry in entries.items():
        _name(key)
        validate(entry)
    data = json.dumps({"format": FORMAT, "presets": entries}, indent=2, ensure_ascii=False,
                      allow_nan=False).encode("utf8")
    if len(data) > MAX_SIZE:
        raise ValueError(T("Invalid preset"))
    stream = tempfile.NamedTemporaryFile(dir=file.parent, delete=False)
    pending = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        os.replace(pending, file)
    finally:
        pending.unlink(missing_ok=True)


def capture(pb):
    s = pb.bc_joint
    # Saving locks alone must not silently introduce the untouched default hinge.
    template = joint._draft(s) if s.saved or s.family == "Custom" else None
    if s.family != "Custom" and s.saved and json.loads(s.saved)["settings"] != template:
        raise ValueError(T("Apply changes before saving."))
    entry = dict(locks=manual._effective(pb), settings=manual.from_template(template))
    validate(entry)
    return entry


def merge(incoming):
    entries = read()
    if entries.keys() & incoming.keys():
        raise ValueError(T("Duplicate preset"))
    write({**entries, **incoming})


ERRORS = (OSError, ValueError, RuntimeError, OverflowError, RecursionError)


class BF_OT_joint_save(joint._Selected, Operator):
    bl_idname = "boneforge.joint_save"
    bl_label = "Save as Preset"
    bl_description = "Save the active custom draft, including pending locks, or an applied preset"

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if context.active_pose_bone.bc_joint.family != "Custom":
            if manual.pending(joint._selection(context)):
                cls.poll_message_set(T("Apply or cancel lock edits first."))
                return False
        return True

    name: StringProperty(name="Name", maxlen=64, description="A unique name for this joint preset")

    def invoke(self, context, event):
        self.name = ""
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        try:
            merge({_name(self.name.strip()): capture(context.active_pose_bone)})
        except ERRORS as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_OT_joint_recall(joint._Ready, Operator):
    bl_idname = "boneforge.joint_recall"
    bl_label = "Apply Saved Preset"
    bl_description = "Apply the stored locks and limits to selected pose bones"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty(options=manual.HIDDEN)

    def execute(self, context):
        try:
            entry = read()[self.name]
            joint._apply(joint._selection(context), entry["settings"], entry["locks"], self.name)
        except (*ERRORS, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_OT_joint_manage(joint._Ready, Operator):
    bl_idname = "boneforge.joint_manage"
    bl_label = "My Presets"
    bl_description = "Replace this file preset from the active bone or delete it from the library"
    name: StringProperty(options=manual.HIDDEN)
    action: EnumProperty(items=[('UPDATE', "Update", "Replace saved settings"),
                                ('DELETE', "Delete", "Delete this preset")], options=manual.HIDDEN)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title=T("Delete" if self.action == "DELETE" else "Update") + " · " + self.name)

    def execute(self, context):
        try:
            presets = read()
            if self.name not in presets:
                raise ValueError(T("Invalid preset"))
            if self.action == "DELETE":
                del presets[self.name]
            else:
                presets[self.name] = capture(context.active_pose_bone)
            write(presets)
        except ERRORS as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_OT_joint_export(Operator, ExportHelper):
    bl_idname = "boneforge.joint_export"
    bl_label = "Export Joint Presets"
    bl_description = "Export the entire joint library as JSON"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    def execute(self, context):
        try:
            write(read(), Path(self.filepath))
        except ERRORS as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_OT_joint_import(Operator, ImportHelper):
    bl_idname = "boneforge.joint_import"
    bl_label = "Import Joint Presets"
    bl_description = "Import a BoneCraft JSON library. Duplicate names cancel the whole import"
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    def execute(self, context):
        try:
            merge(read(Path(self.filepath)))
        except ERRORS as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_MT_joint_library(Menu):
    bl_label = "My Presets"

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator("boneforge.joint_save", text=T("Save as Preset"), icon='ADD')
        try:
            names = sorted(read(), key=str.casefold)
        except ERRORS:
            names = []
            layout.label(text=T("Invalid preset"), icon='ERROR')
        for name in names:
            layout.separator()
            layout.operator("boneforge.joint_recall", text=name, translate=False, icon='CHECKMARK').name = name
            for action, label in (('UPDATE', "Update"), ('DELETE', "Delete")):
                op = layout.operator("boneforge.joint_manage", text=T(label) + " · " + name)
                op.action, op.name = action, name
        layout.separator()
        layout.operator("boneforge.joint_import", text=T("Import"), icon='IMPORT')
        layout.operator("boneforge.joint_export", text=T("Export"), icon='EXPORT')


CLASSES = (BF_OT_joint_save, BF_OT_joint_recall, BF_OT_joint_manage,
           BF_OT_joint_import, BF_OT_joint_export, BF_MT_joint_library)
