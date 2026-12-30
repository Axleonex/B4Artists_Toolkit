"""Single-panel humanoid builder. Shares the body fitter and its undo transaction."""
from collections import defaultdict
from math import isfinite
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty
from mathutils import Matrix, Vector

from boneforge.core.helpers import draw_helper, options_fold
from boneforge.i18n import T
from . import face_gen, finger_gen, geo_detect, session, simple_rig, wizard
from .constants import BODY_MARKERS, FACE_MARKERS, FINGER_MARKERS_ALL


class BC_CustomOptions(bpy.types.PropertyGroup):
    hands: EnumProperty(name="Hands", description="Choose how many fingers can move independently", items=[
        ('NONE', "Simple Hands", "Move each hand as one piece", 0),
        ('GRIP', "Grip", "Curl all the fingers together", 1),
        ('THUMB', "Thumb & Grip", "Move the thumb separately", 2),
        ('INDEX', "Thumb, Index & Grip", "Point while the other fingers grip", 3),
        ('FULL', "Full Fingers", "Pose five individual fingers on each hand", 5)],
        default='INDEX')
    face: BoolProperty(name="Facial Expressions", description="Fit movable eyes, brows, cheeks, lips and jaw")
    skirt: BoolProperty(name="Skirt & Dress Controls", description="Add cloth bones if a skirt surrounds the legs")
    controls: EnumProperty(name="Controls", description="Choose the visible body controls", items=[
        ('SIMPLE', "Simple", "Seven body handles plus your selected features"),
        ('DETAIL', "Detailed", "Show the remaining joints and allow limb IK and FK switching")])
    preview: BoolProperty(name="Preview Joint Placement", description="Show all requested joints before attaching the character")
    spine: IntProperty(name="Spine Segments", description="Number of bones from hips to chest", default=3, min=2, max=8)
    neck: IntProperty(name="Neck Segments", description="Number of bones between shoulders and head", default=1, min=1, max=4)
    twist: BoolProperty(name="Forearm Twist", description="Spread wrist rotation along the forearm")
    twist_count: IntProperty(name="Twist Segments", description="Extra bones per forearm", default=2, min=1, max=4)
    ik: BoolProperty(name="Start with IK", default=True, description="Move targets to pose arms and legs. Turn off to rotate individual joints")
    shapes: BoolProperty(name="Control Shapes", default=True, description="Show boxes on the main body controls")
    correctives: BoolProperty(name="Joint Correctives", description="Add shape keys to fill out elbows and knees as they bend")
    volume: BoolProperty(name="Preserve Volume", description="Keep elbows and knees rounded as they bend")
    quality: EnumProperty(name="Skinning", description="Maximum influences on each vertex", items=[
        ('GAME', "Game", "Up to four bones per vertex"),
        ('FILM', "Film", "Up to eight bones per vertex"),
        ('DRAFT', "Draft", "Fast fit, up to two bones per vertex")])
    reuse: BoolProperty(name="Use Mixamo Weights", default=True, description="Reuse complete weights on an unbound import instead of calculating new ones")
    mirror: BoolProperty(name="Mirror Edits", description="Move the opposite joint by the same reflected distance")
    active: BoolProperty(options={'HIDDEN'})
    skip_face: BoolProperty(options={'HIDDEN'})
    skip_hands: BoolProperty(options={'HIDDEN'})


# One-shot presets use a separate draft so even a paused fit or cancellation
# can never overwrite the artist's custom settings.
_VARIANTS = (
    ('HANDS', 'Human Rig + Fingers', 'HAND', 'Rig the body with the selected finger controls on both hands.'),
    # Keep older scripts and saved operator calls working. No face presets in Quick Rigs.
    ('FACE', 'Body + Face', 'USER', 'Review the face points, then build body and expression controls.'),
    ('FULL', 'Body + Hands + Face', 'POSE_DATA', 'Fit all five fingers and facial controls. Check the guides before building.'),
)


def _options(scene):
    return scene.bc_preset if scene.bc_preset.active else scene.bc_custom


def _start_variant(scene, variant):
    if variant == 'CUSTOM':
        return
    opt = scene.bc_preset
    for key in BC_CustomOptions.__annotations__:
        opt.property_unset(key)
    opt.hands = scene.bc_quick_fingers if variant == 'HANDS' else {'FACE':'NONE', 'FULL':'FULL'}[variant]
    opt.face = variant in {'FACE','FULL'}
    opt.active = True


def _digits(count):
    return {0:(), 1:('index',), 2:('thumb','index'), 3:('thumb','index','middle'),
            5:('thumb','index','middle','ring','pinky')}[count]


def _keys(draft):
    for side in 'LR':
        for digit in _digits(draft.finger_count):
            for end in ('BASE','TIP'):
                yield 'FINGER_' + digit.upper() + '_' + end + '_' + side
    if draft.rig_type == 'BODY_AND_FACE':
        yield from FACE_MARKERS


def marker(draft, name):
    if name.startswith('FINGER_'):
        # Map only the final side suffix. RING is part of the digit name.
        i = FINGER_MARKERS_ALL.index(name[:-1]+'L')
        if name.endswith('_R'):
            i += len(FINGER_MARKERS_ALL)
        return draft.finger_markers[i]
    if name in FACE_MARKERS:
        return session.get_face_marker(draft, name)
    return session.get_body_marker(draft, name)


def _pos(draft, key):
    return Vector(marker(draft, key).position)


def _lateral(draft):
    axis = _pos(draft,'WRIST_LEFT') - _pos(draft,'WRIST_RIGHT')
    axis.z = 0
    return axis.normalized() if axis.length > 1e-6 else Vector((1,0,0))


def move(scene, name, value):
    draft = scene.bc_simple_fit
    m = marker(draft, name)
    delta = Vector(value) - Vector(m.position)
    m.position, m.confirmed = value, True
    if not _options(scene).mirror:
        return
    prefix, _, side = name.rpartition('_')
    other = {'L':'R', 'R':'L', 'LEFT':'RIGHT', 'RIGHT':'LEFT'}.get(side)
    if other:
        axis = _lateral(draft)
        pair = marker(draft, prefix+'_'+other)
        pair.position = Vector(pair.position) + delta - 2*axis*delta.dot(axis)
        pair.confirmed = True


def _hand_hints(obj):
    groups = {g.index:g.name.split(':',1)[1] for g in obj.vertex_groups
              if g.name.startswith(('mixamorig:LeftHand','mixamorig:RightHand'))}
    sums, mass = defaultdict(Vector), defaultdict(float)
    for v in obj.data.vertices:
        for w in v.groups:
            if w.group in groups and w.weight > 0:
                key = groups[w.group]
                sums[key] += (obj.matrix_world @ v.co)*w.weight
                mass[key] += w.weight
    return {k:p/mass[k] for k,p in sums.items() if mass[k] > .05}


def _hands(obj, draft):
    from . import hand_fit
    count = draft.finger_count
    points = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
    hints = _hand_hints(obj)
    front = _lateral(draft).cross(Vector((0,0,1)))
    h = obj.dimensions.z
    issues = []
    for side, full in [('L','LEFT'), ('R','RIGHT')]:
        wrist = _pos(draft,'WRIST_'+full)
        elbow = _pos(draft,'ELBOW_'+full)
        traced = hand_fit.trace(points, obj.data.edges, wrist, elbow, side)
        found = traced or geo_detect.finger_markers(points, tuple(wrist), tuple(elbow), side, tuple(front))
        along = (wrist-elbow).normalized()
        if not along.length:
            along = _lateral(draft)*(1 if side=='L' else -1)
        across = front-along*front.dot(along)
        across = across.normalized() if across.length > .05 else along.orthogonal().normalized()
        # Keep the geometry fallback conservative. A glove without distinct tips
        # must never be treated as five independently detected digits.
        tips = [Vector(found['FINGER_'+d.upper()+'_TIP_'+side]) for d in _digits(5)] if found else []
        distinct = bool(tips) and all((a-b).length > h*.008 for i,a in enumerate(tips) for b in tips[:i])
        for digit in _digits(count):
            key = 'FINGER_'+digit.upper()
            group = full.title()+'Hand'
            members = [digit]
            if count < 5 and digit == _digits(count)[-1]:
                members = list(_digits(5)[count-1:])
            starts, ends = [], []
            for d in members:
                k = group + d.title()
                if k+'1' in hints and k+'3' in hints:
                    starts.append(hints[k+'1'])
                    ends.append(hints[k+'3'])
            offset = (.024 - .012*_digits(5).index(digit))*h
            guide = 'FINGER_MIDDLE' if count < 3 and digit=='index' else key
            a = Vector(found.get(guide+'_BASE_'+side, wrist + along*.043*h + across*offset))
            b = Vector(found.get(guide+'_TIP_'+side, wrist + along*.095*h + across*offset))
            trusted = bool(starts)
            if traced:
                # Imported hand weights can combine several fingers into one
                # group. Centre each requested control on its actual digits.
                fingers = members if count != 1 else _digits(5)[1:]
                def centre(end):
                    return sum((Vector(traced['FINGER_'+d.upper()+'_'+end+'_'+side])
                                for d in fingers), Vector()) / len(fingers)
                a, b = centre('BASE'), centre('TIP')
                trusted = True
            elif trusted:
                a = sum(starts,Vector())/len(starts)
                b = sum(ends,Vector())/len(ends)
                a,b = a.lerp(b,-.25), a.lerp(b,1.25)
            readable = trusted or (bool(found) and (count==1 or (distinct and not hints)))
            if not .008*h < (a-b).length < .15*h or (a-wrist).length > .17*h:
                a = wrist + along*.043*h + across*offset
                b = a + along*.046*h
                readable = False
            for end,p in [('BASE',a), ('TIP',b)]:
                name = key+'_'+end+'_'+side
                m = marker(draft,name)
                m.position, m.confirmed = p, True
                if not readable:
                    issues.append(name)
    return issues


def _face(obj, draft):
    # The profile fitter expects +X to point to the character's left.
    x, z = _lateral(draft), Vector((0,0,1))
    basis = Matrix((x,z.cross(x),z)).to_4x4()
    proxy = SimpleNamespace(data=obj.data, matrix_world=basis @ obj.matrix_world)
    neck = basis @ _pos(draft,'NECK_BASE')
    guesses = wizard._guess_face_markers_from_mesh(proxy, neck, -1.)
    h = max(.05*obj.dimensions.z, _pos(draft,'HEAD_TOP').z-neck.z)
    defaults = {'BROW':(.18,.65), 'EYE':(.18,.55), 'CHEEK':(.26,.39),
                'JAW':(.31,.2), 'NOSE':(0,.41), 'UPPER':(0,.31),
                'LOWER':(0,.26), 'CHIN':(0,.10)}
    used = []
    for name in FACE_MARKERS:
        dx,dz = defaults[name.split('_')[0]]
        p = guesses.get(name)
        if p is None or any((p-q).length < h*.015 for q in used):
            p = neck + Vector((-dx if name.endswith('RIGHT') else dx, -.36, dz))*h
        used.append(p)
        m = marker(draft,name)
        m.position, m.confirmed = basis.transposed() @ p, True
    # Proportions alone cannot distinguish a helmet from a face.
    return list(FACE_MARKERS)


def _prepare(context, obj, *, one_click=False):
    scene = context.scene
    draft, opt = scene.bc_simple_fit, _options(scene)
    issues = simple_rig._detect(context, obj, draft, one_click=one_click)
    if not scene.bc_preset.active:
        # Custom Build keeps its own Simple/Detailed and Start with IK options.
        draft.rig_mode = 'IK_FK'
    draft.finger_count = opt.bl_rna.properties['hands'].enum_items[opt.hands].value
    draft.rig_type = 'BODY_AND_FACE' if opt.face else 'BODY_ONLY'
    draft.spine_segments, draft.neck_segments = opt.spine, opt.neck
    draft.skinning_settings.quality_target = opt.quality
    draft.skinning_settings.max_influences = {'GAME':4,'FILM':8,'DRAFT':2}[opt.quality]
    if draft.finger_count:
        issues += _hands(obj,draft)
    if opt.face:
        issues += _face(obj,draft)
    opt.skip_hands = opt.skip_face = False
    # _hands already wrote estimated base and tip positions for both hands.
    # Only the advanced workflow should turn confidence warnings into a review.
    if not one_click and (issues or opt.preview):
        scene.bc_fit_target, scene.bc_fit_issues = obj, ','.join(issues)
        scene.bc_fit_all = opt.preview
        scene.bc_custom.active = draft.is_active = True
        simple_rig._redraw(context)
        return True
    return False


def _extra_bones(context, rig, draft, h):
    from .constants import FINGER_BONE_NAMES_5
    digits, face = {}, {}
    if draft.rig_type == 'BODY_AND_FACE':
        face = face_gen._derive_face_bones(draft)
        if len(face) != 13 or any((t-a).length < h*.0001 for a,t in face.values()):
            raise ValueError("Separate overlapping face points or skip the face.")
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        bones = rig.data.edit_bones
        for side in 'LR':
            chains = {}
            for digit in _digits(draft.finger_count):
                key = 'FINGER_'+digit.upper()
                a,b = [_pos(draft,key+'_'+end+'_'+side) for end in ('BASE','TIP')]
                if (a-b).length < .002*h:
                    raise ValueError("Separate the base and tip of the "+digit+" finger.")
                n = 2 if digit=='thumb' or draft.finger_count==1 else 3
                chains[digit] = [a.lerp(b,i/n) for i in range(n+1)]
                digits[side,digit] = [s.format(side=side) for s in FINGER_BONE_NAMES_5[digit][:n]]
            finger_gen._create_finger_bones(bones,chains,bones['hand.'+side],side)
        for name,(head,tail) in face.items():
            b = bones.new(name)
            b.head, b.tail, b.parent = head,tail,bones['head']
            b.use_deform = name != 'jaw_root'
        for name in ('lip_lower','chin','jaw.L','jaw.R'):
            if name in face:
                bones[name].parent = bones['jaw_root']
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return digits, face


def _split(row, parent, shares, fraction):
    total = sum(shares.values())
    if total <= 0 or fraction <= 0:
        return
    weight = row[parent] * min(1.,fraction)
    row[parent] -= weight
    for name,value in shares.items():
        row[name] = row.get(name,0.) + weight*value/total


def _detail_weights(obj, rig, rows, digits, face, draft, reuse):
    h = obj.dimensions.z
    bones = rig.data.bones
    # The Mixamo importer has a fixed three-segment spine and one neck.
    # Redistribute its weights when the artist changes that topology.
    remap = {}
    for base, old, new in [('spine',3,draft.spine_segments),('neck',1,draft.neck_segments)]:
        if old != new and reuse:
            names = [base]+[base+'.%03d'%i for i in range(1,new)]
            remap[base] = (names,bones[base].head_local,bones[names[-1]].tail_local)
    hints = {}
    for side, full in [('L','Left'),('R','Right')]:
        for i,digit in enumerate(_digits(5)):
            if not draft.finger_count:
                break
            d = _digits(draft.finger_count)[min(i,draft.finger_count-1)]
            chain = digits[side,d]
            for j in range(3):
                g = obj.vertex_groups.get('mixamorig:'+full+'Hand'+digit.title()+str(j+1))
                if g:
                    hints[g.index] = side,chain[min(j,len(chain)-1)]
    tip_lines = {}
    for (side,d),chain in digits.items():
        a, b = bones[chain[0]].head_local, bones[chain[-1]].tail_local
        tip_lines[side,d] = (a,b-a,chain)
    for v,row in zip(obj.data.vertices,rows):
        p = obj.matrix_world @ v.co
        for base,(names,a,b) in remap.items():
            weight = sum(row.pop(k) for k in list(row) if k==base or k.startswith(base+'.'))
            if weight:
                t = (p-a).dot(b-a)/max(1e-12,(b-a).length_squared)
                u = max(0., min(len(names)-1., t*len(names)-.5))
                j = int(u)
                row[names[j]] = weight*(1-(u-j))
                if u>j:
                    row[names[j+1]] = weight*(u-j)
        if face and row.get('head',0) > 0:
            r = .046*h
            shares = {n:max(0.,1.-(p-a).length/r)**2 for n,(a,t) in face.items() if n!='jaw_root'}
            _split(row,'head',shares,min(.96,2.1*sum(shares.values())))
        for side in 'LR':
            parent = 'hand.'+side
            if not digits or not row.get(parent):
                continue
            shares = defaultdict(float)
            if reuse and draft.finger_count < 5:
                for w in v.groups:
                    if w.group in hints and hints[w.group][0]==side:
                        shares[hints[w.group][1]] += w.weight
            if shares:
                _split(row,parent,shares,sum(shares.values())/row[parent])
                continue
            # For meshes without digit weights choose the nearest finger axis.
            best = None
            for d in _digits(draft.finger_count):
                a,axis,chain = tip_lines[side,d]
                t = (p-a).dot(axis)/axis.length_squared
                dist = (p-a-axis*max(0,min(1,t))).length
                if best is None or dist<best[0]:
                    best = (dist,t,chain)
            dist,t,chain = best
            if dist < .055*h:
                u = max(0.,min(len(chain)-1.,t*len(chain)-.5))
                shares[chain[int(u)]] = 1.-(u-int(u))
                if u > int(u):
                    shares[chain[int(u)+1]] = u-int(u)
                _split(row,parent,shares,max(0,min(1.,(t+.15)*4.)))


def _accessories(context, obj, rig, rows, opt):
    """Run existing garment and twist tools on a private copy of just the new weights."""
    from . import rig_integrate, skirt_rig
    temp = obj.copy()
    data = temp.data = obj.data.copy()
    try:
        context.scene.collection.objects.link(temp)
        temp.modifiers.clear()
        temp.vertex_groups.clear()
        groups = {}
        for i,row in enumerate(rows):
            for n,w in row.items():
                if w <= 0:
                    continue
                if n not in groups:
                    groups[n] = temp.vertex_groups.new(name=n)
                groups[n].add([i],w,'REPLACE')
        temp.modifiers.new('Custom fitting','ARMATURE').object = rig
        context.view_layer.update()
        # The accessory helpers address the engine's bone names.
        aliases = {'spine':'hips'}
        for side in 'LR':
            for key in ('thigh','shin','forearm','hand'):
                aliases[key+'.'+side] = key+'.def-'+side
        def rename(a,b):
            rig.data.bones[a].name = b
            if temp.vertex_groups.get(a):
                temp.vertex_groups[a].name = b
        for a,b in aliases.items():
            rename(a,b)
        if opt.twist:
            rig_integrate.add_twist_bones(rig,opt.twist_count,context)
        if opt.skirt:
            info = skirt_rig.add_skirt_bones(rig,context)
            if not info.get('vertices'):
                rig['bc_no_skirt'] = True
        for a,b in aliases.items():
            rename(b,a)
        groups = {g.index:g.name for g in temp.vertex_groups}
        return [{groups[w.group]:w.weight for w in v.groups if w.weight>0} for v in data.vertices]
    finally:
        bpy.data.objects.remove(temp,do_unlink=True)
        if not data.users:
            bpy.data.meshes.remove(data)


def customize(context, obj, rig, draft, opt):
    rows = simple_rig._mixamo(obj)[1] if opt.reuse else None
    reuse = rows is not None
    if not reuse:
        rows = simple_rig._skin_rows(context,obj,rig,draft,reuse=False)
    digits, face = _extra_bones(context,rig,draft,obj.dimensions.z)
    _detail_weights(obj,rig,rows,digits,face,draft,reuse)
    if opt.twist or opt.skirt:
        rows = _accessories(context,obj,rig,rows,opt)
    limit = draft.skinning_settings.max_influences
    for i,row in enumerate(rows):
        ranked = sorted(((n,w) for n,w in row.items() if w>0 and isfinite(w)),
                        key=lambda pair:pair[1],reverse=True)[:limit]
        total = sum(w for n,w in ranked)
        rows[i] = {n:w/total for n,w in ranked}
    used = {n for row in rows for n in row}
    if used.difference(rig.data.bones.keys()):
        raise ValueError("A fitted bone is missing. Check the joint positions.")
    empty = [key for key,chain in digits.items() if not used.intersection(chain)]
    if empty:
        raise ValueError("No mesh near the "+empty[0][1]+" finger. Adjust the hand guides or skip fingers.")
    if face and not used.intersection(face):
        raise ValueError("No face near the guides. Adjust them or skip the face.")
    rig['bc_custom_body'] = True
    rig['bc_detailed'] = opt.controls=='DETAIL'
    rig['bc_has_fingers'] = bool(digits)
    rig['bc_has_face'] = bool(face)
    return rows



def correctives(obj, rig, rows, added):
    """Bend-driven radial compensation confined to the skinned elbow/knee band."""
    keys = obj.data.shape_keys
    if keys and not keys.use_relative:
        raise ValueError("Joint correctives need relative shape keys.")
    if not keys:
        added.append(obj.shape_key_add(name="Basis",from_mix=False))
    keys = obj.data.shape_keys
    mw = obj.matrix_world
    inv = mw.inverted().to_3x3()
    for joint,upper,lower in [('Elbow','upper_arm','forearm'),('Knee','thigh','shin')]:
        for side in 'LR':
            a,b = [rig.data.bones[n+'.'+side] for n in (upper,lower)]
            centre = b.head_local
            axis = (b.tail_local-a.head_local).normalized()
            radius = min(a.length,b.length)*.48
            key = obj.shape_key_add(name='BC '+joint+' Bend.'+side,from_mix=False)
            added.append(key)
            for v,row in zip(obj.data.vertices,rows):
                weight = row.get(a.name,0.) + row.get(b.name,0.)
                if not weight:
                    continue
                delta = mw @ v.co - centre
                if delta.length >= radius:
                    continue
                radial = delta-axis*axis.dot(delta)
                key.data[v.index].co += inv @ radial * (.22*weight*(1.-delta.length/radius))
            driver = key.driver_add('value').driver
            driver.type = 'SCRIPTED'
            var = driver.variables.new()
            var.name, var.type = 'bend','ROTATION_DIFF'
            for target,bone in zip(var.targets,(a,b)):
                target.id, target.bone_target = rig,bone.name
            rest = a.matrix_local.to_quaternion().rotation_difference(b.matrix_local.to_quaternion()).angle
            driver.expression = "min(1,max(0,(bend-%.7f)/1.55))" % (rest+.01)


def finish(rig,opt):
    detailed = rig['bc_detailed']
    rig.data.show_bone_custom_shapes = opt.shapes and rig.get('bc_quick_mode') != 'FK_ONLY'
    for pb in rig.pose.bones:
        name = pb.name
        if name.startswith(('MCH-','forearm.twist.')):
            continue
        if not detailed and name.startswith(('f_','thumb.')) and '.01.' not in name:
            # One selectable knuckle curls its entire chain in Simple mode.
            con = pb.constraints.new('COPY_ROTATION')
            con.target = rig
            con.subtarget = name.split('.')[0]+'.01.'+name[-1]
            con.owner_space = con.target_space = 'LOCAL'
            con.influence = .65
            continue
        if detailed or name.startswith(('f_', 'thumb.', 'skirt.')) or (pb.parent and
                pb.parent.name in ('head','jaw_root')):
            pb.bone.hide = False
        if detailed and not opt.ik:
            for con in pb.constraints:
                if con.type=='IK':
                    con.influence = 0.
    if 'bc_quick_mode' not in rig:
        rig.name = rig.name + " Custom"


def _clear(scene):
    scene.bc_preset.active = False
    scene.bc_custom.active = False
    scene.bc_custom.skip_hands = scene.bc_custom.skip_face = False
    session.reset_session(scene.bc_simple_fit)
    scene.bc_simple_fit.skinning_settings.property_unset('quality_target')
    scene.bc_simple_fit.skinning_settings.property_unset('max_influences')
    scene.bc_fit_target = None
    scene.bc_fit_all = False
    scene.bc_fit_issues = ""


def build(context, obj, operator):
    scene = context.scene
    draft,opt = scene.bc_simple_fit,_options(scene)
    if opt.skip_face:
        draft.rig_type = 'BODY_ONLY'
    if opt.skip_hands:
        draft.finger_count = 0
    rig = simple_rig._build(context,obj,draft,opt)
    _clear(scene)
    if rig.get('bc_no_skirt'):
        operator.report({'WARNING'}, "Body ready. No surrounding skirt detected.")
    else:
        operator.report({'INFO'}, "Ready to pose.")


class BC_OT_custom_rig(bpy.types.Operator):
    bl_idname = "boneforge.custom_rig"
    bl_label = "Build Custom Rig"
    bl_description = "Fit the selected features and enter Pose Mode. Check uncertain joints before attaching"
    bl_options = {'REGISTER','UNDO'}
    variant: EnumProperty(
        name="Human rig", options={'HIDDEN','SKIP_SAVE'}, default='CUSTOM',
        items=[('CUSTOM', 'Custom', 'Use the custom rig settings')] +
              [(key, title, tip) for key, title, icon, tip in _VARIANTS])

    @classmethod
    def description(cls, context, properties):
        return next((T(tip) for key, title, icon, tip in _VARIANTS
                     if key == properties.variant), cls.bl_description)

    @classmethod
    def poll(cls, context):
        return simple_rig.can_build(cls,context)

    def execute(self, context):
        scene = context.scene
        obj = context.active_object
        try:
            _start_variant(scene, self.variant)
            one_click = self.variant == 'HANDS'
            if not _prepare(context, obj, one_click=one_click):
                try:
                    build(context,obj,self)
                except ValueError as exc:
                    if not scene.bc_simple_fit.finger_count or 'finger' not in str(exc):
                        raise
                    if one_click:
                        raise ValueError(T("Could not fit the fingers. Try fewer controls or use Rigging Wizard.")) from exc
                    scene.bc_fit_target = obj
                    scene.bc_fit_all = False
                    scene.bc_fit_issues = ','.join(_keys(scene.bc_simple_fit))
                    scene.bc_custom.active = scene.bc_simple_fit.is_active = True
                    self.report({'WARNING'},str(exc))
                    simple_rig._redraw(context)
        except Exception as exc:
            _clear(scene)
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class BC_OT_reset_custom(bpy.types.Operator):
    bl_idname = "boneforge.reset_custom_rig"
    bl_label = "Restore Defaults"
    bl_description = "Reset the custom rig choices for this scene"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return not context.scene.bc_simple_fit.is_active

    def execute(self, context):
        opt = context.scene.bc_custom
        for key in BC_CustomOptions.__annotations__:
            opt.property_unset(key)
        return {'FINISHED'}


class BC_OT_skip_custom(bpy.types.Operator):
    bl_idname = "boneforge.skip_custom"
    bl_label = "Skip Feature"
    bl_description = "Leave this feature out of this build and keep your other edits"
    bl_options = {'UNDO'}
    feature: EnumProperty(items=[('FACE','Face','Skip facial controls'),('HANDS','Hands','Skip fingers')])

    @classmethod
    def poll(cls,context):
        return context.scene.bc_custom.active

    def execute(self,context):
        scene = context.scene
        if self.feature=='FACE':
            _options(scene).skip_face = True
            scene.bc_simple_fit.rig_type = 'BODY_ONLY'
        else:
            _options(scene).skip_hands = True
            scene.bc_simple_fit.finger_count = 0
        allowed = set(BODY_MARKERS).union(_keys(scene.bc_simple_fit))
        scene.bc_fit_issues = ','.join(k for k in scene.bc_fit_issues.split(',') if k in allowed)
        simple_rig._redraw(context)
        return {'FINISHED'}


def review(layout,context):
    scene = context.scene
    draft = scene.bc_simple_fit
    issues = set(scene.bc_fit_issues.split(',')) - {''}
    layout.label(text=T("Check Placement") if issues else T("Placement Preview"))
    ready = scene.bc_fit_target == context.active_object and context.mode == 'OBJECT'
    if not ready:
        from . import builder_access
        builder_access.note(layout, context, "Select the original mesh in Object Mode.")
    if any(a.type=='VIEW_3D' and not a.spaces.active.show_gizmo for a in context.screen.areas):
        draw_helper(layout,context,T("Turn on viewport gizmos to see the guides."))
    for label,keys in [('Body',BODY_MARKERS),('Hands',[k for k in _keys(draft) if k.startswith('FINGER_')]),
                       ('Face',FACE_MARKERS if draft.rig_type=='BODY_AND_FACE' else ())]:
        if not keys:
            continue
        check = issues.intersection(keys)
        layout.label(text=T(label + (" needs review" if check else " fitted")), icon='INFO' if check else 'CHECKMARK')
        if check and label=='Body':
            draw_helper(layout,context,', '.join(n.replace('_',' ').title() for n in sorted(check)))
    if scene.bc_fit_all or issues:
        draw_helper(layout,context,T("Drag orange points to adjust the fit." if issues else "Drag blue points to adjust the fit."))
        layout.prop(_options(scene),'mirror')
    proceed = layout.column()
    proceed.enabled = ready
    proceed.operator('boneforge.body_fit_action',text=T("Continue Building"),icon='CHECKMARK').action='CONTINUE'
    if draft.rig_type=='BODY_AND_FACE':
        layout.operator('boneforge.skip_custom',text=T('Skip Facial Rig')).feature='FACE'
    if draft.finger_count:
        layout.operator('boneforge.skip_custom',text=T('Skip Fingers')).feature='HANDS'
    if issues or not scene.bc_fit_all:
        text = 'Only Highlighted' if scene.bc_fit_all else 'Show All Joints'
        layout.operator('boneforge.body_fit_action',text=T(text)).action='MANUAL'
    layout.operator('boneforge.body_fit_action',text=T("Cancel")).action='CANCEL'


def draw(layout,context):
    scene = context.scene
    obj = context.active_object
    if scene.bc_simple_fit.is_active or scene.boneforge_autorig_session.is_active:
        return
    if obj and obj.type=='ARMATURE' and obj.get('bc_simple_body'):
        if context.mode == 'POSE' and obj.get('bc_has_fingers'):
            draw_helper(layout,context,T('Select a knuckle and press R to curl a finger.'))
        if context.mode == 'POSE' and obj.get('bc_has_face'):
            draw_helper(layout,context,T('Move facial points with G. Rotate the jaw with R.'))
        if obj.get('bc_no_skirt'):
            draw_helper(layout,context,T("No surrounding skirt detected."))
        if obj.get('bc_detailed'):
            block = options_fold(layout,'bc_limb_switches','IK / FK')
            if block is not None:
                draw_helper(block,context,T('0 = rotate joints. 1 = move the target.'))
                for key,label in [('forearm.L','Left Arm'),('forearm.R','Right Arm'),
                                  ('shin.L','Left Leg'),('shin.R','Right Leg')]:
                    pb = obj.pose.bones.get(key)
                    if pb:
                        for c in pb.constraints:
                            if c.type=='IK':
                                block.prop(c,'influence',text=T(label),slider=True)
        return
    draw_options(layout, context)


def draw_options(layout, context):
    from . import builder_access
    scene = context.scene
    panel = options_fold(layout,'bc_customize','Custom Build')
    if panel is None:
        return
    reason = simple_rig.build_reason(context)
    builder_access.note(panel, context, reason)
    if scene.bc_simple_fit.is_active or scene.boneforge_autorig_session.is_active:
        # Editing these settings would alter a fit that is already underway.
        disabled = panel.column()
        disabled.enabled = False
        disabled.operator('boneforge.custom_rig', icon='ARMATURE_DATA').variant = "CUSTOM"
        return
    opt = scene.bc_custom
    panel.label(text=T('Hands'))
    panel.prop(opt,'hands',text='')
    panel.prop(opt,'face')
    panel.prop(opt,'skirt')
    panel.label(text=T('Controls'))
    panel.row(align=True).prop(opt,'controls',expand=True)
    panel.prop(opt,'preview')
    button = panel.column()
    button.enabled = not reason
    button.scale_y = 1.35
    button.operator("boneforge.custom_rig",icon='ARMATURE_DATA').variant = "CUSTOM"
    advanced = options_fold(panel,'bc_custom_settings','Advanced Settings')
    if advanced is None:
        return
    body = options_fold(advanced,'bc_custom_body','Body Structure')
    if body is not None:
        body.prop(opt,'spine')
        body.prop(opt,'neck')
        body.prop(opt,'twist')
        if opt.twist:
            body.prop(opt,'twist_count')
    ctrl = options_fold(advanced,'bc_custom_anim','Animation Controls')
    if ctrl is not None:
        ctrl.prop(opt,'shapes')
        if opt.controls=='DETAIL':
            ctrl.prop(opt,'ik')
    skin = options_fold(advanced,'bc_custom_skin','Deformation')
    if skin is not None:
        skin.prop(opt,'quality',text='')
        skin.prop(opt,'correctives')
        if not opt.correctives:
            skin.prop(opt,'volume')
    detection = options_fold(advanced,'bc_custom_detection','Detection & Symmetry')
    if detection is not None:
        detection.prop(opt,'mirror')
        detection.prop(opt,'reuse')
    advanced.operator('boneforge.reset_custom_rig',icon='LOOP_BACK')


def _menu(self,context):
    if not context.scene.bc_simple_fit.is_active:
        self.layout.separator()
        self.layout.label(text=T("Rigging Wizard"))
        self.layout.operator('boneforge.custom_rig',icon='ARMATURE_DATA').variant = 'CUSTOM'


_CLASSES = (BC_CustomOptions, BC_OT_custom_rig, BC_OT_reset_custom, BC_OT_skip_custom)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bc_custom = PointerProperty(type=BC_CustomOptions)
    bpy.types.Scene.bc_preset = PointerProperty(type=BC_CustomOptions)
    bpy.types.VIEW3D_MT_object.append(_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_menu)
    del bpy.types.Scene.bc_preset
    del bpy.types.Scene.bc_custom
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
