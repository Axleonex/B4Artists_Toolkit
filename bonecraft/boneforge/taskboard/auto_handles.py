"""Pose-mode handle creation settings and joint-aware FK generation."""
import json
from math import cos, pi, sin
from collections import defaultdict

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty
from bpy.types import Operator, PropertyGroup
from mathutils import Vector

from boneforge.i18n import T
from boneforge.core.helpers import draw_wrapped
from . import joint_presets as joints

METHODS = ("Create Control Bones", "Shape Existing Bones", "Auto Control Rig")
TARGETS = ("Entire Armature", "Selected Bones")
OPTIONS = (
    ("detect", "Detect Joint Constraints", "Use joint limits and locks to choose a shape"),
    ("skip_fixed", "Skip Fixed Joints", "Omit bones with no free rotation or travel"),
    ("align", "Match Rotation Axes", "Align rings and arrows to the joint axis"),
    ("fit", "Auto-Size to Mesh", "Fit to attached mesh geometry or use bone length"),
    ("color", "Color by Joint Type", "Give each kind of joint a distinct color"),
    ("preserve", "Preserve Existing Controllers", "Keep existing handles unchanged. Turn off to restyle BoneCraft handles"),
    ("organize", "Organize Bone Collections", "Put new handles in BoneCraft FK or inherit the source collections"),
)
# Ring normals are +Z. The arrow mesh points along +X.
STYLES = {
    "Hinge": ("Ring", (1, .58, .12)),
    "Swivel": ("Swivel", (.19, .7, 1)),
    "Slider": ("Arrow", (.15, .94, .53)),
    "Fixed": ("Box", (.65, .67, .72)),
    "Free": ("Globe", (.84, .55, 1)),
}


class BF_PG_handles(PropertyGroup):
    method: EnumProperty(items=joints._items(METHODS), name="Creation Method",
                         description="Creation Method", options={'SKIP_SAVE'})
    target: EnumProperty(items=joints._items(TARGETS), name="Target",
                         description="Target", options={'SKIP_SAVE'})
    for field, label, tip in OPTIONS:
        __annotations__[field] = BoolProperty(name=label, description=T(tip), default=True,
                                               options={'SKIP_SAVE'})
    del field, label, tip


def _kind_axis(pb):
    """Use the applied joint, never a pending edit. Infer local stops for native rigs."""
    state = json.loads(pb.bc_joint.saved or "{}")
    kind, draft = state.get("kind"), state.get("settings")
    owned = list(joints._owned(pb, state))
    if len(owned) != len(state.get("owned", ())) or any(c.mute or c.influence < .99999 for c in owned):
        kind = draft = None
    if kind == "Fixed":
        return "Fixed", None
    if draft and kind in ("Hinge", "Swivel", "Slider", "Elbow", "Knee", "Finger"):
        axis = joints._vector(pb, draft) if kind != "Slider" else Vector(
            tuple(float(a == draft["axis"]) for a in "XYZ"))
        return (kind if kind in STYLES else "Hinge"), axis

    # A custom armature-space hinge may be implemented with a basis conversion.
    if draft and draft.get("armature_axes") and kind == "Custom":
        r = draft["ranges"]
        moving = [i for i in range(3) if r["rotation_min"][i] != r["rotation_max"][i]]
        if all(r["rotation_on"]) and len(moving) == 1:
            return "Hinge", joints._vector(pb, dict(axis="XYZ"[moving[0]], armature_axes=True))

    rot = {i for i, lock in enumerate(pb.lock_rotation) if not lock}
    loc = set() if pb.bone.use_connect else {i for i, lock in enumerate(pb.lock_location) if not lock}
    travel, turns = set(), set()
    for c in pb.constraints:
        if (c.mute or c.influence < .99999 or c.owner_space != 'LOCAL'
                or c.type not in {'LIMIT_ROTATION', 'LIMIT_LOCATION'}):
            continue
        rotation = c.type == 'LIMIT_ROTATION'
        for i, a in enumerate("xyz"):
            limited = (getattr(c, "use_limit_" + a) if rotation else
                       getattr(c, "use_min_" + a) and getattr(c, "use_max_" + a))
            if limited:
                if abs(getattr(c, "max_" + a) - getattr(c, "min_" + a)) < 1e-7:
                    (rot if rotation else loc).discard(i)
                else:
                    (turns if rotation else travel).add(i)
    if not rot and not loc:
        return "Fixed", None
    axes = [Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))]
    if (not rot and len(loc) == 1) or (len(travel & loc) == 1 and not turns):
        return "Slider", axes[next(iter(travel & loc or loc))]
    if len(rot) == 1 or len(turns & rot) == 1:
        i = next(iter(turns & rot or rot))
        return ("Swivel" if i == 1 else "Hinge"), axes[i]
    return "Free", None


def _points(ctx, arm, names):
    """Collect rigid geometry in posed bone space and weights in rest bone space."""
    points = defaultdict(list)
    inv = arm.matrix_world.inverted_safe()
    rest = {n: arm.data.bones[n].matrix_local.inverted_safe() for n in names}
    for ob in ctx.scene.objects:
        if ob.type != 'MESH' or not ob.data.vertices:
            continue
        matrix = inv @ ob.matrix_world
        if ob.parent == arm and ob.parent_type == 'BONE':
            name = ob.parent_bone
            if name in names:
                local = arm.pose.bones[name].matrix.inverted_safe() @ matrix
                verts = ob.data.vertices
                step = max(1, len(verts) // 1500)
                points[name].extend(local @ verts[i].co for i in range(0, len(verts), step))
        elif any(m.type == 'ARMATURE' and m.object == arm for m in ob.modifiers):
            groups = {g.index: (g.name, rest[g.name] @ matrix) for g in ob.vertex_groups if g.name in names}
            if groups:
                for v in ob.data.vertices:
                    for g in v.groups:
                        if g.group in groups and g.weight >= .25:
                            name, local = groups[g.group]
                            points[name].append(local @ v.co)
    return points


def _size(pb, points, axis):
    # A link can be very long. Estimate its cross section in the drawing plane
    # using the narrowest projected width. Avoid sizing a ring to the whole arm.
    length = max(1e-6, pb.bone.length)
    if len(points) < 3:
        return .21
    normal = axis or Vector((0, 1, 0))
    u = normal.orthogonal().normalized()
    v = normal.cross(u)
    step = max(1, len(points) // 1500)
    widths = []
    for i in range(16):
        d = u * cos(pi * i / 16) + v * sin(pi * i / 16)
        values = [p.dot(d) for p in points[::step]]
        widths.append(max(values) - min(values))
    positive = sorted(w for w in widths if w > length * .001)
    if not positive:
        return .21
    return max(.06, min(3.0, positive[0] * .625 / length))


def _plans(ctx, sources, opts):
    data = _points(ctx, ctx.object, set(sources)) if opts.fit and sources else {}
    plans = {}
    for name in sources:
        pb = ctx.object.pose.bones[name]
        kind, axis = _kind_axis(pb)
        if opts.skip_fixed and kind == "Fixed":
            continue
        if not opts.detect:
            kind = "Hinge"
        style, color = STYLES[kind]
        base = Vector((1, 0, 0)) if style == "Arrow" else Vector((0, 0, 1))
        rotation = base.rotation_difference(axis).to_euler() if opts.align and axis else (0, 0, 0)
        size = _size(pb, data.get(name, []), axis)
        plans[name] = style, rotation, size, color if opts.color else None
    return plans


def _style(ctrl, plan):
    from . import control_rig as fk
    style, rotation, size, color = plan
    ctrl.custom_shape = fk._widget(style)
    ctrl.custom_shape_rotation_euler = rotation
    ctrl.custom_shape_scale_xyz = (size,) * 3
    ctrl.use_custom_shape_bone_size = True
    if color:
        ctrl.color.palette = 'CUSTOM'
        ctrl.color.custom.normal = color


def _protected(arm, pairs):
    # Never take over an external IK chain or one of its control targets.
    protected = set()
    for b in arm.pose.bones:
        for c in b.constraints:
            if b.name in pairs and pairs[b.name][2] == c:
                continue
            if c.type in {'COPY_TRANSFORMS', 'COPY_ROTATION', 'CHILD_OF'} and c.target == arm:
                protected.add(c.subtarget)
            if c.type not in {'IK', 'SPLINE_IK'}:
                continue
            linked = [b, *b.parent_recursive]
            protected.update(p.name for p in linked[:c.chain_count or None])
            if c.target == arm:
                protected.add(c.subtarget)
            if getattr(c, 'pole_target', None) == arm:
                protected.add(c.pole_subtarget)
    return protected


def _candidates(ctx, opts):
    from . import control_rig as fk
    from .bone_management import ROLE
    arm = ctx.object
    pairs = fk._pairs(arm)
    protected = _protected(arm, pairs)
    rigid = {obj.parent_bone for obj in ctx.scene.objects
             if obj.type == 'MESH' and obj.parent == arm and obj.parent_type == 'BONE'}
    selected = opts.target == "Selected Bones"
    raw = joints._selection(ctx) if selected else arm.pose.bones
    sources = {pairs.get(b.name, (b,))[0].name for b in raw if not b.get("_bc_chain_role")}
    fresh, existing = [], {}
    for b in arm.pose.bones:
        if (b.name not in sources or b.name in protected or b.get("_bc_chain")
                or b.get(fk._TAG) or fk._animated(b)):
            continue
        pair = pairs.get(b.name)
        if pair:
            _, ctrl, link = pair
            if (not opts.preserve and not fk._animated(ctrl) and ctrl.name not in protected
                    and not link.mute and link.influence == 1 and not ctrl.constraints):
                existing[b.name] = ctrl.name
            continue
        if (b.custom_shape or b.name.startswith(("CTRL-", "MCH-", "ORG-"))
                or b.bone.get(ROLE) in ("Control", "Helper")
                or (not b.bone.use_deform and not b.bc_joint.saved and b.name not in rigid and not selected)
                or any(c.type in {'COPY_TRANSFORMS', 'COPY_ROTATION', 'CHILD_OF'}
                       or c.name.startswith(fk._LINK) for c in b.constraints)):
            continue
        fresh.append(b.name)
    return fresh, existing, len(sources)


class BF_OT_auto_handles(Operator):
    bl_idname = "boneforge.auto_handles"
    bl_label = "Generate Control Rig"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("Create FK handles for eligible bones without changing the mesh or joints")

    @classmethod
    def poll(cls, context):
        from . import control_rig as fk
        if not fk._editable(context):
            cls.poll_message_set(T("Use one editable, single-user armature in Pose Mode."))
            return False
        opts = context.window_manager.bc_handles
        if opts.target == "Selected Bones" and not joints._selection(context):
            cls.poll_message_set(T("Select a pose bone."))
            return False
        return True

    def execute(self, context):
        from . import control_rig as fk
        arm = context.object
        opts = context.window_manager.bc_handles
        group = arm.data.collections.get("BoneCraft FK")
        if (any(g.is_solo for g in arm.data.collections_all)
                or (opts.organize and group and not fk._visible(group))):
            self.report({'WARNING'}, T("Show and unlock the target bones first."))
            return {'CANCELLED'}
        fresh, existing, total = _candidates(context, opts)
        plans = _plans(context, fresh + list(existing), opts)
        fresh = [n for n in fresh if n in plans]
        refresh = {n: c for n, c in existing.items() if n in plans}
        if not plans:
            self.report({'INFO'}, T("No eligible bones. Check the target and existing handles."))
            return {'CANCELLED'}
        if fresh:
            fk._build(arm, fresh, organize=opts.organize,
                      configure=lambda src, ctrl: _style(ctrl, plans[src.name]))
        for name, ctrl in refresh.items():
            _style(arm.pose.bones[ctrl], plans[name])
        if not fresh:
            fk._select(arm, list(refresh.values()))
        self.report({'INFO'}, T("Created {n} · Updated {u} · Skipped {s}").format(
            n=len(fresh), u=len(refresh), s=total-len(plans)))
        return {'FINISHED'}


def draw_auto(layout, context):
    opts = context.window_manager.bc_handles
    layout.prop(opts, "target", text=T("Target"))
    layout.operator(BF_OT_auto_handles.bl_idname, text=T("Generate Control Rig"), icon='ARMATURE_DATA')
    header, body = layout.panel("bonecraft_auto_options", default_closed=True)
    header.label(text=T("Advanced Options"))
    if body:
        for key, label, tip in OPTIONS:
            body.prop(opts, key, text=T(label))
        if not opts.preserve:
            draw_wrapped(body, context, T("Existing BoneCraft handles will be restyled."), icon='INFO')


def register():
    bpy.utils.register_class(BF_PG_handles)
    bpy.types.WindowManager.bc_handles = PointerProperty(type=BF_PG_handles, options={'SKIP_SAVE'})
    bpy.utils.register_class(BF_OT_auto_handles)


def unregister():
    bpy.utils.unregister_class(BF_OT_auto_handles)
    del bpy.types.WindowManager.bc_handles
    bpy.utils.unregister_class(BF_PG_handles)
