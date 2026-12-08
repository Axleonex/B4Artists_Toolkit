"""An editable Mechanisms shot recipe for a native two- or three-bone IK wing."""
import json
import math
from dataclasses import dataclass

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty, StringProperty

from boneforge.core import rig_ops
from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from boneforge.mechanisms.recipes.wing_contact import pin_keys, segment_hits_box


_ACTION_TAG = "wing-contact"
_CONSTRAINT = "BC Wing Contact"
_WEIGHT = '["pin_weight"]'


@dataclass
class Conflict:
    frame: float
    bone: str
    message: str


def active_rig(context):
    obj = context.active_object
    if obj is not None and obj.type == 'ARMATURE' and hasattr(obj, "bonecraft_wing_contact"):
        return obj
    return None


def _frame(scene, value):
    whole = math.floor(value)
    scene.frame_set(whole, subframe=value - whole)


def _ancestors(obj):
    current = obj.parent
    while current is not None:
        yield current
        current = current.parent


def _chain(tip, target):
    ik = next((con for con in tip.constraints if con.type == 'IK'
               and con.target == target and not con.subtarget and not con.mute
               and con.use_tail and con.chain_count in (2, 3)), None)
    if ik is None:
        raise ValueError(T("The Wing Tip needs a native 2- or 3-bone IK constraint using the IK Control."))
    bones = [tip]
    for _ in range(ik.chain_count - 1):
        parent = bones[-1].parent
        if parent is None:
            raise ValueError(T("The IK chain has fewer bones than its Chain Length."))
        bones.append(parent)
    return bones


def _matrix_values(matrix):
    return [round(component, 6) for row in matrix for component in row]


def _signature(scene, rig, chain, target):
    result = {
        target.name_full: [target.parent.name_full if target.parent else "",
                           target.parent_type, target.parent_bone, target.rotation_mode,
                           _matrix_values(target.matrix_parent_inverse),
                           scene.unit_settings.system, round(scene.unit_settings.scale_length, 6)],
    }
    for pose in chain:
        bone = pose.bone
        rest = bone.parent.matrix_local.inverted() @ bone.matrix_local if bone.parent else bone.matrix_local
        result[pose.path_from_id()] = [bone.parent.name if bone.parent else "",
                                       _matrix_values(rest), pose.rotation_mode,
                                       pose.get("bc_mech_id", ""), pose.get("bc_mech_role", "")]
    return result


def _validate_setup(context, rig, settings):
    target, anchor, clearance = settings.ik_control, settings.prop_anchor, settings.clearance
    tip = rig.pose.bones.get(settings.tip_bone)
    if tip is None or target is None or anchor is None:
        raise ValueError(T("Choose a Wing Tip bone, IK Control and Prop Anchor."))
    if target.library or target.type != 'EMPTY' or target == anchor:
        raise ValueError(T("Use an editable Empty as IK Control and a separate Prop Anchor."))
    if any(context.view_layer.objects.get(obj.name) != obj for obj in (target, anchor)):
        raise ValueError(T("The IK Control and Prop Anchor must be in the current view layer."))
    if rig in (target, anchor) or rig in _ancestors(target) or rig in _ancestors(anchor) or target in _ancestors(anchor):
        raise ValueError(T("Parent the Prop Anchor and IK Control outside the wing rig and keep them independent."))
    scene = context.scene
    if not scene.frame_start < settings.attach_frame < settings.release_frame <= scene.frame_end:
        raise ValueError(T("Set contact after the shot start and release by the shot end."))
    if clearance is not None and not (clearance.type == 'MESH' or
                                      clearance.type == 'EMPTY' and clearance.empty_display_type == 'CUBE'):
        raise ValueError(T("Use a mesh or a Cube Empty for Clearance."))
    return _chain(tip, target)


def _new_helper(context, rig, settings):
    helper = bpy.data.objects.new(f"{rig.name} Wing Contact", None)
    helper["bc_wing_owner"] = rig
    helper["pin_weight"] = 0.0
    helper.hide_render = True
    context.scene.collection.objects.link(helper)
    try:
        animation = helper.animation_data_create()
        action, slot = rig_ops.ensure_action(f"{rig.name} Wing Pin", _ACTION_TAG, "pin",
                                             _WEIGHT, 0, pin_keys(settings.attach_frame, settings.release_frame))
        animation.action = action
        animation.action_slot = slot
        bag = action.layers[0].strips[0].channelbag(slot)
        positions = []
        for tick in range(2 * settings.attach_frame, 2 * settings.release_frame + 1):
            value = tick / 2
            _frame(context.scene, value)
            depsgraph = context.evaluated_depsgraph_get()
            anchor = settings.prop_anchor.evaluated_get(depsgraph)
            positions.append((value, anchor.matrix_world.translation.copy()))
        for axis in range(3):
            curve = bag.fcurves.new("location", index=axis)
            for value, position in positions:
                key = curve.keyframe_points.insert(value, position[axis], options={'FAST'})
                key.interpolation = 'LINEAR'
            curve.update()
        helper.hide_set(True)
    except Exception:
        _drop_helper(helper)
        raise
    return helper


def _drop_helper(helper):
    action = helper.animation_data.action if helper.animation_data else None
    bpy.data.objects.remove(helper, do_unlink=True)
    rig_ops.release_action(action)


def _make_constraint(constraint, helper):
    constraint.name = _CONSTRAINT
    constraint.target = helper
    curve = constraint.driver_add("influence")
    driver = curve.driver
    driver.type = 'AVERAGE'
    var = driver.variables.new()
    var.name = "pin"
    var.type = 'SINGLE_PROP'
    var.targets[0].id = helper
    var.targets[0].data_path = _WEIGHT


def _remove_constraint(target, constraint):
    constraint.driver_remove("influence")
    target.constraints.remove(constraint)


def _accepted(settings, rig, target):
    helper = settings.accepted_helper
    if not settings.accepted_constraint:
        return None
    if helper is None or helper.get("bc_wing_owner") != rig or settings.accepted_target != target:
        raise ValueError(T("The accepted contact belongs to a different rig or control. Restore those bindings before replanning."))
    con = target.constraints.get(settings.accepted_constraint)
    if con is None or con.type != 'COPY_LOCATION' or con.target != helper:
        raise ValueError(T("Restore the accepted Wing Contact constraint before replanning."))
    path = con.path_from_id("influence")
    curves = target.animation_data.drivers if target.animation_data else ()
    owned = any(curve.data_path == path and any(var.targets[0].id == helper for var in curve.driver.variables)
                for curve in curves)
    if not owned:
        raise ValueError(T("Restore the accepted contact influence driver before replanning."))
    return con


def _clearance_box(obj):
    if obj.type == 'EMPTY':
        size = obj.empty_display_size
        minimum, maximum = (-size,) * 3, (size,) * 3
    else:
        minimum = tuple(min(v[axis] for v in obj.bound_box) for axis in range(3))
        maximum = tuple(max(v[axis] for v in obj.bound_box) for axis in range(3))
    return obj.matrix_world.inverted_safe(), minimum, maximum


def _sample(context, rig, settings, names):
    scene = context.scene
    before, previous = None, None
    attach, release = settings.attach_frame, settings.release_frame
    for tick in range(2 * scene.frame_start, 2 * scene.frame_end + 1):
        value = tick / 2
        _frame(scene, value)
        depsgraph = context.evaluated_depsgraph_get()
        evaluated = rig.evaluated_get(depsgraph)
        bones = [evaluated.pose.bones[name] for name in names]
        tip = evaluated.matrix_world @ bones[0].tail
        span = sum((evaluated.matrix_world @ bone.tail - evaluated.matrix_world @ bone.head).length
                   for bone in bones)
        precision = span * 0.0025
        pinned = settings.prop_anchor.evaluated_get(depsgraph).matrix_world.translation
        if attach <= value < release:
            error = (tip - pinned).length
            if error > precision:
                return Conflict(value, names[0], T("Pin error {error:.4f} (limit {limit:.4f}). "
                                                    "Target {expected}, tip {tip}.").format(
                    error=error, limit=precision,
                    expected=tuple(round(x, 3) for x in pinned),
                    tip=tuple(round(x, 3) for x in tip)))
        if value in (attach, release) and before is not None:
            predicted = previous + (previous - before)
            error = (tip - predicted).length
            if error > precision:
                return Conflict(value, names[0], T("Contact transition jumps {error:.4f} (limit {limit:.4f}). "
                                                    "Match the keyed wing pose at this frame.").format(
                    error=error, limit=precision))
        if settings.clearance:
            box = settings.clearance.evaluated_get(depsgraph)
            transform, minimum, maximum = _clearance_box(box)
            for bone in bones:
                start = transform @ (evaluated.matrix_world @ bone.head)
                end = transform @ (evaluated.matrix_world @ bone.tail)
                if segment_hits_box(start, end, minimum, maximum):
                    return Conflict(value, bone.name, T("Wing segment intersects the clearance box {name}.")
                                    .format(name=box.name))
        before, previous = previous, tip
    return None


def replan(context, rig):
    """Evaluate one replacement in place, rolling back all staged data on failure."""
    settings = rig.bonecraft_wing_contact
    scene = context.scene
    target = settings.ik_control
    try:
        chain = _validate_setup(context, rig, settings)
        old = _accepted(settings, rig, target)
        signature = _signature(scene, rig, chain, target)
        if old is not None:
            saved = json.loads(settings.control_signature)
            for name, basis in signature.items():
                if saved.get(name) != basis:
                    bone = next((pose.name for pose in chain if pose.path_from_id() == name), chain[0].name)
                    return Conflict(settings.attach_frame, bone,
                                    T("Keyed control basis changed for {name}. Restore or migrate the control before Replan.")
                                    .format(name=bone if name != target.name_full else target.name))
            if saved.keys() != signature.keys():
                raise ValueError(T("The keyed control set changed. Restore or migrate the controls before Replan."))
    except ValueError as exc:
        return Conflict(scene.frame_current + scene.frame_subframe, settings.tip_bone, str(exc))

    original_frame = scene.frame_current + scene.frame_subframe
    candidate = helper = None
    old_helper = settings.accepted_helper
    old_mute = old.mute if old is not None else None
    had_animation = target.animation_data is not None
    accepted = False
    try:
        helper = _new_helper(context, rig, settings)
        candidate = target.constraints.new('COPY_LOCATION')
        _make_constraint(candidate, helper)
        if old is not None:
            old.mute = True
        issue = _sample(context, rig, settings, [bone.name for bone in chain])
        if issue is not None:
            return issue

        settings.control_signature = json.dumps(signature, sort_keys=True)
        settings.accepted_helper = helper
        settings.accepted_target = target
        settings.accepted_constraint = candidate.name
        accepted = True
        if old is not None:
            _remove_constraint(target, old)
            _drop_helper(old_helper)
        return None
    finally:
        if not accepted:
            if candidate is not None:
                _remove_constraint(target, candidate)
            if helper is not None:
                _drop_helper(helper)
            if old is not None:
                old.mute = old_mute
            if not had_animation and target.animation_data is not None:
                target.animation_data_clear()
        _frame(scene, original_frame)


class BC_PG_wing_contact(bpy.types.PropertyGroup):
    tip_bone: StringProperty(name="Wing Tip", description="IK bone whose tail pins to the moving prop")
    ik_control: PointerProperty(name="IK Control", type=bpy.types.Object,
                                description="Editable Empty used as the wing's native IK target")
    prop_anchor: PointerProperty(name="Prop Anchor", type=bpy.types.Object,
                                 description="Object at the contact point, usually an Empty parented to the prop")
    clearance: PointerProperty(name="Clearance", type=bpy.types.Object,
                               description="Optional Cube Empty or mesh bounds that the wing bones must avoid")
    attach_frame: IntProperty(name="Attach Frame", default=12, description="First frame pinned to the prop")
    release_frame: IntProperty(name="First Free Frame", default=30,
                               description="First frame controlled only by the artist's keys")
    accepted_helper: PointerProperty(type=bpy.types.Object, options={'HIDDEN'})
    accepted_target: PointerProperty(type=bpy.types.Object, options={'HIDDEN'})
    accepted_constraint: StringProperty(options={'HIDDEN'})
    control_signature: StringProperty(options={'HIDDEN'})
    issue_message: StringProperty(options={'HIDDEN'})
    issue_frame: FloatProperty(options={'HIDDEN'})
    issue_bone: StringProperty(options={'HIDDEN'})


class BC_OT_wing_replan(bpy.types.Operator):
    bl_idname = "boneforge.wing_replan"
    bl_label = "Replan Wing Contact"
    bl_description = "Validate the native wing pin and keep the last accepted motion if it cannot rebuild"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        rig = active_rig(context)
        if rig is None or rig.mode == 'EDIT' or not rig.is_editable:
            cls.poll_message_set(T("Select an editable wing armature in Object or Pose Mode."))
            return False
        settings = rig.bonecraft_wing_contact
        if settings.ik_control is None or settings.prop_anchor is None or not settings.tip_bone:
            cls.poll_message_set(T("Choose a Wing Tip bone, IK Control and Prop Anchor."))
            return False
        return True

    def execute(self, context):
        rig = active_rig(context)
        settings = rig.bonecraft_wing_contact
        issue = replan(context, rig)
        settings.issue_message = issue.message if issue else ""
        settings.issue_frame = issue.frame if issue else 0.0
        settings.issue_bone = issue.bone if issue else ""
        if issue:
            self.report({'WARNING'}, issue.message)
        else:
            self.report({'INFO'}, T("Wing contact accepted."))
        return {'FINISHED'}


class BC_OT_wing_go_to_conflict(bpy.types.Operator):
    bl_idname = "boneforge.wing_go_to_conflict"
    bl_label = "Go to First Conflict"
    bl_description = "Go to the first failed frame and make the affected wing bone active"

    @classmethod
    def poll(cls, context):
        rig = active_rig(context)
        if rig is None or not rig.bonecraft_wing_contact.issue_message:
            cls.poll_message_set(T("Replan the active wing to locate a conflict."))
            return False
        return True

    def execute(self, context):
        rig = active_rig(context)
        settings = rig.bonecraft_wing_contact
        _frame(context.scene, settings.issue_frame)
        bone = rig.data.bones.get(settings.issue_bone)
        if bone is not None:
            rig.data.bones.active = bone
            if hasattr(bone, "select"):
                bone.select = True
            elif hasattr(rig.pose.bones[bone.name], "select"):
                rig.pose.bones[bone.name].select = True
        return {'FINISHED'}


def draw(layout, context):
    rig = active_rig(context)
    if rig is None:
        draw_wrapped(layout, context, T("Select the wing armature."))
        return
    settings = rig.bonecraft_wing_contact
    layout.prop_search(settings, "tip_bone", rig.data, "bones", text=T("Wing Tip"))
    layout.prop(settings, "ik_control", text=T("IK Control"))
    layout.prop(settings, "prop_anchor", text=T("Prop Anchor"))
    layout.prop(settings, "attach_frame", text=T("Attach Frame"))
    layout.prop(settings, "release_frame", text=T("First Free Frame"))
    layout.prop(settings, "clearance", text=T("Clearance"))
    layout.separator()
    layout.operator(BC_OT_wing_replan.bl_idname, text=T("Replan Wing Contact"), icon='CON_KINEMATIC')
    if settings.issue_message:
        draw_wrapped(layout, context, T("Frame {frame:g}").format(frame=settings.issue_frame))
        draw_wrapped(layout, context, settings.issue_message, icon='ERROR')
        layout.operator(BC_OT_wing_go_to_conflict.bl_idname, text=T("Go to First Conflict"))
    elif settings.accepted_helper is not None:
        draw_wrapped(layout, context, T("Wing contact accepted."))


def _menu(self, context):
    if active_rig(context) is None:
        return
    self.layout.operator(BC_OT_wing_replan.bl_idname, text=T("Replan Wing Contact"))
    self.layout.operator(BC_OT_wing_go_to_conflict.bl_idname, text=T("Go to First Conflict"))


_CLASSES = (BC_PG_wing_contact, BC_OT_wing_replan, BC_OT_wing_go_to_conflict)
_MENUS = (bpy.types.VIEW3D_MT_object, bpy.types.VIEW3D_MT_pose)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.bonecraft_wing_contact = PointerProperty(type=BC_PG_wing_contact)
    for menu in _MENUS:
        menu.append(_menu)


def unregister():
    for menu in _MENUS:
        menu.remove(_menu)
    del bpy.types.Object.bonecraft_wing_contact
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
