"""One-time FK setup for hand-built armatures. Styling uses native pose properties."""
from math import pi
from uuid import uuid4

import bpy
from bpy.props import EnumProperty
from bpy.types import Menu, Operator, Panel

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from .joint_presets import _locks, _restore, _selection
from . import auto_handles, handle_library, handle_style, control_bake

_TAG = "_bc_fk_id"
_LINK = "BoneCraft FK "
_SHAPES = ("Ring", "Box", "Diamond", "Globe", "Swivel", "Arrow")


def _widget(style):
    from boneforge.weights.shapes import generate_circle, generate_cube_wire, generate_diamond
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj.get("_bc_fk_widget") == style:
            return obj
    if style == "Arrow":
        # Double-headed arrow, visible from either side of the travel axis.
        verts, edges = [(-1, 0, 0), (1, 0, 0)], [(0, 1)]
        for i, sign in enumerate((-1, 1)):
            for y, z in ((.23, 0), (-.23, 0), (0, .23), (0, -.23)):
                edges.append((i, len(verts)))
                verts.append((sign * .72, y, z))
    elif style == "Swivel":
        verts, _ = generate_circle(1, 48)
        edges = [(i, i + 1) for i in range(47) if i % 24 < 20]
        for i in (20, 44):
            x, y, _ = verts[i]
            for r in (.83, 1.17):
                edges.append((i, len(verts)))
                verts.append((r*x + .22*y, r*y - .22*x, 0))
    elif style == "Box":
        verts, edges = generate_cube_wire(.8)
    elif style == "Diamond":
        verts, edges = generate_diamond(1.2)
    else:
        verts, edges = generate_circle(1, 48)
        if style == "Globe":
            for plane in ([(x, 0, y) for x, y, z in verts], [(0, x, y) for x, y, z in verts]):
                base = len(verts)
                edges.extend((base + i, base + (i + 1) % 48) for i in range(48))
                verts.extend(plane)
        else:
            # A gap at each quarter and four short radial marks show rotation.
            edges = [(i, j) for i, j in edges if i % 12 not in {0, 11}]
            for x, y, z in verts[::12]:
                edges.append((len(verts), len(verts) + 1))
                verts.extend([(x * .85, y * .85, 0), (x * 1.18, y * 1.18, 0)])
    # Unlinked widgets never appear as renderable meshes in the scene.
    mesh = bpy.data.meshes.new("WGT-BC-" + style)
    mesh.from_pydata(verts, edges, [])
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    obj["_bc_fk_widget"] = style
    return obj


def _pairs(arm):
    """Find both ends by constraint target so renaming either bone is safe."""
    pairs = {}
    for source in arm.pose.bones:
        for c in source.constraints:
            if c.type == 'COPY_TRANSFORMS' and c.target == arm and c.name.startswith(_LINK):
                ctrl = arm.pose.bones.get(c.subtarget)
                if ctrl and ctrl.get(_TAG) and c.name == _LINK + ctrl[_TAG]:
                    pairs[source.name] = pairs[ctrl.name] = (source, ctrl, c)
    return pairs


def _selected_pairs(context):
    bones = _selection(context)
    if not bones:
        return []
    pairs = _pairs(context.active_object)
    return list({pairs[b.name][0].name: pairs[b.name]
                 for b in bones if b.name in pairs}.values())


def _animated(pb):
    data = pb.id_data.animation_data
    if not data:
        return False
    path = pb.path_from_id()

    def used(curves):
        return any(f.data_path.startswith(path) for f in curves)

    def keyed(action):
        if hasattr(action, "layers"):
            return any(used(bag.fcurves) for layer in action.layers for strip in layer.strips
                       for bag in getattr(strip, "channelbags", ()))
        return used(action.fcurves)

    def nla_used(strips):
        return any((strip.action and keyed(strip.action)) if strip.type == 'CLIP'
                   else strip.type == 'META' and nla_used(strip.strips) for strip in strips)

    return (used(data.drivers) or (data.action and keyed(data.action))
            or any(nla_used(track.strips) for track in data.nla_tracks))


def _visible(collection):
    return getattr(collection, "is_visible_effectively", collection.is_visible)


def _select(arm, names):
    bpy.ops.pose.select_all(action='DESELECT')
    for name in names:
        pb = arm.pose.bones[name]
        if hasattr(pb, 'select'):
            pb.select = True
        else:
            pb.bone.select = True
    arm.data.bones.active = arm.data.bones[names[0]]


def _copy_pose(src, dst):
    dst.rotation_mode = src.rotation_mode
    dst.location, dst.scale = src.location, src.scale
    channel = {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}.get(
        src.rotation_mode, 'rotation_euler')
    setattr(dst, channel, getattr(src, channel))


def _editable(context):
    obj = context.active_object
    return (context.mode == 'POSE' and obj and obj.type == 'ARMATURE' and obj.is_editable
            and obj.data.is_editable and obj.data.users == 1
            and len(context.objects_in_mode) == 1 and not obj.override_library)


def _delete_bones(arm, names):
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for name in names:
            bone = arm.data.edit_bones.get(name)
            if bone:
                arm.data.edit_bones.remove(bone)
    finally:
        bpy.ops.object.mode_set(mode='POSE')


def _build(arm, names, *, organize=True, configure=None):
    created, links = [], []
    try:
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bones = arm.data.edit_bones
            for name in names:
                src = bones[name]
                ctrl = bones.new("CTRL-" + name)
                created.append(ctrl.name)
                ctrl.head, ctrl.tail, ctrl.roll = src.head, src.tail, src.roll
                # A sibling follows the actual limited parent, even in a partial chain.
                ctrl.parent = src.parent
                ctrl.use_deform = False
                ctrl.inherit_scale = src.inherit_scale
                ctrl.use_inherit_rotation = src.use_inherit_rotation
                ctrl.use_local_location = src.use_local_location
        finally:
            bpy.ops.object.mode_set(mode='POSE')
        if organize:
            group = arm.data.collections.get("BoneCraft FK") or arm.data.collections.new("BoneCraft FK")
        for name, new_name in zip(names, created):
            src, ctrl = arm.pose.bones[name], arm.pose.bones[new_name]
            groups = [group] if organize else list(src.bone.collections)
            for collection in groups:
                collection.assign(ctrl.bone)
            for collection in list(ctrl.bone.collections):
                if collection not in groups:
                    collection.unassign(ctrl.bone)
            ctrl[_TAG] = uuid4().hex[:16]
            _copy_pose(src, ctrl)
            _restore(ctrl, _locks(src))
            if src.bone.use_connect:
                ctrl.lock_location = (True,) * 3
            free = [i for i, locked in enumerate(src.lock_rotation) if not locked]
            axis = free[0] if len(free) == 1 else 2
            ctrl.custom_shape = _widget("Ring")
            ctrl.custom_shape_rotation_euler = ((0, pi/2, 0), (pi/2, 0, 0), (0, 0, 0))[axis]
            ctrl.custom_shape_scale_xyz = (.21,) * 3
            if hasattr(ctrl, 'custom_shape_wire_width'):
                ctrl.custom_shape_wire_width = 2.3
            ctrl.color.palette = 'CUSTOM'
            ctrl.color.custom.normal = (.12, .82, .99)
            ctrl.color.custom.select = (1, .6, .1)
            ctrl.color.custom.active = (1, .94, .52)
            if configure:
                configure(src, ctrl)
            handle_style.remember(ctrl)
            c = src.constraints.new('COPY_TRANSFORMS')
            links.append((src, c))
            c.name = _LINK + ctrl[_TAG]
            c.target, c.subtarget = arm, ctrl.name
            c.owner_space = c.target_space = 'LOCAL'
            # Existing limits still evaluate last, including BoneCraft hinge frames.
            src.constraints.move(len(src.constraints) - 1, 0)
        _select(arm, created)
    except Exception:
        for src, c in links:
            src.constraints.remove(c)
        if created:
            _delete_bones(arm, created)
        _select(arm, names)
        raise


class _TranslatedTip:
    @classmethod
    def description(cls, context, properties):
        return T(cls.bl_description)


class BF_OT_create_fk(_TranslatedTip, Operator):
    bl_idname = "boneforge.create_fk_controls"
    bl_label = "Add FK Handle"
    bl_description = "Add a non-deforming handle to each selected bone and keep its joint limits"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not _editable(context):
            cls.poll_message_set(T("Use one editable, single-user armature in Pose Mode."))
            return False
        if not _selection(context):
            cls.poll_message_set(T("Select a pose bone."))
            return False
        return True

    def execute(self, context):
        arm = context.active_object
        names = []
        pairs = _pairs(arm)
        for pb in _selection(context):
            if pb.name in pairs:
                continue
            if (pb.get(_TAG) or pb.get("_bc_chain") or _animated(pb) or any(c.type in {'IK', 'SPLINE_IK'}
                    or c.name.startswith(_LINK) for c in pb.constraints)):
                self.report({'WARNING'}, pb.name + " · " + T("Choose an unanimated bone without IK or FK links."))
                return {'CANCELLED'}
            names.append(pb.name)
        if not names:
            self.report({'INFO'}, T("Controls already exist."))
            return {'CANCELLED'}
        group = arm.data.collections.get("BoneCraft FK")
        if ((group and not _visible(group)) or
                (not group and any(getattr(g, 'is_solo', False) for g in getattr(arm.data, "collections_all", arm.data.collections)))):
            self.report({'WARNING'}, T("Show and unlock the target bones first."))
            return {'CANCELLED'}
        _build(arm, names)
        if _direct(context):
            context.window_manager.bc_handles.method = "Create Control Bones"
        self.report({'INFO'}, f"{T('Add FK Handle')} · {len(names)}")
        return {'FINISHED'}


class _HasControls(_TranslatedTip):
    @classmethod
    def poll(cls, context):
        if not _editable(context) or not _selected_pairs(context):
            cls.poll_message_set(T("Select a control or its driven bone."))
            return False
        return True


class BF_OT_switch_fk(_HasControls, Operator):
    bl_idname = "boneforge.switch_fk_selection"
    bl_label = "Switch FK Selection"
    bl_description = "Switch selection between handles and their driven bones"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        pairs = _selected_pairs(context)
        i = 0 if pairs[0][1] == context.active_pose_bone else 1
        names = [pair[i].name for pair in pairs]
        arm = context.active_object
        group = arm.data.collections.get("BoneCraft FK")
        unsolo = i == 0 and group and getattr(group, 'is_solo', False)
        if unsolo:
            group.is_solo = False
        if any(pair[i].bone.hide or pair[i].bone.hide_select or
               (pair[i].bone.collections and not any(_visible(g) for g in pair[i].bone.collections))
               for pair in pairs):
            if unsolo:
                group.is_solo = True
            self.report({'WARNING'}, T("Show and unlock the target bones first."))
            return {'CANCELLED'}
        _select(context.active_object, names)
        return {'FINISHED'}


# Keep RNA enum strings alive when the interface language changes.
_shape_items = {}


def _shape_choices(self, context):
    labels = tuple(T(style) for style in _SHAPES)
    if labels not in _shape_items:
        _shape_items[labels] = [(style, label, label) for style, label in zip(_SHAPES, labels)]
    return _shape_items[labels]


def _direct(context):
    return context.window_manager.bc_handles.method == "Shape Existing Bones"


def _shape_targets(context):
    if _direct(context):
        return [b for b in _selection(context) if not b.get("_bc_chain_role")]
    return [ctrl for _, ctrl, _ in _selected_pairs(context)]


def _active_shape(context):
    active = context.active_pose_bone
    if _direct(context):
        return active if active and not active.get("_bc_chain_role") else None
    pair = _pairs(context.object).get(active.name)
    return pair[1] if pair else None


class _HasShapes(_TranslatedTip):
    @classmethod
    def poll(cls, context):
        if not _editable(context) or not _shape_targets(context) or not _active_shape(context):
            cls.poll_message_set(T("Select a pose bone." if _direct(context) else "Select a control or its driven bone."))
            return False
        return True


class BF_OT_clear_shape(_HasShapes, Operator):
    bl_idname = "boneforge.clear_shape"
    bl_label = "Clear Shape"
    bl_description = "Remove the drawing only. Keep bones, animation and constraints"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        for pb in _shape_targets(context):
            pb.custom_shape = None
        return {'FINISHED'}


class BF_OT_control_shape(_HasShapes, Operator):
    bl_idname = "boneforge.control_shape"
    bl_label = "Change Shape"
    bl_description = "Set the viewport shape of the selected controls"
    bl_options = {'REGISTER', 'UNDO'}

    shape: EnumProperty(name="Shape", description="Set the viewport shape of the selected controls",
                        items=_shape_choices)

    def execute(self, context):
        widget = _widget(self.shape)
        for ctrl in _shape_targets(context):
            if not ctrl.custom_shape:
                ctrl.custom_shape_scale_xyz = (.21,) * 3
            ctrl.custom_shape = widget
        return {'FINISHED'}


def _wire_copy(mesh, normalize):
    verts = [v.co.copy() for v in mesh.vertices]
    if not verts or not mesh.edges:
        raise ValueError(T("Choose a mesh with edges."))
    if normalize:
        from mathutils import Vector
        lo = Vector([min(v[i] for v in verts) for i in range(3)])
        hi = Vector([max(v[i] for v in verts) for i in range(3)])
        center = (lo + hi) / 2
        size = max(hi - lo)
        if size < 1e-8:
            raise ValueError(T("Choose a mesh with edges."))
        verts = [(v - center) * (2 / size) for v in verts]
    data = bpy.data.meshes.new("WGT-BC-" + mesh.name)
    data.from_pydata(verts, [e.vertices[:] for e in mesh.edges], [])
    data.update()
    return bpy.data.objects.new(data.name, data)


class BF_OT_custom_shape(_HasShapes, Operator):
    bl_idname = "boneforge.custom_shape"
    bl_label = "Use Mesh Shape"
    bl_description = "Center and fit a wire copy of this mesh to the selected handles"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        src = context.window_manager.bc_handle_mesh
        if not src or src.type != 'MESH' or not src.data.edges:
            cls.poll_message_set(T("Choose a mesh with edges."))
            return False
        return True

    def execute(self, context):
        src = context.window_manager.bc_handle_mesh
        try:
            obj = _wire_copy(src.data, True)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        for ctrl in _shape_targets(context):
            if not ctrl.custom_shape:
                ctrl.custom_shape_scale_xyz = (.21,) * 3
            ctrl.custom_shape = obj
        return {'FINISHED'}


class BF_OT_share_shape(_HasShapes, Operator):
    bl_idname = "boneforge.share_shape"
    bl_label = "Copy Active Shape"
    bl_description = "Give selected handles the active handle's shape and keep each pivot and size"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if not _active_shape(context).custom_shape or len(_shape_targets(context)) < 2:
            cls.poll_message_set(T("Select at least two handles."))
            return False
        return True

    def execute(self, context):
        source = _active_shape(context).custom_shape
        for ctrl in _shape_targets(context):
            ctrl.custom_shape = source
        return {'FINISHED'}


_EDITING = "_bc_editing_shape"


class BF_OT_edit_handle_shape(_HasShapes, Operator):
    bl_idname = "boneforge.edit_handle_shape"
    bl_label = "Edit Shape Copy"
    bl_description = "Edit a private copy of the active handle in place, then use Finish Shape"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        obj = _active_shape(context).custom_shape
        if not obj or obj.type != 'MESH' or not obj.data.edges or obj.get(_EDITING):
            cls.poll_message_set(T("Choose a mesh with edges."))
            return False
        return True

    def execute(self, context):
        from mathutils import Matrix, Vector
        arm = context.object
        ctrl = _active_shape(context)
        old = ctrl.custom_shape
        obj = _wire_copy(old.data, False)
        obj[_EDITING] = True
        obj.hide_render = True
        size = ctrl.bone.length if ctrl.use_custom_shape_bone_size else 1
        offset = Vector(ctrl.custom_shape_translation) * size
        scale = Vector(ctrl.custom_shape_scale_xyz) * size
        obj.matrix_world = (arm.matrix_world @ (ctrl.custom_shape_transform or ctrl).matrix @
                            Matrix.LocRotScale(offset, ctrl.custom_shape_rotation_euler, scale))
        context.scene.collection.objects.link(obj)
        try:
            ctrl.custom_shape = obj
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            context.view_layer.objects.active = obj
            obj.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
        except Exception:
            ctrl.custom_shape = old
            bpy.data.objects.remove(obj, do_unlink=True)
            context.view_layer.objects.active = arm
            arm.select_set(True)
            bpy.ops.object.mode_set(mode='POSE')
            raise
        return {'FINISHED'}


def _shape_owner(context):
    obj = context.active_object
    if not obj or not obj.get(_EDITING) or context.mode not in {'EDIT_MESH', 'OBJECT'}:
        return None
    for arm in context.view_layer.objects:
        if arm.type == 'ARMATURE' and arm.is_editable and arm.visible_get():
            for pb in arm.pose.bones:
                if pb.custom_shape == obj:
                    return pb
    return None


class BF_OT_finish_shape(_TranslatedTip, Operator):
    bl_idname = "boneforge.finish_shape"
    bl_label = "Finish Shape"
    bl_description = "Keep the drawing on the handle and return to Pose Mode"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not _shape_owner(context):
            cls.poll_message_set(T("Select the editable handle mesh."))
            return False
        return True

    def execute(self, context):
        ctrl = _shape_owner(context)
        arm, obj = ctrl.id_data, context.object
        if context.mode == 'EDIT_MESH':
            obj.update_from_editmode()
        if not obj.data.edges:
            self.report({'WARNING'}, T("Choose a mesh with edges."))
            return {'CANCELLED'}
        if context.mode == 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        context.view_layer.objects.active = arm
        arm.select_set(True)
        bpy.ops.object.mode_set(mode='POSE')
        _select(arm, [ctrl.name])
        del obj[_EDITING]
        if obj.name in context.scene.collection.objects:
            context.scene.collection.objects.unlink(obj)
        return {'FINISHED'}


def _finish_menu(self, context):
    if _shape_owner(context):
        self.layout.operator("boneforge.finish_shape", text=T("Finish Shape"))


def _shape_options(layout, context):
    layout.prop(context.window_manager, "bc_handle_mesh", text=T("Mesh"))
    layout.operator("boneforge.custom_shape", text=T("Use Mesh Shape"))
    layout.operator("boneforge.edit_handle_shape", text=T("Edit Shape Copy"))
    layout.operator("boneforge.share_shape", text=T("Copy Active Shape"))


def _in_use(arm, ctrl, link, baking=False):
    if ctrl.children or ctrl.constraints or (not baking and _animated(ctrl)) or ctrl.bone.use_deform:
        return True
    for obj in bpy.data.objects:
        if obj.parent == arm and obj.parent_bone == ctrl.name:
            return True
        if obj == arm and any(pb.custom_shape_transform == ctrl for pb in arm.pose.bones):
            return True
        if obj.animation_data:
            for curve in obj.animation_data.drivers:
                for var in curve.driver.variables:
                    for target in var.targets:
                        if target.id == arm and (target.bone_target == ctrl.name or
                                                 target.data_path.startswith(ctrl.path_from_id())):
                            return True
        owners = [obj]
        if obj.pose:
            owners.extend(obj.pose.bones)
        for owner in owners:
            for c in owner.constraints:
                if c == link:
                    continue
                if any(getattr(t, "target", None) == arm and getattr(t, "subtarget", "") == ctrl.name
                       for t in [c, *getattr(c, "targets", ())]):
                    return True
                if getattr(c, "pole_target", None) == arm and c.pole_subtarget == ctrl.name:
                    return True
    return False


class BF_OT_remove_fk(_HasControls, Operator):
    bl_idname = "boneforge.remove_fk_controls"
    bl_label = "Remove FK Controls"
    bl_description = "Return the current pose to the driven bones and remove their unused handles"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        arm = context.active_object
        pairs = _selected_pairs(context)
        for src, ctrl, c in pairs:
            if (_in_use(arm, ctrl, c) or _animated(src) or c.mute or c.influence != 1
                    or src.constraints[0] != c or c.mix_mode != 'REPLACE'
                    or c.owner_space != 'LOCAL' or c.target_space != 'LOCAL'):
                self.report({'WARNING'}, ctrl.name + " · " + T("Control is in use or its link changed."))
                return {'CANCELLED'}
        originals = [src.name for src, ctrl, c in pairs]
        handles = [ctrl.name for src, ctrl, c in pairs]
        for src, ctrl, c in pairs:
            _copy_pose(ctrl, src)
            src.constraints.remove(c)
        group = arm.data.collections.get("BoneCraft FK")
        if group and getattr(group, 'is_solo', False):
            group.is_solo = False
        _delete_bones(arm, handles)
        _select(arm, originals)
        self.report({'INFO'}, f"{T('Remove FK Controls')} · {len(handles)}")
        return {'FINISHED'}


_QUICK = (
    (BF_OT_create_fk.bl_idname, "Add FK Handle", "BONE_DATA"),
    ("boneforge.add_ik_handle", "Add IK Handle", "CON_KINEMATIC"),
    ("boneforge.add_ik_fk_handles", "Add IK/FK Handles", "ARMATURE_DATA"),
)


def _shelf(self, context):
    from boneforge.core.access import draw_entries
    draw_entries(self.layout, context, [(op, label, icon, None) for op, label, icon in _QUICK] +
                 [(BF_OT_switch_fk.bl_idname, "Switch FK Selection", 'ARROW_LEFTRIGHT', None)])


def _quick_buttons(layout):
    for op, label, icon in _QUICK:
        layout.operator(op, text=T(label), icon=icon)


def _actions(layout):
    layout.operator(BF_OT_switch_fk.bl_idname, text=T("Switch FK Selection"))
    layout.operator_menu_enum(BF_OT_control_shape.bl_idname, "shape", text=T("Change Shape"))
    layout.operator(BF_OT_remove_fk.bl_idname, text=T("Remove FK Controls"), icon='X')


class BF_MT_control_rig(Menu):
    bl_label = "Add Rig Handles"

    def draw(self, context):
        _quick_buttons(self.layout)
        self.layout.separator()
        self.layout.prop(context.window_manager.bc_handles, "method", text=T("Creation Method"))
        _actions(self.layout)
        self.layout.operator("boneforge.auto_handles", text=T("Generate Control Rig"))
        _shape_options(self.layout, context)
        self.layout.operator_menu_enum("boneforge.handle_style", "action", text=T("Controller Appearance"))
        self.layout.operator("boneforge.bake_handles", text=T("Bake Rig"))
        self.layout.operator("boneforge.clear_shape", text=T("Clear Shape"))


def _menu(self, context):
    self.layout.menu("BF_MT_control_rig", text=T("Add Rig Handles"))


class BF_PT_sb_control_rig(Panel):
    bl_label = " "
    bl_idname = "BF_PT_sb_control_rig"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'BoneCraft'
    bl_parent_id = 'BF_PT_sb_setup'
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text=T("Add Rig Handles"))

    def draw(self, context):
        layout = self.layout
        if _shape_owner(context):
            layout.operator("boneforge.finish_shape", text=T("Finish Shape"), icon='CHECKMARK')
            return
        from . import ik_chain
        _quick_buttons(layout.column(align=True))
        chain = ik_chain._quick_sources(context)
        uid = ik_chain._active(context)
        if uid:
            _, parts = ik_chain._parts(context.object, uid)
            if parts.get("Target") and parts["Target"].get(ik_chain.SOLO):
                ik_chain._solo_controls(layout, parts)
            elif "Slider" in parts:
                row = layout.row(align=True)
                ik_chain._action(row, "FK")
                ik_chain._action(row, "IK")
                ik_chain._action(layout, "Slider")
                ik_chain._action(layout, "Remove")
        elif chain:
            draw_wrapped(layout, context, f"IK · {chain[0].name} → {chain[-1].name} ({len(chain)})")
        elif _editable(context):
            draw_wrapped(layout, context, T("Select an end bone with a parent or select consecutive bones."))
        layout.separator()
        opts = context.window_manager.bc_handles
        layout.prop(opts, "method", text="")
        auto = opts.method == "Auto Control Rig"
        if auto and _editable(context):
            auto_handles.draw_auto(layout, context)
        bones = _selection(context)
        if not bones or not _editable(context):
            if context.mode == 'POSE' and context.active_object:
                group = context.active_object.data.collections.get("BoneCraft FK")
                if group and getattr(group, 'is_solo', False):
                    layout.prop(group, "is_solo", text=T("Solo FK Controls"))
            if auto and _editable(context) and opts.target == "Entire Armature":
                return
            msg = "Select a pose bone." if not bones else "Use one editable, single-user armature in Pose Mode."
            draw_wrapped(layout, context, T(msg), icon='INFO')
            return
        arm = context.active_object
        pairs = _pairs(arm)
        if pairs or any(p.get("_bc_chain") for p in arm.pose.bones):
            layout.operator("boneforge.bake_handles", text=T("Bake Rig"), icon='ACTION')
        active = pairs.get(bones[0].name)
        direct = _direct(context)
        name = f"{active[1].name} → {active[0].name}" if active and not direct else bones[0].name
        draw_wrapped(layout, context, name + (f" (+{len(bones)-1})" if len(bones) > 1 else ""), icon='BONE_DATA')
        if not direct:
            if not any(pb.name in pairs for pb in bones):
                return
            label = "Select Driven Bones" if active and active[1] == bones[0] else "Select Controls"
            layout.operator(BF_OT_switch_fk.bl_idname, text=T(label), icon='ARROW_LEFTRIGHT')
        layout.operator_menu_enum(BF_OT_control_shape.bl_idname, "shape", text=T("Change Shape"))
        handle_library.draw(layout, context)
        header, body = layout.panel("bonecraft_custom_shapes", default_closed=True)
        header.label(text=T("Custom Shapes"))
        if body:
            _shape_options(body, context)
        if direct:
            if any(b.custom_shape for b in bones):
                layout.operator("boneforge.clear_shape", text=T("Clear Shape"), icon='X')
        else:
            layout.operator(BF_OT_remove_fk.bl_idname, text=T("Remove FK Controls"), icon='X')
        if not arm.data.show_bone_custom_shapes:
            layout.prop(arm.data, "show_bone_custom_shapes")
        group = arm.data.collections.get("BoneCraft FK")
        if group and hasattr(group, "is_solo") and active and group in list(active[1].bone.collections):
            layout.prop(group, "is_solo", text=T("Solo FK Controls"))
        layout.prop(arm, "show_in_front", text=T("In Front"))
        if not getattr(arm.data, "show_bone_colors", True):
            layout.prop(arm.data, "show_bone_colors")
        ctrl = _active_shape(context)
        if not ctrl or not ctrl.custom_shape:
            return
        header, body = layout.panel("bonecraft_fk_display", default_closed=True)
        header.label(text=T("Controller Appearance"))
        if body:
            handle_style.draw(body, context)
            body.label(text=ctrl.name)
            body.prop(ctrl, "custom_shape", text=T("Shape"))
            body.prop(ctrl, "custom_shape_scale_xyz", text=T("Size"))
            body.prop(ctrl, "custom_shape_translation", text=T("Offset"))
            body.prop(ctrl, "custom_shape_rotation_euler", text=T("Rotation"))
            if hasattr(ctrl, "custom_shape_wire_width"):
                body.prop(ctrl, "custom_shape_wire_width", text=T("Line Width"))
            body.prop(ctrl.color, "palette", text=T("Color"))
            if ctrl.color.palette == 'CUSTOM':
                for prop in ("normal", "select", "active"):
                    body.prop(ctrl.color.custom, prop)


_CLASSES = (BF_OT_clear_shape, BF_OT_custom_shape, BF_OT_share_shape, BF_OT_edit_handle_shape,
            BF_OT_finish_shape, BF_OT_create_fk, BF_OT_switch_fk, BF_OT_control_shape, BF_OT_remove_fk, BF_MT_control_rig, BF_PT_sb_control_rig)


def register():
    auto_handles.register()
    handle_style.register()
    handle_library.register()
    control_bake.register()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.bc_handle_mesh = bpy.props.PointerProperty(
        type=bpy.types.Object, name="Mesh", options={'SKIP_SAVE'},
        description=T("Choose a mesh with edges."), poll=lambda _, obj: obj.type == 'MESH')
    bpy.types.VIEW3D_MT_edit_mesh.append(_finish_menu)
    bpy.types.VIEW3D_MT_object.append(_finish_menu)
    bpy.types.VIEW3D_MT_pose.append(_menu)
    from boneforge.core.access import BC_PT_shelf_pose
    BC_PT_shelf_pose.append(_shelf)


def unregister():
    from boneforge.core.access import BC_PT_shelf_pose
    BC_PT_shelf_pose.remove(_shelf)
    bpy.types.VIEW3D_MT_pose.remove(_menu)
    bpy.types.VIEW3D_MT_edit_mesh.remove(_finish_menu)
    bpy.types.VIEW3D_MT_object.remove(_finish_menu)
    del bpy.types.WindowManager.bc_handle_mesh
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    control_bake.unregister()
    handle_library.unregister()
    handle_style.unregister()
    auto_handles.unregister()
