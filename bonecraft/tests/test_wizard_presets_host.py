"""Disposable Bforartists tests for each target. Optional BC_TEST_EXPORT_DIR keeps files."""
import json
import os
from pathlib import Path
import tempfile

import bpy


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import presets as ps, wizard as w, session
    from boneforge.io_hub import profiles, bone_naming as naming, tpose
    from test_rb_compact_draw_host import Rec, FakePanel
    c = bpy.context
    ops = bpy.ops.boneforge
    source = c.active_object
    s = c.scene.boneforge_autorig_session
    assert not profiles.validate_profiles() and len(ps.TARGETS) == 31
    assert len(ps.CATEGORIES) == 8 and sum(map(len, ps.CATEGORIES.values())) == 31
    old = ps._folder
    try:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(os.environ.get('BC_TEST_EXPORT_DIR', tmp))
            dest.mkdir(exist_ok=True)
            ps._folder = lambda: Path(tmp)/'library'
            for key in ps.TARGETS:
                target = ps.TARGETS[key]
                bpy.ops.object.select_all(action='DESELECT')
                obj = source.copy()
                obj.data = source.data.copy()
                c.scene.collection.objects.link(obj)
                obj.select_set(True)
                c.view_layer.objects.active = obj
                s.rig_type = 'BODY_AND_FACE' if key.startswith('VRCHAT') or key in ps.CATEGORIES['VTubing'] else 'BODY_ONLY'
                s.rig_mode = 'FK_ONLY' if key == 'UE4' else 'IK_FK'
                assert ops.autorig_wizard_start() == {'FINISHED'}
                assert ops.autorig_wizard_next() == {'FINISHED'}
                assert s.wizard_step == w.STEP_FINGER_MARKERS
                if key == 'GODOT':
                    assert ops.autorig_set_finger_count(finger_count=3)=={'FINISHED'}
                assert ops.autorig_wizard_next() == {'FINISHED'}
                if s.wizard_step == w.STEP_FACE_MARKERS:
                    assert ops.autorig_wizard_next() == {'FINISHED'}
                assert s.wizard_step == w.STEP_REVIEW

                def protected():
                    return (s.rig_type, s.rig_mode, s.finger_count,
                            [tuple(m.position) for group in (s.body_markers, s.finger_markers, s.face_markers)
                             for m in group])
                before = protected()
                assert s.target_id == 'DEFAULT' and not s.target_root
                ps.refresh_choices()
                if key == 'CUSTOM':
                    s.skinning_settings.smooth_iterations = 3
                    current = ps.settings(s)
                assert ops.wizard_target(choice=key)=={'FINISHED'}
                assert s.target_id == key
                assert ps.settings(s)==(current if key=='CUSTOM' else ps.defaults(key))
                log = []
                w.BF_PT_WizardPanel._draw_step_review(FakePanel(Rec(log)), Rec(log), c, s)
                ids = [a[0] for method,a,k in log if method=='operator']
                assert ids.count('boneforge.autorig_generate') == 1
                assert ids.index('boneforge.autorig_generate') < ids.index('boneforge.wizard_target')
                if key == 'UNITY':
                    s.spine_segments = 4
                    s.skinning_settings.preserve_volume = True
                    assert ops.save_wizard_preset(preset_name='My Unity') == {'FINISHED'}
                    try:
                        ps.save_custom(s, 'my unity')
                        assert False
                    except ValueError:
                        pass
                    (ps._folder()/'broken.json').write_text('not valid')
                    assert len(ps.saved()) == 1
                    ps.refresh_choices()
                    custom = next(iter(ps.saved()))
                    assert ops.wizard_target(choice='UE5') == {'FINISHED'}
                    assert ops.wizard_target(choice=custom) == {'FINISHED'}
                    assert s.target_name=='My Unity' and s.spine_segments==4
                    assert s.target_id=='UNITY' and s.skinning_settings.preserve_volume
                    assert ops.autorig_wizard_back()=={'FINISHED'}
                    assert ops.autorig_wizard_next()=={'FINISHED'}
                    assert s.spine_segments==4 and s.target_name=='My Unity'
                    assert ops.wizard_target(choice=key)=={'FINISHED'}
                    print('PASS custom save, reapply, duplicate rejection, broken JSON, Back',flush=True)
                assert protected()==before
                cfg = json.loads(session.session_to_json(s))
                assert cfg['target_id']==key and cfg['target_tpose']==target.tpose
                if key=='UE5':
                    recovered = bpy.data.scenes.new('Recovered')
                    try:
                        copy = recovered.boneforge_autorig_session
                        assert session.json_to_session(json.dumps(cfg),copy)
                        assert copy.target_id==key and ps.settings(copy)==ps.settings(s)
                    finally:
                        bpy.data.scenes.remove(recovered)
                assert ops.autorig_generate() == {'FINISHED'}
                arm = obj.find_armature()
                assert arm and arm.show_in_front
                assert len([b for b in arm.data.bones if b.name.startswith('spine')]) == target.spine
                assert len([b for b in arm.data.bones if b.name.startswith('neck')]) == target.neck
                assert ('root' in arm.data.bones)==target.root
                assert sum(con.type=='IK' for b in arm.pose.bones for con in b.constraints)==(0 if key=='UE4' else 4)
                names = [b.name for b in arm.data.bones]
                groups = [v.name for v in obj.vertex_groups]
                if target.profile:
                    assert ps.recipe(arm)[0]==target
                    mapping, slots = naming.make_plan(arm, 'WIZARD_'+target.names)
                    assert slots['Hips']=='spine' and slots['Spine']=='spine.001'
                    expected = {
                        'CC': 'CC_Base_L_Upperarm', 'G8': 'lShldrBend', 'G9': 'l_upperarm',
                        'XSENS': 'LeftUpperArm', 'HIK': 'LeftArm', 'MMD': '左腕',
                        'SOURCE': 'ValveBiped.Bip01_L_UpperArm', 'R15': 'LeftUpperArm',
                        'UNITY': 'LeftUpperArm', 'GODOT': 'LeftUpperArm',
                        'UNREAL': 'upperarm_l', 'MIXAMO': 'mixamorig:LeftArm',
                        'NATIVE': 'upper_arm.L'}
                    left = slots['LeftUpperArm']
                    assert mapping.get(left, left) == expected[target.names]
                    fmt = profiles.get_profile(target.profile)['container']
                    path = dest/(key+'.'+fmt.lower())
                    print('EXPORT', key, fmt, len(tpose.tpose_targets(arm)),flush=True)
                    if target.tpose:
                        assert len(tpose.tpose_targets(arm))==10
                    current = set(c.scene.objects)
                    deformation = {b.name:b.use_deform for b in arm.data.bones}
                    assert ops.export_wizard_target(armature=arm.name, filepath=str(path))=={'FINISHED'}
                    assert path.stat().st_size>1500 and set(c.scene.objects)==current
                    assert all(arm.data.bones[n].use_deform==flag for n,flag in deformation.items())
                    assert names==[b.name for b in arm.data.bones] and groups==[v.name for v in obj.vertex_groups]
                else:
                    assert not ps.recipe(arm)
                assert ops.autorig_wizard_cancel()=={'FINISHED'}
                print('PASS',key,'spine',target.spine,'neck',target.neck,'weights',target.weights,flush=True)
    finally:
        ps._folder=old
        ps.refresh_choices()
