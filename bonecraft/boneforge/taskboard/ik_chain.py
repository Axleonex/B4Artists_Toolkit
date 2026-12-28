"""Hand-built chains. FK input -> local IK blend -> original joint constraints."""
from uuid import uuid4
import bpy
from bpy.types import Menu, Operator, Panel
from mathutils import Vector

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from . import control_rig as fk
from .joint_presets import _selection

ID = "_bc_chain"
ROLE = "_bc_chain_role"
WIDTH = "_bc_chain_width"
GROUP = "BoneCraft IK"
LINK = "BC IK Blend "
NEED = "Select a parent chain of two or more bones."
INVALID = "Select one unanimated chain without IK or fixed joints."
BUSY = "This chain is animated, edited or in use."
ROLES = ("Target", "Slider", "Pole", "Guide")


def _sources(ctx):
    pairs = fk._pairs(ctx.object)
    selected = (pairs.get(p.name, (p,))[0] for p in _selection(ctx))
    bones = {p.name: p for p in selected}
    chain = sorted(bones.values(), key=lambda b: len(b.parent_recursive))
    if len(chain) < 2 or any(b.parent != a for a, b in zip(chain, chain[1:])):
        return []
    return chain


def _active(ctx):
    if not fk._editable(ctx) or not _selection(ctx):
        return None
    pb = ctx.active_pose_bone
    return fk._pairs(ctx.object).get(pb.name, (pb,))[0].get(ID)


def _parts(arm, uid):
    members = [b for b in arm.pose.bones if b.get(ID) == uid]
    helpers = {b.get(ROLE): b for b in members if b.get(ROLE)}
    return sorted((b for b in members if not b.get(ROLE)),
                  key=lambda b: len(b.parent_recursive)), helpers


def _rail():
    # The track is drawn in the armature XZ plane with FK and IK at the stops.
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj.get("_bc_rail"):
            return obj
    verts, edges = [], []
    for line in [[(0, 0), (1, 0)], [(0, -.055), (0, .055)], [(1, -.055), (1, .055)],
                 [(-.25, -.07), (-.25, .07), (-.17, .07)], [(-.25, .01), (-.19, .01)],
                 [(-.14, -.07), (-.14, .07)], [(-.065, .07), (-.14, 0), (-.065, -.07)],
                 [(1.08, -.07), (1.08, .07)], [(1.13, -.07), (1.13, .07)],
                 [(1.205, .07), (1.13, 0), (1.205, -.07)]]:
        i = len(verts)
        for x, z in line:
            margin = -.08 if x < 0 else .08 if x > 1 else 0
            verts.append((x + margin, 0, z))
        edges.extend((j, j+1) for j in range(i, len(verts)-1))
    mesh = bpy.data.meshes.new("WGT-BC-Switch")
    mesh.from_pydata(verts, edges, [])
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    obj["_bc_rail"] = True
    return obj


def _style(pb, shape, size, color):
    pb.custom_shape = shape
    pb.custom_shape_scale_xyz = (size,) * 3
    pb.lock_rotation = pb.lock_scale = (True,) * 3
    pb.lock_rotation_w = True
    pb.color.palette = 'CUSTOM'
    pb.color.custom.normal = color
    pb.color.custom.select = (1, .7, .2)
    pb.color.custom.active = (1, .95, .55)
    if hasattr(pb, "custom_shape_wire_width"):
        pb.custom_shape_wire_width = 2.4


def _solve_axes(src, solver):
    # Solver settings provide an initial approximation. The originals retain
    # the live limit stack, including BoneCraft's transformed joint spaces.
    for axis, locked in zip("xyz", src.lock_rotation):
        setattr(solver, "lock_ik_" + axis, locked or getattr(src, "lock_ik_" + axis))
    for c in src.constraints:
        if c.type != 'LIMIT_ROTATION' or c.owner_space != 'LOCAL' or c.mute or c.influence != 1:
            continue
        if any(x.type == 'COPY_ROTATION' for x in src.constraints):
            continue
        for axis in 'xyz':
            if not getattr(c, "use_limit_" + axis):
                continue
            lo, hi = getattr(c, "min_" + axis), getattr(c, "max_" + axis)
            if lo == hi == 0:
                setattr(solver, "lock_ik_" + axis, True)
            elif lo <= 0 <= hi:
                setattr(solver, "use_ik_limit_" + axis, True)
                setattr(solver, "ik_min_" + axis, lo)
                setattr(solver, "ik_max_" + axis, hi)


def _bend(chain):
    start, end = chain[0].head, chain[-1].tail
    v = (end - start).normalized()
    offset = chain[1].head - start
    direction = offset - v * offset.dot(v)
    if direction.length < .00001:
        direction = v.orthogonal()
    return chain[1].head + direction.normalized() * sum(b.length for b in chain) * .55


def _move_to(pb, point):
    mat = pb.matrix.copy()
    mat.translation = point
    pb.matrix = mat


def _match(ctx, chain, parts):
    _move_to(parts["Target"], chain[-1].tail)
    if "Pole" in parts:
        from boneforge.advanced_rigging.control_layer import compute_pole_angle
        pole = _bend(chain)
        _move_to(parts["Pole"], pole)
        con = parts["M1"].constraints[0]
        con.pole_angle = -compute_pole_angle(chain[0], chain[-1].tail, pole)
    ctx.view_layer.update()


def _link(src, solver, slider, index, uid):
    link = src.constraints.new('COPY_ROTATION')
    link.name = LINK + uid
    link.target, link.subtarget = src.id_data, solver.name
    link.owner_space = link.target_space = 'LOCAL'
    link.influence = 0
    src.constraints.move(len(src.constraints)-1, index)
    driver = link.driver_add("influence").driver
    var = driver.variables.new()
    var.name, var.type = "travel", 'TRANSFORMS'
    v = var.targets[0]
    v.id, v.bone_target = src.id_data, slider.name
    v.transform_type, v.transform_space = 'LOC_X', 'LOCAL_SPACE'
    # A simple expression works with automatic Python execution disabled.
    driver.expression = f"min(1,max(0,travel/{slider[WIDTH]!r}))"


def _discard(arm, uid, names):
    for src in arm.pose.bones:
        if src.get(ID) != uid or src.get(ROLE):
            continue
        link = src.constraints.get(LINK + uid)
        if link:
            link.driver_remove("influence")
            src.constraints.remove(link)
        del src[ID]
    if names:
        fk._delete_bones(arm, names)


def _make(ctx, chain):
    arm = ctx.object
    uid = uuid4().hex[:16]
    names = [b.name for b in chain]
    width = sum(b.length for b in chain) * .23
    pole = len(chain) == 2 and not any(any(b.lock_rotation) for b in chain)
    created = {}
    try:
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bones = arm.data.edit_bones
            parent = bones[names[0]].parent
            prev = parent
            for i, name in enumerate(names):
                src = bones[name]
                b = bones.new("MCH-IK-" + name)
                created[f"M{i}"] = b.name
                b.head, b.tail, b.roll = src.head, src.tail, src.roll
                b.parent, b.use_connect = prev, src.use_connect
                b.inherit_scale, b.use_inherit_rotation = src.inherit_scale, src.use_inherit_rotation
                b.use_local_location, b.use_deform = src.use_local_location, False
                prev = b
            tip = bones[names[-1]].tail.copy()
            # Keep the switch above the span, away from the end effector.
            origin = tip + Vector((-.5, 0, .85)) * width
            origin.x += max(-width, min(width, (bones[names[0]].head.x - tip.x) * .5))
            for role in ROLES:
                if role == "Pole" and not pole:
                    continue
                b = bones.new("CTRL-IK-" + role + "-" + names[-1])
                created[role] = b.name
                b.parent, b.use_deform = parent, False
                b.head = origin if role in ("Guide", "Slider") else tip
                b.tail = b.head + Vector((0, width, 0))
        finally:
            bpy.ops.object.mode_set(mode='POSE')
        group = arm.data.collections.get(GROUP)
        if not group:
            group = arm.data.collections.new(GROUP)
            group[ID] = True
        parts = {k: arm.pose.bones[n] for k, n in created.items()}
        for role, pb in parts.items():
            pb[ID], pb[ROLE] = uid, role
            group.assign(pb.bone)
            for g in list(pb.bone.collections):
                if g != group:
                    g.unassign(pb.bone)
            pb.bone.hide = role.startswith("M")
        guide, slider = parts["Guide"], parts["Slider"]
        _style(guide, _rail(), 1, (.72, .90, 1.0))
        guide.bone.hide_select = True
        guide.lock_location = (True,) * 3
        _style(slider, fk._widget("Box"), .085, (1, .39, .12))
        slider.lock_location, slider[WIDTH] = (False, True, True), width
        stop = slider.constraints.new('LIMIT_LOCATION')
        stop.owner_space, stop.use_transform_limit = 'LOCAL', True
        stop.use_min_x = stop.use_max_x = True
        stop.max_x = width
        _style(parts["Target"], fk._widget("Globe"), .22, (.12, .98, .65))
        if pole:
            _style(parts["Pole"], fk._widget("Diamond"), .15, (1, .64, .13))
        chain = [arm.pose.bones[n] for n in names]
        for i, src in enumerate(chain):
            solver = parts[f"M{i}"]
            solver.rotation_mode = src.rotation_mode
            solver.matrix_basis = arm.convert_space(pose_bone=src, matrix=src.matrix,
                                                    from_space='POSE', to_space='LOCAL')
            _solve_axes(src, solver)
        ctx.view_layer.update()
        ik = parts[f"M{len(chain)-1}"].constraints.new('IK')
        ik.target, ik.subtarget = arm, parts["Target"].name
        ik.chain_count, ik.use_stretch, ik.use_tail = len(chain), False, True
        if pole:
            ik.pole_target, ik.pole_subtarget = arm, parts["Pole"].name
        _match(ctx, chain, parts)
        pairs = fk._pairs(arm)
        for i, src in enumerate(chain):
            src[ID] = uid
            _link(src, parts[f"M{i}"], slider, int(src.name in pairs), uid)
        arm.update_tag()
        ctx.view_layer.update()
        fk._select(arm, [slider.name])
    except Exception:
        _discard(arm, uid, list(created.values()))
        fk._select(arm, names)
        raise


def _descendants(root):
    queue = [(1, ch) for ch in root.children]
    while queue:
        depth, child = queue.pop()
        yield depth, child
        queue.extend((depth + 1, ch) for ch in child.children)


def _problem(ctx, chain):
    if not chain or len(chain) > 255:
        return NEED
    arm = ctx.object
    group = arm.data.collections.get(GROUP)
    if ((group and not fk._visible(group)) or
            any(g.is_solo for g in arm.data.collections_all)):
        return "Show and unlock the target bones first."
    pairs = fk._pairs(arm)
    for b in chain:
        pair = pairs.get(b.name)
        if (b.get(ID) or b.get(fk._TAG) or fk._animated(b) or all(b.lock_rotation)
                or (pair and (fk._animated(pair[1]) or b.constraints[0] != pair[2]))
                or any(c.type in {'IK', 'SPLINE_IK'} for c in b.constraints)
                or (chain[-1] == b and any(c.type == 'IK' and (not c.chain_count or c.chain_count > depth)
                                          for depth, child in _descendants(b) for c in child.constraints))):
            return INVALID
    return None


class BF_OT_create_ik_chain(fk._TranslatedTip, Operator):
    bl_idname = "boneforge.create_ik_chain"
    bl_label = "Create IK/FK"
    bl_description = "Place a target at the last tail and keep the current FK pose"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not fk._editable(context):
            cls.poll_message_set(T("Use one editable, single-user armature in Pose Mode."))
            return False
        why = _problem(context, _sources(context))
        if why:
            cls.poll_message_set(T(why))
        return not why

    def execute(self, context):
        _make(context, _sources(context))
        return {'FINISHED'}


def _safe(arm, uid, chain, parts):
    expected = {"Target", "Slider", "Guide"} | {f"M{i}" for i in range(len(chain))}
    if (len(chain) < 2 or set(parts) - {"Pole"} != expected
            or any(p.parent != prev for prev, p in zip(chain, chain[1:]))):
        return False
    allowed = set()
    drivers = set()
    for i, src in enumerate(chain):
        link = src.constraints.get(LINK + uid)
        if not link or link.type != 'COPY_ROTATION' or link.target != arm or link.subtarget != parts[f"M{i}"].name:
            return False
        allowed.add(link)
        drivers.add(link.path_from_id("influence"))
    for role, pb in parts.items():
        if (fk._animated(pb) or pb.bone.use_deform or
                any(ch not in parts.values() for ch in pb.children)):
            return False
        expect = 'LIMIT_LOCATION' if role == "Slider" else 'IK' if role == f"M{len(chain)-1}" else None
        if [c.type for c in pb.constraints] != ([expect] if expect else []):
            return False
        allowed.update(pb.constraints)
    ik = parts[f"M{len(chain)-1}"].constraints[0]
    if (ik.target != arm or ik.subtarget != parts["Target"].name or ik.chain_count != len(chain)
            or ("Pole" in parts and (ik.pole_target != arm or ik.pole_subtarget != parts["Pole"].name))):
        return False
    names = {b.name for b in parts.values()}
    for obj in bpy.data.objects:
        if obj.parent == arm and obj.parent_bone in names:
            return False
        if obj.animation_data:
            for fc in obj.animation_data.drivers:
                if obj == arm and fc.data_path in drivers:
                    continue
                for var in fc.driver.variables:
                    if any(t.id == arm and (t.bone_target in names or
                           any(t.data_path.startswith(pb.path_from_id()) for pb in parts.values()))
                           for t in var.targets):
                        return False
        for owner in [obj, *(obj.pose.bones if obj.pose else [])]:
            if getattr(owner, "custom_shape_transform", None) in parts.values():
                return False
            for c in owner.constraints:
                if c in allowed:
                    continue
                if (any(getattr(t, "target", None) == arm and getattr(t, "subtarget", "") in names
                        for t in [c, *getattr(c, "targets", ())]) or
                        (getattr(c, "pole_target", None) == arm and c.pole_subtarget in names)):
                    return False
    return True


ACTIONS = {
    "FK": "FK", "IK": "IK", "Match": "Match Target to FK", "Snap": "Match FK to IK",
    "Target": "Select Target", "Pole": "Select Pole", "Slider": "Select Switch",
    "Source": "Select FK", "Remove": "Remove IK/FK",
}


class BF_OT_ik_chain_action(Operator):
    bl_idname = "boneforge.ik_chain_action"
    bl_label = "IK/FK"
    bl_options = {'REGISTER', 'UNDO'}

    action: bpy.props.EnumProperty(items=[(k, v, v) for k, v in ACTIONS.items()],
                                   options={'HIDDEN', 'SKIP_SAVE'}, description="IK/FK")

    @classmethod
    def description(cls, context, properties):
        tips = {"Snap": "Copy the IK rotations to FK and switch to FK",
                "Remove": "Return to FK and remove this chain's IK helpers",
                "Match": "Move the target to the current tip in FK",
                "IK": "Use the current IK target", "FK": "Return to the stored FK pose"}
        return T(tips.get(properties.action, ACTIONS.get(properties.action, "IK/FK")))

    @classmethod
    def poll(cls, context):
        if not _active(context):
            cls.poll_message_set(T("Select an IK/FK chain."))
            return False
        return True

    def execute(self, context):
        arm, uid = context.object, _active(context)
        chain, parts = _parts(arm, uid)
        k = self.action
        if not chain or not {"Slider", "Target"} <= parts.keys() or (k == "Pole" and k not in parts):
            self.report({'WARNING'}, T(BUSY))
            return {'CANCELLED'}
        slider = parts["Slider"]
        if not slider.get(WIDTH):
            self.report({'WARNING'}, T(BUSY))
            return {'CANCELLED'}
        if k == "Remove":
            if not _safe(arm, uid, chain, parts):
                self.report({'WARNING'}, T(BUSY))
                return {'CANCELLED'}
            names = [p.name for p in chain]
            _discard(arm, uid, [p.name for p in parts.values()])
            group = arm.data.collections.get(GROUP)
            if group and not group.bones and not group.children and group.get(ID):
                arm.data.collections.remove(group)
            fk._select(arm, names)
        elif k == "Snap":
            if slider.location.x < slider[WIDTH] * .99999:
                self.report({'WARNING'}, T("Switch to IK first."))
                return {'CANCELLED'}
            pairs = fk._pairs(arm)
            for b in chain:
                dst = pairs[b.name][1] if b.name in pairs else b
                local = arm.convert_space(pose_bone=b, matrix=b.matrix, from_space='POSE', to_space='LOCAL')
                _, rot, _ = local.decompose()
                if dst.rotation_mode == 'QUATERNION':
                    dst.rotation_quaternion = rot
                elif dst.rotation_mode == 'AXIS_ANGLE':
                    axis, angle = rot.to_axis_angle()
                    dst.rotation_axis_angle = (angle, *axis)
                else:
                    dst.rotation_euler = rot.to_euler(dst.rotation_mode, dst.rotation_euler)
            slider.location.x = 0
            context.view_layer.update()
        elif k == "Match":
            if abs(slider.location.x) > .000001 or ("Pole" in parts and "M1" not in parts):
                self.report({'WARNING'}, T("Switch to FK first."))
                return {'CANCELLED'}
            _match(context, chain, parts)
        else:
            pairs = fk._pairs(arm)
            if k in ("FK", "Source"):
                picks = [pairs[b.name][1] if b.name in pairs else b for b in chain]
            else:
                picks = [parts["Target" if k == "IK" else k]]
            if any(b.bone.hide or b.bone.hide_select or (b.bone.collections and
                   not any(fk._visible(g) for g in b.bone.collections)) for b in picks):
                self.report({'WARNING'}, T("Show and unlock the target bones first."))
                return {'CANCELLED'}
            if k in ("FK", "IK"):
                slider.location.x = slider[WIDTH] if k == "IK" else 0
                context.view_layer.update()
            fk._select(arm, [b.name for b in picks])
        return {'FINISHED'}


def _action(layout, k):
    layout.operator(BF_OT_ik_chain_action.bl_idname, text=T(ACTIONS[k])).action = k


class BF_PT_sb_ik_chain(Panel):
    bl_idname = "BF_PT_sb_ik_chain"
    bl_label = " "
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'BoneCraft'
    bl_parent_id = 'BF_PT_sb_setup'
    bl_order = 2
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text=T("IK/FK Creator"))

    def draw(self, context):
        layout = self.layout
        uid = _active(context)
        if not uid:
            chain = _sources(context) if fk._editable(context) else []
            why = _problem(context, chain) if fk._editable(context) else "Use one editable, single-user armature in Pose Mode."
            draw_wrapped(layout, context, T(why) if why else chain[0].name + " → " + chain[-1].name)
            layout.operator(BF_OT_create_ik_chain.bl_idname, text=T("Create IK/FK"))
            return
        chain, parts = _parts(context.object, uid)
        if not chain or "Slider" not in parts or not parts["Slider"].get(WIDTH) or "Target" not in parts:
            draw_wrapped(layout, context, T(BUSY))
            return
        draw_wrapped(layout, context, chain[0].name + " → " + chain[-1].name)
        s = parts["Slider"]
        mix = round(max(0, min(1, s.location.x / s[WIDTH])), 5)
        row = layout.row(align=True)
        for key in ("FK", "IK"):
            row.operator(BF_OT_ik_chain_action.bl_idname, text=key,
                         depress=mix == int(key == "IK")).action = key
        layout.progress(factor=mix, text=f"IK {mix:.0%}")
        _action(layout, "Slider")
        _action(layout, "Target")
        if "Pole" in parts:
            _action(layout, "Pole")
        _action(layout, "Source")
        if mix < .00001:
            _action(layout, "Match")
        elif mix >= .99999:
            _action(layout, "Snap")
        if not context.object.show_in_front:
            layout.prop(context.object, "show_in_front", text=T("In Front"))
        if not context.object.data.show_bone_custom_shapes:
            layout.prop(context.object.data, "show_bone_custom_shapes")
        _action(layout, "Remove")


class BF_MT_ik_chain(Menu):
    bl_label = "IK/FK Creator"

    def draw(self, context):
        self.layout.operator(BF_OT_create_ik_chain.bl_idname, text=T("Create IK/FK"))
        uid = _active(context)
        if uid:
            _, parts = _parts(context.object, uid)
            for k in ACTIONS:
                if k != "Pole" or k in parts:
                    _action(self.layout, k)


def _menu(self, context):
    self.layout.menu("BF_MT_ik_chain", text=T("IK/FK Creator"))


def _shelf(self, context):
    if _active(context):
        from boneforge.core.access import draw_entries
        draw_entries(self.layout, context, [(BF_OT_ik_chain_action.bl_idname, k, icon, {"action": k})
                                           for k, icon in (("FK", "BONE_DATA"), ("IK", "CON_KINEMATIC"))])


_CLASSES = (BF_OT_create_ik_chain, BF_OT_ik_chain_action, BF_MT_ik_chain, BF_PT_sb_ik_chain)


def register():
    from boneforge.core.access import BC_PT_shelf_pose
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_pose.append(_menu)
    BC_PT_shelf_pose.append(_shelf)


def unregister():
    from boneforge.core.access import BC_PT_shelf_pose
    BC_PT_shelf_pose.remove(_shelf)
    bpy.types.VIEW3D_MT_pose.remove(_menu)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
