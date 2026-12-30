"""Single-bone setup tools for existing pose rigs, independent of Mechanisms.

Custom constraints and native transform locks have independent controls.
"""
import json
import math
import time
import uuid

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty
from bpy.types import Menu, Operator, Panel, PropertyGroup
from mathutils import Quaternion, Vector

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T

# Angles in degrees, travel in scene units. These are starting points.
MECH = ("Hinge", "Swivel", "Slider", "Fixed")
HUMAN = ("Elbow", "Knee", "Wrist", "Finger")
DEFAULTS = {
    "Hinge": ("Y", -90, 90), "Swivel": ("Z", -180, 180),
    "Slider": ("Y", 0, .25), "Fixed": ("X", 0, 0),
    "Elbow": ("X", 0, 145), "Knee": ("X", 0, 135),
    "Wrist": ("X", -65, 70), "Finger": ("X", 0, 90),
}
AXES = "XYZ"
LOCKS = ("lock_rotation", "lock_location", "lock_scale", "lock_rotations_4d", "lock_rotation_w")
FIELDS = ("family", "mechanical", "human", "axis", "armature_axes", "reverse",
          "low", "high", "start", "end", "other", "location", "scale")


class _Selected:
    @classmethod
    def poll(cls, context):
        if not _selection(context):
            cls.poll_message_set(T("Select a pose bone."))
            return False
        return True


class _Ready(_Selected):
    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if manual.pending(_selection(context)):
            cls.poll_message_set(T("Apply or cancel lock edits first."))
            return False
        return True


# The two feature modules use the shared selection poll defined above.
from . import joint_settings as manual
from . import joint_library as library


def kind_of(d):
    if d["family"] == "Custom":
        return "Custom"
    return d["mechanical" if d["family"] == "Mechanical Parts" else "human"]


def _kind(s):
    if s.family == "Custom":
        return "Custom"
    return s.mechanical if s.family == "Mechanical Parts" else s.human


def _defaults(s, context):
    kind = _kind(s)
    if kind == "Custom":
        saved = json.loads(s.saved or "{}")
        manual.load(s, manual.from_template(saved.get("settings")))
        return
    s.wrist_xyz = kind == "Wrist"
    if s.wrist_xyz:
        s.wrist_min, s.wrist_max = WRIST_MIN, WRIST_MAX
    s.axis, low, high = DEFAULTS[kind]
    s.armature_axes = kind in {"Hinge", "Swivel"}
    s.reverse = False
    if kind == "Slider":
        s.start, s.end = low, high
    else:
        s.low, s.high = map(math.radians, (low, high))
    s.other = kind != "Wrist"
    s.location = s.scale = True


def _items(names):
    # Keep the dynamic enum strings alive across redraws and language changes.
    cache = {}

    def choices(self, context):
        labels = tuple(T(n) for n in names)
        if labels not in cache:
            cache[labels] = [(n, label, label, i) for i, (n, label) in enumerate(zip(names, labels))]
        return cache[labels]
    return choices


SECTIONS = ("Preset Joints", "Custom Joints")
FAMILIES = ("Mechanical Parts", "Human Anatomy")
WRIST_MIN = tuple(map(math.radians, (-65, -30, -20)))
WRIST_MAX = tuple(map(math.radians, (70, 30, 35)))


def _section(s):
    return int(s.family == "Custom")


def _switch(s, index):
    """Preserve both editors on the bone. Navigation never writes pose channels."""
    if index == _section(s):
        return
    current = _draft(s)
    alt = json.loads(s.alternate or "{}")
    if alt and (alt["family"] == "Custom") == bool(index):
        _load(s, alt)
    elif index:
        s.family = "Custom"  # Seed from the actually applied joint, if any.
    else:
        s.family = FAMILIES[0]
    s.alternate = json.dumps(current)


def _category(s):
    return int(s.family == FAMILIES[1])


def _set_category(s, index):
    s.family = FAMILIES[index]


class BF_PG_joint(PropertyGroup):
    section: EnumProperty(items=_items(SECTIONS), get=_section, set=_switch,
                          description="Switch editors without applying changes")
    category: EnumProperty(items=_items(FAMILIES), get=_category, set=_set_category,
                           description="Choose mechanical or anatomical presets")
    alternate: StringProperty(options={'HIDDEN'}, description="Draft in the other joint editor")
    source: StringProperty(options={'HIDDEN'}, description="Starting preset for custom edits")
    wrist_xyz: BoolProperty(options={'HIDDEN'})  # Legacy wrists keep their original single range.
    wrist_min: bpy.props.FloatVectorProperty(size=3, unit='ROTATION', min=-math.pi, max=math.pi,
                                             default=WRIST_MIN, description="Minimum wrist angles")
    wrist_max: bpy.props.FloatVectorProperty(size=3, unit='ROTATION', min=-math.pi, max=math.pi,
                                             default=WRIST_MAX, description="Maximum wrist angles")
    ranges: PointerProperty(type=manual.BF_PG_joint_ranges)
    lock_draft: StringProperty(options={'HIDDEN'}, description="Pending lock edits for this pose bone")
    lock_backup: StringProperty(options={'HIDDEN'})
    family: EnumProperty(items=_items(("Mechanical Parts", "Human Anatomy", "Custom")), update=_defaults,
                         description="Choose the joint family")
    mechanical: EnumProperty(items=_items(MECH), update=_defaults, description="Choose a mechanical joint")
    human: EnumProperty(items=_items(HUMAN), update=_defaults, description="Choose a human joint")
    axis: EnumProperty(items=[(a, a, a) for a in AXES], default='Y', description="Axis of rotation or travel")
    armature_axes: BoolProperty(default=True, description="Use armature axes at rest, following the parent as it moves")
    reverse: BoolProperty(description="Reverse the direction of motion and the limits")
    low: FloatProperty(subtype='ANGLE', min=-math.pi, max=math.pi, default=-math.pi/2,
                       description="Minimum rotation from rest")
    high: FloatProperty(subtype='ANGLE', min=-math.pi, max=math.pi, default=math.pi/2,
                        description="Maximum rotation from rest")
    start: FloatProperty(subtype='DISTANCE', description="Minimum local travel from rest")
    end: FloatProperty(subtype='DISTANCE', default=.25, description="Maximum local travel from rest")
    other: BoolProperty(default=True, description="Keep the other rotation axes at rest")
    location: BoolProperty(default=True, description="Lock translation outside the allowed motion")
    scale: BoolProperty(default=True, description="Prevent manual scaling")
    saved: StringProperty(options={'HIDDEN'}, description="Applied settings and original locks")


def _draft(s):
    if s.family == "Custom":
        return manual.read(s)
    d = {k: getattr(s, k) for k in FIELDS}
    if _kind(s) == "Wrist" and s.wrist_xyz:
        d.update(wrist_min=list(s.wrist_min), wrist_max=list(s.wrist_max),
                 low=s.wrist_min[0], high=s.wrist_max[0])
    return d


def _load(s, values):
    if values["family"] == "Custom":
        s.family = "Custom"
        manual.load(s, values)
        return
    # Set the enums first, before restoring manually edited options.
    for k in FIELDS:
        setattr(s, k, values[k])
    if _kind(s) == "Wrist":
        s.wrist_xyz = "wrist_min" in values
        if s.wrist_xyz:
            s.wrist_min, s.wrist_max = values["wrist_min"], values["wrist_max"]


def _range(d):
    sliding = d["mechanical"] == "Slider" and d["family"] == "Mechanical Parts"
    lo, hi = (d["start"], d["end"]) if sliding else (d["low"], d["high"])
    return (-hi, -lo) if d["reverse"] else (lo, hi)


def _locks(pb):
    values = {}
    for key in LOCKS:
        value = getattr(pb, key)
        values[key] = value if isinstance(value, bool) else list(value)
    return values


def _restore(pb, locks):
    for key, value in locks.items():
        setattr(pb, key, value)


def _selection(context):
    if context.mode != 'POSE' or not context.active_object or not context.active_object.is_editable:
        return []
    obj = context.active_object
    active = context.active_pose_bone
    bones = [b for b in (context.selected_pose_bones or ()) if b.id_data == obj]
    return [active] + [b for b in bones if b != active] if active in bones else []


def _vector(pb, d):
    axis = Vector((0, 0, 0))
    axis[AXES.index(d["axis"])] = 1
    if d["armature_axes"]:
        axis = pb.bone.matrix_local.to_quaternion().inverted() @ axis
    return axis.normalized()


def _basis(pb, d):
    v = _vector(pb, d)
    i = max(range(3), key=lambda j: abs(v[j]))
    sign = 1 if v[i] >= 0 else -1
    unit = Vector((0, 0, 0))
    unit[i] = sign
    return i, sign, v.rotation_difference(unit) if (v - unit).length > 1e-5 else None


def _offset(new, pb, q, mode):
    # Constant rotation in local space. A parent target keeps this valid and
    # acyclic. Both mapping endpoints are equal, so no target motion is added.
    c = new('TRANSFORM')
    c.target, c.subtarget = pb.id_data, pb.parent.name
    c.map_to = 'ROTATION'
    c.mix_mode_rot = mode
    for axis, value in zip("xyz", q.to_euler()):
        setattr(c, "to_min_" + axis + "_rot", value)
        setattr(c, "to_max_" + axis + "_rot", value)


def _preset_locks(pb, d):
    """Use the same axis mapping for live presets and Customize Preset."""
    kind = kind_of(d)
    slide, fixed = kind == "Slider", kind == "Fixed"
    i, _, basis = _basis(pb, d) if not (slide or fixed) else (AXES.index(d["axis"]), 1, None)
    rot = [fixed or slide or (d["other"] and j != i and basis is None) for j in range(3)]
    return dict(lock_rotation=rot, lock_rotations_4d=False, lock_rotation_w=all(rot),
                lock_location=[fixed or (d["location"] and (not slide or i != j)) for j in range(3)],
                lock_scale=[fixed or d["scale"]] * 3)


def _build(pb, d, kind, made):
    token = uuid.uuid4().hex[:12]

    def new(ctype):
        c = pb.constraints.new(ctype)
        made.append(c)
        c.name = f"BC {kind} {len(made)} · {token}"
        c.owner_space = 'LOCAL'
        return c

    if kind == "Custom":
        manual.build(new, pb, d)
        return
    slide, fixed = kind == "Slider", kind == "Fixed"
    lo, hi = _range(d)
    i, sign, basis = _basis(pb, d) if not (slide or fixed) else (AXES.index(d["axis"]), 1, None)
    if sign < 0:
        lo, hi = -hi, -lo
    _restore(pb, _preset_locks(pb, d))
    if "wrist_min" in d:
        manual.build(new, pb, manual.from_template(d))
        return
    if basis:
        # Conjugate the local delta into the hinge frame, limit it, then
        # conjugate back. No edits to bone roll, rest pose, parenting or keys.
        _offset(new, pb, basis, 'BEFORE')
        _offset(new, pb, basis.inverted(), 'AFTER')
    c = new('LIMIT_ROTATION')
    c.use_transform_limit = not basis
    c.euler_order = ('XYZ', 'YXZ', 'ZXY')[i]
    for j, a in enumerate('xyz'):
        setattr(c, 'use_limit_' + a, fixed or slide or d["other"] or j == i)
        if j == i and not (fixed or slide):
            setattr(c, 'min_' + a, lo)
            setattr(c, 'max_' + a, hi)
    if basis:
        _offset(new, pb, basis.inverted(), 'BEFORE')
        _offset(new, pb, basis, 'AFTER')
    if slide or fixed:
        c = new('LIMIT_LOCATION')
        c.use_transform_limit = True
        for j, a in enumerate('xyz'):
            for bound, value in (('min_', lo), ('max_', hi)):
                setattr(c, 'use_' + bound + a, fixed or d["location"] or i == j)
                setattr(c, bound + a, value if slide and i == j else 0)
    if fixed:
        c = new('LIMIT_SCALE')
        c.use_transform_limit = True
        for a in 'xyz':
            for bound in ('min_', 'max_'):
                setattr(c, 'use_' + bound + a, True)
                setattr(c, bound + a, 1.0)


def _owned(pb, state):
    for name, ctype in state.get("owned", []):
        c = pb.constraints.get(name)
        if c and c.type == ctype:
            yield c


def _apply(bones, d, native=None, label="", *, include_locks=False):
    kind = kind_of(d)
    if kind == "Custom":
        manual.validate(d)
    elif "wrist_min" in d:
        manual.validate(manual.from_template(d))
        if any(lo >= hi for lo, hi in zip(d["wrist_min"], d["wrist_max"])):
            raise ValueError(T("Minimum must be below maximum."))
    elif kind != "Fixed":
        lo, hi = _range(d)
        if lo >= hi:
            raise ValueError(T("Minimum must be below maximum."))
    for pb in bones:
        previous = json.loads(pb.bc_joint.saved or "{}")
        if len(list(_owned(pb, previous))) != len(previous.get("owned", [])):
            raise ValueError(pb.name + " · " + T("Check renamed or missing constraints before updating."))
        if kind == "Custom":
            manual.check_target(pb, d)
            continue
        if kind == "Slider" and pb.bone.use_connect:
            raise ValueError(pb.name + " · " + T("Slider needs a disconnected bone."))
        if kind not in {"Fixed", "Slider"} and not pb.parent and _basis(pb, d)[2]:
            raise ValueError(pb.name + " · " + T("Use local axes for an angled root."))
    # Stage all replacements before retiring any old constraints.
    pending = []
    try:
        for pb in bones:
            s = pb.bc_joint
            prev = json.loads(s.saved or "{}")
            locks, made = _locks(pb), []
            pending.append((pb, list(_owned(pb, prev)), locks, made, s.saved, _draft(s)))
            _build(pb, d, kind, made)
            if include_locks:
                _restore(pb, manual._effective(pb))
            elif native is not None:
                _restore(pb, native)
            _load(s, d)
            original = prev.get("locks") or (json.loads(s.lock_backup) if s.lock_backup else locks)
            s.saved = json.dumps(dict(kind=kind, label=label, settings=_draft(s), locks=original,
                                      owned=[(c.name, c.type) for c in made]))
    except Exception:
        for pb, old, locks, made, saved, draft in pending:
            for c in made:
                pb.constraints.remove(c)
            _restore(pb, locks)
            _load(pb.bc_joint, draft)
            pb.bc_joint.saved = saved
        raise
    for pb, old, locks, *_ in pending:
        s = pb.bc_joint
        if include_locks and s.lock_draft:
            manual.finish_edits(s, locks, _locks(pb))
        s.alternate = ""
        s.source = ""
        for c in old:
            pb.constraints.remove(c)


def _remove(pb):
    s = pb.bc_joint
    prev = json.loads(s.saved)
    for c in list(_owned(pb, prev)):
        pb.constraints.remove(c)
    _restore(pb, prev["locks"])
    s.saved = ""
    s.alternate = s.source = ""
    if s.family == "Custom":
        manual.load(s, manual.from_template())
    s.lock_backup = ""


class BF_OT_joint_customize(_Ready, Operator):
    bl_idname = "boneforge.joint_customize"
    bl_label = "Customize Preset"
    bl_description = "Replace the custom draft with this preset's locks and ranges. The pose stays unchanged"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return super().poll(context) and not _section(context.active_pose_bone.bc_joint)

    def execute(self, context):
        bones = _selection(context)
        d = _draft(bones[0].bc_joint)
        custom = manual.from_template(d)
        for pb in bones:
            s = pb.bc_joint
            locks = _preset_locks(pb, d)
            s.alternate = json.dumps(d)
            _load(s, custom)
            s.source = kind_of(d)
            s.lock_draft = json.dumps(locks) if locks != _locks(pb) else ""
        return {'FINISHED'}


class BF_OT_joint_apply_all(_Selected, Operator):
    bl_idname = "boneforge.joint_apply_all"
    # Legacy scripting entry point. The panel uses independent constraint and lock actions.
    bl_label = "Apply All Settings"
    bl_description = "Apply the active custom ranges and each selected bone's pending locks in one undo step"
    bl_options = {'UNDO', 'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return super().poll(context) and bool(_section(context.active_pose_bone.bc_joint))

    def execute(self, context):
        bones = _selection(context)
        try:
            _apply(bones, manual.read(bones[0].bc_joint), include_locks=True)
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, T("Applied to {n} bones").format(n=len(bones)))
        return {'FINISHED'}


class BF_OT_joint_restore(_Selected, Operator):
    bl_idname = "boneforge.joint_restore"
    bl_label = "Restore Draft"
    bl_description = "Discard unapplied edits and reload the last applied joint in this editor"
    bl_options = {'UNDO'}

    def execute(self, context):
        for pb in _selection(context):
            s = pb.bc_joint
            applied = json.loads(s.saved or "{}").get("settings")
            if _section(s):
                manual.load(s, manual.from_template(applied))
                s.lock_draft = s.source = ""
            elif applied and applied["family"] != "Custom":
                _load(s, applied)
            else:
                _defaults(s, context)
        return {'FINISHED'}


class BF_OT_joint_apply(_Selected, Operator):
    bl_idname = "boneforge.joint_apply"
    bl_label = "Apply Joint"
    bl_description = "Apply the selected preset or custom constraints to selected bones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        s = context.active_pose_bone.bc_joint
        if _section(s):
            if not any(any(getattr(s.ranges, g + "_on")) for g in manual.GROUPS):
                cls.poll_message_set(T("Enable a limit axis first."))
                return False
        elif manual.pending(_selection(context)):
            cls.poll_message_set(T("Apply or cancel lock edits first."))
            return False
        return True

    @classmethod
    def description(cls, context, properties):
        pb = context.active_pose_bone
        if pb and _section(pb.bc_joint):
            return T("Update BoneCraft constraints only. Keep native locks unchanged.")
        return T("Apply preset locks and constraints together.")

    def execute(self, context):
        bones = _selection(context)
        try:
            _apply(bones, _draft(bones[0].bc_joint))
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, T("Applied") + " · " + bones[0].name if len(bones) == 1 else
                    T("Applied to {n} bones").format(n=len(bones)))
        return {'FINISHED'}


class BF_OT_joint_remove(_Ready, Operator):
    bl_idname = "boneforge.joint_remove"
    bl_label = "Remove Joint"
    bl_description = "Remove BoneCraft joint limits from selected bones and restore their previous locks"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if not any(pb.bc_joint.saved for pb in _selection(context)):
            cls.poll_message_set(T("Apply a joint first."))
            return False
        return True

    def execute(self, context):
        for pb in _selection(context):
            if pb.bc_joint.saved:
                _remove(pb)
        return {'FINISHED'}


class BF_OT_joint_clear_constraints(_Selected, Operator):
    bl_idname = "boneforge.joint_clear_constraints"
    bl_label = "Remove Constraints"
    bl_description = "Remove only BoneCraft joint constraints. Keep native locks and other constraints"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        return any(json.loads(pb.bc_joint.saved or "{}").get("owned")
                   for pb in _selection(context))

    def execute(self, context):
        pending = []
        for pb in _selection(context):
            state = json.loads(pb.bc_joint.saved or "{}")
            if not state.get("owned"):
                continue
            constraints = list(_owned(pb, state))
            if len(constraints) != len(state["owned"]):
                self.report({'ERROR'}, pb.name + " · " + T("Check renamed or missing constraints before updating."))
                return {'CANCELLED'}
            pending.append((pb, state, constraints))
        for pb, state, constraints in pending:
            s = pb.bc_joint
            for c in constraints:
                pb.constraints.remove(c)
            if not s.lock_backup and state["locks"] != _locks(pb):
                s.lock_backup = json.dumps(state["locks"])
            s.saved = s.source = s.alternate = ""
            if _section(s):
                manual.load(s, manual.from_template())
        return {'FINISHED'}


class BF_OT_joint_copy(_Ready, Operator):
    bl_idname = "boneforge.joint_copy"
    bl_label = "Copy Joint"
    bl_description = "Copy the active bone's joint settings, including pending edits"

    def execute(self, context):
        pb = context.active_pose_bone
        s = pb.bc_joint
        settings = _draft(s)
        locks = _locks(pb)
        if s.family != "Custom" and json.loads(s.saved or "{}").get("settings") != settings:
            if not s.saved and s.lock_backup:
                settings = manual.from_template()
            else:
                # An unapplied template calculates its own locks on the target.
                locks = None
        context.window_manager.bc_joint_copy = json.dumps(dict(settings=settings, locks=locks))
        return {'FINISHED'}


class BF_OT_joint_paste(_Ready, Operator):
    bl_idname = "boneforge.joint_paste"
    bl_label = "Paste Joint"
    bl_description = "Apply copied joint settings to all selected bones on this armature"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if not context.window_manager.bc_joint_copy:
            cls.poll_message_set(T("Copy a joint first."))
            return False
        return True

    def execute(self, context):
        try:
            clip = json.loads(context.window_manager.bc_joint_copy)
            _apply(_selection(context), clip.get("settings", clip), clip.get("locks"))
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_OT_joint_test(_Ready, Operator):
    bl_idname = "boneforge.joint_test"
    bl_label = "Test Joint"
    bl_options = {'INTERNAL'}
    bl_description = "Preview the active joint without keyframes. Esc restores the starting pose"
    group: EnumProperty(items=[('auto', "Auto", "First moving axis")] +
                        [(k, k, k) for k in manual.GROUPS], options=manual.HIDDEN)
    index: bpy.props.IntProperty(min=0, max=2, options=manual.HIDDEN)
    _timer = None

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        s = context.active_pose_bone.bc_joint
        state = json.loads(s.saved or "{}")
        if not state or state["settings"] != _draft(s):
            cls.poll_message_set(T("Apply changes before testing."))
            return False
        if state["kind"] == "Custom" and not manual.moving(state["settings"]):
            cls.poll_message_set(T("No moving axis"))
            return False
        if state["kind"] == "Fixed":
            cls.poll_message_set(T("Fixed joints have no travel."))
            return False
        if context.screen and context.screen.is_animation_playing:
            cls.poll_message_set(T("Stop playback first."))
            return False
        return True

    def invoke(self, context, event):
        self._bone = context.active_pose_bone
        self._state = json.loads(self._bone.bc_joint.saved)
        channel = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
            self._bone.rotation_mode, "rotation_euler")
        if self._state["kind"] == "Custom":
            axes = manual.moving(self._state["settings"])
            selected = (self.group, self.index) if self.group != "auto" else axes[0]
            if selected not in axes:
                return {'CANCELLED'}
            self._state["preview"] = selected
            if selected[0] != "rotation":
                channel = selected[0]
        elif self._state["kind"] == "Slider":
            channel = "location"
        self._before = {channel: tuple(getattr(self._bone, channel))}
        self._time = time.monotonic()
        wm = context.window_manager
        self._timer = wm.event_timer_add(.033, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        try:
            for k, v in self._before.items():
                setattr(self._bone, k, v)
        except ReferenceError:
            pass

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or context.mode != 'POSE':
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'TIMER':
            t = (time.monotonic() - self._time) / 2.4
            if t >= 1:
                self.cancel(context)
                return {'FINISHED'}
            try:
                _sample(self._bone, self._state, t)
            except Exception:
                self.cancel(context)
                raise
        return {'RUNNING_MODAL'}


def _sample(pb, state, t):
    d = state["settings"]
    if state["kind"] == "Custom":
        group, i = state["preview"] if "preview" in state else manual.moving(d)[0]
        r = d["ranges"]
        lo, hi = r[group + "_min"][i], r[group + "_max"][i]
        d = dict(axis=AXES[i], armature_axes=d["armature_axes"])
    else:
        group = "location" if state["kind"] == "Slider" else "rotation"
        lo, hi = _range(d)
        i = AXES.index(d["axis"])
    rest = 1 if group == "scale" else 0
    stops = [rest, lo, hi, rest]
    step = min(int(t * 3), 2)
    u = (1 - math.cos(math.pi * (3 * t - step))) / 2
    value = stops[step] * (1 - u) + stops[step + 1] * u
    if group != "rotation":
        getattr(pb, group)[i] = value
        return
    q = Quaternion(_vector(pb, d), value)
    if pb.rotation_mode == 'QUATERNION':
        pb.rotation_quaternion = q
    elif pb.rotation_mode == 'AXIS_ANGLE':
        pb.rotation_axis_angle = (q.angle, *q.axis)
    else:
        pb.rotation_euler = q.to_euler(pb.rotation_mode)


ACTIONS = (
    (BF_OT_joint_apply, "Apply"), (BF_OT_joint_test, "Test"), (BF_OT_joint_remove, "Remove"),
    (BF_OT_joint_copy, "Copy"), (BF_OT_joint_paste, "Paste"),
)


def _apply_label(s):
    return T("Apply Constraints" if s and s.family == "Custom" else "Apply Preset")


def _has_presets(bones):
    kinds = {json.loads(pb.bc_joint.saved)["kind"] for pb in bones if pb.bc_joint.saved}
    return bool(kinds) and "Custom" not in kinds


class BF_MT_joint_presets(Menu):
    bl_label = "Add Joint Constraints"
    bl_idname = "BF_MT_joint_presets"

    def draw(self, context):
        bones = _selection(context)
        s = bones[0].bc_joint if bones else None
        self.layout.operator_context = 'INVOKE_DEFAULT'
        self.layout.operator("boneforge.joint_apply", text=_apply_label(s))
        if s and not _section(s):
            self.layout.operator("boneforge.joint_customize", text=T("Customize Preset"))
            if _has_presets(bones):
                self.layout.operator("boneforge.joint_remove", text=T("Remove Preset"))
        else:
            self.layout.operator("boneforge.joint_clear_constraints", text=T("Remove Constraints"))
        self.layout.operator("boneforge.joint_copy", text=T("Copy"))
        self.layout.operator("boneforge.joint_paste", text=T("Paste"))
        self.layout.operator("boneforge.joint_restore", text=T("Restore Draft"))
        self.layout.menu("BF_MT_joint_locks", text=T("Quick Locks"))
        if manual.pending(bones) or not context.window_manager.bc_live_locks:
            self.layout.operator("boneforge.joint_apply_locks", text=T("Apply Locks"))
            self.layout.operator("boneforge.joint_cancel_locks", text=T("Cancel Lock Edits"))
        self.layout.menu("BF_MT_joint_library", text=T("My Presets"))


def _pose_menu(self, context):
    self.layout.menu(BF_MT_joint_presets.bl_idname, text=T("Add Joint Constraints"))


class BF_PT_sb_joints(Panel):
    bl_idname = "BF_PT_sb_joints"
    bl_label = " "
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'BoneCraft'
    bl_parent_id = "BF_PT_sb_setup"
    bl_order = -1
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text=T("Add Joint Constraints"))

    def draw(self, context):
        layout = self.layout
        bones = _selection(context)
        if not bones:
            draw_wrapped(layout, context, T("Select a pose bone."), icon='INFO')
            layout.operator(BF_OT_joint_apply.bl_idname, text=_apply_label(None))
            return
        pb = bones[0]
        s = pb.bc_joint
        name = pb.name if len(bones) == 1 else f"{pb.name} (+{len(bones)-1})"
        draw_wrapped(layout, context, name, icon='BONE_DATA')
        state = json.loads(s.saved or "{}")
        _draw_status(layout, context, pb, bones, state)
        layout.row(align=True).prop(s, "section", expand=True)
        if _section(s):
            manual.draw_ranges(layout, s)
            layout.operator("boneforge.joint_apply", text=T("Apply Constraints"))
            if any(json.loads(b.bc_joint.saved or "{}").get("owned") for b in bones):
                layout.operator("boneforge.joint_clear_constraints", text=T("Remove Constraints"))
        else:
            layout.prop(s, "category", text="")
            layout.prop(s, "mechanical" if s.family == "Mechanical Parts" else "human", text="")
            kind = _kind(s)
            if kind != "Fixed":
                _draw_options(layout, s, kind)
            layout.operator("boneforge.joint_apply", text=T("Apply Preset"))
            layout.operator("boneforge.joint_customize", text=T("Customize Preset"))
        row = layout.row(align=True)
        row.operator("boneforge.joint_restore", text=T("Restore Draft"))
        if _section(s):
            save = row.row(align=True)
            save.operator_context = 'INVOKE_DEFAULT'
            save.operator("boneforge.joint_save", text=T("Save as Preset"))
        elif _has_presets(bones):
            row.operator("boneforge.joint_remove", text=T("Remove Preset"))
        row = layout.row(align=True)
        row.operator(BF_OT_joint_copy.bl_idname, text=T("Copy"))
        row.operator(BF_OT_joint_paste.bl_idname, text=T("Paste"))
        layout.menu("BF_MT_joint_library", text=T("My Presets"))
        layout.separator()
        manual.draw_locks(layout, context, bones)


def _status(pb, bones, state):
    """Always identify the live joint separately from a pending draft."""
    s = pb.bc_joint
    applied = state.get("settings")
    if applied:
        live = state.get("label") or T(state["kind"])
        if state["kind"] != "Custom" and _locks(pb) != _preset_locks(pb, applied):
            live += " + " + T("Custom Locks")
    elif s.lock_backup or any(any(getattr(pb, "lock_" + k)) for k in manual.LOCK_LABELS):
        live = T("Transform Locks")
    else:
        live = ""
    draft = _draft(s)
    if _section(s):
        base = manual.from_template(applied)
        changed = bool(s.source) or not manual.same_ranges(base, draft)
        editing = T(s.source or "Custom")
    else:
        editing = T(_kind(s))
        changed = draft != applied if applied else not _is_default(draft)
    return live, editing if changed else ""


def _is_default(d):
    kind = kind_of(d)
    if kind == "Fixed":
        return True
    if "wrist_min" in d:
        return all(math.isclose(a, b, abs_tol=1e-6) for a, b in
                   zip(d["wrist_min"] + d["wrist_max"], WRIST_MIN + WRIST_MAX))
    axis, lo, hi = DEFAULTS[kind]
    if kind != "Slider":
        lo, hi = math.radians(lo), math.radians(hi)
    a, b = _range(d)
    return (d["axis"] == axis and not d["reverse"] and
            d["armature_axes"] == (kind in {"Hinge", "Swivel"}) and
            math.isclose(a, lo, abs_tol=1e-6) and math.isclose(b, hi, abs_tol=1e-6))


def _draw_status(layout, context, pb, bones, state):
    live, editing = _status(pb, bones, state)
    if live:
        draw_wrapped(layout, context, live + " · " + T("Applied"), icon='CHECKMARK')
    else:
        layout.label(text=T("Unconfigured"), icon='INFO')
    if editing:
        draw_wrapped(layout, context, editing + " · " + T("Modified"), icon='TIME')


def _draw_options(layout, s, kind):
    body = layout.column(align=True)
    if kind == "Wrist" and s.wrist_xyz:
        row = body.row(align=True)
        for title in ("", "Min", "Max"):
            row.label(text=T(title) if title else "")
        for i, axis in enumerate(AXES):
            row = body.row(align=True)
            row.label(text=axis)
            row.prop(s, "wrist_min", index=i, text="")
            row.prop(s, "wrist_max", index=i, text="")
        return
    if kind != 'Slider':
        body.prop(s, "armature_axes", text=T("Armature axes"))
    body.row(align=True).prop(s, "axis", expand=True)
    body.prop(s, "start" if kind == "Slider" else "low", text=T("Min"))
    body.prop(s, "end" if kind == "Slider" else "high", text=T("Max"))
    body.prop(s, "reverse", text=T("Reverse"))


CLASSES = (*manual.CLASSES, *library.CLASSES, BF_PG_joint, BF_OT_joint_customize,
           BF_OT_joint_apply_all, BF_OT_joint_clear_constraints, BF_OT_joint_restore, *(op for op, _ in ACTIONS),
           BF_MT_joint_presets, BF_PT_sb_joints)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.PoseBone.bc_joint = PointerProperty(type=BF_PG_joint)
    bpy.types.WindowManager.bc_live_locks = BoolProperty(
        name="Live Locks", default=True, options={'SKIP_SAVE'},
        description="Apply padlock clicks and Quick Locks immediately, without adding constraints")
    bpy.types.WindowManager.bc_joint_copy = StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    bpy.types.VIEW3D_MT_pose.append(_pose_menu)


def unregister():
    bpy.types.VIEW3D_MT_pose.remove(_pose_menu)
    del bpy.types.WindowManager.bc_live_locks
    del bpy.types.WindowManager.bc_joint_copy
    del bpy.types.PoseBone.bc_joint
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
