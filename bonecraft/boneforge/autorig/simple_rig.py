"""Body-only shortcut. Keep the detailed wizard and its saved state independent."""
from collections import defaultdict
from functools import lru_cache
from math import isfinite

import bpy
from mathutils import Vector
from bpy.props import BoolProperty, PointerProperty, StringProperty
from boneforge.i18n import T
from . import body_gen, builder_access, inference, quick_skin, session, skin_gen
from .constants import BODY_MARKERS, REQUIRED_BODY_MARKERS


def _problem(obj):
    if obj is None or obj.type != 'MESH':
        return "Select a character mesh."
    if obj.mode != 'OBJECT':
        return "Switch to Object Mode."
    if obj.find_armature() or any(m.type == 'ARMATURE' and m.object for m in obj.modifiers):
        return "This mesh already has a rig."
    if obj.library or obj.data.library or obj.data.users > 1:
        return "Make the mesh local and single-user first."
    if not obj.data.polygons or min(obj.dimensions) < 1e-6:
        return "Select a 3D character with faces."
    return ""


def _mixamo(obj):
    """Read orphaned Mixamo weights as landmarks and as a non-destructive bind."""
    mapping = dict(Hips='spine', Spine='spine.001', Spine1='spine.001',
                   Spine2='spine.002', Neck='neck', Head='head')
    for side, letter in [('Left', '.L'), ('Right', '.R')]:
        for suffix, bone in [('Shoulder','spine.002'), ('Arm','upper_arm'+letter),
                             ('ForeArm','forearm'+letter), ('Hand','hand'+letter),
                             ('UpLeg','thigh'+letter), ('Leg','shin'+letter),
                             ('Foot','foot'+letter), ('ToeBase','toe'+letter)]:
            mapping[side+suffix] = bone
    names = {}
    for group in obj.vertex_groups:
        if group.name.startswith('mixamorig:'):
            name = group.name.split(':', 1)[1]
            for prefix in ('LeftHand', 'RightHand'):
                if name.startswith(prefix):
                    name = prefix
            if name in mapping:
                names[group.index] = name
    if not {'LeftHand','RightHand','LeftFoot','RightFoot','Hips','Head'} <= set(names.values()):
        return {}, None
    mass = defaultdict(float)
    sums = defaultdict(Vector)
    rows = []
    for v in obj.data.vertices:
        pos = obj.matrix_world @ v.co
        row = defaultdict(float)
        weights = defaultdict(float)
        for g in v.groups:
            name = names.get(g.group)
            if name and g.weight > 0:
                row[mapping[name]] += g.weight
                weights[name] += g.weight
        total = sum(row.values())
        if total < .001:
            return {}, None
        rows.append({key: w / total for key, w in row.items()})
        for key, w in weights.items():
            sums[key] += pos*w
            mass[key] += w
        # A seam between adjacent segments approximates their joint centre.
        for side in ('Left', 'Right'):
            for a, b in [('Arm','ForeArm'), ('ForeArm','Hand'), ('Leg','Foot'),
                         ('UpLeg','Leg'), ('Shoulder','Arm')]:
                w = min(weights.get(side+a, 0), weights.get(side+b, 0))
                if w:
                    key = side+a+b
                    sums[key] += pos*w
                    mass[key] += w
    centers = {k: v/mass[k] for k, v in sums.items() if mass[k] > .1}
    hints = {}
    for side, suffix in [('Left','_LEFT'), ('Right','_RIGHT')]:
        for key, marker in [('ShoulderArm','SHOULDER'), ('ArmForeArm','ELBOW'),
                            ('ForeArmHand','WRIST'), ('UpLegLeg','KNEE'),
                            ('LegFoot','ANKLE'), ('ToeBase','TOE')]:
            if side+key in centers:
                hints[marker+suffix] = centers[side+key]
        for key, marker in [('Hand','WRIST'), ('Foot','ANKLE')]:
            if side+key in centers:
                hints.setdefault(marker+suffix, centers[side+key])
    if 'Neck' in centers:
        hints['NECK_BASE'] = centers['Neck']
    return hints, rows


def body_proposals(context, obj):
    """Shared initial fit. Neither reset a wizard session nor bind the mesh."""
    cloud = inference.sample_point_cloud(obj, context=context)
    result = inference.detect_landmarks(cloud, inference._model_path(context))
    if not result.success:
        raise ValueError(result.message)
    hints, _ = _mixamo(obj)
    return {**result.proposals, **{k: (v, 1.0) for k, v in hints.items()}}


def _detect(context, obj, draft, *, one_click=False):
    session.reset_session(draft)
    draft.rig_mode = context.scene.bc_quick_mode
    draft.mesh_object_name = obj.name
    draft.rig_type = 'BODY_ONLY'
    draft.finger_count = 0
    session._ensure_marker_slots(draft)
    proposals = body_proposals(context, obj)
    missing = []
    for name in BODY_MARKERS:
        marker = session.get_body_marker(draft, name)
        point, score = proposals.get(name, (None, 0))
        if point is not None:
            marker.position = point
            marker.confidence = score
            marker.confirmed = True
        else:
            marker.position = obj.matrix_world @ (sum((Vector(c) for c in obj.bound_box), Vector()) / 8)
        # A low score alone is a review suggestion, not an invalid joint.
        if name in REQUIRED_BODY_MARKERS and (point is None or (not one_click and score < .48)):
            missing.append(name)
    h = obj.dimensions.z
    if h < max(obj.dimensions.x, obj.dimensions.y)*.65:
        raise ValueError("Stand the character upright with Z up.")
    def at(name):
        return Vector(session.get_body_marker(draft, name).position)
    for joint in ('WRIST','ANKLE'):
        if (at(joint+'_LEFT')-at(joint+'_RIGHT')).length < h*.045:
            missing.extend([joint+'_LEFT', joint+'_RIGHT'])
    if not at('HEAD_TOP').z > at('NECK_BASE').z > at('PELVIS').z:
        missing.extend(['HEAD_TOP','NECK_BASE','PELVIS'])
    # A perfectly straight two-bone chain has no preferred IK bending plane.
    # Seed only singular chains, before the user has a chance to edit them.
    for side in ('_LEFT', '_RIGHT'):
        front = at('TOE'+side) - at('ANKLE'+side)
        front.z = 0
        front.normalize()
        for start, mid, end, axis in [('HIP','KNEE','ANKLE',front),
                                      ('SHOULDER','ELBOW','WRIST',-front)]:
            a, b, c = (at(key+side) for key in (start,mid,end))
            line = c-a
            if line.length < .05*h:
                missing.append(mid+side)
                continue
            bend = b-a-(b-a).project(line)
            perpendicular = axis-axis.project(line)
            if bend.length < .006*h and perpendicular.length > .1:
                marker = session.get_body_marker(draft, mid+side)
                marker.position = b + perpendicular.normalized()*(.012*h)
    if one_click and missing:
        raise ValueError(T("Could not fit the body. Use Rigging Wizard to place the joints."))
    return list(dict.fromkeys(missing))


def _skin_rows(context, obj, rig, draft, reuse=True):
    """Weight a disposable copy so fallback skinning cannot erase user groups."""
    rows = _mixamo(obj)[1] if reuse else None
    if rows is not None:
        return rows
    temp = obj.copy()
    temp.data = obj.data.copy()
    data = temp.data
    try:
        context.scene.collection.objects.link(temp)
        temp.modifiers.clear()
        temp.vertex_groups.clear()
        context.view_layer.update()
        result = skin_gen.apply_production_weights(context, temp, rig, draft)
        if not result.success:
            raise RuntimeError("Could not attach the mesh.")
        groups = {g.index:g.name for g in temp.vertex_groups if g.name in rig.data.bones
                  and rig.data.bones[g.name].use_deform}
        return [{groups[g.group]:g.weight for g in v.groups if g.group in groups and g.weight > 0}
                for v in data.vertices]
    finally:
        bpy.data.objects.remove(temp, do_unlink=True)
        if not data.users:
            bpy.data.meshes.remove(data)


def _handles(rig, height, shapes, fk=False):
    """Use native bones for Quick FK and endpoint handles for IK."""
    rig['bc_simple_body'] = True
    rig.data.show_bone_custom_shapes = not fk
    if fk:
        rig.data.display_type = 'OCTAHEDRAL'
        for pb in rig.pose.bones:
            # The grip preset still drives its child knuckles as a unit.
            pb.bone.hide = pb.name.startswith(('f_', 'thumb.')) and '.01.' not in pb.name
            pb.select = False
        rig.data.bones.active = rig.data.bones['spine']
        rig.pose.bones['spine'].select = True
        return
    handles = {'spine':.115, 'spine.002':.125, 'head':.085}
    for side in ('.L', '.R'):
        handles['hand_ik'+side] = .047
        handles['foot_ik'+side] = .052
    if rig.get('bc_custom_body'):
        chest = sorted(n for n in rig.data.bones.keys() if n.startswith("spine."))[-1]
        handles[chest] = handles.pop("spine.002")
    # A wire box remains selectable from front, side and top views.
    verts = [(x,y,z) for x in (-1,1) for y in (-1,1) for z in (-1,1)]
    edges = [(a,a^bit) for a in range(8) for bit in (1,2,4) if a < (a^bit)]
    mesh = bpy.data.meshes.new("BC Body Handle")
    mesh.from_pydata(verts, edges, [])
    mesh.update()
    shape = bpy.data.objects.new("BC Body Handle", mesh)
    shapes.append(shape)
    for pb in rig.pose.bones:
        name = pb.name
        pb.bone.hide = name not in handles
        pb.select = False
        if name not in handles:
            continue
        radius = handles[name]*height
        pb.custom_shape = shape
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (radius, radius*.47, radius*.72)
        if name=='head' or name.startswith('spine.'):
            pb.custom_shape_translation.y = pb.length*.5
        pb.bone.color.palette = 'CUSTOM'
        pb.bone.color.custom.normal = ((.16,.63,1) if name.endswith('.L') else
                                       (1,.52,.10) if name.endswith('.R') else (.18,.94,.66))
        pb.bone.color.custom.select = (1,.87,.35)
        pb.bone.color.custom.active = (1,1,.84)
    rig.data.bones.active = rig.data.bones['spine']
    rig.pose.bones['spine'].select = True


def _rebuild_rows(obj, rig, rows, renamed, managed, quick):
    """Reuse matching weights and keep changed weights under a backup name."""
    deform = {b.name for b in rig.data.bones if b.use_deform}
    conflicts = deform.intersection(obj.vertex_groups.keys())
    if not conflicts and not managed:
        return rows

    # Older Quick Rigs left no tag. Require both an orphan modifier and the
    # body signature. The modifier may have been imported with the model.
    if quick and not managed:
        old_body = {'spine', 'head', 'thigh.L', 'thigh.R', 'upper_arm.L', 'upper_arm.R'}
        orphan = any(m.type == 'ARMATURE' and not m.object for m in obj.modifiers)
        if orphan and old_body <= conflicts:
            # Remember legacy fingers and face even on a Body Only rebuild.
            from .constants import FINGER_BONE_NAMES_5
            extras = {pattern.format(side=side) for side in 'LR'
                      for chain in FINGER_BONE_NAMES_5.values() for pattern in chain}
            extras.update(('brow.L', 'brow.R', 'eye.L', 'eye.R', 'nose_tip', 'cheek.L',
                           'cheek.R', 'lip_upper', 'lip_lower', 'chin', 'jaw.L', 'jaw.R'))
            for name in conflicts | extras.intersection(obj.vertex_groups.keys()):
                managed[name] = name
    if not quick or _problem(obj) or any(managed.get(n) != n for n in conflicts):
        raise ValueError("Matching body groups already exist. Use Rigging Wizard.")

    # Compare sparse columns, including old entries absent in the new skin.
    # Count matches so missing entries also disqualify a candidate.
    candidates = {g.index: (g, managed[g.name]) for g in obj.vertex_groups
                  if managed.get(g.name) in deform}
    needed = defaultdict(int)
    matches = defaultdict(int)
    for v, row in zip(obj.data.vertices, rows):
        for name in row:
            needed[name] += 1
        for item in v.groups:
            index = item.group
            if index not in candidates:
                continue
            name = candidates[index][1]
            if abs(item.weight - row.get(name, -1.)) > 1e-7:
                del candidates[index]
            else:
                matches[index] += 1

    # Prefer the active group. Otherwise swap in a saved set from a prior
    # variant so repeatedly changing variants does not duplicate weights.
    reuse = {}
    for index, (group, name) in candidates.items():
        if matches[index] == needed[name] and (name not in reuse or group.name == name):
            reuse[name] = group
    for name in sorted(conflicts | reuse.keys()):
        group = obj.vertex_groups.get(name)
        if group is not None:
            if reuse.get(name) == group:
                continue
            renamed.append((group, name))
            group.name = 'BC Saved - ' + name
            managed[group.name] = name
            del managed[name]
        if name in reuse:
            saved = reuse[name]
            renamed.append((saved, saved.name))
            del managed[saved.name]
            saved.name = name
            managed[name] = name
    return [{name: w for name, w in row.items() if name not in reuse} for row in rows]


def _build(context, obj, draft, custom=None):
    for name in REQUIRED_BODY_MARKERS:
        marker = session.get_body_marker(draft, name)
        if not marker.confirmed or not all(isfinite(v) for v in marker.position):
            raise ValueError("Place " + name.lower().replace('_',' ') + " first.")
    session.recalculate_derived_joints(draft, context)
    layer = context.view_layer
    was_active, selected = layer.objects.active, list(context.selected_objects)
    before = {o.as_pointer() for o in bpy.data.objects if o.type == 'ARMATURE'}
    rig = None
    added, shapes, keys, renamed = [], [], [], []
    modifier = None
    was_selected = obj.select_get()
    original_group = obj.vertex_groups.active_index
    draft.snapshot_blend_data = "{}"
    try:
        for ob in selected:
            ob.select_set(False)
        layer.objects.active = obj
        obj.select_set(True)
        fk = draft.rig_mode == 'FK_ONLY'
        result = body_gen.generate_body_rig(context, draft, include_targets=not fk)
        if not result.success:
            raise RuntimeError(result.message)
        rig = bpy.data.objects[result.armature_object_name]
        rig.name = obj.name + " Body"
        if len(rig.data.bones) != result.bone_count:
            raise ValueError("Overlapping joints. Separate them before continuing.")
        if custom is not None:
            from . import custom_rig
            rows = custom_rig.customize(context, obj, rig, draft, custom)
        else:
            rows = _skin_rows(context, obj, rig, draft)
        if len(rows) != len(obj.data.vertices) or not all(rows):
            raise ValueError("Some vertices have no weights. Check the fit or use Rigging Wizard.")
        layer.objects.active = rig
        rig.select_set(True)
        obj.select_set(False)
        quick = draft.rig_mode in ('FK_ONLY', 'IK_ONLY')
        managed = dict(obj.get('_bc_quick_bind', {})) if quick else {}
        pending = _rebuild_rows(obj, rig, rows, renamed, managed, quick)
        quick_skin.add_groups(obj, pending, added)
        slot = next((m for m in obj.modifiers if m.type == 'ARMATURE' and not m.object
                     and m.show_viewport and not m.vertex_group and m.use_vertex_groups), None)
        modifier = slot or obj.modifiers.new("Body", 'ARMATURE')
        initial_volume = modifier.use_deform_preserve_volume
        modifier.object = rig
        _handles(rig, obj.dimensions.z, shapes, fk)
        if quick:
            rig['bc_quick_mode'] = draft.rig_mode
        if custom is not None:
            modifier.use_deform_preserve_volume = custom.volume and not custom.correctives
            if custom.correctives:
                custom_rig.correctives(obj,rig,rows,keys)
            custom_rig.finish(rig, custom)
        # Newer hosts can store Pose Mode visibility separately.
        for pb in rig.pose.bones:
            if hasattr(pb, 'hide'):
                pb.hide = pb.bone.hide
        if bpy.ops.object.mode_set(mode='POSE') != {'FINISHED'}:
            raise RuntimeError("Unable to enter Pose Mode.")
        if quick:
            managed.update((g.name, g.name) for g in added)
            obj['_bc_quick_bind'] = managed
        return rig
    except Exception:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for key in reversed(keys):
            key.driver_remove('value')
            obj.shape_key_remove(key)
        if modifier is not None:
            if slot is not None:
                modifier.object = None
                modifier.use_deform_preserve_volume = initial_volume
            else:
                obj.modifiers.remove(modifier)
        for group in reversed(added):
            obj.vertex_groups.remove(group)
        for group, name in reversed(renamed):
            group.name = name
        if obj.vertex_groups:
            obj.vertex_groups.active_index = original_group
        for ob in list(bpy.data.objects):
            if (ob.type == 'ARMATURE' and ob.as_pointer() not in before
                    and (ob == rig or (rig is None and ob.name.startswith('BoneForge_Body')))):
                data = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
                if not data.users:
                    bpy.data.armatures.remove(data)
        for shape in shapes:
            data = shape.data
            bpy.data.objects.remove(shape, do_unlink=True)
            if not data.users:
                bpy.data.meshes.remove(data)
        obj.select_set(was_selected)
        layer.objects.active = was_active
        for ob in selected:
            ob.select_set(True)
        raise

def _redraw(context):
    for area in context.screen.areas if context.screen else ():
        if area.type in {'VIEW_3D','PROPERTIES'}:
            area.tag_redraw()


def build_reason(context):
    return builder_access.start_reason(context) or _problem(context.active_object)


def can_build(cls, context):
    reason = build_reason(context)
    if reason:
        cls.poll_message_set(T(reason))
    return not reason


class BC_OT_rig_humanoid(bpy.types.Operator):
    bl_idname = "boneforge.rig_humanoid"
    bl_label = "Rig Humanoid"
    bl_description = "Rig the body without finger controls. Each hand moves as one piece"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return can_build(cls,context)

    def execute(self, context):
        obj = context.active_object
        scene = context.scene
        draft = scene.bc_simple_fit
        try:
            _detect(context, obj, draft, one_click=True)
            _build(context, obj, draft)
            session.reset_session(draft)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            session.reset_session(draft)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Ready to pose.")
        return {'FINISHED'}


class BC_OT_fit_action(bpy.types.Operator):
    bl_idname = "boneforge.body_fit_action"
    bl_label = "Edit Body Fit"
    bl_options = {'UNDO'}
    action: bpy.props.EnumProperty(items=[
        ('CONTINUE', 'Continue', 'Build from these joint positions'),
        ('MANUAL', 'Manual Fit', 'Switch between all body joints and highlighted joints without losing edits'),
        ('CANCEL', 'Cancel', 'Discard placement and leave the mesh unchanged')], options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.scene.bc_simple_fit.is_active

    @classmethod
    def description(cls, context, properties):
        return cls.bl_rna.properties["action"].enum_items[properties.action].description

    def execute(self, context):
        scene = context.scene
        draft = scene.bc_simple_fit
        if self.action == 'MANUAL':
            scene.bc_fit_all = not scene.bc_fit_all
        else:
            if self.action == 'CONTINUE':
                obj = scene.bc_fit_target
                if not obj or obj != context.active_object or _problem(obj):
                    self.report({'WARNING'}, "Select the original unbound mesh in Object Mode.")
                    return {'CANCELLED'}
                draft.mesh_object_name = obj.name
                try:
                    if scene.bc_custom.active:
                        from . import custom_rig
                        custom_rig.build(context, obj, self)
                        _redraw(context)
                        return {'FINISHED'}
                    _build(context, obj, draft)
                except Exception as exc:
                    self.report({'ERROR'}, str(exc))
                    return {'CANCELLED'}
            if scene.bc_custom.active:
                from . import custom_rig
                custom_rig._clear(scene)
                _redraw(context)
                return {'FINISHED'}
            session.reset_session(draft)
            scene.bc_fit_target = None
            scene.bc_fit_issues = ""
            scene.bc_fit_all = False
        _redraw(context)
        return {'FINISHED'}


class BC_GGT_body_fit(bpy.types.GizmoGroup):
    bl_idname = "BC_GGT_body_fit"
    bl_label = "Body joint placement"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'3D', 'PERSISTENT', 'SCALE', 'SHOW_MODAL_ALL'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.scene.bc_simple_fit.is_active

    def setup(self, context):
        self.dots = {}
        from .constants import FINGER_MARKERS_ALL, FACE_MARKERS
        fingers = tuple(k[:-1]+side for side in 'LR' for k in FINGER_MARKERS_ALL)
        for name in tuple(BODY_MARKERS)+fingers+tuple(FACE_MARKERS):
            dot = self.gizmos.new("GIZMO_GT_move_3d")
            dot.scale_basis = .18 if name in BODY_MARKERS else .105
            dot.color_highlight = (1, 1, .85)
            dot.alpha, dot.alpha_highlight = .9, 1.0
            dot.use_draw_modal = True
            dot.target_set_handler('offset', get=lambda n=name: self._get(n),
                                   set=lambda value, n=name: self._set(n,value))
            self.dots[name] = dot

    @staticmethod
    def _get(name):
        from . import custom_rig
        draft = bpy.context.scene.bc_simple_fit
        if not draft.is_active:
            return (0.,0.,0.)
        m = custom_rig.marker(draft, name)
        return tuple(m.position) if m else (0.,0.,0.)

    @staticmethod
    def _set(name, value):
        scene = bpy.context.scene
        if scene.bc_custom.active:
            from . import custom_rig
            custom_rig.move(scene,name,value)
            return
        marker = session.get_body_marker(scene.bc_simple_fit, name)
        marker.position = value
        marker.confirmed = True

    def draw_prepare(self, context):
        scene = context.scene
        issues = scene.bc_fit_issues.split(',')
        allowed = set(BODY_MARKERS)
        if scene.bc_custom.active:
            from . import custom_rig
            allowed.update(custom_rig._keys(scene.bc_simple_fit))
        for name, dot in self.dots.items():
            dot.hide = name not in allowed or (not scene.bc_fit_all and name not in issues)
            dot.color = (1,.41,.04) if name in issues else (.24,.65,1)


def _draw_status(layout, context):
    from boneforge.core.helpers import draw_helper
    scene = context.scene
    obj = context.active_object
    if scene.bc_simple_fit.is_active:
        if scene.bc_custom.active:
            from . import custom_rig
            custom_rig.review(layout, context)
            return
        issues = scene.bc_fit_issues.split(',')
        layout.label(text=T("Manual Fit" if scene.bc_fit_all else "Check the fit"))
        draw_helper(layout, context, T("Drag the orange dots on the character."))
        for name in issues:
            layout.label(text=name.replace('_',' ').title(), icon='PIVOT_CURSOR')
        ready = scene.bc_fit_target == obj and context.mode == 'OBJECT'
        if not ready:
            builder_access.note(layout, context, "Select the original mesh in Object Mode.")
        if any(a.type == 'VIEW_3D' and not a.spaces.active.show_gizmo for a in context.screen.areas):
            layout.label(text=T("Turn on viewport gizmos."), icon='INFO')
        proceed = layout.column()
        proceed.enabled = ready
        proceed.operator("boneforge.body_fit_action", text=T("Continue"), icon='CHECKMARK').action = 'CONTINUE'
        label = "Back to highlighted" if scene.bc_fit_all else "Manual Fit"
        layout.operator("boneforge.body_fit_action", text=T(label)).action = 'MANUAL'
        layout.operator("boneforge.body_fit_action", text=T("Cancel")).action = 'CANCEL'
        return
    if obj and obj.type == 'ARMATURE' and obj.get('bc_simple_body'):
        mode = obj.get('bc_quick_mode')
        label = {'FK_ONLY':'FK Controls', 'IK_ONLY':'IK Controls'}.get(mode, 'Body controls')
        layout.label(text=T(label), icon='ARMATURE_DATA')
        if context.mode != 'POSE':
            builder_access.note(layout, context, "Switch to Pose Mode to pose this rig.")
            return
        if mode == 'FK_ONLY':
            draw_helper(layout, context, T("Rotate joints with R. Move hips with G."))
            return
        if obj.get('bc_detailed'):
            draw_helper(layout, context, T("Move IK targets with G or rotate FK joints with R. Set each limb below."))
        else:
            draw_helper(layout, context, T("Pose Mode: move hands, feet and hips with G. Rotate chest and head with R."))
        return
    if obj and obj.type == 'MESH':
        layout.label(text=obj.name, icon='MESH_DATA')


# Identifiers match BC_CustomOptions.hands. The quick choice is independent
# of the advanced settings and is copied to the draft only when building.
_FINGER_CHOICES = (
    ('GRIP', '1', 'All curl together', 1),
    ('THUMB', '2', 'Thumb + four together', 2),
    ('INDEX', '3', 'Thumb, index + last three', 3),
    ('FULL', '5', 'Five separate fingers', 5),
)
_FINGER_HINTS = {key: hint for key, _, hint, _ in _FINGER_CHOICES}


def draw_body(layout, context):
    _draw_status(layout, context)
    scene = context.scene
    obj = context.active_object
    if obj and obj.type == 'ARMATURE' and obj.get('bc_simple_body') and hasattr(scene, 'bc_custom'):
        from . import custom_rig
        custom_rig.draw(layout, context)
    from boneforge.core.helpers import draw_wrapped
    width = context.region.width / (context.preferences.system.ui_scale or 1.0) if context.region else 300
    compact = width < 202
    box = layout.box()
    box.label(text=T("One Click Rig"))
    reason = build_reason(context)
    box = builder_access.actions(box, context, reason)
    box.row(align=True).prop(scene, 'bc_quick_mode', expand=True)
    if not reason:
        draw_wrapped(box, context, T("Rotate joints" if scene.bc_quick_mode == 'FK_ONLY' else "Move hands & feet"), inset=18)
    body = box.row()
    body.scale_y = 1.3
    body.operator("boneforge.rig_humanoid", text=T("Body Only" if compact else "Human Rig"),
                  icon='NONE' if compact else 'ARMATURE_DATA')

    box.separator(factor=.6)
    fingers = box.column(align=True)
    draw_wrapped(fingers, context, T("Fingers per hand"), inset=18)
    fingers.row(align=True).prop(scene, 'bc_quick_fingers', expand=True)
    if not reason:
        draw_wrapped(fingers, context, T(_FINGER_HINTS[scene.bc_quick_fingers]), inset=18)
    action = box.row()
    action.scale_y = 1.3
    action.operator("boneforge.custom_rig", text=T("With Fingers" if compact else "Human Rig + Fingers"),
                    icon='NONE' if compact else 'HAND').variant = 'HANDS'


def _menu(self, context):
    if context.scene.bc_simple_fit.is_active:
        for key,label in [('CONTINUE','Continue Fit'), ('MANUAL','Manual Fit'), ('CANCEL','Cancel Fit')]:
            self.layout.operator('boneforge.body_fit_action', text=T(label)).action = key
    else:
        self.layout.separator()
        self.layout.label(text=T("One Click Rig"))
        self.layout.prop(context.scene, 'bc_quick_mode', expand=True)
        self.layout.operator("boneforge.rig_humanoid", text=T('Human Rig'), icon='ARMATURE_DATA')
        self.layout.prop(context.scene, 'bc_quick_fingers', text=T("Fingers per hand"))
        self.layout.operator('boneforge.custom_rig', text=T('Human Rig + Fingers'), icon='HAND').variant = 'HANDS'


_CLASSES = (BC_OT_rig_humanoid, BC_OT_fit_action, BC_GGT_body_fit, quick_skin.BC_OT_quick_skin)


def register():
    bpy.types.Object.bc_skin_mesh = PointerProperty(
        name="Mesh", description="Mesh to attach to this skeleton with automatic weights",
        type=bpy.types.Object, poll=quick_skin.mesh_poll)
    bpy.types.Scene.bc_quick_mode = bpy.props.EnumProperty(
        name="One Click Rig Controls", description="Choose how the arms and legs of the new rig move",
        items=[('IK_ONLY', 'IK', 'Move the hands and feet and let the limbs bend'),
               ('FK_ONLY', 'FK', 'Rotate each limb joint from the body outwards')],
        default='IK_ONLY')
    bpy.types.Scene.bc_quick_fingers = bpy.props.EnumProperty(
        name="Fingers per hand", description="Choose how many fingers or groups move independently on each hand",
        items=_FINGER_CHOICES, default='INDEX')
    bpy.types.Scene.bc_simple_fit = PointerProperty(type=session.BF_AutoRigSession)
    bpy.types.Scene.bc_fit_target = PointerProperty(type=bpy.types.Object)
    bpy.types.Scene.bc_fit_issues = StringProperty()
    bpy.types.Scene.bc_fit_all = BoolProperty()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_object.append(_menu)
    bpy.types.VIEW3D_MT_object.append(quick_skin.menu)
    _load_icons()


def unregister():
    bpy.types.VIEW3D_MT_object.remove(quick_skin.menu)
    bpy.types.VIEW3D_MT_object.remove(_menu)
    del bpy.types.Object.bc_skin_mesh
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    for key in ('bc_fit_all','bc_fit_issues','bc_fit_target','bc_simple_fit','bc_quick_mode','bc_quick_fingers'):
        delattr(bpy.types.Scene,key)
    _free_icons()

# Low-resolution silhouettes for the six bundled animals. The manifest owns the actions.
_OUTLINES = {
    'basic_quadruped': [(1,7),(5,2),(10,7),(26,7),(31,13),(26,11),(27,19),(24,19),(22,12),(14,12),(14,18),(12,18),(10,12),(9,19),(7,19),(7,10),(5,7)],
    'cat': [(1,7),(2,2),(5,4),(8,2),(8,8),(14,8),(20,6),(24,8),(27,7),(26,3),(28,1),(31,2),(29,4),(28,3),(29,8),(24,11),(26,19),(23,19),(20,13),(17,18),(15,18),(17,12),(11,13),(12,18),(10,18),(9,14),(8,19),(6,19),(6,11),(2,9)],
    'horse': [(1,8),(6,2),(6,0),(9,2),(11,1),(11,4),(14,6),(24,5),(28,7),(31,16),(28,14),(26,9),(25,13),(27,19),(24,19),(22,12),(20,18),(18,18),(19,12),(14,12),(16,18),(14,18),(12,13),(11,19),(9,19),(10,10),(8,6),(4,10)],
    'wolf': [(0,6),(5,4),(6,1),(8,4),(11,1),(11,5),(23,6),(31,15),(27,14),(24,11),(24,14),(27,19),(23,19),(20,12),(17,18),(15,18),(17,12),(12,12),(13,18),(11,18),(10,13),(9,19),(7,19),(7,12),(5,13),(5,9)],
    'bird': [(0,11),(6,8),(11,9),(8,1),(14,3),(18,8),(25,4),(31,3),(20,13),(28,18),(16,15),(10,15),(5,11)],
    'shark': [(0,11),(5,8),(13,6),(11,1),(16,3),(19,7),(26,10),(31,3),(29,11),(31,17),(25,13),(17,14),(12,19),(13,14),(5,14)],
}
_icons = None


def _load_icons():
    global _icons
    if bpy.app.background:
        return
    from bpy.utils import previews
    _icons = previews.new()
    for key, poly in _OUTLINES.items():
        pixels = []
        for y in reversed(range(32)):
            sy = y-6+.5
            intersections = sorted(x1+(sy-y1)*(x2-x1)/(y2-y1)
                                   for (x1,y1),(x2,y2) in zip(poly, poly[1:]+poly[:1])
                                   if (y1 > sy) != (y2 > sy))
            for x in range(32):
                on = sum(value > x+.5 for value in intersections) % 2
                pixels.extend((.65*on,.78*on,.96*on,float(on)))
        icon = _icons.new(key)
        icon.icon_size = icon.image_size = (32,32)
        icon.icon_pixels_float = pixels
        icon.image_pixels_float = pixels


def _free_icons():
    global _icons
    if _icons is not None:
        from bpy.utils import previews
        previews.remove(_icons)
        _icons = None


@lru_cache(maxsize=1)
def _starters():
    from .rig_assets import starter_manifest
    return starter_manifest()


def draw_starters(layout, context, group='animals', *, show_reason=True):
    from .quick_human import discover_rigify_metarigs
    reason = builder_access.start_reason(context)
    if group != 'other' and reason:
        if show_reason:
            builder_access.note(layout, context, reason)
        layout = layout.column(align=True)
        layout.enabled = False
    manifest = _starters()
    installed = discover_rigify_metarigs()
    available = {item['op_id'] for item in installed}

    def starter(tile, item, label):
        if item['op_id'] in available and (context.area is None or context.area.type == 'VIEW_3D'):
            op = tile.operator('boneforge.add_quick_rig', text=T(label))
            op.rig_op_id, op.rig_label = item['op_id'], item['label']
            op.generate_control_rig = False
            op.parent_with_auto_weights = False
        else:
            op = tile.operator('boneforge.add_starter_asset', text=T(label))
            op.relative_asset_identifier = 'Object/' + item['asset_name']
            op.generate_control_rig = False
            op.parent_with_auto_weights = False
        if group == 'humans':
            op.fit_to_active_mesh = True

    if group == 'humans':
        for item in manifest:
            if item['group']=='humans':
                label = "BoneCraft Basic Humanoid" if not item['requires_rigify'] else item['label']
                starter(layout, item, label)
        return
    if group == 'other':
        known = {item['op_id'] for item in manifest}
        if not installed:
            layout.operator('boneforge.enable_rigify', text=T("Enable Rigify"))
        extras = [desc for desc in installed if desc['op_id'] not in known]
        if extras:
            tiles = builder_access.actions(layout, context, reason)
            for desc in extras:
                op = tiles.operator("boneforge.add_quick_rig", text=desc['label'])
                op.rig_op_id, op.rig_label = desc['op_id'], desc['label']
        layout.operator('boneforge.starter_catalog', text=T('Starter Rig Catalog'))
        return
    animals = [item for item in manifest if item['group'] != 'humans']
    # Use the real layout for this small grid, including on the narrow left shelf.
    width = context.region.width / (context.preferences.system.ui_scale or 1.0) if context.region else 300
    cols = 3 if width >= 305 else 2 if width >= 150 else 1
    grid = layout.grid_flow(columns=cols, row_major=True, even_columns=True, even_rows=True)
    for item in animals:
        tile = grid.column(align=True)
        icon = _icons.get(item['rig_name']) if _icons else None
        if icon:
            row = tile.row()
            row.alignment = 'CENTER'
            row.template_icon(icon_value=icon.icon_id, scale=1.7)
        label = 'Quadruped' if item['rig_name']=='basic_quadruped' else item['label']
        starter(tile, item, label)
    if not reason:
        layout.label(text=T("Animals use Rigify."), icon='INFO')
