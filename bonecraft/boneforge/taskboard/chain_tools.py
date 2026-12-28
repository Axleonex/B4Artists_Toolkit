"""Chain operations on the current Pose Mode selection."""
from math import radians
from uuid import uuid4
import bpy
from mathutils import Matrix
from boneforge.i18n import T
from . import control_rig as fk, ik_chain as ik

LABELS = {"DISTRIBUTE": "Distribute Rotation", "TWIST": "Generate Twist Bones", "STRETCH": "Stretch Chain"}


def _weights(arm, sources):
    plans = []
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH' or not any(m.type == 'ARMATURE' and m.object == arm for m in obj.modifiers):
            continue
        for src in sources:
            group = obj.vertex_groups.get(src.name)
            if not group:
                continue
            if obj.data.users > 1 or not obj.data.is_editable or not obj.is_editable or group.lock_weight:
                raise ValueError("Shared or locked weights · " + obj.name)
            local = src.bone.matrix_local.inverted_safe() @ arm.matrix_world.inverted_safe() @ obj.matrix_world
            values = []
            for v in obj.data.vertices:
                for slot in v.groups:
                    if slot.group == group.index and slot.weight > 0:
                        t = (local @ v.co).y / src.bone.length
                        values.append((v.index, slot.weight, max(0., min(1., t))))
            plans.append((obj, group, src.name, values))
    return plans


def _twist(context, sources, count, weights):
    arm = context.object
    plans = _weights(arm, sources) if weights else []
    created = {p.name: [] for p in sources}
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        bones = arm.data.edit_bones
        for name, items in created.items():
            src = bones[name]
            for i in range(count):
                b = bones.new(f"DEF-Twist-{i+1}-" + name)
                while any(obj.vertex_groups.get(b.name) for obj, *_ in plans):
                    b.name = "DEF-Twist-" + uuid4().hex[:12]
                items.append(b.name)
                b.head = src.head.lerp(src.tail, i/count)
                b.tail = src.head.lerp(src.tail, (i+1)/count)
                b.roll, b.parent, b.use_deform = src.roll, src, True
    finally:
        bpy.ops.object.mode_set(mode='POSE')
    group = arm.data.collections.get("BoneCraft Twist") or arm.data.collections.new("BoneCraft Twist")
    for name, items in created.items():
        for i, item in enumerate(items):
            p = arm.pose.bones[item]
            group.assign(p.bone)
            p.rotation_mode = 'XYZ'
            driver = p.driver_add("rotation_euler", 1).driver
            var = driver.variables.new()
            var.name, var.type = "twist", 'TRANSFORMS'
            t = var.targets[0]
            t.id, t.bone_target = arm, name
            t.transform_type, t.transform_space, t.rotation_mode = 'ROT_Y', 'LOCAL_SPACE', 'SWING_TWIST_Y'
            # Inherit swing and subtract the unneeded portion of the parent's twist.
            driver.expression = f"twist*{(i+.5)/count-1!r}"
    for obj, group, name, values in plans:
        groups = [obj.vertex_groups.new(name=n) for n in created[name]]
        for idx, w, t in values:
            pos = max(0., min(count-1, t*count-.5))
            first, blend = int(pos), pos-int(pos)
            groups[first].add([idx], w*(1-blend), 'REPLACE')
            if blend:
                groups[first+1].add([idx], w*blend, 'REPLACE')
            group.remove([idx])
    fk._select(arm, [item for items in created.values() for item in items])


def _distribute(arm, chain, op):
    if any(b.lock_rotation['XYZ'.index(op.axis)] for b in chain):
        raise ValueError("Locked axis · " + op.axis)
    weights = list(range(1, len(chain)+1)) if op.falloff != 'EVEN' else [1]*len(chain)
    if op.falloff == 'ROOT':
        weights.reverse()
    if any(b.get("_bc_rotation") for b in chain):
        raise ValueError("Edit the existing rotation driver")
    if op.live:
        if any(fk._animated(b) or b.rotation_mode in {'QUATERNION', 'AXIS_ANGLE'} for b in chain):
            raise ValueError("Live distribution requires unanimated Euler bones")
        key = "BC Rotation " + uuid4().hex[:6]
        arm[key] = op.angle
        arm.id_properties_ui(key).update(subtype='ANGLE', soft_min=-3.14159, soft_max=3.14159)
    for pb, w in zip(chain, weights):
        portion = w/sum(weights)
        if op.live:
            i = 'XYZ'.index(op.axis)
            base = pb.rotation_euler[i]
            driver = pb.driver_add("rotation_euler", i).driver
            var = driver.variables.new()
            var.name, var.type = "amount", 'SINGLE_PROP'
            var.targets[0].id, var.targets[0].data_path = arm, f'["{key}"]'
            driver.expression = f"{base!r}+amount*{portion!r}"
            pb["_bc_rotation"] = key
        else:
            pb.matrix_basis = pb.matrix_basis @ Matrix.Rotation(op.angle*portion, 4, op.axis)


class BF_OT_chain_tool(bpy.types.Operator):
    bl_idname = "boneforge.chain_tool"
    bl_label = "Chain Tools"
    bl_options = {'REGISTER', 'UNDO'}
    action: bpy.props.EnumProperty(items=[(k,v,v) for k,v in LABELS.items()], options={'HIDDEN'})
    count: bpy.props.IntProperty(name="Twist Bones", min=1, max=16, default=3)
    weights: bpy.props.BoolProperty(name="Split Mesh Weights", default=False)
    angle: bpy.props.FloatProperty(name="Total Rotation", subtype='ANGLE', default=radians(90))
    axis: bpy.props.EnumProperty(name="Local Axis", items=[(k,k,k) for k in 'XYZ'], default='Y')
    falloff: bpy.props.EnumProperty(name="Distribution", items=[
        ('EVEN','Even','Equal angles'), ('ROOT','Root','More at the root'), ('TIP','Tip','More at the tip')])
    live: bpy.props.BoolProperty(name="Live Driver", default=False)

    @classmethod
    def description(cls, context, properties):
        return T(LABELS.get(properties.action, "Chain Tools")) + " · " + T("Selected Bones")

    @classmethod
    def poll(cls, context):
        return fk._editable(context) and bool(fk._selection(context))

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.label(text=T(LABELS[self.action]))
        if self.action == 'STRETCH':
            for key in ("amount", "maximum", "volume"):
                self.layout.prop(context.window_manager.bc_ik_setup, key)
        else:
            for key in (("count", "weights") if self.action == 'TWIST' else ("axis", "angle", "falloff", "live")):
                self.layout.prop(self, key)

    def execute(self, context):
        arm = context.object
        bones = sorted(fk._selection(context), key=lambda b: len(b.parent_recursive))
        try:
            if self.action == 'TWIST':
                if any(p.get(ik.ROLE) or p.get(fk._TAG) or p.name.startswith("DEF-Twist-") for p in bones):
                    raise ValueError("Select original bones")
                _twist(context, bones, self.count, self.weights)
            else:
                pairs = fk._pairs(arm)
                bones = [pairs.get(p.name, (p,))[0] for p in bones]
                bones.sort(key=lambda b: len(b.parent_recursive))
                if len(bones) < 2 or any(b.parent != a for a,b in zip(bones, bones[1:])):
                    raise ValueError(T(ik.NEED))
                if self.action == 'STRETCH':
                    reason = ik._problem(context, bones)
                    if reason:
                        raise ValueError(T(reason))
                    opts = context.window_manager.bc_ik_setup
                    previous = opts.stretch, opts.endpoint
                    try:
                        opts.stretch, opts.endpoint = True, "TAIL"
                        ik._make(context, bones)
                    finally:
                        opts.stretch, opts.endpoint = previous
                else:
                    _distribute(arm, [pairs[p.name][1] if p.name in pairs else p for p in bones], self)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        context.view_layer.update()
        return {'FINISHED'}


def draw(layout, context):
    head, body = layout.panel("bc_chains", default_closed=True)
    head.label(text=T("Chain Tools"))
    if body:
        for key, label in LABELS.items():
            body.operator("boneforge.chain_tool", text=T(label)).action = key
        active = context.active_pose_bone
        if active and active.get("_bc_rotation") and active["_bc_rotation"] in context.object.keys():
            key = active["_bc_rotation"]
            if key.startswith("BC Rotation "):
                body.prop(context.object, f'["{bpy.utils.escape_identifier(key)}"]', text=T("Rotation"))


def register():
    bpy.utils.register_class(BF_OT_chain_tool)


def unregister():
    bpy.utils.unregister_class(BF_OT_chain_tool)
