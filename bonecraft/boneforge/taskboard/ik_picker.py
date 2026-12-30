"""Selection-aware navigation for BoneCraft rigs on the active armature."""
import bpy
from boneforge.i18n import T
from . import control_rig as fk

NAME = "_bc_rig_name"
# A manual tab choice lasts until the active bone or its rig changes.
# Store numbers only, never references to RNA invalidated by undo or load.
_tabs = {}


def _key(ctx):
    return ctx.window.as_pointer() if ctx.window else 0


def _selection_key(ctx, uid):
    arm, bone = ctx.object, ctx.active_pose_bone
    return (arm.as_pointer() if arm else 0, bone.as_pointer() if bone else 0, uid)


def editing(ctx, uid):
    key = _key(ctx)
    choice = _tabs.get(key)
    if choice and choice[0] == _selection_key(ctx, uid):
        return choice[1]
    _tabs.pop(key, None)
    return bool(uid)


@bpy.app.handlers.persistent
def clear(*_args):
    _tabs.clear()


def span(chain):
    return chain[0].name + " → " + chain[-1].name


def rigs(arm):
    """Index once on menu open, even on armatures with many chains."""
    from . import ik_chain as ik
    targets, chains = {}, {}
    for p in arm.pose.bones:
        uid = p.get(ik.ID)
        if not uid:
            continue
        if p.get(ik.ROLE) == "Target":
            targets[uid] = p
        elif not p.get(ik.ROLE):
            chains.setdefault(uid, []).append(p)
    for uid, target in targets.items():
        chain = chains.get(uid)
        if chain:
            chain.sort(key=lambda p: len(p.parent_recursive))
            yield uid, target.get(NAME, ""), span(chain)


class BF_OT_ik_tab(bpy.types.Operator):
    bl_idname = "boneforge.ik_tab"
    bl_label = "IK/FK Rigging"
    edit: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("Choose a rig to pose or edit" if properties.edit else "Build a rig from unused bones")

    def execute(self, context):
        from . import ik_chain as ik
        _tabs[_key(context)] = (_selection_key(context, ik._active(context)), self.edit)
        for area in context.screen.areas:
            if area.type in {'PROPERTIES', 'VIEW_3D'}:
                area.tag_redraw()
        return {'FINISHED'}


class BF_OT_pick_ik_rig(fk._TranslatedTip, bpy.types.Operator):
    bl_idname = "boneforge.pick_ik_rig"
    bl_label = "Select Rig"
    bl_description = "Select the visible controls without switching modes"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    select_all: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if not fk._editable(context):
            cls.poll_message_set(T("Use one editable, single-user armature in Pose Mode."))
            return False
        return True

    def execute(self, context):
        from . import ik_chain as ik
        arm = context.object
        uid = self.uid or ik._active(context)
        chain, parts = ik._parts(arm, uid) if uid else ([], {})
        if not chain or "Target" not in parts:
            self.report({'WARNING'}, T("Select an IK/FK chain."))
            return {'CANCELLED'}
        candidates = [parts[k] for k in ("Slider", "Target", "Pole") if k in parts]
        pairs = fk._pairs(arm)
        candidates.extend(pairs[p.name][1] if p.name in pairs else p for p in chain)
        names = [p.name for p in candidates if ik._selectable(p)]
        if not names:
            self.report({'WARNING'}, T("Show and unlock the target bones first."))
            return {'CANCELLED'}
        fk._select(arm, names if self.select_all else names[:1])
        _tabs.pop(_key(context), None)
        return {'FINISHED'}


class BF_MT_ik_rigs(bpy.types.Menu):
    bl_label = "Active IK/FK Rig"

    def draw(self, context):
        if fk._editable(context):
            entries = sorted(rigs(context.object), key=lambda r: (r[1] or r[2]).casefold())
            for uid, name, bones in entries:
                label = name + " · " + bones if name else bones
                self.layout.operator(BF_OT_pick_ik_rig.bl_idname, text=label, translate=False).uid = uid
            if not entries:
                self.layout.label(text=T("No rigs on this armature."))


class BF_OT_rename_ik_rig(fk._TranslatedTip, bpy.types.Operator):
    bl_idname = "boneforge.rename_ik_rig"
    bl_label = "Rename Rig"
    bl_description = "Change the rig label and keep all bone names"
    bl_options = {'REGISTER', 'UNDO'}
    name: bpy.props.StringProperty(name="Name", maxlen=64, description="Leave blank to use bone names.")
    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        from . import ik_chain as ik
        if not ik._active(context):
            cls.poll_message_set(T("Select an IK/FK chain."))
            return False
        return True

    def invoke(self, context, event):
        from . import ik_chain as ik
        self.uid = ik._active(context)
        _, parts = ik._parts(context.object, self.uid)
        if "Target" not in parts:
            return {'CANCELLED'}
        self.name = parts["Target"].get(NAME, "")
        return context.window_manager.invoke_props_dialog(self, width=300)

    def draw(self, context):
        self.layout.prop(self, "name", text=T("Name"))
        self.layout.label(text=T("Leave blank to use bone names."))

    def execute(self, context):
        from . import ik_chain as ik
        uid = ik._active(context)
        _, parts = ik._parts(context.object, uid)
        if (self.uid and self.uid != uid) or "Target" not in parts:
            self.report({'WARNING'}, T(ik.BUSY))
            return {'CANCELLED'}
        name = self.name.strip()
        if name and any(other != uid and name.casefold() == (label or bones).casefold()
                        for other, label, bones in rigs(context.object)):
            self.report({'WARNING'}, T("Rig name already in use."))
            return {'CANCELLED'}
        target = parts["Target"]
        if name:
            target[NAME] = name
        elif NAME in target:
            del target[NAME]
        return {'FINISHED'}


CLASSES = (BF_OT_ik_tab, BF_OT_pick_ik_rig, BF_MT_ik_rigs, BF_OT_rename_ik_rig)
