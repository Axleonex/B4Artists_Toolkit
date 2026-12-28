"""Manual ranges and native pose locks for the Joint Settings panel."""
import json
import math

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, EnumProperty, FloatVectorProperty, IntProperty
from bpy.types import Menu, Operator, PropertyGroup

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from . import joint_presets as joint

GROUPS = {"rotation": "Rotation Limits", "location": "Location Limits", "scale": "Scale Limits"}
LOCK_LABELS = {"location": "Location", "rotation": "Rotation", "scale": "Scale"}
QUICK = {
    'LOCK': "Lock All", 'UNLOCK': "Unlock All", 'ROT': "Rotation Only", 'LOC': "Location Only",
    'X': "X Only", 'Y': "Y Only", 'Z': "Z Only", 'RESTORE': "Restore",
}
HIDDEN = {'HIDDEN', 'SKIP_SAVE'}


class BF_PG_joint_ranges(PropertyGroup):
    """All values are native Blender units, including radians for angles."""
    __annotations__ = {}
    for group in GROUPS:
        __annotations__[group + "_on"] = BoolVectorProperty(
            size=3, description="Enable both limits on this axis")
        __annotations__[group + "_affect"] = BoolProperty(
            default=True, description="Apply limits during interactive transforms")
        for suffix, sign in (("min", -1), ("max", 1)):
            value = {"rotation": sign * math.pi/2, "location": sign * .25,
                     "scale": 1 + sign * .5}[group]
            options = {"rotation": dict(unit='ROTATION', min=-math.pi, max=math.pi),
                       "location": dict(unit='LENGTH'), "scale": {}}[group]
            __annotations__[group + "_" + suffix] = FloatVectorProperty(
                size=3, default=(value,) * 3, description="Limit on the selected axis", **options)
    del group, suffix, sign, value, options


def read(s):
    ranges = {}
    for field in BF_PG_joint_ranges.__annotations__:
        value = getattr(s.ranges, field)
        ranges[field] = value if isinstance(value, bool) else list(value)
    return {"family": "Custom", "ranges": ranges, "armature_axes": s.armature_axes}


def load(s, d):
    s.armature_axes = d["armature_axes"]
    for field in BF_PG_joint_ranges.__annotations__:
        setattr(s.ranges, field, d["ranges"][field])


def from_template(d=None):
    """Convert an existing applied template, or start with no active limits."""
    if d and d["family"] == "Custom":
        return d
    r = {}
    for group, extent in zip(GROUPS, (math.pi/2, .25, .5)):
        default = 1 if group == "scale" else 0
        r[group + "_on"] = [False] * 3
        r[group + "_min"] = [default - extent] * 3
        r[group + "_max"] = [default + extent] * 3
        r[group + "_affect"] = True
    result = dict(family="Custom", ranges=r, armature_axes=False)
    if not d:
        return result
    kind = joint.kind_of(d)
    fixed, slide = kind == "Fixed", kind == "Slider"
    idx = joint.AXES.index(d["axis"])
    for i in range(3):
        if fixed or slide or d["other"] or i == idx:
            r["rotation_on"][i] = True
            r["rotation_min"][i] = r["rotation_max"][i] = 0
        if fixed or (slide and (d["location"] or i == idx)):
            r["location_on"][i] = True
            r["location_min"][i] = r["location_max"][i] = 0
        if fixed:
            r["scale_on"][i] = True
            r["scale_min"][i] = r["scale_max"][i] = 1
    if not fixed:
        group = "location" if slide else "rotation"
        r[group + "_min"][idx], r[group + "_max"][idx] = joint._range(d)
        result["armature_axes"] = not slide and d["armature_axes"]
    return result


def validate(d):
    if not isinstance(d, dict) or set(d) != {"family", "ranges", "armature_axes"}:
        raise ValueError(T("Invalid preset"))
    r = d["ranges"]
    if (d["family"] != "Custom" or type(d["armature_axes"]) is not bool or
            not isinstance(r, dict) or set(r) != set(BF_PG_joint_ranges.__annotations__)):
        raise ValueError(T("Invalid preset"))
    for k, values in r.items():
        if k.endswith("_affect"):
            valid = type(values) is bool
        elif not isinstance(values, list) or len(values) != 3:
            valid = False
        elif k.endswith("_on"):
            valid = all(type(v) is bool for v in values)
        else:
            bound = math.pi + 1e-6 if k.startswith("rotation") else 1e30
            valid = all(type(v) in (float, int) and -bound <= v <= bound for v in values)
        if not valid:
            raise ValueError(T("Invalid preset"))
    for group in GROUPS:
        for i, enabled in enumerate(r[group + "_on"]):
            if enabled and r[group + "_min"][i] > r[group + "_max"][i]:
                raise ValueError(f"{T(GROUPS[group])} {joint.AXES[i]} · " + T("Min exceeds Max"))


def moving(d):
    r = d["ranges"]
    return [(g, i) for g in GROUPS for i in range(3)
            if r[g + "_on"][i] and r[g + "_min"][i] < r[g + "_max"][i]]


def check_target(pb, d):
    r = d["ranges"]
    if any(r["location_on"]) and pb.bone.use_connect:
        raise ValueError(pb.name + " · " + T("Location limits need a disconnected bone."))
    if d["armature_axes"] and any(r["rotation_on"]) and not pb.parent:
        raise ValueError(pb.name + " · " + T("Use local axes for a root bone."))


def build(new, pb, d):
    r = d["ranges"]
    for group in GROUPS:
        on = r[group + "_on"]
        if not any(on):
            continue
        # Conjugate the whole rotation into the rest frame for independent XYZ limits.
        basis = group == "rotation" and d["armature_axes"]
        if basis:
            q = pb.bone.matrix_local.to_quaternion()
            joint._offset(new, pb, q, 'BEFORE')
            joint._offset(new, pb, q.inverted(), 'AFTER')
        c = new('LIMIT_' + group.upper())
        c.use_transform_limit = r[group + "_affect"] and not basis
        if group == "rotation":
            free = [i for i in range(3) if not on[i] or r["rotation_min"][i] != r["rotation_max"][i]]
            c.euler_order = ('XYZ', 'YXZ', 'ZXY')[free[0]] if len(free) == 1 else 'XYZ'
        for i, axis in enumerate("xyz"):
            if group == "rotation":
                setattr(c, "use_limit_" + axis, on[i])
            for bound in ("min", "max"):
                if group != "rotation":
                    setattr(c, "use_" + bound + "_" + axis, on[i])
                setattr(c, bound + "_" + axis, r[group + "_" + bound][i])
        if basis:
            joint._offset(new, pb, q.inverted(), 'BEFORE')
            joint._offset(new, pb, q, 'AFTER')


def lock_state(bones, channel, index):
    values = {getattr(pb, "lock_" + channel)[index] for pb in bones}
    return values.pop() if len(values) == 1 else None


class BF_OT_joint_lock(joint._Selected, Operator):
    bl_idname = "boneforge.joint_lock"
    bl_label = "Quick Locks"
    bl_description = "Change native pose locks on the selection. Mixed axes lock on the first click"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=[(k, label, label) for k, label in QUICK.items()] +
                         [('AXIS', "Axis", "Toggle one axis")], options=HIDDEN)
    channel: EnumProperty(items=[(k, v, v) for k, v in LOCK_LABELS.items()], options=HIDDEN)
    index: IntProperty(min=0, max=2, options=HIDDEN)

    def execute(self, context):
        bones = joint._selection(context)
        target = not lock_state(bones, self.channel, self.index)
        for pb in bones:
            s = pb.bc_joint
            if self.action == 'RESTORE':
                if s.lock_backup:
                    joint._restore(pb, json.loads(s.lock_backup))
                    s.lock_backup = ""
                continue
            if not s.lock_backup:
                s.lock_backup = json.dumps(joint._locks(pb))
            if self.action == 'AXIS':
                getattr(pb, "lock_" + self.channel)[self.index] = target
            else:
                pb.lock_scale = (self.action != 'UNLOCK',) * 3
                pb.lock_location = (self.action not in {'LOC', 'UNLOCK'},) * 3
                pb.lock_rotation = tuple(self.action not in {'ROT', 'UNLOCK', a} for a in joint.AXES)
                pb.lock_rotations_4d = False
                pb.lock_rotation_w = all(pb.lock_rotation)
        return {'FINISHED'}


class BF_MT_joint_locks(Menu):
    bl_label = "Quick Locks"

    def draw(self, context):
        for k, label in QUICK.items():
            row = self.layout.row()
            if k == "RESTORE":
                row.enabled = any(p.bc_joint.lock_backup for p in joint._selection(context))
            row.operator(BF_OT_joint_lock.bl_idname, text=T(label)).action = k


def draw_locks(layout, bones):
    header, body = layout.panel("bc_transform_locks", default_closed=True)
    header.label(text=T("Transform Locks"))
    if body is None:
        return
    body.menu("BF_MT_joint_locks", text=T("Quick Locks"))
    col = body.column(align=True)
    for channel in LOCK_LABELS:
        row = col.row(align=True)
        row.label(text=T(LOCK_LABELS[channel]))
        for i, a in enumerate(joint.AXES):
            state = lock_state(bones, channel, i)
            icon = 'REMOVE' if state is None else 'LOCKED' if state else 'UNLOCKED'
            op = row.operator(BF_OT_joint_lock.bl_idname, text=a, icon=icon, depress=bool(state))
            op.action, op.channel, op.index = 'AXIS', channel, i
    if len(bones) > 1:
        draw_wrapped(body, bpy.context, T("Dash means mixed locks."))


def draw_ranges(layout, s):
    axes = moving(read(s))
    for group, title in GROUPS.items():
        header, body = layout.panel("bc_range_" + group, default_closed=True)
        header.label(text=T(title))
        if body is None:
            continue
        if group == "rotation":
            body.prop(s, "armature_axes", text=T("Armature axes"))
        else:
            body.label(text=T("Local"))
        r = s.ranges
        row = body.row(align=True)
        row.label(text="")
        row.label(text=T("Min"))
        row.label(text=T("Max"))
        for i, axis in enumerate(joint.AXES):
            row = body.row(align=True)
            row.prop(r, group + "_on", index=i, text=axis)
            for suffix in ("_min", "_max"):
                row.prop(r, group + suffix, index=i, text="")
        if group == "rotation" and s.armature_axes:
            draw_wrapped(body, bpy.context, T("Limits affect the result only."))
        else:
            body.prop(r, group + "_affect", text=T("Affect Transform"))
        row = body.row(align=True)
        row.operator_context = 'INVOKE_DEFAULT'
        for i, axis in enumerate(joint.AXES):
            cell = row.row(align=True)
            cell.enabled = (group, i) in axes
            op = cell.operator("boneforge.joint_test", text=axis, icon='PLAY')
            op.group, op.index = group, i


CLASSES = (BF_PG_joint_ranges, BF_OT_joint_lock, BF_MT_joint_locks)
