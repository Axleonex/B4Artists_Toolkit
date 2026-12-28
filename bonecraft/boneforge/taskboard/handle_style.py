"""Display-only changes. Never scale the pose bone."""
import json
import bpy
from boneforge.i18n import T
from . import auto_handles

INITIAL = "_bc_start_style"
FIELDS = ("custom_shape_scale_xyz", "custom_shape_rotation_euler", "custom_shape_translation")
COLORS = ("normal", "select", "active")


def _style(pb):
    return dict(vectors=[list(getattr(pb, key)) for key in FIELDS],
                shape=pb.custom_shape.name if pb.custom_shape else "",
                kind=pb.custom_shape.get("_bc_fk_widget") if pb.custom_shape else None,
                palette=pb.color.palette, colors=[list(getattr(pb.color.custom, c)) for c in COLORS],
                width=getattr(pb, "custom_shape_wire_width", 1), relative=pb.use_custom_shape_bone_size)


def remember(pb):
    if INITIAL not in pb:
        pb[INITIAL] = json.dumps(_style(pb))


def _apply(pb, data):
    from . import control_rig as fk
    for key, value in zip(FIELDS, data["vectors"]):
        setattr(pb, key, value)
    pb.custom_shape = fk._widget(data["kind"]) if data["kind"] else bpy.data.objects.get(data["shape"])
    pb.color.palette = data["palette"]
    if pb.color.palette == 'CUSTOM':
        for key, value in zip(COLORS, data["colors"]):
            setattr(pb.color.custom, key, value)
    pb.use_custom_shape_bone_size = data["relative"]
    if hasattr(pb, "custom_shape_wire_width"):
        pb.custom_shape_wire_width = data["width"]


LABELS = {"LARGER": "+25%", "SMALLER": "−25%", "FIT": "Fit to Mesh",
          "MATCH": "Match Active", "RESET": "Reset Appearance", "SIZE": "Set Size"}


class BF_OT_handle_style(bpy.types.Operator):
    bl_idname = "boneforge.handle_style"
    bl_label = "Controller Appearance"
    bl_options = {'REGISTER', 'UNDO'}
    action: bpy.props.EnumProperty(items=[(k, v, v) for k, v in LABELS.items()], options={'HIDDEN'})
    uniform: bpy.props.BoolProperty(name="Uniform", default=True)
    size: bpy.props.FloatProperty(name="Size", min=.001, default=.21)
    axes: bpy.props.FloatVectorProperty(name="XYZ", min=.001, default=(.21,)*3)

    @classmethod
    def description(cls, context, properties):
        return T(LABELS.get(properties.action, "Controller Appearance")) + " · " + T("Selected Bones")

    @classmethod
    def poll(cls, context):
        from . import control_rig as fk
        return fk._editable(context) and bool(fk._shape_targets(context))

    def invoke(self, context, event):
        if self.action == 'SIZE':
            from . import control_rig as fk
            self.axes = fk._shape_targets(context)[0].custom_shape_scale_xyz
            self.size = self.axes[0]
            return context.window_manager.invoke_props_dialog(self)
        return self.execute(context)

    def draw(self, context):
        if self.action == 'SIZE':
            self.layout.prop(self, "uniform")
            self.layout.prop(self, "size" if self.uniform else "axes")

    def execute(self, context):
        from . import control_rig as fk
        targets = fk._shape_targets(context)
        active = fk._active_shape(context)
        if self.action == 'MATCH' and (not active or not active.custom_shape):
            self.report({'WARNING'}, T("Select a pose bone."))
            return {'CANCELLED'}
        pairs = fk._pairs(context.object)
        sources = {p.name: pairs.get(p.name, (p,))[0] for p in targets}
        if self.action == 'FIT':
            points = auto_handles._points(context, context.object, {p.name for p in sources.values()})
        count = 0
        for pb in targets:
            if self.action == 'RESET' and INITIAL not in pb:
                continue
            remember(pb)
            if self.action == 'MATCH':
                _apply(pb, _style(active))
            elif self.action == 'RESET':
                _apply(pb, json.loads(pb[INITIAL]))
            elif self.action == 'FIT':
                src = sources[pb.name]
                axis = auto_handles._kind_axis(src)[1]
                pb.use_custom_shape_bone_size = True
                pb.custom_shape_scale_xyz = (auto_handles._size(src, points.get(src.name, []), axis),)*3
            elif self.action == 'SIZE':
                pb.custom_shape_scale_xyz = (self.size,)*3 if self.uniform else self.axes
            else:
                pb.custom_shape_scale_xyz *= 1.25 if self.action == 'LARGER' else .75
            count += 1
        self.report({'INFO'}, f"{T(LABELS[self.action])} · {count}")
        return {'FINISHED'}


def draw(layout, context):
    for group in (("SMALLER", "SIZE", "LARGER"), ("FIT", "MATCH"), ("RESET",)):
        row = layout.row(align=True)
        for key in group:
            row.operator("boneforge.handle_style", text=T(LABELS[key])).action = key


def register():
    bpy.utils.register_class(BF_OT_handle_style)


def unregister():
    bpy.utils.unregister_class(BF_OT_handle_style)
