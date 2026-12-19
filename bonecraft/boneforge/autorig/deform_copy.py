"""Prepare independent, exportable deformation rigs from evaluated poses."""
import math
import re

import bpy
from mathutils import Matrix, Quaternion, Vector

from .prep_map import family, roles, strip_namespace


def deform_names(rig):
    bones = rig.data.bones
    # Both Rigify and ARP can have custom weighted bones. In particular
    # ARP's c_* bend and twist channels really do deform the mesh.
    return [b.name for b in bones if b.use_deform]


def is_metarig(rig):
    return any(getattr(b, "rigify_type", "") for b in rig.pose.bones) and not (
        rig.data.get("rig_id") or family(rig.data.bones.keys()) == "Rigify")


def calibration(source, target, mapping, offset):
    """Rest orientation in object space, independent of the current pose."""
    by_role = {role: name for name, role in roles(target.data.bones.keys()).items()
               if role and name in mapping}
    src, dst = source.data.bones, target.data.bones
    sr, tr = source.matrix_world.to_quaternion(), target.matrix_world.to_quaternion()
    yaw = None
    for part in ("thigh", "upperarm", "hand", "foot", "clavicle"):
        l, r = (by_role.get(part + ".fk-" + side) for side in "LR")
        if not (l and r):
            continue
        a = sr @ (src[mapping[l]].head_local - src[mapping[r]].head_local)
        b = tr @ (dst[l].head_local - dst[r].head_local)
        if a.xy.length > 1e-6 and b.xy.length > 1e-6:
            yaw = math.atan2(a.x * b.y - a.y * b.x, a.x * b.x + a.y * b.y)
            break
    facing = tr.inverted() @ Quaternion((0, 0, 1), (yaw or 0) + offset) @ sr
    limbs = [name for role, name in by_role.items() if role.startswith("upperarm.")]
    angles = [(facing @ src[mapping[n]].vector).angle(dst[n].vector, 0.0) for n in limbs]
    # Estimate travel scale from matched spans, independent of object scale.
    def span(points):
        return max((max(v[i] for v in points) - min(v[i] for v in points)
                    for i in range(3)), default=0.0)
    a = span([src[n].head_local for n in mapping.values()])
    b = span([dst[n].head_local for n in mapping])
    scale = b / a if min(a, b) > 1e-6 else 1.0
    return facing, scale, yaw, max(angles, default=None)


def _arp_links(names):
    """Rejoin detached skin segments where ARP uses parallel control chains."""
    lookup = {strip_namespace(n).lower(): n for n in names}
    links = {}

    def chain(parent, *parts):
        for part in parts:
            child = lookup.get(part)
            if child:
                if parent and child != parent:
                    links[child] = parent
                parent = child
        return parent

    pelvis = lookup.get("c_root_bend.x") or lookup.get("root.x")
    if not pelvis:
        return links
    spine = sorted(n for n in lookup if re.fullmatch(r"(?:c_spine_[0-9]+_bend|spine_[0-9]+)\.x", n))
    chest = chain(pelvis, *spine)
    neck = chain(chest, "subneck_twist_1.x", "neck.x")
    chain(neck, "head.x")
    chain(neck, "c_neck_01.x")

    def limb(parent, stem, side, reverse):
        # Upper twists run outward. Lower twists are numbered from wrist/ankle.
        base = "c_" + stem
        numbered = sorted((n for n in lookup if n.startswith(base + "_twist_")
                           and n.endswith(side) and n.split("_")[-1][:-2].isdigit()),
                          key=lambda n: int(n.split("_")[-1][:-2]))
        parts = [base + "_twist" + side, *numbered, base + "_stretch" + side]
        if reverse:
            parts.reverse()
        return chain(parent, stem + "_stretch" + side, *parts)

    for side in (".l", ".r"):
        shoulder = chain(chest, "shoulder" + side)
        elbow = limb(shoulder, "arm", side, False)
        chain(elbow, "c_elbow_in_01" + side)
        chain(elbow, "c_elbow_out_01" + side)
        wrist = limb(elbow, "forearm", side, True)
        chain(wrist, "hand" + side)
        knee = limb(pelvis, "thigh", side, False)
        ankle = limb(knee, "leg", side, True)
        chain(ankle, "foot" + side, "toes_01" + side)
    return links


def _build_bones(context, target, obj, names):
    for selected in context.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    edit = obj.data.edit_bones
    try:
        for name in names:
            bone = target.data.bones[name]
            new = edit.new(name)
            new.head, new.tail = bone.head_local, bone.tail_local
            new.align_roll(bone.matrix_local.to_3x3().col[2])
            new.use_deform = True
            new.head_radius, new.tail_radius = bone.head_radius, bone.tail_radius
            new.envelope_distance = bone.envelope_distance
            new.envelope_weight = bone.envelope_weight
        links = _arp_links(names) if family(target.data.bones.keys()) == "Auto-Rig Pro" else {}
        for name in names:
            parent = target.data.bones[name].parent
            while parent and parent.name not in edit:
                parent = parent.parent
            if parent:
                edit[name].parent = edit[parent.name]
            elif name in links:
                edit[name].parent = edit[links[name]]
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def _copy_skin(context, target, output, collection, created):
    for mesh in list(context.scene.objects):
        if mesh.type != 'MESH' or not any(m.type == 'ARMATURE' and m.object == target
                                         for m in mesh.modifiers):
            continue
        clone = mesh.copy()
        created.append(clone)
        clone.data = mesh.data.copy()
        collection.objects.link(clone)
        clone.animation_data_clear()
        clone.constraints.clear()
        clone.parent = output
        clone.parent_type = 'OBJECT'
        clone.matrix_parent_inverse = output.matrix_world.inverted()
        clone.matrix_basis = mesh.matrix_world.copy()
        for mod in clone.modifiers:
            if mod.type == 'ARMATURE' and mod.object == target:
                mod.object = output


def _keys(item, basis, frame, previous):
    loc, rot, scale = basis.decompose()
    if item.name in previous and rot.dot(previous[item.name]) < 0:
        rot.negate()
    previous[item.name] = rot
    item.rotation_mode = 'QUATERNION'
    item.location, item.rotation_quaternion, item.scale = loc, rot, scale
    if frame is not None:
        for prop in ("location", "rotation_quaternion", "scale"):
            item.keyframe_insert(data_path=prop, frame=frame)


def _sample(context, output, source, mapping, alignment, frames, preview, subframe):
    """Bake full visual transforms, or rest-relative rotations on a new skeleton."""
    scene = context.scene
    facing, ratio = alignment[:2] if mapping else (None, None)
    order = sorted(output.data.bones, key=lambda b: len(b.parent_recursive))
    if not mapping and family(source.data.bones.keys()) == "Auto-Rig Pro":
        # The new parent links should not propagate the stretch of an
        # independent control chain into fingers, eyelids and other children.
        for bone in order:
            bone.inherit_scale = 'NONE'

    previous, object_rot = {}, {}
    reference = source.matrix_world.copy()
    origins = {}
    if mapping:
        first = source.evaluated_get(context.evaluated_depsgraph_get())
        origins = {n: first.pose.bones[s].head.copy() for n, s in mapping.items()}
    for frame in frames:
        scene.frame_set(frame, subframe=subframe if preview else 0.0)
        evaluated = source.evaluated_get(context.evaluated_depsgraph_get())
        if not mapping:
            _keys(output, evaluated.matrix_world, frame, object_rot)
        poses = {}
        for bone in order:
            name = bone.name
            rest = bone.matrix_local
            parent = bone.parent
            base = poses[parent.name] @ parent.matrix_local.inverted() @ rest if parent else rest
            if not mapping:
                pose = evaluated.pose.bones[name].matrix.copy()
            elif name in mapping:
                src = evaluated.pose.bones[mapping[name]]
                visual = reference.inverted() @ evaluated.matrix_world @ src.matrix
                # Conjugate the full rest delta so wrist twist survives A/T changes.
                delta = visual.to_quaternion() @ src.bone.matrix_local.to_quaternion().inverted()
                rot = facing @ delta @ facing.inverted() @ rest.to_quaternion()
                head = base.translation
                if not any(p.name in mapping for p in bone.parent_recursive):
                    start = origins[name]
                    head = rest.translation + (facing @ (visual.translation - start)) * ratio
                pose = Matrix.LocRotScale(head, rot, Vector((1, 1, 1)))
            else:
                poses[name] = base
                continue
            parent_args = (dict(parent_matrix=poses[parent.name],
                                parent_matrix_local=parent.matrix_local) if parent else {})
            basis = bone.convert_local_to_pose(pose, rest, invert=True, **parent_args)
            _keys(output.pose.bones[name], basis, None if preview else frame, previous)
            # A sheared control transform can only be keyed as TRS. Solve
            # children against the parent we actually wrote to prevent drift.
            poses[name] = bone.convert_local_to_pose(
                Matrix.LocRotScale(*basis.decompose()), rest, **parent_args)


def build(context, target, *, source=None, mapping=None, offset=0.0,
          preview=False, bake=False, skins=True):
    """Publish a fresh collection only on success. Never edit an input datablock."""
    scene = context.scene
    active, selection = context.active_object, list(context.selected_objects)
    frame, subframe = scene.frame_current, scene.frame_subframe
    source = source or target
    names = deform_names(target)
    if not names:
        raise ValueError("No deform bones")
    start, end = scene.frame_start, scene.frame_end
    if source.animation_data and source.animation_data.action:
        a, b = source.animation_data.action.frame_range
        start, end = math.floor(a + 1e-4), math.ceil(b - 1e-4)
    label = target.name + (" Preview" if preview else " Deform")
    created = []
    collection = bpy.data.collections.new(label)
    scene.collection.children.link(collection)
    try:
        if bake or preview:
            scene.frame_set(start)
        context.view_layer.update()
        obj = bpy.data.objects.new(label, bpy.data.armatures.new(label))
        created.append(obj)
        collection.objects.link(obj)
        obj.matrix_world = target.matrix_world.copy()
        obj.show_in_front = preview
        if preview:
            obj.data.display_type = 'STICK'
        _build_bones(context, target, obj, names)
        if skins and not preview:
            _copy_skin(context, target, obj, collection, created)
        if bake or preview:
            align = calibration(source, target, mapping, offset) if mapping else None
            _sample(context, obj, source, mapping, align,
                    [frame] if preview else range(start, end + 1), preview, subframe)
            if bake and obj.animation_data:
                obj.animation_data.action.name = label + " Motion"
        return obj
    except Exception:
        action = created[0].animation_data.action if created and created[0].animation_data else None
        for item in reversed(created):
            data = item.data
            bpy.data.objects.remove(item, do_unlink=True)
            if not data.users:
                (bpy.data.armatures if isinstance(data, bpy.types.Armature)
                 else bpy.data.meshes).remove(data)
        if action and not action.users:
            bpy.data.actions.remove(action)
        bpy.data.collections.remove(collection)
        raise
    finally:
        if bake or preview:
            scene.frame_set(frame, subframe=subframe)
        for ob in context.selected_objects:
            ob.select_set(False)
        for ob in selection:
            ob.select_set(True)
        context.view_layer.objects.active = active
        context.view_layer.update()
