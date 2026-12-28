"""Bone Management for the active armature. Roles are independent of skinning."""
import json
import uuid

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator, Panel, UIList

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from boneforge.control_ui.picker import _set_selected

ROLES = ('Deform', 'Control', 'Helper')
ROLE = "bonecraft_role"
VIEW = "_bonecraft_previous_visibility"
HIDDEN = {'HIDDEN', 'SKIP_SAVE'}


def role(bone):
    explicit = bone.get(ROLE)
    if explicit in ROLES:
        return explicit
    if bone.name.startswith(('MCH-', 'ORG-')):
        return 'Helper'
    if 'boneforge_deform_layer' in bone:
        return 'Deform' if bone['boneforge_deform_layer'] else 'Control'
    return 'Deform' if bone.use_deform or bone.name.startswith('DEF-') else 'Control'


def selected(ctx):
    return [pb for pb in (ctx.selected_pose_bones or ()) if pb.id_data == ctx.active_object]


def relatives(pb, action):
    if action == 'Parent':
        return [pb.parent] if pb.parent else []
    if action == 'Children':
        return list(pb.children)
    if action == 'Chain':
        return [*reversed(pb.parent_recursive), pb]
    # Linked follows connected head/tail joints in both directions.
    while pb.parent and pb.bone.use_connect:
        pb = pb.parent
    result = [pb]
    for current in result:
        result.extend(child for child in current.children if child.bone.use_connect)
    return result


def collections(arm):
    return getattr(arm.data, 'collections_all', arm.data.collections)


def visibility(arm):
    return dict(hidden=[pb.name for pb in arm.pose.bones if getattr(pb, 'hide', pb.bone.hide)],
                groups={g.name: [g.is_visible, getattr(g, 'is_solo', False)] for g in collections(arm)})


def hide(pb, value):
    if hasattr(pb, 'hide'):
        pb.hide = value
    else:
        pb.bone.hide = value


def remember(arm):
    if VIEW not in arm:
        arm[VIEW] = json.dumps(visibility(arm))


def reveal(arm, bones):
    groups = {g.name for pb in bones for g in pb.bone.collections}
    if any(getattr(g, 'is_solo', False) for g in collections(arm)):
        remember(arm)
        for g in collections(arm):
            g.is_solo = False
    for g in collections(arm):
        if g.name in groups:
            while g:
                if not g.is_visible:
                    remember(arm)
                    g.is_visible = True
                g = getattr(g, "parent", None)
    for pb in bones:
        if getattr(pb, 'hide', pb.bone.hide):
            remember(arm)
            hide(pb, False)


def choose(arm, bones):
    bones = [pb for pb in bones if pb and not pb.bone.hide_select]
    if not bones:
        return False
    reveal(arm, bones)
    for pb in arm.pose.bones:
        _set_selected(arm, pb, False)
    for pb in bones:
        _set_selected(arm, pb, True)
    arm.data.bones.active = bones[-1].bone
    return True


class _Pose:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        obj = ctx.active_object
        if ctx.mode != 'POSE' or not obj or not obj.is_editable or not obj.data.is_editable:
            cls.poll_message_set(T("Select a pose bone."))
            return False
        return True


class BF_OT_manage_bones(_Pose, Operator):
    bl_idname = "boneforge.manage_bones"
    bl_label = "Manage Bones"
    action: StringProperty(options=HIDDEN)
    target: StringProperty(options=HIDDEN)

    @classmethod
    def description(cls, ctx, props):
        return T(TIPS.get(props.action, props.action)) + (" · " + props.target if props.target else "")

    def execute(self, ctx):
        arm, pb = ctx.active_object, ctx.active_pose_bone
        bones = arm.pose.bones
        chosen = selected(ctx)
        action = self.action
        if action == 'Select':
            targets = [bones.get(self.target)]
        elif action in ROLES:
            targets = [p for p in bones if role(p.bone) == action]
        elif action in ('Parent', 'Children', 'Linked', 'Chain'):
            targets = relatives(pb, action) if pb else []
        elif action == 'Restore' and VIEW in arm:
            previous = json.loads(arm[VIEW])
            for group in collections(arm):
                if group.name in previous["groups"]:
                    group.is_visible, solo = previous["groups"][group.name]
                    if hasattr(group, 'is_solo'):
                        group.is_solo = solo
            hidden = set(previous["hidden"])
            for p in bones:
                hide(p, p.name in hidden)
            del arm[VIEW]
            return {'FINISHED'}
        elif action in ('Controls Only', 'Deform Only', 'Isolate', 'Hide Helpers'):
            keep = {p.name for p in chosen}
            if action == 'Hide Helpers':
                keep = {p.name for p in bones if role(p.bone) != 'Helper'}
            elif action != 'Isolate':
                kind = 'Control' if action == 'Controls Only' else 'Deform'
                keep = {p.name for p in bones if role(p.bone) == kind}
            if not keep:
                self.report({'WARNING'}, T("No matching bones."))
                return {'CANCELLED'}
            remember(arm)
            if action != 'Hide Helpers':
                reveal(arm, [bones[n] for n in keep])
            for p in bones:
                if p.name not in keep:
                    hide(p, True)
            return {'FINISHED'}
        elif action == 'Assign' and self.target in (*ROLES, 'Auto') and chosen:
            for p in chosen:
                if self.target == 'Auto':
                    if ROLE in p.bone:
                        del p.bone[ROLE]
                else:
                    p.bone[ROLE] = self.target
            return {'FINISHED'}
        elif action == 'Meshes' and pb:
            matches = [obj for obj in ctx.view_layer.objects if obj.type == 'MESH' and obj.visible_get()
                       and not obj.hide_select and ((obj.parent == arm and obj.parent_type == 'BONE'
                       and obj.parent_bone == pb.name) or
                       (obj.vertex_groups.get(pb.name) and any(m.type == 'ARMATURE' and m.object == arm
                                                               for m in obj.modifiers)))]
            if not matches:
                self.report({'WARNING'}, T("No visible attached meshes."))
                return {'CANCELLED'}
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            for obj in matches:
                obj.select_set(True)
            ctx.view_layer.objects.active = matches[0]
            return {'FINISHED'}
        else:
            self.report({'WARNING'}, T("Select a pose bone."))
            return {'CANCELLED'}
        if not choose(arm, targets):
            self.report({'WARNING'}, T("No matching bones."))
            return {'CANCELLED'}
        return {'FINISHED'}


class BF_OT_bone_names(_Pose, Operator):
    bl_idname = "boneforge.bone_names"
    bl_label = "Rename Bones"
    bl_description = "Rename selected bones in armature order, preserving native bone links"
    base: StringProperty(name="Base Name", description="Leave empty to keep the original names")
    find: StringProperty(name="Find", description="Exact text to replace")
    replacement: StringProperty(name="Replace", description="Replacement text")
    prefix: StringProperty(name="Prefix", description="Text before each name")
    suffix: StringProperty(name="Suffix", description="Text after each name")
    number: BoolProperty(name="Number", description="Append sequential numbers starting at 001")

    @classmethod
    def poll(cls, ctx):
        if not super().poll(ctx) or not selected(ctx):
            cls.poll_message_set(T("Select a pose bone."))
            return False
        return True

    def invoke(self, ctx, event):
        for prop in ('base', 'find', 'replacement', 'prefix', 'suffix', 'number'):
            self.property_unset(prop)
        return ctx.window_manager.invoke_props_dialog(self, width=330)

    def proposed(self, ctx):
        names = {p.name for p in selected(ctx)}
        result = {}
        for p in ctx.active_object.pose.bones:
            if p.name in names:
                value = self.base or p.name
                if self.find:
                    value = value.replace(self.find, self.replacement)
                tail = f".{len(result)+1:03d}" if self.number else ""
                result[p.name] = self.prefix + value + self.suffix + tail
        return result

    def draw(self, ctx):
        for prop in ('base', 'find', 'replacement', 'prefix', 'suffix', 'number'):
            self.layout.prop(self, prop, text=T(self.bl_rna.properties[prop].name))
        for i, (old, new) in enumerate(self.proposed(ctx).items()):
            if i == 3:
                self.layout.label(text="…")
                break
            self.layout.label(text=f"{old} → {new}")

    def execute(self, ctx):
        arm = ctx.active_object
        names = self.proposed(ctx)
        taken = set(arm.data.bones.keys()) - names.keys()
        if (len(set(names.values())) != len(names) or any(not n.strip() or n in taken
                or len(n.encode('utf8')) > 63 for n in names.values())):
            self.report({'WARNING'}, T("Use unique names up to 63 bytes."))
            return {'CANCELLED'}
        if all(src == dst for src, dst in names.items()):
            return {'CANCELLED'}
        # Blender maintains parenting, constraints, weights and F-curve paths.
        pairs = [(arm.data.bones[src], dst) for src, dst in names.items() if src != dst]
        for bone, dst in pairs:
            bone.name = "BC-" + uuid.uuid4().hex
        for bone, dst in pairs:
            bone.name = dst
        if VIEW in arm:
            state = json.loads(arm[VIEW])
            state["hidden"] = [names.get(n, n) for n in state["hidden"]]
            arm[VIEW] = json.dumps(state)
        from boneforge.control_ui import picker
        layout = picker.get_layout(arm)
        if layout:
            identifiers = {c['id'] for c in layout['controls']}
            for control in layout['controls']:
                key = control['bone']
                control['bone'] = names.get(key, key)
                if control['id'] == key and control['bone'] not in identifiers:
                    control['id'] = control['bone']
            picker.set_layout(arm, layout)
        return {'FINISHED'}


class BF_OT_new_bone_group(_Pose, Operator):
    bl_idname = "boneforge.new_bone_group"
    bl_label = "Collection from Selection"
    bl_description = "Add selected bones to a new collection and keep existing memberships"
    name: StringProperty(name="Name", description="Name of the new bone collection")

    def invoke(self, ctx, event):
        return ctx.window_manager.invoke_props_dialog(self)

    def execute(self, ctx):
        bones = selected(ctx)
        if not bones or not self.name.strip():
            self.report({'WARNING'}, T("Select bones and enter a name."))
            return {'CANCELLED'}
        group = ctx.active_object.data.collections.new(self.name.strip())
        for pb in bones:
            group.assign(pb.bone)
        return {'FINISHED'}


TIPS = {
    'Chain': "Select the path from the root to this bone",
    'Linked': "Select all bones connected at joints",
    'Children': "Select immediate children",
    'Parent': "Select the parent bone",
    'Meshes': "Switch to Object Mode and select attached meshes",
    'Assign': "Set the organizational role without changing deformation",
    'Restore': "Restore visibility before isolation",
    'Select': "Reveal and select this bone",
    **{r: "Select bones by role" for r in ROLES},
}


def button(layout, action, label=None, target="", **kw):
    op = layout.operator("boneforge.manage_bones", text=label or T(action), **kw)
    op.action, op.target = action, target


class BF_UL_managed(UIList):
    def filter_items(self, ctx, data, prop):
        wm = ctx.window_manager
        query, kind = wm.bc_find.lower(), wm.bc_role
        return [self.bitflag_filter_item if query in pb.name.lower() and
                (kind == 'All' or role(pb.bone) == kind) else 0 for pb in getattr(data, prop)], []

    def draw_item(self, ctx, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        button(row, "Select", item.name, item.name, depress=item == ctx.active_pose_bone)
        data = item if hasattr(item, "hide") else item.bone
        row.prop(data, "hide", text="", icon='HIDE_ON' if data.hide else 'HIDE_OFF', emboss=False)


def draw_find(layout, ctx):
    wm = ctx.window_manager
    layout.prop(wm, "bc_find", text="", icon='VIEWZOOM')
    layout.prop(wm, "bc_role", text="")
    layout.template_list("BF_UL_managed", "", ctx.active_object.pose, "bones", wm, "bc_index", rows=5)
    for left, right in [('Parent', 'Children'), ('Chain', 'Linked')]:
        row = layout.row(align=True)
        button(row, left)
        button(row, right)


def draw_summary(layout, ctx):
    arm = ctx.active_object
    if not arm or arm.type != 'ARMATURE':
        draw_wrapped(layout, ctx, T("Select an armature to use this."), icon='INFO')
        return
    if ctx.mode != 'POSE':
        draw_wrapped(layout, ctx, T("Select a pose bone."), icon='INFO')
        return
    pb = ctx.active_pose_bone
    if pb:
        draw_wrapped(layout, ctx, f"{pb.name} · {T(role(pb.bone))}", icon='BONE_DATA')
    kinds = [role(b) for b in arm.data.bones]
    for kind in ROLES:
        if kind in kinds:
            button(layout, kind, f"{T('Select')} {T(kind)} ({kinds.count(kind)})")
    if VIEW in arm:
        button(layout, "Restore", T("Restore Visibility"), icon='LOOP_BACK')


def draw_visibility(layout, ctx):
    if ctx.mode == 'POSE':
        kinds = {role(b) for b in ctx.active_object.data.bones}
        for kind, action in zip(ROLES, ("Deform Only", "Controls Only", "Hide Helpers")):
            if kind in kinds and len(kinds) > 1:
                button(layout, action)
        button(layout, "Isolate", T("Isolate Selection"))
        layout.operator("boneforge.new_bone_group", text=T("Collection from Selection"), icon='ADD')


class _Section:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "BoneCraft"
    bl_parent_id = "BF_PT_sb_management"
    bl_label = " "
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'POSE'


class BF_PT_bone_names(_Section, Panel):
    bl_idname = "BF_PT_bone_names"
    bl_order = 2

    def draw_header(self, ctx):
        self.layout.label(text=T("Rename Bones"))

    def draw(self, ctx):
        self.layout.operator("boneforge.bone_names", text=T("Rename Selected"))
        if hasattr(bpy.types, "BONEFORGE_PT_p2b_deform_control"):
            self.layout.operator_menu_enum("boneforge.remap_deform_names", "template", text=T("Remap All Bones"))


class BF_PT_bone_roles(_Section, Panel):
    bl_idname = "BF_PT_bone_roles"
    bl_order = 3

    def draw_header(self, ctx):
        self.layout.label(text=T("Bone Roles"))

    def draw(self, ctx):
        pb = ctx.active_pose_bone
        if not pb:
            draw_wrapped(self.layout, ctx, T("Select a pose bone."))
            return
        draw_wrapped(self.layout, ctx, T("Role for selected bones"))
        for kind in (*ROLES, 'Auto'):
            button(self.layout, 'Assign', T(kind), kind, depress=pb.bone.get(ROLE, 'Auto') == kind)
        self.layout.separator()
        self.layout.prop(pb.bone, 'use_deform', text=T("Deform Mesh (Active)"))
        if hasattr(bpy.types, "BONEFORGE_PT_p2b_deform_control"):
            self.layout.operator("boneforge.tag_deform_bones", text=T("Tag All by DEF- Prefix"))


class BF_MT_management(Menu):
    bl_label = "Bone Management"

    def draw(self, ctx):
        for action in (*ROLES, 'Parent', 'Children', 'Chain', 'Linked', 'Meshes'):
            button(self.layout, action, T("Select") + " " + T(action))
        self.layout.operator("boneforge.bone_names", text=T("Rename Bones"))
        self.layout.operator("boneforge.new_bone_group", text=T("Collection from Selection"))
        for action in ('Controls Only', 'Deform Only', 'Hide Helpers'):
            button(self.layout, action)
        button(self.layout, 'Isolate', T('Isolate Selection'))
        if VIEW in ctx.active_object:
            button(self.layout, 'Restore', T('Restore Visibility'))
        if hasattr(bpy.types, "BONEFORGE_PT_p2b_deform_control"):
            self.layout.operator("boneforge.export_deform_only", text=T("Export Deform Bones (FBX)"))


def _menu(self, ctx):
    self.layout.menu("BF_MT_management", text=T("Bone Management"))


def _shelf(self, ctx):
    self.layout.menu("BF_MT_management", text=T("Bone Management"), icon='BONE_DATA')


_CLASSES = (BF_OT_manage_bones, BF_OT_bone_names, BF_OT_new_bone_group, BF_UL_managed,
            BF_MT_management, BF_PT_bone_names, BF_PT_bone_roles)


def _active_index(self):
    ctx = bpy.context
    pb = getattr(ctx, "active_pose_bone", None)
    return pb.id_data.pose.bones.find(pb.name) if pb else -1


def _set_index(self, index):
    arm = bpy.context.active_object
    if arm and arm.mode == 'POSE' and 0 <= index < len(arm.pose.bones):
        choose(arm, [arm.pose.bones[index]])


def register():
    from boneforge.core.access import BC_PT_shelf_pose
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    wm = bpy.types.WindowManager
    wm.bc_index = IntProperty(get=_active_index, set=_set_index, options={'SKIP_SAVE'})
    wm.bc_find = StringProperty(name="Find Bones", description="Search by part of a bone name", options={'SKIP_SAVE'})
    wm.bc_role = EnumProperty(name="Role", description="Filter bones by organizational role",
                              items=[(r, T(r), T(r)) for r in ('All', *ROLES)], options={'SKIP_SAVE'})
    bpy.types.VIEW3D_MT_pose.append(_menu)
    BC_PT_shelf_pose.append(_shelf)


def unregister():
    from boneforge.core.access import BC_PT_shelf_pose
    BC_PT_shelf_pose.remove(_shelf)
    bpy.types.VIEW3D_MT_pose.remove(_menu)
    for attr in ('bc_find', 'bc_index', 'bc_role'):
        delattr(bpy.types.WindowManager, attr)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
