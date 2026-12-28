"""Audit local axes before changing rest orientation."""
import bpy
from math import degrees
from mathutils import Vector
from boneforge.i18n import T
from . import control_rig as fk

ACTIONS = {"CHECK": "Analyze Axes", "ALIGN": "Align to Active", "ROLL": "Recalculate Roll",
           "FLIP": "Flip Direction"}


def _bound(arm):
    return (arm.animation_data or arm.data.animation_data or
            any(p.constraints or p.custom_shape for p in arm.pose.bones) or
            any(o.parent == arm or any(getattr(m, "object", None) == arm for m in o.modifiers)
                for o in bpy.data.objects))


class BF_OT_bone_axes(bpy.types.Operator):
    bl_idname = "boneforge.bone_axes"
    bl_label = "Orient Rig"
    bl_description = "Check rest axes or test a rest orientation change on a separate armature"
    bl_options = {'REGISTER', 'UNDO'}
    action: bpy.props.EnumProperty(items=[(k,v,v) for k,v in ACTIONS.items()], options={'HIDDEN'})
    preview: bpy.props.BoolProperty(name="Preview on Copy", default=True)
    axis: bpy.props.EnumProperty(name="Reference Z", items=[(k,k,k) for k in ("Z", "Y", "X", "-Z", "-Y", "-X")])

    @classmethod
    def poll(cls, context):
        return fk._editable(context) and bool(fk._selection(context))

    def invoke(self, context, event):
        if self.action == "CHECK":
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.label(text=T(ACTIONS[self.action]))
        self.layout.prop(self, "preview", text=T("Preview on Copy"))
        if self.action == "ROLL":
            self.layout.prop(self, "axis")

    def execute(self, context):
        arm = context.object
        selected = fk._selection(context)
        names = [p.name for p in selected]
        if self.action == "CHECK":
            arm.data.show_axes = True
            rows = []
            for p in selected:
                b = p.bone
                angle = degrees(b.z_axis.angle(selected[0].bone.z_axis, 0))
                rows.append(f"{p.name}   Z Δ {angle:.1f}°   Y {tuple(round(v, 2) for v in b.y_axis)}")
            self.report({'INFO'}, " | ".join(rows))
            if not bpy.app.background:
                def popup(menu, ctx):
                    for line in rows[:24]:
                        menu.layout.label(text=line)
                context.window_manager.popup_menu(popup, title=T("Analyze Axes"))
            return {'FINISHED'}
        if not self.preview and _bound(arm):
            self.report({'WARNING'}, T("Preview on Copy"))
            return {'CANCELLED'}
        if self.action == "FLIP" and not self.preview and any(
                p.parent or p.children for p in selected):
            self.report({'WARNING'}, T("Preview on Copy"))
            return {'CANCELLED'}
        if self.preview:
            bpy.ops.object.mode_set(mode='OBJECT')
            copy = bpy.data.objects.new(arm.name + " · Axes", arm.data.copy())
            copy.data.animation_data_clear()
            copy.matrix_world = arm.matrix_world
            copy.location.x += max(.1, arm.dimensions.x * 1.15)
            copy.show_in_front = True
            context.scene.collection.objects.link(copy)
            bpy.ops.object.select_all(action='DESELECT')
            copy.select_set(True)
            context.view_layer.objects.active = arm = copy
        arm.data.show_axes = True
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bones = arm.data.edit_bones
            ref = bones[names[0]].z_axis.copy()
            if self.action == "ROLL":
                ref = Vector()
                ref["XYZ".index(self.axis[-1])] = -1 if '-' in self.axis else 1
            for name in names:
                b = bones[name]
                if self.action == "FLIP":
                    b.use_connect = False
                    for child in b.children:
                        child.use_connect = False
                    b.head, b.tail = b.tail.copy(), b.head.copy()
                else:
                    b.align_roll(ref if abs(ref.dot(b.y_axis.normalized())) < .99999 else ref.orthogonal())
        finally:
            bpy.ops.object.mode_set(mode='POSE')
        fk._select(arm, names)
        return {'FINISHED'}


def draw(layout, context):
    head, body = layout.panel("bc_axes", default_closed=True)
    head.label(text=T("Orient Rig"))
    if body:
        if context.object and context.object.type == 'ARMATURE':
            body.prop(context.object.data, "show_axes")
        for key, label in ACTIONS.items():
            body.operator("boneforge.bone_axes", text=T(label)).action = key


def register():
    bpy.utils.register_class(BF_OT_bone_axes)


def unregister():
    bpy.utils.unregister_class(BF_OT_bone_axes)
