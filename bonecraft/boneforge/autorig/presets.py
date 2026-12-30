"""Rigging Wizard target recipes. Keep the authored rig independent of export names."""
import json
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from boneforge.i18n import T
from .constants import STEP_REVIEW
from .session import save_session_backup


@dataclass(frozen=True)
class Target:
    label: str
    profile: str = ''
    names: str = ''
    spine: int = 3
    neck: int = 1
    twists: int = 0
    weights: int = 4
    root: bool = False
    tpose: bool = False
    skirt: bool = False
    face: bool = True


# Segment counts include the hip segment. These are starting points for
# retargeting, not replicas of the destination software's proprietary rigs.
CATEGORIES = {
    'General': {
        'DEFAULT': Target('BoneCraft Default', skirt=True),
        'SIMPLE': Target('Simple Humanoid', 'wizard_animation', 'NATIVE', 2, face=False),
        'CUSTOM': Target('Custom', 'wizard_animation', 'NATIVE', skirt=True),
    },
    'Game Engines': {
        'UNITY': Target('Unity Humanoid', 'unity_humanoid', 'UNITY', tpose=True),
        'UNITY_GENERIC': Target('Unity Generic', 'wizard_animation', 'NATIVE', root=True),
        'UE4': Target('Unreal Engine 4', 'unreal_humanoid', 'UNREAL', 4, 1, 1, 4, True),
        'UE5': Target('Unreal Engine 5 Manny/Quinn', 'unreal_humanoid', 'UNREAL', 6, 2, 2, 8, True),
        'GODOT': Target('Godot', 'godot_humanoid', 'GODOT', root=True),
    },
    'Animation': {
        'CASCADEUR': Target('Cascadeur', 'wizard_animation', 'MIXAMO', 4, weights=8),
        'MIXAMO': Target('Mixamo Retargeting', 'wizard_animation', 'MIXAMO', 4),
        'BLENDER': Target('Blender', spine=4, twists=1, weights=8, skirt=True),
        'RIGIFY': Target('Rigify', spine=4, neck=2, weights=8),
        'HUMANIK': Target('Maya HumanIK', 'wizard_animation', 'HIK', 4, weights=8, root=True, tpose=True),
        'MOTIONBUILDER': Target('MotionBuilder', 'wizard_animation', 'HIK', 4, root=True, tpose=True),
    },
    'Social VR': {
        'VRCHAT_PC': Target('VRChat PC', 'vrchat', 'UNITY', tpose=True, skirt=True),
        'VRCHAT_QUEST': Target('VRChat Quest', 'vrchat', 'UNITY', weights=2, tpose=True, face=False),
        'CVR': Target('ChilloutVR', 'unity_humanoid', 'UNITY', tpose=True, skirt=True),
        'RESONITE': Target('Resonite', 'wizard_animation', 'UNITY', root=True, tpose=True),
    },
    'VTubing': {
        'VRM0': Target('VRM 0.x', 'unity_humanoid', 'UNITY', tpose=True, skirt=True),
        'VRM1': Target('VRM 1.0', 'unity_humanoid', 'UNITY', 4, tpose=True, skirt=True),
        'VSEEFACE': Target('VSeeFace', 'unity_humanoid', 'UNITY', tpose=True, skirt=True),
        'WARUDO': Target('Warudo', 'unity_humanoid', 'UNITY', 4, tpose=True, skirt=True),
    },
    'Character Creation': {
        'CC': Target('Character Creator', 'wizard_animation', 'CC', 4, 2, weights=8, tpose=True),
        'G8': Target('DAZ Genesis 8', 'wizard_animation', 'G8', 5, 2, weights=8),
        'G9': Target('DAZ Genesis 9', 'wizard_animation', 'G9', 5, 2, weights=8),
    },
    'Motion Capture': {
        'ROKOKO': Target('Rokoko', 'wizard_animation', 'HIK', 4, tpose=True),
        'XSENS': Target('Xsens', 'wizard_animation', 'XSENS', 5, tpose=True),
        'BVH': Target('BVH Humanoid', 'wizard_animation', 'HIK', 3, face=False),
    },
    'Other Platforms': {
        'R15': Target('Roblox R15', 'wizard_animation', 'R15', 2, root=True, face=False),
        'SOURCE': Target('Source Engine', 'wizard_animation', 'SOURCE', 4, root=True),
        'MMD': Target('MMD', 'wizard_animation', 'MMD', root=True, skirt=True),
    },
}
TARGETS = {k: t for group in CATEGORIES.values() for k, t in group.items()}

# Display the next step wherever a native rig or converter is still needed.
HANDOFF = {
    'CUSTOM': 'Edit your current settings below.',
    'BLENDER': 'Animate in Blender or Bforartists.',
    'RIGIFY': 'Fit a Rigify metarig separately.',
    'HUMANIK': 'Map the skeleton in HumanIK.',
    'MOTIONBUILDER': 'Characterize the skeleton in MotionBuilder.',
    'CVR': 'Finish setup in the ChilloutVR CCK.',
    'RESONITE': 'Finish avatar setup in Resonite.',
    'VRM0': 'Convert the FBX to VRM 0.x.',
    'VRM1': 'Convert the FBX to VRM 1.0.',
    'VSEEFACE': 'Convert the FBX to VRM 0.x.',
    'WARUDO': 'Convert the FBX to VRM 1.0.',
    'BVH': 'Retarget BVH motion onto this rig.',
    'R15': 'Map body parts in Roblox Studio.',
    'SOURCE': 'Convert and compile for Source.',
    'MMD': 'Convert the FBX to PMX for MMD.',
}
for _group in ('Character Creation', 'Motion Capture'):
    for _key in CATEGORIES[_group]:
        HANDOFF.setdefault(_key, 'For retargeting. Check joint mapping after import.')

SKIN = ('max_influences', 'quality_target', 'smooth_iterations', 'preserve_volume',
        'joint_correctives', 'face_isolation', 'corrective_presets')


def defaults(key):
    t = TARGETS[key]
    return dict(spine_segments=t.spine, neck_segments=t.neck,
                twist_bones=bool(t.twists), twist_segments=t.twists or 2,
                skirt_bones=t.skirt, face_controls=t.face, generate_controllers=t.face,
                max_influences=t.weights, smooth_iterations=1,
                preserve_volume=key in {'BLENDER', 'RIGIFY'},
                quality_target='FILM' if t.weights == 8 else 'GAME',
                joint_correctives=False, face_isolation=True, corrective_presets=True,
                target_root=t.root, target_tpose=t.tpose)


def settings(s):
    return {k: getattr(s.skinning_settings if k in SKIN else s, k)
            for k in defaults('DEFAULT')}


def _valid(key, values):
    if key not in TARGETS or not isinstance(values, dict):
        return False
    schema = defaults(key)
    if values.keys() != schema.keys() or any(type(values[k]) is not type(v) for k,v in schema.items()):
        return False
    limits = {'spine_segments': (2,8), 'neck_segments': (1,4), 'twist_segments': (1,4),
              'smooth_iterations': (0,10), 'max_influences': (1,16)}
    return (values['quality_target'] in {'GAME','FILM','DRAFT'} and
            all(lo <= values[k] <= hi for k,(lo,hi) in limits.items()))


def apply(s, key, values=None, name=''):
    values = defaults(key) if values is None else values
    if not _valid(key, values):
        raise ValueError("Invalid rig preset")
    for k, value in values.items():
        setattr(s.skinning_settings if k in SKIN else s, k, value)
    s.target_id = key
    s.target_name = name
    s.target_snapshot = json.dumps(values, sort_keys=True)


def _folder():
    base = bpy.utils.user_resource('CONFIG')
    if not base:
        raise OSError('Bforartists configuration directory is unavailable')
    return Path(base) / 'bonecraft' / 'rig-presets'


def saved():
    records = {}
    for path in sorted(_folder().glob('*.json')):
        try:
            if path.stat().st_size > 16384:
                continue
            item = json.loads(path.read_text('utf-8'))
            if (isinstance(item, dict) and item.get('version') == 1
                    and isinstance(item.get('name'), str) and 0 < len(item['name']) <= 48
                    and isinstance(item.get('target'), str)
                    and _valid(item['target'], item.get('values'))):
                records['CUSTOM_' + path.stem] = item
        except (ValueError, OSError, RecursionError):
            continue
    return records


def save_custom(s, name):
    name = name.strip()
    if not name or not name.isprintable() or len(name) > 48:
        raise ValueError(T('Enter a preset name.'))
    used = [v.label for v in TARGETS.values()] + [r['name'] for r in saved().values()]
    if name.casefold() in {n.casefold() for n in used}:
        raise ValueError(T('Choose a different preset name.'))
    data = dict(version=1, name=name, target=s.target_id, values=settings(s))
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    # Never derive a filesystem path from a user-entered name or a blend file.
    path = folder / (uuid4().hex + '.json')
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    apply(s, data['target'], data['values'], name)


def _changed(context):
    save_session_backup(context.scene)
    # Search popups can finish in a different region from the originating shelf.
    for area in getattr(context.screen, 'areas', ()):
        if area.type in {'VIEW_3D', 'PROPERTIES'}:
            area.tag_redraw()


def _review(s):
    return s.is_active and s.wizard_step == STEP_REVIEW and s.rig_type != 'FACE_ONLY'


# Keep RNA enum string storage alive through the search popup. Reading the
# preset library only on invoke avoids disk access in panel draw callbacks.
_choices = [(k, t.label, t.label) for k,t in TARGETS.items()]


def _items(self, context):
    return _choices


def refresh_choices():
    _choices[:] = [(k, f'{T(category)}  /  {T(t.label)}', t.label)
                   for category, group in CATEGORIES.items() for k, t in group.items()]
    for key, item in sorted(saved().items(), key=lambda pair: pair[1]['name'].casefold()):
        _choices.append((key, T('Custom') + ' · ' + item['name'], TARGETS[item['target']].label))


class BF_OT_TargetPreset(bpy.types.Operator):
    """Search generation presets. Keep markers, fingers and IK/FK choices"""
    bl_idname = 'boneforge.wizard_target'
    bl_label = 'Target Software'
    bl_options = {'UNDO'}
    bl_property = 'choice'
    choice: EnumProperty(name='Target Software', items=_items, options={'SKIP_SAVE'},
                         description='Apply generation and export settings for this target')

    @classmethod
    def poll(cls, context):
        return _review(context.scene.boneforge_autorig_session)

    def invoke(self, context, event):
        if self.properties.is_property_set('choice'):
            return self.execute(context)
        try:
            refresh_choices()
        except OSError as exc:
            self.report({'WARNING'}, str(exc))
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        s = context.scene.boneforge_autorig_session
        key = self.choice
        try:
            if key in TARGETS:
                apply(s, key, settings(s) if key == "CUSTOM" else None)
            else:
                item = saved()[key]
                apply(s, item['target'], item['values'], item['name'])
        except (KeyError, OSError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        _changed(context)
        return {'FINISHED'}


class BF_OT_SaveWizardPreset(bpy.types.Operator):
    """Save these generation settings for other characters on this computer"""
    bl_idname = 'boneforge.save_wizard_preset'
    bl_label = 'Save Custom Preset'
    preset_name: StringProperty(name='Name', maxlen=48, options={'SKIP_SAVE'},
                                description='A unique name for these generation settings')

    @classmethod
    def poll(cls, context):
        return _review(context.scene.boneforge_autorig_session)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        try:
            save_custom(context.scene.boneforge_autorig_session, self.preset_name)
        except (OSError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        _changed(context)
        return {'FINISHED'}


def summary(s):
    return json.dumps(dict(target=s.target_id, name=s.target_name, values=settings(s),
                           rig_mode=s.rig_mode, fingers=s.finger_count), sort_keys=True)


def finish(s, arm):
    if arm and s.rig_type != 'FACE_ONLY' and (s.target_id != 'DEFAULT' or s.target_name):
        arm['bc_wizard_preset'] = summary(s)


def _arm(context):
    obj = context.active_object
    if obj and obj.type == 'MESH':
        obj = obj.find_armature()
    return obj if obj and obj.type == 'ARMATURE' else None


def recipe(arm):
    if arm is None:
        return None
    try:
        data = json.loads(arm.get('bc_wizard_preset', ''))
        key, values = data['target'], data['values']
        if _valid(key, values) and TARGETS[key].profile:
            return TARGETS[key], values
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    return None


def export_target(context, arm, filepath, animated=False):
    """Export just this character. Apply names and pose on the export copies."""
    from boneforge.io_hub import profile_export, profiles
    from boneforge.io_hub.bone_naming import object_export_context, deselect_objects
    item = recipe(arm)
    if not item:
        raise ValueError(T('Select the generated rig.'))
    target, values = item
    profile = profiles.get_profile(target.profile)
    suffix = '.' + profile['container'].lower()
    if Path(filepath).suffix.lower() != suffix:
        raise ValueError(T('Expected file type') + ' ' + suffix)
    meshes = [obj for obj in context.scene.objects if obj.type == 'MESH'
              and any(m.type == 'ARMATURE' and m.object == arm for m in obj.modifiers)]
    if not meshes:
        raise ValueError(T('No bound mesh found.'))
    with object_export_context(context):
        deselect_objects(context)
        for obj in [arm, *meshes]:
            obj.select_set(True)
            if not obj.select_get() or not obj.visible_get():
                raise ValueError(T('Make the rig and its meshes visible.'))
        context.view_layer.objects.active = arm
        ok, message = profile_export.export_with_profile(
            context, target.profile, filepath, 'ACTIVE' if animated else 'NONE',
            root_motion=values['target_root'], t_pose=values['target_tpose'] and not animated,
            bone_naming='WIZARD_' + target.names)
    if not ok:
        raise ValueError(message)
    return message


class BF_OT_ExportWizardTarget(bpy.types.Operator, ExportHelper):
    """Export this rig and its bound meshes using the chosen software settings"""
    bl_idname = 'boneforge.export_wizard_target'
    bl_label = 'Export Character'
    @property
    def filename_ext(self):
        return self.filter_glob.removeprefix('*')

    armature: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(options={'HIDDEN'})
    animated: bpy.props.BoolProperty(
        name='Include Active Action', default=False, options={'SKIP_SAVE'},
        description='Use the original rest pose and bake the active animation')

    def invoke(self, context, event):
        from boneforge.io_hub.profiles import get_profile
        arm = context.scene.objects.get(self.armature) if self.armature else _arm(context)
        item = recipe(arm)
        if not item:
            self.report({'WARNING'}, T('Select the generated rig.'))
            return {'CANCELLED'}
        self.armature = arm.name
        ext = '.' + get_profile(item[0].profile)['container'].lower()
        self.filter_glob = '*' + ext
        self.filepath = bpy.path.abspath('//' + bpy.path.clean_name(arm.name) + ext)
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        try:
            arm = context.scene.objects.get(self.armature) if self.armature else _arm(context)
            message = export_target(context, arm, self.filepath, self.animated)
        except (OSError, ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, message)
        return {'FINISHED'}


def draw_picker(layout, context, s):
    from boneforge.core.helpers import draw_wrapped
    if s.rig_type == 'FACE_ONLY':
        return
    t = TARGETS.get(s.target_id, TARGETS['DEFAULT'])
    box = layout.box()
    box.label(text=T('Target Software'))
    label = 'UE5 Manny/Quinn' if s.target_id == 'UE5' else T(t.label)
    box.operator('boneforge.wizard_target', text=s.target_name or label, icon='VIEWZOOM')
    if s.target_name:
        draw_wrapped(box, context, T(t.label), inset=18)
    if s.target_id == 'DEFAULT' and not s.target_name:
        draw_wrapped(box, context, T('Keep defaults or search for your app.'), inset=18)
    if t.profile:
        from boneforge.io_hub.profiles import get_profile
        fmt = get_profile(t.profile)['container']
        naming = {'UNITY':'Unity', 'UNREAL':'Unreal', 'MIXAMO':'Mixamo', 'GODOT':'Godot',
                  'NATIVE':'BoneCraft', 'HIK':'HumanIK', 'XSENS':'Xsens',
                  'SOURCE':'ValveBiped'}.get(t.names, t.names)
        pose = 'T-pose' if s.target_tpose else T('Rest pose')
        draw_wrapped(box, context, f'{fmt} · {naming} · {pose}', inset=18)
        draw_wrapped(box, context, T('Spine {s} · Neck {n} · Weights {w}').format(
            s=s.spine_segments, n=s.neck_segments, w=s.skinning_settings.max_influences), inset=18)
    if s.target_id in HANDOFF:
        draw_wrapped(box, context, T(HANDOFF[s.target_id]), inset=18)
    if s.target_snapshot and json.dumps(settings(s), sort_keys=True) != s.target_snapshot:
        box.label(text=T('Customized'), icon='GREASEPENCIL')
    if t.profile and s.target_id != 'CUSTOM' and (
                      s.spine_segments < t.spine or s.neck_segments < t.neck
                      or s.skinning_settings.max_influences > t.weights
                      or (t.root and not s.target_root)):
        draw_wrapped(box, context, T('Settings exceed the preset limits or omit a recommended bone.'),
                     icon='INFO', inset=18)
        box.operator('boneforge.wizard_target', text=T('Restore Target Defaults'),
                     icon='LOOP_BACK').choice = s.target_id
    if (s.target_id in {'MIXAMO', 'CASCADEUR', *CATEGORIES['Social VR'], *CATEGORIES['VTubing']}
            and s.finger_count != 5):
        draw_wrapped(box, context, T('For full hand mapping, go Back and choose 5 fingers.'),
                     icon='INFO', inset=18)
    if s.target_id in {'UE4','UE5'}:
        draw_wrapped(box, context, T('For retargeting. Not an exact mannequin skeleton.'), inset=18)
    elif s.target_id in {'VRCHAT_PC', 'VRCHAT_QUEST'}:
        draw_wrapped(box, context, T('Check avatar performance in the VRChat SDK.'), inset=18)


def draw_settings(layout, s):
    if s.rig_type == 'FACE_ONLY':
        return
    if TARGETS.get(s.target_id, TARGETS['DEFAULT']).profile:
        box = layout.box()
        box.label(text=T('Export'))
        box.prop(s, 'target_root', text=T('Root bone'))
        box.prop(s, 'target_tpose', text=T('T-pose on export'))
    layout.operator('boneforge.save_wizard_preset', text=T('Save Custom Preset'), icon='ADD')


def draw_export(layout, arm):
    item = recipe(arm)
    if item:
        from boneforge.io_hub.profiles import get_profile
        target = item[0]
        box = layout.box()
        box.label(text=T(target.label))
        fmt = get_profile(target.profile)['container']
        box.operator('boneforge.export_wizard_target', text=T('Export') + ' ' + fmt,
                     icon='EXPORT').armature = arm.name


def file_menu(self, context):
    if recipe(_arm(context)):
        self.layout.operator('boneforge.export_wizard_target', text=T('Export Character'), icon='EXPORT')


def object_menu(self, context):
    if _review(context.scene.boneforge_autorig_session):
        self.layout.operator('boneforge.wizard_target', text=T('Target Software'))
        self.layout.operator('boneforge.save_wizard_preset', text=T('Save Custom Preset'))


classes = (BF_OT_TargetPreset, BF_OT_SaveWizardPreset, BF_OT_ExportWizardTarget)
