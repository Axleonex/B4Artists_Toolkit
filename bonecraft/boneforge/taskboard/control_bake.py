"""Bake managed links only. Verify the evaluated pose before removing helpers."""
import bpy
from boneforge.i18n import T


def _scope(ctx, whole, chain_uid=""):
    from . import control_rig as fk, ik_chain as ik
    arm = ctx.object
    pairs = fk._pairs(arm)
    if chain_uid:
        if ik._active(ctx) != chain_uid:
            raise ValueError(T("Select an IK/FK chain."))
        picked = ik._parts(arm, chain_uid)[0]
    else:
        picked = arm.pose.bones if whole else fk._selection(ctx)
    sources = {pairs[p.name][0].name for p in picked if p.name in pairs}
    uids = {pairs.get(p.name, (p,))[0].get(ik.ID) for p in picked} - {None}
    links, helpers = [], []
    for uid in uids:
        chain, parts = ik._parts(arm, uid)
        if not ik._safe(arm, uid, chain, parts, baking=True):
            raise ValueError(T(ik.BUSY))
        helpers.extend(parts.values())
        for p in chain:
            sources.add(p.name)
            links.extend(c for c in p.constraints if c.name in (ik.LINK + uid, ik.SCALE + uid, "BC Volume " + uid))
    for name in sorted(sources):
        if name in pairs:
            _, ctrl, link = pairs[name]
            if fk._in_use(arm, ctrl, link, baking=True):
                raise ValueError(ctrl.name + " · " + T("Control is in use or its link changed."))
            helpers.append(ctrl)
            links.append(link)
    if not sources:
        raise ValueError(T("Select Controls"))
    data = arm.animation_data
    paths = tuple(p.path_from_id() for p in helpers)
    if data and (data.nla_tracks or data.use_tweak_mode or
                 any(f.data_path.startswith(paths) for f in data.drivers)):
        raise ValueError("Bake requires a single active action without NLA or driven handles")
    return [arm.pose.bones[n] for n in sorted(sources)], links, helpers


def _backup(ctx, arm):
    copy = arm.copy()
    copy.data = arm.data.copy()
    copy.name = arm.name + " · Before Bake"
    ctx.scene.collection.objects.link(copy)
    for owner in [copy, *copy.pose.bones]:
        for c in owner.constraints:
            for field in ("target", "pole_target", "space_object"):
                if getattr(c, field, None) == arm:
                    setattr(c, field, copy)
    if copy.animation_data:
        for fc in copy.animation_data.drivers:
            for var in fc.driver.variables:
                for t in var.targets:
                    if t.id == arm:
                        t.id = copy
    copy.hide_render = copy.hide_viewport = True
    return copy


def _strip_curves(data, paths):
    if hasattr(data.action, "layers"):
        groups = [bag.fcurves for layer in data.action.layers for strip in layer.strips
                  for bag in getattr(strip, "channelbags", ()) if bag.slot == data.action_slot]
    else:
        groups = [data.action.fcurves]
    for curves in groups:
        for fc in list(curves):
            if fc.data_path.startswith(paths):
                curves.remove(fc)


def _sample(arm, pb):
    mat = pb.matrix.copy()
    return mat, arm.convert_space(pose_bone=pb, matrix=mat, from_space='POSE', to_space='LOCAL')


def _key(pb, matrix, frame):
    prev, euler = pb.rotation_quaternion.copy(), pb.rotation_euler.copy()
    pb.matrix_basis = matrix
    if pb.rotation_mode == 'QUATERNION':
        if prev.dot(pb.rotation_quaternion) < 0:
            pb.rotation_quaternion.negate()
        rotation = 'rotation_quaternion'
    elif pb.rotation_mode == 'AXIS_ANGLE':
        rotation = 'rotation_axis_angle'
    else:
        pb.rotation_euler.make_compatible(euler)
        rotation = 'rotation_euler'
    for path in ('location', rotation, 'scale'):
        if not pb.keyframe_insert(data_path=path, frame=frame, group=pb.name):
            raise ValueError("Cannot key " + pb.name)


def _bake(ctx, bones, links, helpers, frames, remove, backup):
    from . import control_rig as fk, ik_chain as ik
    arm, scene = ctx.object, ctx.scene
    current, sub = scene.frame_current, scene.frame_subframe
    basis = [p.matrix_basis.copy() for p in bones]
    mutes = [c.mute for c in links]
    data = arm.animation_data_create()
    old, slot = data.action, getattr(data, "action_slot", None)
    samples = {}
    working = None
    saved = None
    try:
        for frame in frames:
            scene.frame_set(frame)
            samples[frame] = [_sample(arm, p) for p in bones]
        scene.frame_set(current, subframe=sub)
        if backup:
            saved = _backup(ctx, arm)
        working = old.copy() if old else bpy.data.actions.new(arm.name + " · Bake")
        data.action = working
        if slot:
            data.action_slot = working.slots[slot.identifier]
        if old and remove:
            _strip_curves(data, tuple(p.path_from_id() for p in helpers) +
                          tuple(c.path_from_id() for c in links))
        for link in links:
            link.mute = True
        for frame in frames:
            for p, (_, local) in zip(bones, samples[frame]):
                _key(p, local, frame)
        arm.update_tag()
        for frame in frames:
            scene.frame_set(frame)
            if any(not c.mute for c in links):
                raise ValueError("Animated constraint state")
            for p, (expected, _) in zip(bones, samples[frame]):
                if not all(abs(a-b) <= .0002 for x, y in zip(p.matrix, expected) for a, b in zip(x, y)):
                    raise ValueError(f"Pose mismatch · {p.name} · {frame}")
    except Exception:
        data.action = old
        if slot:
            data.action_slot = slot
        for c, mute in zip(links, mutes):
            c.mute = mute
        for p, matrix in zip(bones, basis):
            p.matrix_basis = matrix
        if working and not working.users:
            bpy.data.actions.remove(working)
        if saved:
            block = saved.data
            bpy.data.objects.remove(saved, do_unlink=True)
            if not block.users:
                bpy.data.armatures.remove(block)
        raise
    finally:
        scene.frame_set(current, subframe=sub)
    if old and not backup and old.is_editable:
        old.use_fake_user = True
    if remove:
        names = [p.name for p in bones]
        drop = [p.name for p in helpers]
        for p in bones:
            for c in list(p.constraints):
                if c in links:
                    c.driver_remove("influence")
                    p.constraints.remove(c)
            if ik.ID in p:
                del p[ik.ID]
        fk._delete_bones(arm, drop)
        for key in ("BoneCraft FK", ik.GROUP):
            group = arm.data.collections.get(key)
            if group and group.is_solo:
                group.is_solo = False
        fk._select(arm, names)
    return len(samples)


class BF_OT_bake_handles(bpy.types.Operator):
    bl_idname = "boneforge.bake_handles"
    bl_label = "Bake Rig"
    bl_description = "Key evaluated poses on original bones and verify every frame before removing controls"
    bl_options = {'REGISTER', 'UNDO'}
    chain_uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    whole: bpy.props.BoolProperty(name="Entire Armature")
    start: bpy.props.IntProperty(name="Start", default=1)
    end: bpy.props.IntProperty(name="End", default=250)
    backup: bpy.props.BoolProperty(name="Keep Backup", default=True)
    remove: bpy.props.BoolProperty(name="Remove Controls", default=True)

    @classmethod
    def description(cls, context, properties):
        return T("Bake only this rig to its original bones" if properties.chain_uid else cls.bl_description)

    @classmethod
    def poll(cls, context):
        from . import control_rig as fk
        return fk._editable(context) and any(p.get(fk._TAG) or p.get("_bc_chain") for p in context.object.pose.bones)

    def invoke(self, context, event):
        self.start, self.end = context.scene.frame_start, context.scene.frame_end
        return context.window_manager.invoke_props_dialog(self, width=330)

    def draw(self, context):
        if self.chain_uid:
            from . import ik_chain, ik_picker
            chain, parts = ik_chain._parts(context.object, self.chain_uid)
            if chain and "Target" in parts:
                self.layout.label(text=parts["Target"].get(ik_picker.NAME) or ik_picker.span(chain), translate=False)
        else:
            self.layout.prop(self, "whole", text=T("Entire Armature"))
        row = self.layout.row()
        row.prop(self, "start")
        row.prop(self, "end")
        self.layout.prop(self, "backup", text=T("Keep Backup"))
        self.layout.prop(self, "remove", text=T("Remove Controls"))
        if not self.remove:
            self.layout.label(text=T("Control links will be muted."))

    def execute(self, context):
        try:
            scope = _scope(context, self.whole, self.chain_uid)
            frames = range(self.start, self.end+1)
            if not frames or len(frames)*len(scope[0]) > 500000:
                raise ValueError("Check frame range · maximum 500000 bone samples")
            count = _bake(context, *scope, frames, self.remove, self.backup)
        except (ValueError, RuntimeError, KeyError, TypeError, AttributeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, f"{T('Bake Rig')} · {len(scope[0])} × {count}")
        return {'FINISHED'}


def register():
    bpy.utils.register_class(BF_OT_bake_handles)


def unregister():
    bpy.utils.unregister_class(BF_OT_bake_handles)
