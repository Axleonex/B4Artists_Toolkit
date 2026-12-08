"""Bforartists proof and optional editable revision cast for Rig Revisions."""
import math
import os

import addon_utils
import bpy
from mathutils import Quaternion, Vector

from boneforge.autorig.rig_build import RigSpec, build_control_rig
from boneforge.autorig.rig_revision import RevisionError, apply_revision, stage_revision
from boneforge.control_ui import picker, selection_sets


def _select(obj):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for item in bpy.context.selected_objects:
        item.select_set(False)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)


def _material(name, color):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    return mat


def _skin(arm, design, revision):
    """Make an original, rigid-weighted concept mannequin from deform-bone shapes."""
    palettes = ((0.10, 0.56, 0.51), (0.74, 0.30, 0.18), (0.32, 0.36, 0.75))
    model = bpy.data.meshes.new(arm.name + " skin")
    model.materials.append(_material("Cast | Main " + str(design), palettes[design]))
    model.materials.append(_material("Cast | Revision panel", (0.82, 0.67, 0.29)))
    verts, faces, panel_faces, weights = [], [], [], {}

    def piece(bone, width, depth, center, height, panel=False):
        base = len(verts)
        for ring in range(5):
            angle = math.pi * ring / 4
            radius = max(0.01, math.sin(angle))
            y = center + height * math.cos(angle)
            for side in range(10):
                turn = 2 * math.pi * side / 10
                vertex = Vector((width * radius * math.cos(turn), y,
                                 depth * radius * math.sin(turn)))
                verts.append(bone.matrix_local @ vertex)
        weights.setdefault(bone.name, []).extend(range(base, base + 50))
        for ring in range(4):
            for side in range(10):
                nxt = (side + 1) % 10
                faces.append((base + 10 * ring + nxt, base + 10 * ring + side,
                              base + 10 * (ring + 1) + side, base + 10 * (ring + 1) + nxt))
                if panel:
                    panel_faces.append(len(faces) - 1)
        faces.append(tuple(base + side for side in range(10)))
        faces.append(tuple(base + 49 - side for side in range(10)))

    for bone in arm.data.bones:
        if not bone.use_deform or not (bone.name in ("hips", "chest", "head", "neck")
                                       or ".def-" in bone.name):
            continue
        name = bone.name
        width = 0.12 if name in ("hips", "chest") else 0.052
        if name == "head":
            width = (0.105, 0.122, 0.11)[design]
        if name == "chest":
            width *= (1.05, 1.35, 1.12)[design]
        depth = width * 0.68
        half = max(bone.length * 0.58, width * 0.68)
        piece(bone, width, depth, bone.length * 0.52, half)
        if design == 2 and name in ("hips", "chest"):
            piece(bone, width * 1.24, depth * 1.25, bone.length * 0.45, half * 0.64, True)
        if revision and name in ("upperarm.def-L", "forearm.def-R"):
            piece(bone, width * (1.38 if revision == 1 else 1.60), depth * 1.45,
                  bone.length * 0.45, half * 0.52, True)
    model.from_pydata(verts, [], faces)
    model.update()
    for poly in model.polygons:
        poly.use_smooth = True
    for index in panel_faces:
        model.polygons[index].material_index = 1
    obj = bpy.data.objects.new(arm.name + " Model", model)
    bpy.context.collection.objects.link(obj)
    obj.parent = arm
    for name, members in weights.items():
        obj.vertex_groups.new(name=name).add(members, 1.0, 'REPLACE')
    modifier = obj.modifiers.new("BoneCraft skin", 'ARMATURE')
    modifier.object = arm
    return obj


def _new_rig(name, design, revision, position):
    data = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    _select(obj)
    build_control_rig(obj, RigSpec(fingers=False), bpy.context)
    if bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    obj.location = position
    obj.scale = (1, 1, (1.0, 1.16, 0.94)[design])
    obj.show_in_front = True
    _skin(obj, design, revision)
    return obj


def _key(pose, values):
    for frame, angle in values:
        pose.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(angle))
        pose.keyframe_insert("rotation_quaternion", frame=frame)


def _animate(rig, design):
    _key(rig.pose.bones["upperarm.fk-L"], ((1, 0), (12, 30 + design * 9), (22, 0)))
    main = rig.animation_data.action
    main.name = rig.name + " | Wave"
    main.use_fake_user = True
    main_slot = rig.animation_data.action_slot
    rig.animation_data.action = None
    _key(rig.pose.bones["forearm.fk-R"], ((1, 0), (9, -23), (17, 0)))
    other = rig.animation_data.action
    other.name = rig.name + " | Gesture"
    other_slot = rig.animation_data.action_slot
    track = rig.animation_data.nla_tracks.new()
    track.name = "Secondary gesture"
    strip = track.strips.new("Gesture", 28, other)
    strip.action_slot = other_slot
    strip.extrapolation = 'NOTHING'
    rig.animation_data.action = main
    rig.animation_data.action_slot = main_slot
    rig.animation_data.action_extrapolation = 'NOTHING'
    picker.ensure_layout(rig)
    selection_sets.store_set(rig, "Arms", ["upperarm.fk-L", "forearm.fk-R"])
    return main, main_slot, strip


def _toggle(obj, state):
    obj.hide_set(state)
    obj.hide_render = state
    for child in obj.children:
        child.hide_set(state)
        child.hide_render = state


def _fail(action, reason):
    try:
        action()
    except RevisionError as exc:
        assert reason.lower() in str(exc).lower(), str(exc)
    else:
        raise AssertionError("Expected refusal: " + reason)


def _author_intro(cast):
    scene = bpy.context.scene
    scene.frame_set(10)
    _select(cast[0][0])
    state = scene.bonecraft_rig_revision
    state.candidate = cast[0][1]
    state.renames = '{"upperarm.fk-L":"wing_wave-L"}'
    state.report = ""
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.show_region_ui = True
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
                space.region_3d.view_rotation = Quaternion((1.0, 0.0, 0.0), math.pi / 2)
                space.region_3d.view_perspective = 'ORTHO'
                space.region_3d.view_location = (0, 0, 0.85)
                space.region_3d.view_distance = 8.75
    info = bpy.data.texts.new("START HERE - Rig Revision Cast")
    info.write(
        "BONECRAFT RIG REVISION CAST\n\n"
        "Three original mannequin styles are arranged across the front. Play frames 1 through 48.\n"
        "Select Courier, Atlas, or Lookout in Object Mode. Open N > Rig Builder > Rig Revisions.\n"
        "Choose its R1 candidate, paste {\"upperarm.fk-L\":\"wing_wave-L\"}, and Stage Rig Revision.\n"
        "Use Staged Rig makes the checked candidate active and hides the original in the viewport and render.\n"
        "Its rig, mesh and Actions stay intact. Use the Outliner visibility controls to restore it.\n"
        "For R2, choose that character's R2 candidate. Use {\"wing_wave-L\":\"upperarm.fk-L\"}.\n"
        "Candidate rigs and proof builds are in the Outliner. Toggle visibility for comparison.\n"
    )


def run():
    assert addon_utils.enable("boneforge", default_set=True), "BoneCraft failed to load"
    scene = bpy.context.scene
    scene.frame_end = 48
    first_proof = None
    cast = []
    for design, name in enumerate(("Courier", "Atlas", "Lookout")):
        x = (design - 1) * 2.4
        rig = _new_rig(name, design, 0, (x, 0, 0))
        original_action, original_slot, original_strip = _animate(rig, design)
        first = _new_rig(name + " R1 Candidate", design, 1, (x, 2.3, 0))
        first.data.bones["upperarm.fk-L"].name = "wing_wave-L"
        _toggle(first, True)
        second = _new_rig(name + " R2 Candidate", design, 2, (x, 4.6, 0))
        _toggle(second, True)
        _select(rig)
        assert bpy.ops.boneforge.stage_rig_revision.poll()
        if design == 0:
            _fail(lambda: stage_revision(bpy.context, rig, first), "Missing control")
            shared = _new_rig("Shared Action fixture", design, 0, (0, 8, 0))
            shared_ad = shared.animation_data_create()
            shared_ad.action = original_action
            shared_ad.action_slot = original_slot
            _toggle(shared, True)
            _select(rig)
        revised, report = stage_revision(bpy.context, rig, first, {"upperarm.fk-L": "wing_wave-L"})
        assert "channels preserved" in report
        assert not revised.hide_get() and not revised.hide_render
        assert revised.children and all(not child.hide_get() and not child.hide_render for child in revised.children)
        assert not rig.hide_get() and not rig.hide_render
        assert revised.animation_data.action != original_action
        revised_strip = revised.animation_data.nla_tracks[0].strips[0]
        assert revised_strip.action != original_strip.action
        assert revised_strip.action_slot.identifier == original_strip.action_slot.identifier
        original_curve = original_strip.action.layers[0].strips[0].channelbag(original_strip.action_slot).fcurves[0]
        revised_curve = revised_strip.action.layers[0].strips[0].channelbag(revised_strip.action_slot).fcurves[0]
        assert original_curve.data_path == revised_curve.data_path
        original_keys = [tuple(key.co) for key in original_curve.keyframe_points]
        assert [tuple(key.co) for key in revised_curve.keyframe_points] == original_keys
        assert rig.animation_data.action == original_action and rig.animation_data.action_slot == original_slot
        assert any(c["id"] == "upperarm.fk-L" and c["bone"] == "wing_wave-L"
                   for c in picker.get_layout(revised)["controls"])
        assert selection_sets.get_sets(revised)["Arms"] == ["wing_wave-L", "forearm.fk-R"]
        if design == 0:
            assert shared.animation_data.action == original_action and shared.animation_data.action_slot == original_slot
            curve = original_action.layers[0].strips[0].channelbag(original_slot).fcurves[0]
            assert "upperarm.fk-L" in curve.data_path
            curve.mute = True
            _fail(lambda: apply_revision(bpy.context, revised), "changed")
            curve.mute = False
        assert apply_revision(bpy.context, revised) == revised
        assert revised["bonecraft_revision_status"] == "ACCEPTED"
        assert rig.hide_get() and rig.hide_render
        assert rig.children and all(child.hide_get() and child.hide_render for child in rig.children)
        assert not revised.hide_get() and not revised.hide_render

        # An animator can edit a promoted key without changing the archived Action.
        revised_curve.keyframe_points[1].co.y += 0.01
        revised_curve.update()
        assert [tuple(point.co) for point in original_curve.keyframe_points] == original_keys
        assert [tuple(point.co) for point in revised_curve.keyframe_points] != original_keys

        again, report = stage_revision(bpy.context, revised, second, {"wing_wave-L": "upperarm.fk-L"})
        assert apply_revision(bpy.context, again) == again
        assert scene.bonecraft_rig_revision.token == ""
        assert rig.animation_data.action == original_action and "upperarm.fk-L" in rig.pose.bones
        assert all(a.animation_data.action is not None for a in (revised, again))
        _toggle(first, True)
        _toggle(second, True)
        _toggle(revised, True)
        _toggle(again, True)
        _toggle(rig, False)
        if first_proof is None:
            first_proof = rig, second
        cast.append((rig, first, second))
        print(f"PASS revision: {name}, two staged revisions with Action and NLA slot continuity")

    rig, expected = first_proof
    old_mode = expected.pose.bones["upperarm.fk-L"].rotation_mode
    expected.pose.bones["upperarm.fk-L"].rotation_mode = 'XYZ' if old_mode != 'XYZ' else 'ZYX'
    _fail(lambda: stage_revision(bpy.context, rig, expected), "Control basis changed")
    expected.pose.bones["upperarm.fk-L"].rotation_mode = old_mode
    original_bone = rig.data.bones["upperarm.fk-L"]
    draft_bone = expected.data.bones["upperarm.fk-L"]
    original_id = original_bone.get("bonecraft_control_id")
    draft_id = draft_bone.get("bonecraft_control_id")
    if not original_id:
        original_bone["bonecraft_control_id"] = "upperarm.fk-L"
    draft_bone["bonecraft_control_id"] = "different-control-role"
    _fail(lambda: stage_revision(bpy.context, rig, expected), "Control identity changed")
    if not original_id:
        del original_bone["bonecraft_control_id"]
    if draft_id:
        draft_bone["bonecraft_control_id"] = draft_id
    else:
        del draft_bone["bonecraft_control_id"]
    print("PASS revision: missing/basis/identity changes and stale promotion refused; shared Action is pristine")
    if output := os.environ.get("BC_CAST_OUT"):
        _author_intro(cast)
        filepaths = bpy.context.preferences.filepaths
        save_version = filepaths.save_version
        try:
            filepaths.save_version = 0
            bpy.ops.wm.save_as_mainfile(filepath=output)
        finally:
            filepaths.save_version = save_version
