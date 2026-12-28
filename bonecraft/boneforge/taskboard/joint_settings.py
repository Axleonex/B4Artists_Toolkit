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
    if "wrist_min" in d:
        r.update(rotation_on=[True] * 3, rotation_min=list(d["wrist_min"]),
                 rotation_max=list(d["wrist_max"]))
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


def same_ranges(a, b):
    if a["armature_axes"] != b["armature_axes"]:
        return False
    for key, value in a["ranges"].items():
        other = b["ranges"][key]
        if key.endswith(("_min", "_max")):
            if not all(math.isclose(x, y, abs_tol=1e-6) for x, y in zip(value, other)):
                return False
        elif value != other:
            return False
    return True


def moving(d):
    r = d["ranges"]
    return [(g, i) for g in GROUPS for i in range(3)
            if r[g + "_on"][i] and r[g + "_min"][i] < r[g + "_max"][i]]


def _root_ranges(pb, d):
    """Map a single armature hinge on an aligned root to its signed local axis."""
    r = d["ranges"]
    axes = [i for i in range(3) if r["rotation_min"][i] or r["rotation_max"][i]]
    if all(r["rotation_on"]) and len(axes) == 1:
        axis = axes[0]
        index, sign, offset = joint._basis(pb, dict(axis=joint.AXES[axis], armature_axes=True))
        if offset is None:
            lo, hi = [0.0] * 3, [0.0] * 3
            lo[index], hi[index] = sorted(sign * r[key][axis] for key in ("rotation_min", "rotation_max"))
            return dict(r, rotation_min=lo, rotation_max=hi)
    raise ValueError(pb.name + " · " + T("Use local axes for a root bone."))


def check_target(pb, d):
    r = d["ranges"]
    if pb.bone.use_connect and any(
            on and (r["location_min"][i] or r["location_max"][i])
            for i, on in enumerate(r["location_on"])):
        raise ValueError(pb.name + " · " + T("Location limits need a disconnected bone."))
    if d["armature_axes"] and any(r["rotation_on"]) and not pb.parent:
        _root_ranges(pb, d)


def build(new, pb, d):
    r = d["ranges"]
    for group in GROUPS:
        on = r[group + "_on"]
        if not any(on):
            continue
        # Conjugate the whole rotation into the rest frame for independent XYZ limits.
        if group == "rotation" and d["armature_axes"] and not pb.parent:
            r = _root_ranges(pb, d)
        basis = group == "rotation" and d["armature_axes"] and pb.parent is not None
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


def pending(bones):
    return any(pb.bc_joint.lock_draft for pb in bones)


def _effective(pb):
    """Overlay only staged axes so other Item-tab edits are preserved."""
    locks = joint._locks(pb)
    if pb.bc_joint.lock_draft:
        for key, value in json.loads(pb.bc_joint.lock_draft).items():
            if isinstance(value, list):
                for i, flag in enumerate(value):
                    if flag is not None:
                        locks[key][i] = flag
            else:
                locks[key] = value
    return locks


def _state(rows, channel, index):
    values = {locks["lock_" + channel][index] for locks in rows}
    return values.pop() if len(values) == 1 else None


def lock_state(bones, channel, index):
    return _state(map(_effective, bones), channel, index)


class BF_OT_joint_lock(joint._Selected, Operator):
    bl_idname = "boneforge.joint_lock"
    bl_label = "Edit Transform Locks"
    bl_description = "Change native locks only. With Live Locks off, use Apply Locks to commit edits"
    bl_options = {'UNDO'}

    action: EnumProperty(items=[(k, label, label) for k, label in QUICK.items()] +
                         [('AXIS', "Axis", "Toggle one axis")], options=HIDDEN)
    channel: EnumProperty(items=[(k, v, v) for k, v in LOCK_LABELS.items()], options=HIDDEN)
    index: IntProperty(min=0, max=2, options=HIDDEN)

    def execute(self, context):
        bones = joint._selection(context)
        # A transferred preset or staged edits must be resolved explicitly.
        live = context.window_manager.bc_live_locks and not pending(bones)
        target = not lock_state(bones, self.channel, self.index)
        for pb in bones:
            s = pb.bc_joint
            if self.action == 'RESTORE':
                if not s.lock_backup:
                    continue
                draft = json.loads(s.lock_backup)
            elif self.action == 'AXIS':
                draft = json.loads(s.lock_draft or "{}")
                key = "lock_" + self.channel
                axes = draft.setdefault(key, [None] * 3)
                axes[self.index] = None if getattr(pb, key)[self.index] == target else target
                if all(flag is None for flag in axes):
                    del draft[key]
            else:
                rot = [self.action not in {'ROT', 'UNLOCK', a} for a in joint.AXES]
                draft = dict(lock_scale=[self.action != 'UNLOCK'] * 3,
                             lock_location=[self.action not in {'LOC', 'UNLOCK'}] * 3,
                             lock_rotation=rot, lock_rotations_4d=False, lock_rotation_w=all(rot))
            s.lock_draft = json.dumps(draft) if draft else ""
        if live:
            commit_locks(bones)
        return {'FINISHED'}


class _Pending(joint._Selected):
    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if not pending(joint._selection(context)):
            cls.poll_message_set(T("Edit a lock first."))
            return False
        return True


def finish_edits(s, before, after):
    if not s.lock_backup and before != after:
        s.lock_backup = json.dumps(before)
    if s.lock_backup and json.loads(s.lock_backup) == after:
        s.lock_backup = ""
    s.lock_draft = ""


def commit_locks(bones):
    changes = [(pb, joint._locks(pb), _effective(pb)) for pb in bones if pb.bc_joint.lock_draft]
    for pb, before, after in changes:
        joint._restore(pb, after)
        finish_edits(pb.bc_joint, before, after)
    return len(changes)


class BF_OT_joint_apply_locks(_Pending, Operator):
    bl_idname = "boneforge.joint_apply_locks"
    bl_label = "Apply Locks"
    bl_description = "Apply pending locks on selected bones. Keep joint limits, parenting and poses unchanged"
    bl_options = {'UNDO'}

    def execute(self, context):
        count = commit_locks(joint._selection(context))
        self.report({'INFO'}, T("Locks applied") + " · " + str(count))
        return {'FINISHED'}


class BF_OT_joint_cancel_locks(_Pending, Operator):
    bl_idname = "boneforge.joint_cancel_locks"
    bl_label = "Cancel Lock Edits"
    bl_description = "Discard pending locks on selected bones and show their current Item tab values"
    bl_options = {'UNDO'}

    def execute(self, context):
        for pb in joint._selection(context):
            if pb.bc_joint.lock_draft:
                pb.bc_joint.lock_draft = ""
        return {'FINISHED'}


def draw_lock_actions(layout, dirty):
    row = layout.row(align=True)
    row.operator(BF_OT_joint_apply_locks.bl_idname, text=T("Apply Locks"), depress=dirty)
    row.operator(BF_OT_joint_cancel_locks.bl_idname, text=T("Cancel"))


class BF_MT_joint_locks(Menu):
    bl_label = "Quick Locks"

    def draw(self, context):
        for k, label in QUICK.items():
            row = self.layout.row()
            if k == "RESTORE":
                row.enabled = any(p.bc_joint.lock_backup for p in joint._selection(context))
            row.operator(BF_OT_joint_lock.bl_idname, text=T(label)).action = k


def draw_locks(layout, context, bones):
    header, body = layout.panel("bc_shared_transform_locks", default_closed=True)
    dirty = pending(bones)
    header.label(text=T("Pending Locks") if dirty else T("Transform Locks"),
                 icon='TIME' if dirty else 'NONE')
    if body is None:
        return
    wm = context.window_manager
    if not dirty:
        body.prop(wm, "bc_live_locks", text=T("Live Locks"))
    else:
        body.label(text=T("Pending changes"), icon='TIME')
    body.menu("BF_MT_joint_locks", text=T("Quick Locks"))
    rows = [_effective(pb) for pb in bones]
    col = body.column(align=True)
    for channel in LOCK_LABELS:
        row = col.row(align=True)
        row.label(text=T(LOCK_LABELS[channel]))
        for i, a in enumerate(joint.AXES):
            state = _state(rows, channel, i)
            icon = 'REMOVE' if state is None else 'LOCKED' if state else 'UNLOCKED'
            op = row.operator(BF_OT_joint_lock.bl_idname, text=a, icon=icon, depress=bool(state))
            op.action, op.channel, op.index = 'AXIS', channel, i
    if dirty or not wm.bc_live_locks:
        draw_lock_actions(body, dirty)
    if len(bones) > 1:
        draw_wrapped(body, bpy.context, T("Dash means mixed locks."))


def draw_ranges(layout, s):
    r = s.ranges
    for group, title in GROUPS.items():
        header, body = layout.panel("bc_limits_" + group, default_closed=group != "rotation")
        enabled = getattr(r, group + "_on")
        axes = "".join(a for a, on in zip(joint.AXES, enabled) if on)
        header.label(text=T(title) + (" · " + axes if axes else ""))
        if body is None:
            continue
        if group == "rotation":
            body.prop(s, "armature_axes", text=T("Armature axes"))
        else:
            body.label(text=T("Local"))
        row = body.row(align=True)
        row.label(text="")
        row.label(text=T("Min"))
        row.label(text=T("Max"))
        for i, axis in enumerate(joint.AXES):
            row = body.row(align=True)
            row.prop(r, group + "_on", index=i, text=axis)
            inputs = row.row(align=True)
            inputs.enabled = enabled[i]
            for suffix in ("_min", "_max"):
                inputs.prop(r, group + suffix, index=i, text="")
        if group == "rotation" and s.armature_axes:
            draw_wrapped(body, bpy.context, T("Limits affect the result only."))
        else:
            body.prop(r, group + "_affect", text=T("Affect Transform"))


CLASSES = (BF_PG_joint_ranges, BF_OT_joint_lock, BF_OT_joint_apply_locks,
           BF_OT_joint_cancel_locks, BF_MT_joint_locks)
