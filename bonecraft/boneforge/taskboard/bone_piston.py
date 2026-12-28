"""Two rigid, opposing telescoping parts, driven by independent anchor bones."""
import bpy
from uuid import uuid4
from boneforge.i18n import T
from . import control_rig as fk


class BF_OT_bone_piston(bpy.types.Operator):
    bl_idname = "boneforge.bone_piston"
    bl_label = "Piston From Bones"
    bl_description = "Select the rod anchor first and the cylinder anchor last. Aim both parts at the opposite pivot"
    bl_options = {'REGISTER', 'UNDO'}
    stretch: bpy.props.BoolProperty(name="Stretch Rod", default=False)
    overlap: bpy.props.FloatProperty(name="Overlap", default=.2, min=0, max=1, subtype='FACTOR')
    remove: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return fk._editable(context) and bool(fk._selection(context))

    def invoke(self, context, event):
        if self.remove:
            return context.window_manager.invoke_confirm(self, event)
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        for label, p in zip(("Cylinder", "Rod"), fk._selection(context)):
            self.layout.label(text=T(label) + " · " + p.name)
        self.layout.prop(self, "overlap")
        self.layout.prop(self, "stretch", text=T("Stretch Rod"))

    def execute(self, context):
        arm = context.object
        anchors = fk._selection(context)
        if self.remove:
            uid = anchors[0].get("_bc_piston")
            parts = [p for p in arm.pose.bones if uid and p.get("_bc_piston") == uid]
            if len(parts) != 2 or any(p.children or fk._animated(p) or p.bone.use_deform or
                    [c.type for c in p.constraints] not in (["DAMPED_TRACK"], ["STRETCH_TO"]) for p in parts):
                return {'CANCELLED'}
            names = {p.name for p in parts}
            for obj in bpy.data.objects:
                if obj.parent == arm and obj.parent_bone in names:
                    self.report({'WARNING'}, T("Control is in use or its link changed."))
                    return {'CANCELLED'}
                for owner in [obj, *(obj.pose.bones if obj.pose else [])]:
                    if any(getattr(c, "target", None) == arm and getattr(c, "subtarget", "") in names
                           for c in owner.constraints):
                        return {'CANCELLED'}
            fk._delete_bones(arm, names)
            return {'FINISHED'}
        if len(anchors) != 2 or any(p.get("_bc_piston") for p in anchors):
            self.report({'WARNING'}, T("Select two anchor bones."))
            return {'CANCELLED'}
        points = [p.bone.head_local.copy() for p in anchors]
        names = [p.name for p in anchors]
        if (points[0]-points[1]).length < .0001:
            self.report({'WARNING'}, "Anchor heads coincide")
            return {'CANCELLED'}
        uid = uuid4().hex[:12]
        created = []
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bones = arm.data.edit_bones
            for i, role in enumerate(("Cylinder", "Rod")):
                part = bones.new("MCH-" + role + "-" + names[i])
                created.append(part.name)
                part.head = points[i]
                part.tail = points[i].lerp(points[1-i], .5 + self.overlap*.5)
                part.parent = bones[names[i]]
                part.inherit_scale = 'NONE'
                part.use_deform = False
        finally:
            bpy.ops.object.mode_set(mode='POSE')
        group = arm.data.collections.get("BoneCraft Pistons") or arm.data.collections.new("BoneCraft Pistons")
        for i, name in enumerate(created):
            p = arm.pose.bones[name]
            group.assign(p.bone)
            p["_bc_piston"] = uid
            c = p.constraints.new("STRETCH_TO" if i and self.stretch else "DAMPED_TRACK")
            c.target, c.subtarget = arm, names[1-i]
            if c.type == "STRETCH_TO":
                c.rest_length = (points[0]-points[1]).length
                c.volume = 'NO_VOLUME'
            else:
                c.track_axis = 'TRACK_Y'
        context.view_layer.update()
        fk._select(arm, created)
        return {'FINISHED'}


def draw(layout, context):
    if context.mode != 'POSE':
        return
    head, body = layout.panel("bc_piston_pair", default_closed=True)
    head.label(text=T("Piston From Bones"))
    if body:
        selected = fk._selection(context)
        if selected and selected[0].get("_bc_piston"):
            body.operator("boneforge.bone_piston", text=T("Remove Piston")).remove = True
        elif len(selected) == 2:
            for label, p in zip(("Cylinder", "Rod"), selected):
                body.label(text=T(label) + " · " + p.name)
            body.operator("boneforge.bone_piston", text=T("Piston From Bones"))
        else:
            body.label(text=T("Select two anchor bones."))


def register():
    bpy.utils.register_class(BF_OT_bone_piston)


def unregister():
    bpy.utils.unregister_class(BF_OT_bone_piston)
