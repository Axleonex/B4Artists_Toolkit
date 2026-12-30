"""On-demand, per-rig recommendations. Never run mesh scans during redraw."""
from dataclasses import dataclass
from hashlib import sha256
import json

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, StringProperty
from bpy.types import Menu, Operator

from boneforge.core import find_avatar_armature
from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T
from . import analyzer, tasks


PROFILES = ("Automatic", "Mechanical", "Humanoid", "Creature", "VRChat Avatar", "Custom")
_REPORTS = {}
DISMISSED = "_bc_dismissed_checks"


@dataclass(frozen=True)
class Finding:
    key: str
    title: str
    bones: tuple = ()
    meshes: tuple = ()
    details: tuple = ()
    critical: bool = False

    @property
    def signature(self):
        # A changed set of affected items must appear again.
        return sha256(repr(self).encode()).hexdigest()[:24]


def detect(arm):
    return _automatic(arm) if arm.bc_rig_type == "Automatic" else arm.bc_rig_type


def _automatic(arm):
    from boneforge.mechanisms import records
    if not arm or arm.type != 'ARMATURE':
        return "Custom"
    if hasattr(arm.data, "bonecraft_mech") and records.has_records(arm.data):
        return "Mechanical"
    if "boneforge_vrchat_rank" in arm:
        return "VRChat Avatar"
    names = {b.name.lower().split(":")[-1] for b in arm.data.bones}
    if "head" in names and names.intersection({"hips", "spine", "pelvis"}):
        return "Humanoid"
    if any(o.type == 'MESH' and o.parent_type == 'BONE' for o in arm.children):
        return "Mechanical"
    if names.intersection({"tail", "tail.001", "wing.l", "wing.r"}):
        return "Creature"
    return "Custom"


# Blender requires dynamic enum strings to outlive the callback.
_LABELS = {}


def _profiles(arm, context):
    names = (T("Automatic") + " · " + T(_automatic(arm)), *(T(name) for name in PROFILES[1:]))
    if names not in _LABELS:
        _LABELS[names] = [(key, names[i], names[i], i) for i, key in enumerate(PROFILES)]
    return _LABELS[names]


def _chain(p, con):
    chain = [p, *p.parent_recursive]
    return chain[:con.chain_count] if con.chain_count else chain


def _needs_pole(p, profile):
    for c in p.constraints:
        if c.type != 'IK' or c.mute or c.pole_target or not c.target:
            continue
        chain = _chain(p, c)
        if len(chain) < 2:
            continue
        if profile == "Mechanical" and all(
                sum(getattr(b, "lock_ik_"+ax) or b.lock_rotation[i]
                    for i, ax in enumerate("xyz")) >= 2 for b in chain):
            continue
        return True
    return False


def _unweighted(mesh, deform):
    indices = {g.index for g in mesh.vertex_groups if g.name in deform}
    return (v.index for v in mesh.data.vertices
            if not any(g.group in indices and g.weight > .001 for g in v.groups))


def _bindings(arm, scene, profile):
    """Only consider meshes with an explicit relationship to this rig."""
    broken, loose, weights = [], [], []
    deform = {b.name for b in arm.data.bones if b.use_deform}
    for ob in scene.objects:
        if ob.type != 'MESH':
            continue
        if ob.parent == arm and ob.parent_type == 'BONE':
            if ob.parent_bone not in arm.data.bones:
                broken.append(ob.name)
            continue
        bound = [m for m in ob.modifiers if m.type == 'ARMATURE' and m.object == arm]
        if not bound:
            if ob.parent == arm and ob.parent_type == 'OBJECT':
                loose.append(ob.name)
            continue
        if not any(m.use_vertex_groups and not m.use_bone_envelopes for m in bound):
            continue
        count = sum(1 for _ in _unweighted(ob, deform))
        if count:
            weights.append((ob.name, count))
    if broken:
        yield Finding("binding", "Missing parent bone", meshes=tuple(broken), critical=True)
    if loose and profile == "Mechanical":
        yield Finding("loose", "Attached to the rig only", meshes=tuple(loose),
                      details=(T("For moving parts, use Rigging → Mesh to Bone."),))
    for name, count in weights:
        yield Finding("weights:"+name, "Vertices without weights", meshes=(name,),
                      details=(f"{name} · {count}",))


def _bad_links(arm):
    for p in arm.pose.bones:
        for c in p.constraints:
            if c.mute:
                continue
            target = getattr(c, "target", None)
            sub = getattr(c, "subtarget", "")
            managed = (p.get("_bc_chain_role") or c.name.startswith(("BC IK ", "BoneCraft FK ")))
            # Blender supports intentional targetless IK on ordinary pose bones.
            if (not target and (c.type in {'COPY_TRANSFORMS', 'COPY_ROTATION', 'COPY_LOCATION',
                                         'COPY_SCALE', 'DAMPED_TRACK', 'STRETCH_TO', 'CHILD_OF'}
                                or (c.type == 'IK' and managed))):
                yield p.name
            elif target and target.type == 'ARMATURE' and (
                    (sub and sub not in target.pose.bones) or (managed and not sub and target == arm)):
                yield p.name
            if c.type == 'IK' and c.pole_target and c.pole_target.type == 'ARMATURE':
                if c.pole_subtarget and c.pole_subtarget not in c.pole_target.pose.bones:
                    yield p.name


def _validator(arm, profile):
    from boneforge.advanced_rigging.rig_validator import run_all_checks
    groups, poles = {}, set()
    for r in run_all_checks(arm):
        if r.status not in {'fail', 'warn'}:
            continue
        if r.status == 'warn' and r.check_name == "collections":
            # The raw report includes naming conventions and one row per bone.
            continue
        if r.status == 'warn' and r.check_name == "structure" and r.message.endswith("has no pole target"):
            p = arm.pose.bones.get(r.affected_bone)
            if p and _needs_pole(p, profile):
                poles.add(p.name)
            continue
        groups.setdefault((r.status, r.check_name), []).append(r)
    if poles:
        yield Finding("poles", "Review elbow or knee direction", tuple(sorted(poles)),
                      details=(T("Check for flipping. Use a pole to guide the bend if needed."),))
    for (status, category), rows in groups.items():
        bones = tuple(sorted({r.affected_bone for r in rows if r.affected_bone in arm.pose.bones}))
        details = tuple(dict.fromkeys(r.message for r in rows if r.message))
        yield Finding(f"validator:{category}:{status}", category.replace("_", " ").title(),
                      bones, details=details, critical=status == 'fail')


def _optional(arm, profile):
    if profile in {"Humanoid", "VRChat Avatar"}:
        if tasks.check_twist_bones(arm):
            names = tuple(sorted(tasks._LIMBS_NEEDING_TWIST & set(arm.pose.bones.keys())))
            yield Finding("twist", "Review limb twisting", names,
                          details=(T("For flexible limbs, see Advanced Rigging → Chain Tools."),))
        if tasks.check_face_rig(arm):
            names = ("head",) if "head" in arm.pose.bones else ()
            yield Finding("face", "Review facial controls", names,
                          details=(T("Check facial controls if this rig needs expressions."),))
        if tasks.check_mixamo_bone_names(arm):
            names = tuple(p.name for p in arm.pose.bones if "mixamo" in p.name.lower())
            yield Finding("mixamo", "Review imported names", names,
                          details=(T("See Rig Builder → Retarget Animation."),))
    if profile in {"Humanoid", "Creature", "VRChat Avatar"}:
        # Only suggest space switching on actual hand/foot IK targets.
        targets = {c.subtarget for p in arm.pose.bones for c in p.constraints
                   if c.type == 'IK' and c.target == arm and c.subtarget}
        limbs = tuple(sorted(name for name in targets if name in {"hand.L", "hand.R", "foot.L", "foot.R"}
                            and name in arm.pose.bones and not any(
                                c.type == 'CHILD_OF' for c in arm.pose.bones[name].constraints)))
        if limbs:
            yield Finding("spaces", "Review IK spaces", limbs,
                          details=(T("See Advanced Rigging → Space Switch."),))
    if profile == "VRChat Avatar":
        for check in (tasks.check_vrchat_performance, tasks.check_physbone_hair):
            for task in check(arm):
                yield Finding(task.task_id, task.title, details=(task.description,))


def inspect_rig(arm, scene):
    profile = detect(arm)
    issues = list(_validator(arm, profile))
    broken = tuple(dict.fromkeys(_bad_links(arm)))
    if broken:
        issues.append(Finding("links", "Broken constraint targets", broken, critical=True))
    issues.extend(_bindings(arm, scene, profile))
    issues.extend(_optional(arm, profile))
    ungrouped = tuple(b.name for b in arm.data.bones if not b.collections)
    if ungrouped:
        issues.append(Finding("collections", "Bones outside collections", ungrouped))
    issues.sort(key=lambda item: not item.critical)
    return issues


def _key(arm):
    return getattr(arm, "session_uid", arm.as_pointer())


def _stamp(arm, scene):
    return (_key(scene), _key(arm.data), arm.bc_rig_type, detect(arm), len(arm.data.bones),
            len(arm.data.collections_all), len(scene.objects))


def _scan(arm, scene):
    analyzer.invalidate(arm.name)
    _REPORTS.pop(_key(arm), None)
    results = inspect_rig(arm, scene)
    _REPORTS[_key(arm)] = (_stamp(arm, scene), results)
    return results


def _results(arm, scene):
    entry = _REPORTS.get(_key(arm))
    if entry and entry[0] == _stamp(arm, scene):
        return entry[1]
    return None


def _ignored(arm):
    try:
        data = json.loads(arm.get(DISMISSED, "{}"))
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def _split(arm, results):
    visible, hidden = [], []
    ignored = _ignored(arm)
    for item in results or ():
        muted = not item.critical and ignored.get(item.key) == item.signature
        (hidden if muted else visible).append(item)
    return visible, hidden


def _selectable(ctx, obj):
    return (obj and ctx.view_layer.objects.get(obj.name) == obj
            and not obj.hide_select and obj.visible_get(view_layer=ctx.view_layer))


def _activate(ctx, objects, pose=False):
    available = [o for o in objects if _selectable(ctx, o)]
    if not available:
        raise ValueError(T("Show and unlock the target objects first."))
    if ctx.mode != 'OBJECT' and ctx.object:
        bpy.ops.object.mode_set(mode='OBJECT')
    for old in ctx.selected_objects:
        old.select_set(False)
    for ob in available:
        ob.select_set(True)
    ctx.view_layer.objects.active = available[0]
    if pose:
        bpy.ops.object.mode_set(mode='POSE')
    return len(available)


def _select_bones(ctx, arm, names):
    from . import control_rig, ik_chain
    editable = []
    for name in names:
        p = arm.pose.bones.get(name)
        if not p:
            continue
        if p.get(ik_chain.ROLE, "").startswith("M") and p.get(ik_chain.ID):
            chain, parts = ik_chain._parts(arm, p[ik_chain.ID])
            editable.extend(chain)
            if "Target" in parts:
                editable.append(parts["Target"])
        else:
            editable.append(p)
    picks = list(dict.fromkeys(p.name for p in editable
                 if not getattr(p, "hide", p.bone.hide) and not p.bone.hide_select and
                 (not p.bone.collections or any(control_rig._visible(g) for g in p.bone.collections))))
    if not picks:
        raise ValueError(T("Show and unlock the target bones first."))
    if ctx.object != arm or ctx.mode != 'POSE':
        _activate(ctx, [arm], pose=True)
    control_rig._select(arm, picks)
    return len(picks)


def _organize(arm):
    from .bone_management import role
    if not arm.data.is_editable or arm.data.users != 1 or arm.override_library:
        raise ValueError(T("Use an editable rig with its own armature data."))
    for bone in arm.data.bones:
        if bone.collections:
            continue
        name = "BoneCraft " + role(bone)
        group = arm.data.collections_all.get(name) or arm.data.collections.new(name)
        group.assign(bone)


class BF_OT_CheckRig(Operator):
    """Refresh the active rig’s recommendations after edits. Expand Recommendations to act on them"""
    bl_idname = "boneforge.taskboard_refresh"
    bl_label = "Check Rig"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        if not find_avatar_armature(context):
            cls.poll_message_set(T("Select an armature or a mesh bound to one."))
            return False
        if context.mode.startswith("EDIT"):
            cls.poll_message_set(T("Leave Edit Mode to check the rig."))
            return False
        return True

    def execute(self, context):
        arm = find_avatar_armature(context)
        issues, _ = _split(arm, _scan(arm, context.scene))
        self.report({'INFO'}, f"{arm.name} · {_summary(issues)}")
        return {'FINISHED'}


ACTIONS = {
    "VERTS": "Select Vertices", "POSE": "Pose Mode", "BONES": "Select Bones", "MESH": "Select Meshes",
    "GROUP": "Organize Collections", "DISMISS": "Dismiss", "RESTORE": "Restore",
}


class BF_OT_OverviewAction(Operator):
    bl_idname = "boneforge.overview_action"
    bl_label = "Rig Recommendations"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=[(k, v, v) for k, v in ACTIONS.items()],
                         options={'HIDDEN', 'SKIP_SAVE'})
    signature: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if not find_avatar_armature(context):
            cls.poll_message_set(T("Select an armature or a mesh bound to one."))
            return False
        return True

    @classmethod
    def description(cls, context, properties):
        return T({"GROUP": "Group only unassigned bones by role. Keep existing collections.",
                  "POSE": "Make this rig active and enter Pose Mode",
                  "DISMISS": "Hide this suggestion for the current rig",
                  "RESTORE": "Show this suggestion again"}.get(
                      properties.action, ACTIONS.get(properties.action, "Recommendations")))

    def execute(self, context):
        arm = find_avatar_armature(context)
        try:
            if self.action == "POSE":
                _activate(context, [arm], pose=True)
                return {'FINISHED'}
            if context.mode.startswith("EDIT"):
                raise ValueError(T("Leave Edit Mode to check the rig."))
            # Recheck before changing the scene. A stale button cannot act on a new set.
            items = _scan(arm, context.scene)
            item = next((i for i in items if i.signature == self.signature), None)
            if not item:
                raise ValueError(T("Results changed. Review the updated list."))
            if self.action in {"DISMISS", "RESTORE"}:
                if item.critical or not arm.is_editable:
                    return {'CANCELLED'}
                ignored = _ignored(arm)
                if self.action == "DISMISS":
                    ignored[item.key] = item.signature
                else:
                    ignored.pop(item.key, None)
                arm[DISMISSED] = json.dumps(ignored)
            elif self.action == "GROUP" and item.key == "collections":
                _organize(arm)
                _scan(arm, context.scene)
            elif self.action == "BONES" and item.bones:
                count = _select_bones(context, arm, item.bones)
                self.report({'INFO'}, f"{T('Select Bones')} · {count}")
            elif self.action == "VERTS" and item.key.startswith("weights:"):
                mesh = context.scene.objects[item.meshes[0]]
                if not mesh.data.is_editable:
                    raise ValueError(T("Select an editable mesh."))
                _activate(context, [mesh])
                import bmesh
                indices = set(_unweighted(mesh, {b.name for b in arm.data.bones if b.use_deform}))
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_mode(type='VERT')
                bpy.ops.mesh.select_all(action='DESELECT')
                bm = bmesh.from_edit_mesh(mesh.data)
                bm.verts.index_update()
                for vertex in bm.verts:
                    if not vertex.hide and vertex.index in indices:
                        vertex.select_set(True)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(mesh.data, loop_triangles=False, destructive=False)
            elif self.action == "MESH" and item.meshes:
                count = _activate(context, [context.scene.objects.get(n) for n in item.meshes])
                self.report({'INFO'}, f"{T('Select Meshes')} · {count}")
            else:
                return {'CANCELLED'}
        except (ValueError, RuntimeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def _rig_menu(layout, ctx):
    for arm in sorted((o for o in ctx.view_layer.objects
                       if o.type == 'ARMATURE' and _selectable(ctx, o)), key=lambda a: a.name):
        layout.operator("boneforge.select_object", text=arm.name, icon='ARMATURE_DATA').name = arm.name


class BF_MT_OverviewRigs(Menu):
    bl_idname = "BF_MT_overview_rigs"
    bl_label = "Select Rig"

    def draw(self, context):
        _rig_menu(self.layout, context)


def _action(layout, key, item=None):
    op = layout.operator("boneforge.overview_action", text=T(ACTIONS[key]))
    op.action = key
    if item:
        op.signature = item.signature


def _summary(issues):
    critical = sum(i.critical for i in issues)
    if not issues:
        return T("No open issues")
    return f"{T('Critical')} {critical} · {T('Optional')} {len(issues)-critical}"


def draw(layout, ctx):
    arm = find_avatar_armature(ctx)
    if not arm:
        from boneforge.core import needs
        from boneforge.mechanisms import part_prep
        rigs = [o for o in ctx.view_layer.objects if o.type == 'ARMATURE' and _selectable(ctx, o)]
        if len(rigs) > 1:
            layout.menu(BF_MT_OverviewRigs.bl_idname, text=T("Select Rig"))
        if part_prep.can_draw(ctx) and part_prep.draw_entry(layout, ctx):
            if len(rigs) == 1:
                layout.operator("boneforge.select_object", text=rigs[0].name).name = rigs[0].name
            return
        if len(rigs) <= 1:
            needs.draw(layout, ctx, "Select an armature to use this.", ("ARMATURE",))
        return
    layout.menu(BF_MT_OverviewRigs.bl_idname, text=arm.name, icon='ARMATURE_DATA')
    if ctx.mode != 'POSE' or ctx.object != arm:
        if ctx.object != arm and _selectable(ctx, arm):
            layout.operator("boneforge.select_object", text=T("Select Rig")).name = arm.name
        if _selectable(ctx, arm):
            _action(layout, "POSE")
    layout.prop(arm, "bc_rig_type", text=T("Rig Type"))
    layout.operator("boneforge.taskboard_refresh", text=T("Check Rig"), icon='CHECKMARK')
    results = _results(arm, ctx.scene)
    if results is not None and not ctx.mode.startswith("EDIT"):
        issues, hidden = _split(arm, results)
        icon = 'ERROR' if any(i.critical for i in issues) else 'INFO' if issues else 'CHECKMARK'
        message = _summary(issues)
        if hidden:
            message += f" · {T('Dismissed')} {len(hidden)}"
        draw_wrapped(layout, ctx, message, icon=icon)


def _card(layout, ctx, arm, item, menu=False):
    box = layout if menu else layout.box()
    count = len(item.meshes or item.bones)
    label = T(item.title) + (f" ({count})" if count else "")
    if menu:
        box.label(text=label)
    else:
        draw_wrapped(box, ctx, label, icon='ERROR' if item.critical else 'INFO')
        if item.details:
            draw_wrapped(box, ctx, item.details[0])
            if len(item.details) > 1:
                header, body = box.panel("bc_detail_" + item.signature, default_closed=True)
                header.label(text=T("Details") + f" ({len(item.details)-1})")
                if body:
                    for line in item.details[1:]:
                        draw_wrapped(body, ctx, line)
    if item.bones:
        _action(box, "BONES", item)
    if item.meshes:
        _action(box, "MESH", item)
    if item.key.startswith("weights:"):
        _action(box, "VERTS", item)
    if item.key == "collections":
        if arm.data.is_editable and arm.data.users == 1 and not arm.override_library:
            _action(box, "GROUP", item)
    elif item.key.startswith("validator:"):
        box.operator("boneforge.open_health_check", text=T("Rig Validator"))
    if arm.is_editable and not item.critical:
        _action(box, "DISMISS", item)


def draw_results(layout, ctx, arm, menu=False):
    results = _results(arm, ctx.scene)
    if results is None:
        draw_wrapped(layout, ctx, T("Run Check Rig in Overview."))
        return
    issues, hidden = _split(arm, results)
    for item in issues:
        _card(layout, ctx, arm, item, menu)
    if hidden:
        body = layout
        if not menu:
            header, body = layout.panel("bc_hidden_recs", default_closed=True)
            header.label(text=T("Dismissed") + f" ({len(hidden)})")
        if body:
            for item in hidden:
                body.label(text=T(item.title))
                _action(body, "RESTORE", item)
    if not issues and not hidden:
        draw_wrapped(layout, ctx, T("No open issues"), icon='CHECKMARK')


class BF_MT_Overview(Menu):
    bl_idname = "BF_MT_overview"
    bl_label = "Overview"

    def draw(self, context):
        layout = self.layout
        arm = find_avatar_armature(context)
        layout.menu(BF_MT_OverviewRigs.bl_idname, text=T("Select Rig"))
        if arm and context.mode != 'POSE':
            _action(layout, "POSE")
        layout.operator("boneforge.taskboard_refresh", text=T("Check Rig"))
        if arm and _results(arm, context.scene):
            draw_results(layout, context, arm, menu=True)


def _menu(self, context):
    self.layout.menu(BF_MT_Overview.bl_idname, text="BoneCraft · " + T("Overview"))


@persistent
def _clear(*args):
    _REPORTS.clear()


_CLASSES = (BF_OT_CheckRig, BF_OT_OverviewAction, BF_MT_OverviewRigs, BF_MT_Overview)
_MENUS = (bpy.types.VIEW3D_MT_pose, bpy.types.VIEW3D_MT_object)
_HANDLERS = (bpy.app.handlers.load_post, bpy.app.handlers.undo_post, bpy.app.handlers.redo_post)


def register():
    bpy.types.Object.bc_rig_type = EnumProperty(
        name="Rig Type", items=_profiles,
        description="Choose which recommendations apply to this rig")
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    for menu in _MENUS:
        menu.append(_menu)
    for handlers in _HANDLERS:
        handlers.append(_clear)


def unregister():
    _clear()
    for handlers in _HANDLERS:
        if _clear in handlers:
            handlers.remove(_clear)
    for menu in _MENUS:
        menu.remove(_menu)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.Object.bc_rig_type
