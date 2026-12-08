"""Stage a rebuilt control rig without changing an animator's accepted rig."""
import hashlib
import json
import math
import re
import uuid

import bpy
from bpy.props import PointerProperty, StringProperty

from boneforge.control_ui import picker, selection_sets
from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T

_BONE_PATH = re.compile(r'^pose\.bones\[("(?:[^"\\]|\\.)*")\]')
_STATUS = "bonecraft_revision_status"
_TOKEN = "bonecraft_revision_token"
_TOLERANCE = 0.0001
_TRACK_FIELDS = ("mute", "is_solo")
_STRIP_FIELDS = (
    "action_frame_start", "action_frame_end", "scale", "repeat",
    "frame_start", "frame_end", "blend_type", "extrapolation",
    "blend_in", "blend_out", "use_auto_blend", "influence",
    "use_reverse", "mute", "use_sync_length",
)


class RevisionError(ValueError):
    """The rebuilt rig could not safely take the accepted animation."""


def parse_renames(text):
    """Parse an explicit JSON map of accepted names to revised names."""
    if not text.strip():
        return {}
    try:
        mapping = json.loads(text)
    except ValueError as exc:
        raise RevisionError(T('Enter renames as JSON. Example {"Old Control": "New Control"}.')) from exc
    if (not isinstance(mapping, dict)
            or any(not isinstance(old, str) or not isinstance(new, str) or not old or not new
                   for old, new in mapping.items())):
        raise RevisionError(T("Each rename needs an old and a new control name."))
    return {old: new for old, new in mapping.items() if old != new}


def _bone_name(path):
    match = _BONE_PATH.match(path)
    return bpy.utils.unescape_identifier(match[1][1:-1]) if match else None


def _remap(path, mapping):
    match = _BONE_PATH.match(path)
    old = _bone_name(path)
    if old not in mapping:
        return path
    return 'pose.bones["' + bpy.utils.escape_identifier(mapping[old]) + '"]' + path[match.end():]


def _animation(anim):
    """Return active and NLA Action/slot bindings, including muted bindings."""
    if anim is None:
        return []
    if anim.use_tweak_mode:
        raise RevisionError(T("Exit NLA Tweak Mode before staging a revision."))
    bindings = [(anim.action, anim.action_slot)] if anim.action else []
    for track in anim.nla_tracks:
        for strip in track.strips:
            if (strip.type != 'CLIP' or strip.action is None or strip.fcurves
                    or getattr(strip, "modifiers", ()) or strip.use_animated_time or strip.use_animated_influence):
                raise RevisionError(T("Use plain Action strips. Animated strip controls, modifiers, transitions and meta strips need manual migration."))
            bindings.append((strip.action, strip.action_slot))
    return bindings


def _curves(action, slot):
    if not len(action.slots):
        if not action.is_empty:
            raise RevisionError(T("Convert the legacy Action to an Action with slots first."))
        return []
    if slot is None:
        raise RevisionError(T("Assign the Action to a slot before building a revision."))
    return [curve for layer in action.layers for strip in layer.strips
            if (bag := strip.channelbag(slot)) is not None for curve in bag.fcurves]


def _resolve(obj, path, index):
    try:
        value = obj.path_resolve(path)
        if hasattr(value, "__len__"):
            value = value[index]
        elif index != 0:
            raise IndexError(index)
        if not isinstance(value, (float, int)) or not math.isfinite(value):
            raise TypeError(path)
        return value
    except (AttributeError, TypeError, ValueError, IndexError) as exc:
        raise RevisionError(T("Unresolved animation channel: {channel}").format(channel=path)) from exc


def _rest_basis(bone):
    matrix = bone.bone.matrix_local
    if bone.parent:
        matrix = bone.parent.bone.matrix_local.inverted_safe() @ matrix
    return matrix.to_quaternion()


def _paired_controls(source, candidate, mapping, paths):
    names = {old for _, _, path, _ in paths if (old := _bone_name(path)) is not None} | set(mapping)
    for old in mapping:
        if old not in source.pose.bones:
            raise RevisionError(T("Unknown accepted control: {name}").format(name=old))
    # A rename must never map two accepted controls onto the same candidate bone.
    paired = {old: mapping.get(old, old) for old in sorted(names)}
    if len(set(paired.values())) != len(paired):
        raise RevisionError(T("Each accepted control needs a unique destination."))
    for old, new in paired.items():
        original, revised = source.pose.bones.get(old), candidate.pose.bones.get(new)
        if original is None or revised is None:
            raise RevisionError(T("Missing control: {name}").format(name=new))
        source_id = original.bone.get("bonecraft_control_id")
        candidate_id = revised.bone.get("bonecraft_control_id")
        if source_id and candidate_id and source_id != candidate_id:
            raise RevisionError(T("Control identity changed: {name}").format(name=old))
        left_parent = original.parent.name if original.parent else ""
        right_parent = revised.parent.name if revised.parent else ""
        if (mapping.get(left_parent, left_parent) != right_parent
                or original.rotation_mode != revised.rotation_mode
                or abs(_rest_basis(original).dot(_rest_basis(revised))) < 1 - 1e-7
                or original.bone.inherit_scale != revised.bone.inherit_scale):
            raise RevisionError(T("Control basis changed: {name}").format(name=old))
    return paired


def _path_check(source, candidate, mapping, bindings):
    paths = [(action, slot, curve.data_path, curve.array_index) for action, slot in bindings
             for curve in _curves(action, slot)]
    paired = _paired_controls(source, candidate, mapping, paths)
    for _, _, path, index in paths:
        _resolve(source, path, index)
        _resolve(candidate, _remap(path, mapping), index)
    return paired, paths


def _signature(source, bindings):
    """Detect changes between staging and promotion, including edits to shared keys."""
    actions = []
    for action, slot in bindings:
        curves = [(fc.data_path, fc.array_index, fc.mute,
                   [(list(key.co), list(key.handle_left), list(key.handle_right), key.interpolation)
                    for key in fc.keyframe_points],
                   [(list(point.co)) for point in fc.sampled_points])
                  for fc in _curves(action, slot)]
        actions.append([action.name_full, slot.identifier if slot else None, curves])
    anim = source.animation_data
    tracks = [(t.name, tuple(getattr(t, f) for f in _TRACK_FIELDS),
               [(s.name, tuple(getattr(s, f) for f in _STRIP_FIELDS)) for s in t.strips])
              for t in anim.nla_tracks] if anim else []
    rest = [(b.name, b.rotation_mode, b.bone.get("bonecraft_control_id"),
             tuple(tuple(row) for row in b.bone.matrix_local))
            for b in source.pose.bones]
    mode = (anim.action_blend_type, anim.action_extrapolation, anim.action_influence, anim.use_nla) if anim else ()
    payload = json.dumps([actions, tracks, rest, mode], separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _transfer_anim(source, staged, bindings, mapping, created_actions):
    """Give the revision its own copies without splitting shared slots within it."""
    src = source.animation_data
    dst = staged.animation_data_create()
    revised = {}
    for action, _ in bindings:
        if action not in revised:
            revised[action] = copy = action.copy()
            copy.name = action.name + " (Revision)"
            copy.use_fake_user = False
            created_actions.append(copy)
    done = set()
    for action, slot in bindings:
        if slot is None or (action, slot.identifier) in done:
            continue
        copied = revised[action]
        copied_slot = next(s for s in copied.slots if s.identifier == slot.identifier)
        for curve in _curves(copied, copied_slot):
            curve.data_path = _remap(curve.data_path, mapping)
        done.add((action, slot.identifier))

    def resolve(binding):
        action = binding.action
        original_slot = binding.action_slot
        value = revised[action]
        slot = next((s for s in value.slots if original_slot and s.identifier == original_slot.identifier), None)
        return value, slot

    if src.action:
        dst.action, dst.action_slot = resolve(src)
    dst.action_blend_type = src.action_blend_type
    dst.action_extrapolation = src.action_extrapolation
    dst.action_influence = src.action_influence
    prior = None
    for track in src.nla_tracks:
        new_track = dst.nla_tracks.new(prev=prior) if prior else dst.nla_tracks.new()
        prior = new_track
        new_track.name = track.name
        for strip in track.strips:
            action, slot = resolve(strip)
            copy = new_track.strips.new(strip.name, math.floor(strip.frame_start), action)
            copy.action_slot = slot
            for field in _STRIP_FIELDS:
                setattr(copy, field, getattr(strip, field))
            if any(getattr(copy, field) != getattr(strip, field) for field in _STRIP_FIELDS):
                raise RevisionError(T("Could not preserve NLA strip timing: {name}").format(name=strip.name))
        for field in _TRACK_FIELDS:
            setattr(new_track, field, getattr(track, field))
    dst.use_nla = src.use_nla


def _retarget_self(original, duplicate, owner):
    constraints = list(getattr(owner, "constraints", ()))
    if getattr(owner, "type", None) == 'ARMATURE':
        constraints.extend(c for pb in owner.pose.bones for c in pb.constraints)
    for constraint in constraints:
        for attr in ("target", "pole_target"):
            if getattr(constraint, attr, None) == original:
                setattr(constraint, attr, duplicate)
        for entry in getattr(constraint, "targets", ()):
            if entry.target == original:
                entry.target = duplicate
    anim = getattr(owner, "animation_data", None)
    if anim is not None:
        for curve in anim.drivers:
            for variable in curve.driver.variables:
                for target in variable.targets:
                    if target.id == original:
                        target.id = duplicate


def _mesh_targets(mesh):
    targets = {modifier.object for modifier in mesh.modifiers
               if modifier.type == 'ARMATURE' and modifier.object is not None}
    if mesh.parent and mesh.parent.type == 'ARMATURE':
        targets.add(mesh.parent)
    return targets


def _set_visible(obj, visible):
    obj.hide_set(not visible)
    obj.hide_render = not visible


def _archive(context, rig):
    _set_visible(rig, False)
    for mesh in context.view_layer.objects:
        if mesh.type == 'MESH' and mesh.is_editable and _mesh_targets(mesh) == {rig}:
            _set_visible(mesh, False)


def _clone_candidate(scene, candidate, collection, objects, data):
    staged = candidate.copy()
    objects.append(staged)
    staged.data = candidate.data.copy()
    data.append((bpy.data.armatures, staged.data))
    staged.name = candidate.name + " (Staged)"
    collection.objects.link(staged)
    staged.hide_viewport = False
    _set_visible(staged, True)
    _retarget_self(candidate, staged, staged)

    for mesh in tuple(scene.objects):
        if mesh.type != 'MESH' or candidate not in _mesh_targets(mesh):
            continue
        copy = mesh.copy()
        objects.append(copy)
        copy.data = mesh.data.copy()
        data.append((bpy.data.meshes, copy.data))
        collection.objects.link(copy)
        copy.hide_viewport = False
        _set_visible(copy, True)
        if copy.parent == candidate:
            copy.parent = staged
        for modifier in copy.modifiers:
            if modifier.type == 'ARMATURE' and modifier.object == candidate:
                modifier.object = staged
        _retarget_self(candidate, staged, copy)
        if copy.data.shape_keys is not None:
            _retarget_self(candidate, staged, copy.data.shape_keys)
    return staged


def _motion_matrix(pose):
    rest = pose.bone.matrix_local
    motion = pose.matrix
    if pose.parent:
        rest = pose.parent.bone.matrix_local.inverted_safe() @ rest
        motion = pose.parent.matrix.inverted_safe() @ motion
    return rest.inverted_safe() @ motion


def _verify_motion(context, source, staged, paired, paths, mapping):
    scene = context.scene
    frames = {float(scene.frame_start), float(scene.frame_end)}
    anim = source.animation_data
    if anim.action:
        for curve in _curves(anim.action, anim.action_slot):
            frames.update(float(point.co.x) for point in curve.keyframe_points)
    for track in anim.nla_tracks:
        for strip in track.strips:
            frames.update((strip.frame_start, strip.frame_end, (strip.frame_start + strip.frame_end) / 2))
    ordered = sorted(set(frames) | {(a + b) / 2 for a, b in zip(sorted(frames), sorted(frames)[1:])})
    if len(ordered) > 65:
        ordered = [ordered[round(i * (len(ordered) - 1) / 64)] for i in range(65)]
    original, subframe = scene.frame_current, scene.frame_subframe
    try:
        for frame in ordered:
            integer = math.floor(frame)
            scene.frame_set(integer, subframe=frame - integer)
            depsgraph = context.evaluated_depsgraph_get()
            left, right = source.evaluated_get(depsgraph), staged.evaluated_get(depsgraph)
            for _, _, path, index in paths:
                left_value = _resolve(left, path, index)
                right_value = _resolve(right, _remap(path, mapping), index)
                if not math.isclose(left_value, right_value, abs_tol=_TOLERANCE, rel_tol=_TOLERANCE):
                    raise RevisionError(T("Animation differs at frame {frame:g}: {channel}")
                                        .format(frame=frame, channel=path))
            for old, new in paired.items():
                first, second = _motion_matrix(left.pose.bones[old]), _motion_matrix(right.pose.bones[new])
                if any(abs(a - b) > _TOLERANCE for row1, row2 in zip(first, second)
                       for a, b in zip(row1, row2)):
                    raise RevisionError(T("Pose differs at frame {frame:g}: {name}").format(frame=frame, name=old))
    finally:
        scene.frame_set(original, subframe=subframe)
    return len(ordered)


def _transfer_picker(source, staged, mapping):
    def renamed(original):
        name = mapping.get(original, original)
        if name not in staged.pose.bones:
            raise RevisionError(T("Picker control could not migrate: {name}").format(name=original))
        return name

    layout = picker.get_layout(source)
    if layout is not None:
        for control in layout.get("controls", []):
            control["bone"] = renamed(control["bone"])
        picker.set_layout(staged, layout)
    for name, bones in selection_sets.get_sets(source).items():
        selection_sets.store_set(staged, name, [renamed(bone) for bone in bones])


def stage_revision(context, accepted, candidate, rename_map=None):
    """Validate a separate editable candidate. The accepted rig stays intact."""
    names = rename_map or {}
    if (accepted is None or candidate is None or accepted == candidate
            or accepted.type != 'ARMATURE' or candidate.type != 'ARMATURE'
            or not accepted.is_editable or not candidate.is_editable
            or context.view_layer.objects.get(accepted.name) != accepted
            or context.view_layer.objects.get(candidate.name) != candidate):
        raise RevisionError(T("Select the accepted armature and choose another candidate armature in this view layer."))
    if _animation(candidate.animation_data):
        raise RevisionError(T("Choose a rebuilt candidate with no active Action or NLA tracks."))
    bindings = _animation(accepted.animation_data)
    if not bindings:
        raise RevisionError(T("The accepted rig needs an active Action or NLA strip."))
    paired, paths = _path_check(accepted, candidate, names, bindings)
    if not paths:
        raise RevisionError(T("The accepted Action slots contain no animation channels."))
    signature = _signature(accepted, bindings)

    collection = bpy.data.collections.new(candidate.name + " Revision")
    context.scene.collection.children.link(collection)
    objects, data, actions = [], [], []
    try:
        staged = _clone_candidate(context.scene, candidate, collection, objects, data)
        _transfer_anim(accepted, staged, bindings, names, actions)
        _transfer_picker(accepted, staged, names)
        samples = _verify_motion(context, accepted, staged, paired, paths, names)
    except Exception:
        for obj in reversed(objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        for owner, block in data:
            if block.users == 0:
                owner.remove(block)
        for action in actions:
            if action.users == 0:
                bpy.data.actions.remove(action)
        bpy.data.collections.remove(collection)
        raise

    state = context.scene.bonecraft_rig_revision
    token = uuid.uuid4().hex
    staged[_TOKEN] = token
    staged[_STATUS] = "STAGED"
    state.accepted, state.staged, state.staged_candidate = accepted, staged, candidate
    state.token, state.signature = token, signature
    state.staged_renames = json.dumps(names)
    state.report = T("{channels} channels preserved across {samples} pose samples.")
    state.report = state.report.format(channels=len(paths), samples=samples)
    return staged, state.report


def apply_revision(context, staged):
    """Promote exactly the staged revision after rechecking the source and preview."""
    state = context.scene.bonecraft_rig_revision
    source = state.accepted
    if (staged is None or staged != state.staged or source is None
            or staged.get(_TOKEN) != state.token or staged.get(_STATUS) != "STAGED"
            or context.view_layer.objects.get(staged.name) != staged
            or context.active_object not in (source, staged)):
        raise RevisionError(T("Select the accepted rig or its current staged revision."))
    bindings = _animation(source.animation_data)
    if _signature(source, bindings) != state.signature:
        raise RevisionError(T("The accepted animation changed. Stage the revision again."))
    mapping = parse_renames(state.staged_renames)
    paired, paths = _path_check(source, staged, mapping, bindings)
    _verify_motion(context, source, staged, paired, paths, mapping)
    staged[_STATUS] = "ACCEPTED"
    source.select_set(False)
    _archive(context, source)
    candidate = state.staged_candidate
    if candidate is not None and context.view_layer.objects.get(candidate.name) == candidate:
        _archive(context, candidate)
    staged.select_set(True)
    context.view_layer.objects.active = staged
    state.token = ""
    state.report = T("Revised rig selected. Show the previous version in the Outliner to return to it.")
    return staged


def _candidate_poll(_settings, obj):
    return obj.type == 'ARMATURE'


class BF_PG_RigRevision(bpy.types.PropertyGroup):
    candidate: PointerProperty(name="Candidate Rig", type=bpy.types.Object, poll=_candidate_poll,
                               description="Rebuilt armature to validate against the selected animated rig")
    renames: StringProperty(name="Control Renames",
                            description='Optional JSON map from accepted to candidate bone names')
    accepted: PointerProperty(type=bpy.types.Object, options={'HIDDEN'})
    staged: PointerProperty(type=bpy.types.Object, options={'HIDDEN'})
    staged_candidate: PointerProperty(type=bpy.types.Object, options={'HIDDEN'})
    token: StringProperty(options={'HIDDEN'})
    signature: StringProperty(options={'HIDDEN'})
    staged_renames: StringProperty(options={'HIDDEN'})
    report: StringProperty(options={'HIDDEN'})


class BF_OT_StageRigRevision(bpy.types.Operator):
    bl_idname = "boneforge.stage_rig_revision"
    bl_label = "Stage Rig Revision"
    bl_description = "Validate the candidate against the selected rig's animation and create an editable staged copy"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode == 'OBJECT' and context.active_object and context.active_object.type == 'ARMATURE':
            return True
        cls.poll_message_set(T("Select the accepted animated armature in Object Mode."))
        return False

    def execute(self, context):
        settings = context.scene.bonecraft_rig_revision
        try:
            _, report = stage_revision(context, context.active_object, settings.candidate,
                                       parse_renames(settings.renames))
        except (RevisionError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, report)
        return {'FINISHED'}


class BF_OT_ApplyRigRevision(bpy.types.Operator):
    bl_idname = "boneforge.apply_rig_revision"
    bl_label = "Use Staged Rig"
    bl_description = "Select the validated revised rig and retain the previous rig"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        state = context.scene.bonecraft_rig_revision
        if context.mode == 'OBJECT' and state.token and context.active_object in (state.accepted, state.staged):
            return True
        cls.poll_message_set(T("Stage a rig revision and select the accepted or staged armature."))
        return False

    def execute(self, context):
        state = context.scene.bonecraft_rig_revision
        try:
            apply_revision(context, state.staged)
        except (RevisionError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, state.report)
        return {'FINISHED'}


class BF_PT_RigRevision(bpy.types.Panel):
    bl_idname = "BF_PT_rig_revision"
    bl_label = "Rig Revisions"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Rig Builder"
    bl_options = {'DEFAULT_CLOSED'}
    bl_order = 50

    def draw(self, context):
        layout = self.layout
        state = context.scene.bonecraft_rig_revision
        draw_wrapped(layout, context, T("Select the accepted animated armature in Object Mode."))
        layout.prop(state, "candidate", text=T("Candidate Rig"))
        layout.prop(state, "renames", text=T("Control Renames"))
        layout.operator("boneforge.stage_rig_revision", text=T("Stage Rig Revision"))
        layout.operator("boneforge.apply_rig_revision", text=T("Use Staged Rig"))
        if state.report:
            draw_wrapped(layout, context, state.report)


def _menu(self, context):
    if context.active_object and context.active_object.type == 'ARMATURE':
        self.layout.operator("boneforge.stage_rig_revision", text=T("Stage Rig Revision"))
        self.layout.operator("boneforge.apply_rig_revision", text=T("Use Staged Rig"))


_CLASSES = (BF_PG_RigRevision, BF_OT_StageRigRevision, BF_OT_ApplyRigRevision, BF_PT_RigRevision)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bonecraft_rig_revision = PointerProperty(type=BF_PG_RigRevision)
    bpy.types.VIEW3D_MT_object.append(_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_menu)
    del bpy.types.Scene.bonecraft_rig_revision
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
