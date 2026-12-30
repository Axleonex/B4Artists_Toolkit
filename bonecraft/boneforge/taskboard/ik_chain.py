"""Hand-built chains. FK input -> local IK blend -> original joint constraints."""
from threading import current_thread, main_thread
from uuid import uuid4
import bpy
from bpy.types import Menu, Operator, Panel
from mathutils import Vector

from boneforge.i18n import T
from . import control_rig as fk, ik_preview, ik_picker
from .joint_presets import _selection

ID = "_bc_chain"
ROLE = "_bc_chain_role"
WIDTH = "_bc_chain_width"
GROUP = "BoneCraft IK"
LINK = "BC IK Blend "
NEED = "Select a parent chain of two or more bones."
OVERLAP = "Already rigged. Choose Edit Existing or select unused bones."
INVALID = "Select one unanimated chain without IK or fixed joints."
BUSY = "This chain is animated, edited or in use."
ROLES = ("Target", "Slider", "Pole", "Guide")


SCALE = "BC IK Scale "


_SHAPES = [(name, name, name) for name in ("Box", "Ring", "Diamond", "Globe", "Arrow", "Swivel")]
_SHAPES.append(("Mesh", "Custom Mesh", "Fit an independent wire copy of a mesh to this handle"))
_HANDLES = (("Slider", "knob", .085), ("Target", "target", .22), ("Pole", "pole", .15))
_STYLE_KEYS = ("labels", "fk_label", "ik_label", "label_size", "label_font", "vertical", "length",
               "offset", "angle", "snap", "color", "rail", "target", "elbow", "knob",
               "target_shape", "pole_shape", "knob_size", "target_size", "pole_size",
               "knob_mesh", "target_mesh", "pole_mesh")


def _mesh_only(self, obj):
    return obj.type == 'MESH'


def _style_update(field):
    """Only a selected, initialized slider can drive its own appearance."""
    def update(style, ctx):
        if current_thread() is not main_thread() or not style.live_appearance:
            return
        if not ctx or not isinstance(style.id_data, bpy.types.Object) or style.id_data != ctx.object:
            return
        uid = _active(ctx)
        if not uid:
            return
        chain, parts = _parts(ctx.object, uid)
        slider = parts.get("Slider")
        if (not slider or not slider.get("_bc_style_saved")
                or slider.bc_switch_style.as_pointer() != style.as_pointer()):
            return
        # A previously incomplete mesh choice can have other pending changes.
        changed = None if style.live_error else field
        try:
            why = _apply_appearance(ctx.object, uid, chain, parts, changed)
        except (ValueError, RuntimeError, ReferenceError) as exc:
            why = str(exc)
        if style.live_error != (why or ""):
            style.live_error = why or ""
    return update


class BF_PG_ik_setup(bpy.types.PropertyGroup):
    live_appearance: bpy.props.BoolProperty(
        name="Live Appearance", default=False, options=set(), update=_style_update(None),
        description="Apply pending edits and update this rig as you change its appearance")
    live_error: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    parents: bpy.props.BoolProperty(name="From Active Bone")
    count: bpy.props.IntProperty(name="Chain Length", default=2, min=2, max=255)
    endpoint: bpy.props.EnumProperty(name="Target", items=[
        ("TAIL", "Tail", "Reach the last tip"), ("HEAD", "Head", "End the chain before the last bone"),
        ("CURSOR", "3D Cursor", "Place the IK target at the cursor"),
        ("POINT", "Custom", "Armature coordinates")])
    position: bpy.props.FloatVectorProperty(name="Position", subtype='TRANSLATION')
    pole: bpy.props.EnumProperty(name="Pole", items=[("AUTO", "Auto", "Free two-bone chains"),
        ("ON", "Always", "Add an elbow guide"), ("OFF", "Off", "No pole")])
    distance: bpy.props.FloatProperty(name="Pole Distance", min=.02, default=.55)
    direction: bpy.props.EnumProperty(name="Direction", items=[(k, k, k) for k in
                                            ("Auto", "+X", "-X", "+Y", "-Y", "+Z", "-Z")])
    limits: bpy.props.BoolProperty(name="Respect Joint Limits", default=True)
    stretch: bpy.props.BoolProperty(name="Stretch", default=False)
    amount: bpy.props.FloatProperty(name="Stretch Weight", min=.001, max=1, default=.1)
    maximum: bpy.props.FloatProperty(name="Max Reach", min=1, max=10, default=1.25)
    volume: bpy.props.BoolProperty(name="Preserve Volume")
    vertical: bpy.props.BoolProperty(update=_style_update("vertical"), name="Vertical")
    length: bpy.props.FloatProperty(update=_style_update("length"), name="Length", min=.1, max=10, default=1)
    offset: bpy.props.FloatVectorProperty(update=_style_update("offset"), name="Offset", subtype='TRANSLATION')
    angle: bpy.props.FloatProperty(update=_style_update("angle"), name="Rotation", subtype='ANGLE')
    snap: bpy.props.BoolProperty(update=_style_update("snap"), name="Snap at 50%")
    labels: bpy.props.BoolProperty(update=_style_update("labels"), name="Show Labels", default=True)
    fk_label: bpy.props.StringProperty(update=_style_update("fk_label"), name="FK Label", default="FK",
        description="Text at the FK end of the switch. Leave empty to hide this end")
    ik_label: bpy.props.StringProperty(update=_style_update("ik_label"), name="IK Label", default="IK",
        description="Text at the IK end of the switch. Leave empty to hide this end")
    label_size: bpy.props.FloatProperty(update=_style_update("label_size"), name="Label Size", default=1, min=.1, max=5)
    label_font: bpy.props.PointerProperty(update=_style_update("label_font"), name="Font", type=bpy.types.VectorFont,
        description="Use a loaded font or leave blank for the built-in font")
    knob: bpy.props.EnumProperty(update=_style_update("knob"), name="Switch Shape", items=_SHAPES, default="Box")
    target_shape: bpy.props.EnumProperty(update=_style_update("target_shape"), name="Target Shape", items=_SHAPES, default="Globe")
    pole_shape: bpy.props.EnumProperty(update=_style_update("pole_shape"), name="Pole Shape", items=_SHAPES, default="Diamond")
    knob_mesh: bpy.props.PointerProperty(update=_style_update("knob_mesh"), name="Mesh", type=bpy.types.Object, poll=_mesh_only)
    target_mesh: bpy.props.PointerProperty(update=_style_update("target_mesh"), name="Mesh", type=bpy.types.Object, poll=_mesh_only)
    pole_mesh: bpy.props.PointerProperty(update=_style_update("pole_mesh"), name="Mesh", type=bpy.types.Object, poll=_mesh_only)
    knob_size: bpy.props.FloatProperty(update=_style_update("knob_size"), name="Switch Size", min=.05, max=10, default=1)
    target_size: bpy.props.FloatProperty(update=_style_update("target_size"), name="Target Size", min=.05, max=10, default=1)
    pole_size: bpy.props.FloatProperty(update=_style_update("pole_size"), name="Pole Size", min=.05, max=10, default=1)
    color: bpy.props.FloatVectorProperty(update=_style_update("color"), name="Switch", subtype='COLOR', min=0, max=1, default=(1,.39,.12))
    rail: bpy.props.FloatVectorProperty(update=_style_update("rail"), name="Guide", subtype='COLOR', min=0, max=1, default=(.72,.9,1))
    target: bpy.props.FloatVectorProperty(update=_style_update("target"), name="IK", subtype='COLOR', min=0, max=1, default=(.12,.98,.65))
    elbow: bpy.props.FloatVectorProperty(update=_style_update("elbow"), name="Pole", subtype='COLOR', min=0, max=1, default=(1,.64,.13))


def _handle_options(layout, opts, key, title):
    shape = "knob" if key == "knob" else key + "_shape"
    layout.prop(opts, shape, text=T(title))
    if getattr(opts, shape) == "Mesh":
        layout.prop(opts, key + "_mesh", text=T("Mesh"))
    layout.prop(opts, key + "_size", text=T("Size"))


def _switch_panel(layout, opts, parts=None):
    head, body = layout.panel("bc_slider_style" if parts else "bc_ik_new_style", default_closed=True)
    head.label(text=T("Edit Switch Appearance" if parts else "Customize Switch"))
    if not body:
        return
    if parts and not parts["Slider"].get("_bc_style_saved"):
        _action(body, "Load")
        return
    body.prop(opts, "labels", text=T("Show Labels"))
    if opts.labels:
        body.prop(opts, "fk_label", text=T("FK Label"))
        body.prop(opts, "ik_label", text=T("IK Label"))
        body.prop(opts, "label_size", text=T("Label Size"))
        body.prop(opts, "label_font", text=T("Font"))
    _handle_options(body, opts, "knob", "Switch Shape")
    head, settings = body.panel("bc_switch_placement", default_closed=True)
    head.label(text=T("Placement and Colors"))
    if settings:
        for key in ("vertical", "length", "offset", "angle", "color", "rail"):
            settings.prop(opts, key)
    body.prop(opts, "snap")
    return True


def _style_problem(opts, pole, parts=None):
    for role, key, _ in _HANDLES:
        if role == "Pole" and not pole:
            continue
        field = "knob" if key == "knob" else key + "_shape"
        if getattr(opts, field) == "Mesh":
            src = getattr(opts, key + "_mesh")
            if not src and parts and _saved_copy(parts[role]):
                continue
            if not src or src.type != 'MESH' or not src.data.edges or not any(
                    (src.data.vertices[e.vertices[0]].co - src.data.vertices[e.vertices[1]].co).length > 1e-8
                    for e in src.data.edges):
                return T("Choose a mesh with edges.")
    return None


def _saved_copy(bone):
    # A label-only edit still works after deletion of the original mesh template.
    obj = bone.custom_shape
    return obj if obj and obj.type == 'MESH' and obj.get("_bc_switch_copy") else None


def _copy_style(slider, opts):
    style = slider.bc_switch_style
    for key in _STYLE_KEYS:
        if key.endswith("_mesh"):
            role = key[:-5]
            if getattr(opts, "knob" if role == "knob" else role + "_shape") != "Mesh":
                continue
        setattr(style, key, getattr(opts, key))
    slider["_bc_style_saved"] = True
    return style


def _load_legacy(parts):
    """Seed an older switch from its own display, independent of creation settings."""
    guide, slider = parts["Guide"], parts["Slider"]
    opts = slider.bc_switch_style
    opts.labels = bool(guide.custom_shape and guide.custom_shape.get("_bc_labels", True))
    opts.snap = bool(slider.get("_bc_snap"))
    opts.offset, opts.angle, opts.length = guide.location, guide.rotation_euler.y, guide.scale.x
    opts.color, opts.rail = slider.color.custom.normal, guide.color.custom.normal
    opts.target = parts["Target"].color.custom.normal
    if "Pole" in parts:
        opts.elbow = parts["Pole"].color.custom.normal
    for role, key, scale in _HANDLES:
        if role not in parts:
            continue
        bone = parts[role]
        shape = bone.custom_shape
        if shape and shape.type == 'MESH':
            name = shape.get("_bc_fk_widget")
            if name not in {item[0] for item in _SHAPES}:
                name = "Mesh"
                setattr(opts, key + "_mesh", shape)
            setattr(opts, "knob" if key == "knob" else key + "_shape", name)
        setattr(opts, key + "_size", bone.custom_shape_scale_xyz.x / scale)
    slider["_bc_style_saved"] = True


def _tune(parts, opts, changed=None):
    from math import pi
    from .switch_labels import rail
    guide, slider = parts["Guide"], parts["Slider"]
    angle = opts.angle - (pi/2 if opts.vertical else 0)
    track = guide.custom_shape
    if changed in {None, "labels", "fk_label", "ik_label", "label_size", "label_font",
                   "angle", "vertical", "knob_size"}:
        track = rail(opts, angle if slider.parent == guide else guide.rotation_euler.y)
    shapes = {}
    for role, key, scale in _HANDLES:
        if role not in parts:
            continue
        field = "knob" if key == "knob" else key + "_shape"
        if changed is not None and changed not in {field, key + "_mesh"}:
            if changed == key + "_size":
                parts[role].custom_shape_scale_xyz = (scale * getattr(opts, changed),) * 3
            continue
        name = getattr(opts, field)
        if name == "Mesh":
            src = getattr(opts, key + "_mesh")
            if src:
                shape = fk._wire_copy(src.data, True)
                shape["_bc_switch_copy"] = True
            else:
                shape = _saved_copy(parts[role])
        else:
            shape = fk._widget(name)
        # Flat XY widgets would appear edge-on beside the guide in front view.
        flat = name in {"Diamond", "Ring", "Swivel"} or (
            name == "Mesh" and all(abs(v.co.z) < 1e-6 for v in shape.data.vertices))
        shapes[role] = shape, scale * getattr(opts, key + "_size"), flat
    old = {parts[role].custom_shape for role in ("Guide", *shapes) if parts[role].custom_shape}
    if guide.custom_shape != track:
        guide.custom_shape = track
    for role, (shape, size, flat) in shapes.items():
        parts[role].custom_shape = shape
        parts[role].custom_shape_rotation_euler = (pi/2 if flat else 0, 0, 0)
        parts[role].custom_shape_scale_xyz = (size,) * 3
    for obj in old:
        if (obj.type == "MESH" and not obj.users and not obj.library and not obj.users_collection and
                (obj.get("_bc_switch_copy") or obj.get("_bc_switch_text"))):
            mesh = obj.data
            bpy.data.objects.remove(obj)
            if not mesh.users and not mesh.library:
                bpy.data.meshes.remove(mesh)
    for role, key in (("Guide", "rail"), ("Slider", "color"), ("Target", "target"), ("Pole", "elbow")):
        if role in parts and changed in {None, key}:
            parts[role].color.custom.normal = getattr(opts, key)
    if slider.parent == guide and changed in {None, "vertical", "angle", "offset", "length"}:
        guide.rotation_mode = 'XYZ'
        guide.rotation_euler.y = angle
        guide.location = opts.offset
        guide.scale = (opts.length,)*3
    if changed in {None, "snap"}:
        slider["_bc_snap"] = opts.snap


def _apply_appearance(arm, uid, chain, parts, changed=None):
    slider = parts["Slider"]
    if not slider.get(WIDTH) or not _safe(arm, uid, chain, parts, baking=True):
        return T(BUSY)
    if not slider.get("_bc_style_saved"):
        _load_legacy(parts)
    style = slider.bc_switch_style
    if why := _style_problem(style, "Pole" in parts, parts):
        return why
    _tune(parts, style, changed)
    if changed in {None, "snap"}:
        paths = {c.path_from_id("influence") for p in chain for c in p.constraints
                 if c.name in (LINK + uid, SCALE + uid, "BC Volume " + uid)}
        for fc in (arm.animation_data.drivers if arm.animation_data else ()):
            if fc.data_path in paths:
                fc.driver.expression = _expression(slider)
    arm.update_tag()
    return None


def _expression(slider):
    width = slider[WIDTH]
    if slider.get("_bc_snap"):
        return f"1 if travel >= {width*.5!r} else 0"
    return f"min(1,max(0,travel/{width!r}))"


def _path(ctx):
    pairs = fk._pairs(ctx.object)
    selected = (pairs.get(p.name, (p,))[0] for p in _selection(ctx))
    opts = ctx.window_manager.bc_ik_setup
    bones = {p.name: p for p in selected}
    if opts.parents and bones:
        end = next(iter(bones.values()))
        items = [end, *end.parent_recursive][:opts.count]
        if len(items) != opts.count:
            return []
        bones = {p.name: p for p in items}
    chain = sorted(bones.values(), key=lambda b: len(b.parent_recursive))
    if any(b.parent != a for a, b in zip(chain, chain[1:])):
        return []
    return chain


def _effective(path, opts):
    chain = path[:-1] if opts.endpoint == "HEAD" else path
    return chain if len(chain) >= 2 else []


def _sources(ctx):
    return _effective(_path(ctx), ctx.window_manager.bc_ik_setup)


def _uses_pole(chain, mode):
    return bool(chain) and (mode == "ON" or (mode == "AUTO" and len(chain) == 2
                            and not any(any(b.lock_rotation) for b in chain)))


def _mix(slider):
    fraction = max(0, min(1, slider.location.x / slider[WIDTH]))
    return float(fraction >= .5) if slider.get("_bc_snap") else round(fraction, 5)


def _active(ctx):
    if not fk._editable(ctx) or not _selection(ctx):
        return None
    pb = ctx.active_pose_bone
    if pb.get(fk._TAG):
        pb = fk._pairs(ctx.object).get(pb.name, (pb,))[0]
    return pb.get(ID)


def _parts(arm, uid):
    members = [b for b in arm.pose.bones if b.get(ID) == uid]
    helpers = {b.get(ROLE): b for b in members if b.get(ROLE)}
    return sorted((b for b in members if not b.get(ROLE)),
                  key=lambda b: len(b.parent_recursive)), helpers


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
    for ax in 'xyz':
        setattr(solver, "use_ik_limit_" + ax, getattr(src, "use_ik_limit_" + ax))
        for side in ("ik_min_", "ik_max_"):
            setattr(solver, side+ax, getattr(src, side+ax))
    for axis, locked in zip("xyz", src.lock_rotation):
        setattr(solver, "lock_ik_" + axis, locked or getattr(src, "lock_ik_" + axis))
    for c in src.constraints:
        if c.type != 'LIMIT_ROTATION' or c.owner_space != 'LOCAL' or c.mute or c.influence != 1:
            continue
        if any(x.type == 'COPY_ROTATION' and not x.name.startswith(LINK) for x in src.constraints):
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


def _pole_settings(target, distance, direction):
    # Each rig owns an independent draft, separate from Create New.
    draft = target.bc_switch_style
    draft.distance, draft.direction = distance, direction
    target["_bc_pole_settings"] = True


def _bend(chain, slider):
    start, end = chain[0].head, chain[-1].tail
    v = (end - start).normalized()
    offset = chain[1].head - start
    direction = offset - v * offset.dot(v)
    if direction.length < .00001:
        direction = v.orthogonal()
    axis = slider.get("_bc_dir", "Auto")
    if axis != "Auto":
        direction = Vector()
        direction["XYZ".index(axis[-1])] = 1 if axis.startswith("+") else -1
    return chain[1].head + direction.normalized() * sum(b.length for b in chain) * slider.get("_bc_dist", .55)


def _move_to(pb, point):
    mat = pb.matrix.copy()
    mat.translation = point
    pb.matrix = mat


def _match(ctx, chain, parts):
    _move_to(parts["Target"], chain[-1].tail)
    if "Pole" in parts:
        from boneforge.advanced_rigging.control_layer import compute_pole_angle
        pole = _bend(chain, parts.get("Slider", parts["Target"]))
        _move_to(parts["Pole"], pole)
        con = parts[f"M{len(chain)-1}"].constraints[0]
        con.pole_angle = -compute_pole_angle(chain[0], chain[-1].tail, pole)
    ctx.view_layer.update()


def _link(src, solver, slider, index, uid, scale=False):
    link = src.constraints.new('COPY_SCALE' if scale else 'COPY_ROTATION')
    link.name = (SCALE if scale else LINK) + uid
    link.target, link.subtarget = src.id_data, solver.name
    link.owner_space = link.target_space = 'LOCAL'
    link.influence = 0 if slider else 1
    src.constraints.move(len(src.constraints)-1, index)
    if slider:
        _drive(link, src, slider)


def _drive(link, src, slider):
    driver = link.driver_add("influence").driver
    var = driver.variables.new()
    var.name, var.type = "travel", 'TRANSFORMS'
    v = var.targets[0]
    v.id, v.bone_target = src.id_data, slider.name
    v.transform_type, v.transform_space = 'LOC_X', 'LOCAL_SPACE'
    # A simple expression works with automatic Python execution disabled.
    driver.expression = _expression(slider)


def _discard(arm, uid, names):
    for src in arm.pose.bones:
        if src.get(ID) != uid or src.get(ROLE):
            continue
        for prefix in (LINK, SCALE, "BC Volume "):
            link = src.constraints.get(prefix + uid)
            if link:
                link.driver_remove("influence")
                src.constraints.remove(link)
        del src[ID]
    if names:
        fk._delete_bones(arm, names)


def _make(ctx, chain, *, switch=True, quick=False):
    arm = ctx.object
    uid = uuid4().hex[:16]
    names = [b.name for b in chain]
    width = sum(b.length for b in chain) * .23
    opts = ctx.window_manager.bc_ik_setup
    # Quick buttons always reach the selected tip with rigid links, regardless
    # of a previous advanced operation's target, stretch or chain settings.
    stretch = not quick and opts.stretch
    pole_mode = "AUTO" if quick else opts.pole
    pole = _uses_pole(chain, pole_mode)
    if switch and (why := _style_problem(opts, pole)):
        raise ValueError(why)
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
            for role in (ROLES if switch else ("Target", "Pole")):
                if role == "Pole" and not pole:
                    continue
                b = bones.new("CTRL-IK-" + role + "-" + names[-1])
                created[role] = b.name
                b.parent, b.use_deform = parent, False
                b.head = origin if role in ("Guide", "Slider") else tip
                b.tail = b.head + Vector((0, width, 0))
            if switch:
                bones[created["Slider"]].parent = bones[created["Guide"]]
            if stretch:
                base = bones.new("MCH-IK-Anchor")
                base.head = bones[names[0]].head
                base.tail = base.head + Vector((0, width, 0))
                base.parent, base.use_deform = parent, False
                created["Mount"] = base.name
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
            if hasattr(pb, "hide"):
                pb.hide = role.startswith("M")
            else:
                pb.bone.hide = role.startswith("M")
        slider = None
        if switch:
            guide, slider = parts["Guide"], parts["Slider"]
            _style(guide, None, 1, (.72, .90, 1.0))
            guide.bone.hide_select = True
            guide.lock_location = (True,) * 3
            _style(slider, None, .085, (1, .39, .12))
            slider.lock_location, slider[WIDTH] = (False, True, True), width
            stop = slider.constraints.new('LIMIT_LOCATION')
            stop.owner_space, stop.use_transform_limit = 'LOCAL', True
            stop.use_min_x = stop.use_max_x = True
            stop.max_x = width
        _style(parts["Target"], None if switch else fk._widget("Globe"), .22, (.12, .98, .65))
        if pole:
            _style(parts["Pole"], None if switch else fk._widget("Diamond"), .15, (1, .64, .13))
            _pole_settings(parts["Target"], opts.distance, opts.direction)
        if switch:
            slider["_bc_dist"], slider["_bc_dir"] = opts.distance, opts.direction
            _tune(parts, _copy_style(slider, opts))
        else:
            parts["Target"][SOLO] = True
        chain = [arm.pose.bones[n] for n in names]
        for i, src in enumerate(chain):
            solver = parts[f"M{i}"]
            solver.rotation_mode = src.rotation_mode
            solver.matrix_basis = arm.convert_space(pose_bone=src, matrix=src.matrix,
                                                    from_space='POSE', to_space='LOCAL')
            if quick or opts.limits:
                _solve_axes(src, solver)
            if stretch:
                solver.ik_stretch = opts.amount
        if stretch:
            cap = parts["Target"].constraints.new("LIMIT_DISTANCE")
            cap.name = "BC Reach"
            cap.target, cap.subtarget = arm, parts["Mount"].name
            cap.owner_space = cap.target_space = 'POSE'
            cap.distance = sum(b.bone.length for b in chain) * opts.maximum
            cap.limit_mode = 'LIMITDIST_INSIDE'
        ctx.view_layer.update()
        ik = parts[f"M{len(chain)-1}"].constraints.new('IK')
        ik.target, ik.subtarget = arm, parts["Target"].name
        ik.chain_count, ik.use_stretch, ik.use_tail = len(chain), stretch, True
        if pole:
            ik.pole_target, ik.pole_subtarget = arm, parts["Pole"].name
        _match(ctx, chain, parts)
        if not quick and opts.endpoint == "CURSOR":
            _move_to(parts["Target"], arm.matrix_world.inverted_safe() @ ctx.scene.cursor.location)
        elif not quick and opts.endpoint == "POINT":
            _move_to(parts["Target"], Vector(opts.position))
        pairs = fk._pairs(arm)
        for i, src in enumerate(chain):
            src[ID] = uid
            index = int(src.name in pairs)
            _link(src, parts[f"M{i}"], slider, index, uid)
            if stretch:
                _link(src, parts[f"M{i}"], slider, index+1, uid, scale=True)
                if opts.volume:
                    volume = src.constraints.new("MAINTAIN_VOLUME")
                    volume.name = "BC Volume " + uid
                    volume.owner_space = 'LOCAL'
                    volume.free_axis = 'SAMEVOL_Y'
                    src.constraints.move(len(src.constraints)-1, index+2)
                    _drive(volume, src, slider)
        arm.update_tag()
        ctx.view_layer.update()
        fk._select(arm, [slider.name if switch else parts["Target"].name])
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
    if any(b.get(ID) for b in chain):
        return OVERLAP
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
        if (b.get(fk._TAG) or fk._animated(b) or all(b.lock_rotation)
                or (pair and (fk._animated(pair[1]) or b.constraints[0] != pair[2]))
                or any(c.type in {'IK', 'SPLINE_IK'} for c in b.constraints)
                or (chain[-1] == b and any(c.type == 'IK' and (not c.chain_count or c.chain_count > depth)
                                          for depth, child in _descendants(b) for c in child.constraints))):
            return INVALID
    return None


SOLO = "_bc_target_only"
SOLO_ACTIONS = {"Target", "Pole", "Remove", "LoadPole", "Refresh", "Recalc", "Plus", "Minus", "Flip", "Reset"}


def _quick_sources(ctx):
    """One selected tip implies its parent. Multiple picks specify the exact span."""
    if not fk._editable(ctx):
        return []
    pairs = fk._pairs(ctx.object)
    selected = [pairs.get(b.name, (b,))[0] for b in _selection(ctx)]
    chain = sorted(set(selected), key=lambda b: len(b.parent_recursive))
    if len(chain) == 1 and chain[0].parent and len(selected) == 1:
        chain.insert(0, chain[0].parent)
    if len(chain) < 2 or any(b.parent != a for a, b in zip(chain, chain[1:])):
        return []
    return chain


def _quick_problem(ctx, chain, combined):
    if not fk._editable(ctx):
        return "Use one editable, single-user armature in Pose Mode."
    if not chain:
        return "Select an end bone with a parent or select consecutive bones."
    why = _problem(ctx, chain)
    if why:
        return why
    arm = ctx.object
    group = arm.data.collections.get("BoneCraft FK")
    if combined and group and not fk._visible(group):
        return "Show and unlock the target bones first."
    pairs = fk._pairs(arm)
    for b in chain:
        pair = pairs.get(b.name)
        if not pair and any(c.name.startswith(fk._LINK) for c in b.constraints):
            return INVALID
        if pair:
            ctrl, link = pair[1:]
            if link.mute or link.influence != 1 or ctrl.constraints or link.mix_mode != 'REPLACE':
                return INVALID
            if combined and (getattr(ctrl, "hide", ctrl.bone.hide) or ctrl.bone.hide_select):
                return "Show and unlock the target bones first."
    return None


def _quick_create(ctx, combined):
    arm = ctx.object
    chain = _quick_sources(ctx)
    why = _quick_problem(ctx, chain, combined)
    if why:
        raise ValueError(T(why))
    original = [b.name for b in _selection(ctx)]
    names = [p.name for p in chain]
    pairs = fk._pairs(arm)
    missing = [n for n in names if n not in pairs] if combined else []
    had_fk = arm.data.collections.get("BoneCraft FK") is not None
    had_ik = arm.data.collections.get(GROUP) is not None
    added = []
    try:
        if missing:
            fk._build(arm, missing)
            added = missing
            ctx.view_layer.update()
        _make(ctx, [arm.pose.bones[n] for n in names], switch=combined, quick=True)
    except Exception:
        # Edit mode invalidates pose references. Roll back only links from this click.
        if added:
            pairs = fk._pairs(arm)
            drop = []
            for name in added:
                src, ctrl, link = pairs[name]
                drop.append(ctrl.name)
                src.constraints.remove(link)
            fk._delete_bones(arm, drop)
        for group_name, existed in (("BoneCraft FK", had_fk), (GROUP, had_ik)):
            group = arm.data.collections.get(group_name)
            if not existed and group and not group.bones and not group.children:
                arm.data.collections.remove(group)
        fk._select(arm, original)
        raise
    return names


class _QuickHandle(fk._TranslatedTip):
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        why = _quick_problem(context, _quick_sources(context), cls.combined)
        if why:
            cls.poll_message_set(T(why))
        return not why

    def execute(self, context):
        try:
            names = _quick_create(context, self.combined)
        except (RuntimeError, ValueError, KeyError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if self.combined and fk._direct(context):
            context.window_manager.bc_handles.method = "Create Control Bones"
        self.report({'INFO'}, f"{T(self.bl_label)} · {names[0]} → {names[-1]}")
        return {'FINISHED'}


class BF_OT_add_ik_handle(_QuickHandle, Operator):
    bl_idname = "boneforge.add_ik_handle"
    bl_label = "Add IK Handle"
    bl_description = "Move the tip with one target. Select a chain or just the last bone for two joints"
    combined = False


class BF_OT_add_ik_fk_handles(_QuickHandle, Operator):
    bl_idname = "boneforge.add_ik_fk_handles"
    bl_label = "Add IK/FK Handles"
    bl_description = "Create missing FK handles, an IK target and a switch. Start in FK"
    combined = True


class BF_OT_create_ik_chain(fk._TranslatedTip, Operator):
    bl_idname = "boneforge.create_ik_chain"
    bl_label = "Create IK/FK Rig"
    bl_description = "Create an IK target and viewport switch while keeping the current FK pose"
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
        try:
            _make(context, _sources(context))
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def _safe(arm, uid, chain, parts, baking=False):
    expected = {"Target"} | {f"M{i}" for i in range(len(chain))}
    if not (parts.get("Target") and parts["Target"].get(SOLO)):
        expected.update(("Slider", "Guide"))
    if (len(chain) < 2 or set(parts) - {"Pole", "Mount"} != expected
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
        if "Mount" in parts:
            volume = src.constraints.get("BC Volume " + uid)
            if volume and volume.type != 'MAINTAIN_VOLUME':
                return False
            scale = src.constraints.get(SCALE + uid)
            if not scale or scale.type != 'COPY_SCALE' or scale.target != arm or scale.subtarget != link.subtarget:
                return False
            for c in (scale, src.constraints.get("BC Volume " + uid)):
                if c:
                    allowed.add(c)
                    drivers.add(c.path_from_id("influence"))
    if "Mount" in parts:
        cap = parts["Target"].constraints.get("BC Reach")
        if not cap or cap.type != 'LIMIT_DISTANCE' or cap.target != arm or cap.subtarget != parts["Mount"].name:
            return False
    for role, pb in parts.items():
        if ((not baking and fk._animated(pb)) or pb.bone.use_deform or
                any(ch not in parts.values() for ch in pb.children)):
            return False
        expect = 'LIMIT_LOCATION' if role == "Slider" else 'IK' if role == f"M{len(chain)-1}" else None
        if role == "Target" and "Mount" in parts:
            expect = 'LIMIT_DISTANCE'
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
    "Load": "Edit Switch Style", "Style": "Apply Switch Style",
    "Refresh": "Refresh Solver", "Recalc": "Recalculate Pole",
    "Plus": "+90°", "Minus": "−90°", "Flip": "180°", "Reset": "Reset Pole",
    "Source": "Select FK", "Remove": "Remove IK/FK",
    "MatchIK": "Match Tip → IK", "LoadPole": "Load Guide Settings",
}


def _selectable(b):
    return not (getattr(b, "hide", b.bone.hide) or b.bone.hide_select or
                (b.bone.collections and not any(fk._visible(g) for g in b.bone.collections)))


class BF_OT_ik_chain_action(Operator):
    bl_idname = "boneforge.ik_chain_action"
    bl_label = "IK/FK"
    bl_options = {'REGISTER', 'UNDO'}

    action: bpy.props.EnumProperty(items=[(k, v, v) for k, v in ACTIONS.items()],
                                   options={'HIDDEN', 'SKIP_SAVE'}, description="IK/FK")

    @classmethod
    def description(cls, context, properties):
        if properties.action == "Remove" and (uid := _active(context)):
            _, parts = _parts(context.object, uid)
            if parts.get("Target") and parts["Target"].get(SOLO):
                return T("Remove IK Handle")
        tips = {"Snap": "Copy the IK rotations to FK and switch to FK",
                "Remove": "Return to FK and remove this chain's IK helpers",
                "MatchIK": "Align the target with the current tip and switch to IK. Check the bend.",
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
        solo = parts.get("Target") and parts["Target"].get(SOLO)
        if solo and k not in SOLO_ACTIONS:
            self.report({'WARNING'}, T("This handle uses IK only."))
            return {'CANCELLED'}
        if not chain or "Target" not in parts or (k == "Pole" and k not in parts):
            self.report({'WARNING'}, T(BUSY))
            return {'CANCELLED'}
        slider = parts["Target"] if solo else parts.get("Slider")
        if not slider or (not solo and not slider.get(WIDTH)):
            self.report({'WARNING'}, T(BUSY))
            return {'CANCELLED'}
        if k == "LoadPole":
            if "Pole" not in parts or parts["Target"].get("_bc_pole_settings"):
                return {'CANCELLED'}
            _pole_settings(parts["Target"], slider.get("_bc_dist", .55), slider.get("_bc_dir", "Auto"))
            return {'FINISHED'}
        if k == "Load":
            if "Guide" not in parts or slider.get("_bc_style_saved"):
                return {'CANCELLED'}
            _load_legacy(parts)
            return {'FINISHED'}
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
        elif k == "Style":
            if why := _apply_appearance(arm, uid, chain, parts):
                self.report({'WARNING'}, why)
                return {'CANCELLED'}
            if slider.parent != parts["Guide"]:
                self.report({'INFO'}, T("Legacy switch keeps its track placement."))
            slider.bc_switch_style.live_error = ""
            context.view_layer.update()
        elif k in {"Refresh", "Recalc", "Plus", "Minus", "Flip", "Reset"}:
            from math import pi
            if not _safe(arm, uid, chain, parts, baking=True):
                self.report({'WARNING'}, T(BUSY))
                return {'CANCELLED'}
            ik = parts[f"M{len(chain)-1}"].constraints[0]
            if k == "Refresh":
                for i, src in enumerate(chain):
                    _solve_axes(src, parts[f"M{i}"])
            elif "Pole" not in parts:
                return {'CANCELLED'}
            elif k == "Recalc":
                from boneforge.advanced_rigging.control_layer import compute_pole_angle
                target = parts["Target"]
                if not target.get("_bc_pole_settings"):
                    _pole_settings(target, slider.get("_bc_dist", .55), slider.get("_bc_dir", "Auto"))
                opts = target.bc_switch_style
                slider["_bc_dist"], slider["_bc_dir"] = opts.distance, opts.direction
                pole = _bend(chain, slider)
                _move_to(parts["Pole"], pole)
                ik.pole_angle = -compute_pole_angle(chain[0], chain[-1].tail, pole)
            else:
                delta = {"Plus": pi/2, "Minus": -pi/2, "Flip": pi, "Reset": -ik.pole_angle}
                ik.pole_angle = (ik.pole_angle + delta[k] + pi) % (2*pi) - pi
            arm.update_tag()
            context.view_layer.update()
        elif k == "Snap":
            if _mix(slider) != 1:
                self.report({'WARNING'}, T("Switch to IK first."))
                return {'CANCELLED'}
            pairs = fk._pairs(arm)
            for b in chain:
                dst = pairs[b.name][1] if b.name in pairs else b
                local = arm.convert_space(pose_bone=b, matrix=b.matrix, from_space='POSE', to_space='LOCAL')
                _, rot, scale = local.decompose()
                if "Mount" in parts:
                    dst.scale = scale
                if dst.rotation_mode == 'QUATERNION':
                    dst.rotation_quaternion = rot
                elif dst.rotation_mode == 'AXIS_ANGLE':
                    axis, angle = rot.to_axis_angle()
                    dst.rotation_axis_angle = (angle, *axis)
                else:
                    dst.rotation_euler = rot.to_euler(dst.rotation_mode, dst.rotation_euler)
            slider.location.x = 0
            context.view_layer.update()
        else:
            if k in {"Match", "MatchIK"}:
                if _mix(slider) != 0:
                    self.report({'WARNING'}, T("Switch to FK first."))
                    return {'CANCELLED'}
                end = parts.get(f"M{len(chain)-1}")
                if not end or not end.constraints or end.constraints[0].type != 'IK':
                    self.report({'WARNING'}, T(BUSY))
                    return {'CANCELLED'}
                if k == "MatchIK" and not _selectable(parts["Target"]):
                    self.report({'WARNING'}, T("Show and unlock the target bones first."))
                    return {'CANCELLED'}
                _match(context, chain, parts)
                if k == "Match":
                    return {'FINISHED'}
                k = "IK"
            if k in ("FK", "Source"):
                pairs = fk._pairs(arm)
                picks = [pairs[b.name][1] if b.name in pairs else b for b in chain]
            else:
                picks = [parts["Target" if k == "IK" else k]]
            if not all(_selectable(b) for b in picks):
                self.report({'WARNING'}, T("Show and unlock the target bones first."))
                return {'CANCELLED'}
            if k in ("FK", "IK"):
                slider.location.x = slider[WIDTH] if k == "IK" else 0
                context.view_layer.update()
            fk._select(arm, [b.name for b in picks])
        return {'FINISHED'}


def _action(layout, k, label=None):
    layout.operator(BF_OT_ik_chain_action.bl_idname, text=T(label or ACTIONS[k])).action = k


def _solo_controls(layout, parts):
    _action(layout, "Target")
    if "Pole" in parts:
        _action(layout, "Pole")
    _action(layout, "Refresh")
    layout.operator(BF_OT_ik_chain_action.bl_idname, text=T("Remove IK Handle")).action = "Remove"


class BF_PT_sb_ik_chain(Panel):
    bl_idname = "BF_PT_sb_ik_chain"
    bl_label = " "
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'BoneCraft'
    bl_parent_id = 'BF_PT_sb_setup'
    bl_order = 0
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text=T("IK/FK Rigging"))

    def draw(self, context):
        from . import ik_panel
        ik_panel.draw(self.layout, context)


class BF_MT_ik_chain(Menu):
    bl_label = "IK/FK Rigging"

    def draw(self, context):
        self.layout.menu("BF_MT_ik_rigs", text=T("Active IK/FK Rig"))
        uid = _active(context)
        if not uid:
            ik_preview.toggle(self.layout, context)
            self.layout.operator(BF_OT_create_ik_chain.bl_idname, text=T("Create IK/FK Rig"))
        else:
            _, parts = _parts(context.object, uid)
            self.layout.operator("boneforge.pick_ik_rig", text=T("Select Rig")).select_all = True
            ik_preview.toggle(self.layout, context, existing=True)
            self.layout.operator("boneforge.rename_ik_rig", text=T("Rename Rig"))
            self.layout.operator("boneforge.bake_handles", text=T("Bake Rig")).chain_uid = uid
            if "Target" not in parts:
                return
            if "Pole" in parts and not parts["Target"].get("_bc_pole_settings"):
                _action(self.layout, "LoadPole")
            if parts["Target"].get(SOLO):
                _solo_controls(self.layout, parts)
                return
            if "Slider" not in parts or "Guide" not in parts:
                return
            ready = parts["Slider"].get("_bc_style_saved")
            if not parts["Slider"].get(WIDTH):
                return
            mix = _mix(parts["Slider"])
            for k in ACTIONS:
                if k == "LoadPole":
                    continue
                if (k in {"Match", "MatchIK"} and mix != 0) or (k == "Snap" and mix != 1):
                    continue
                if "Pole" not in parts and k in {"Recalc", "Minus", "Plus", "Flip", "Reset"}:
                    continue
                if (k == "Load" and ready) or (k == "Style" and not ready):
                    continue
                if k != "Pole" or k in parts:
                    _action(self.layout, k)


def _menu(self, context):
    self.layout.menu("BF_MT_ik_chain", text=T("IK/FK Rigging"))


def _shelf(self, context):
    uid = _active(context)
    if uid:
        _, parts = _parts(context.object, uid)
        if "Slider" not in parts:
            return
        from boneforge.core.access import draw_entries
        draw_entries(self.layout, context, [(BF_OT_ik_chain_action.bl_idname, k, icon, {"action": k})
                                           for k, icon in (("FK", "BONE_DATA"), ("IK", "CON_KINEMATIC"))])


_CLASSES = (*ik_picker.CLASSES, ik_preview.BF_OT_highlight_ik_chain, BF_OT_add_ik_handle,
             BF_OT_add_ik_fk_handles, BF_OT_create_ik_chain, BF_OT_ik_chain_action, BF_MT_ik_chain, BF_PT_sb_ik_chain)


def register():
    from boneforge.core.access import BC_PT_shelf_pose
    bpy.utils.register_class(BF_PG_ik_setup)
    bpy.types.PoseBone.bc_switch_style = bpy.props.PointerProperty(type=BF_PG_ik_setup)
    bpy.types.WindowManager.bc_ik_setup = bpy.props.PointerProperty(type=BF_PG_ik_setup)
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.app.handlers.load_pre.append(ik_picker.clear)
    bpy.types.VIEW3D_MT_pose.append(_menu)
    BC_PT_shelf_pose.append(_shelf)


def unregister():
    ik_preview.stop()
    ik_picker.clear()
    if ik_picker.clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(ik_picker.clear)
    from boneforge.core.access import BC_PT_shelf_pose
    BC_PT_shelf_pose.remove(_shelf)
    bpy.types.VIEW3D_MT_pose.remove(_menu)
    del bpy.types.PoseBone.bc_switch_style
    del bpy.types.WindowManager.bc_ik_setup
    bpy.utils.unregister_class(BF_PG_ik_setup)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
