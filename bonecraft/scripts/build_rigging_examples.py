"""Build the editable BoneCraft examples and measured wing comparison in Bforartists.

Usage inside Bforartists: --python bonecraft/scripts/build_rigging_examples.py
-- --output OUTPUT_DIR [--package ADDON_ZIP] [--wing-only | --record-only]
"""
import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import addon_utils
import bpy


TESTS = Path(__file__).resolve().parents[1] / "tests"


def _enable(package):
    if package is None:
        sys.path.insert(0, str(TESTS.parent))
    else:
        run = Path(os.environ["LAPART_RUN_DIR"])
        for kind in ("CONFIG", "SCRIPTS", "EXTENSIONS", "DATAFILES"):
            folder = run / ("user-" + kind.lower())
            folder.mkdir(exist_ok=True)
            os.environ["BLENDER_USER_" + kind] = str(folder)
        scripts = Path(bpy.utils.user_resource("SCRIPTS", create=True)).resolve()
        assert scripts == (run / "user-scripts").resolve(), scripts
        assert bpy.ops.preferences.addon_install(filepath=str(package), overwrite=True) == {"FINISHED"}
        sys.path.insert(0, str(scripts / "addons"))
    sys.path.insert(0, str(TESTS))
    import_path = Path(addon_utils.enable("boneforge", default_set=True).__file__).resolve()
    if package is not None:
        assert import_path.is_relative_to((scripts / "addons").resolve()), import_path


def _camera():
    scene = bpy.context.scene
    data = bpy.data.cameras.new("Wing Review Camera")
    camera = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(camera)
    camera.location = (1.1, .15, 8)
    data.type = "ORTHO"
    data.ortho_scale = 5.0
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = 720, 480
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True


def _sample(wing, rig, cfg):
    scene = bpy.context.scene
    samples = []
    errors = []
    contact_ticks = range(2 * cfg.attach_frame, 2 * cfg.release_frame)
    for tick in range(2 * scene.frame_start, 2 * scene.frame_end + 1):
        frame = tick / 2
        position = wing._position(rig, frame)
        samples.append([frame, *position])
        if tick in contact_ticks:
            depsgraph = bpy.context.evaluated_depsgraph_get()
            anchor = cfg.prop_anchor.evaluated_get(depsgraph).matrix_world.translation
            errors.append((position - anchor).length)
    return samples, max(errors)


def _move_keys(action_owner, frames):
    data = action_owner.animation_data
    curves = data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves
    for curve in curves:
        for key in curve.keyframe_points:
            key.co.x += frames
        curve.update()


def _revise(cfg, prop):
    for obj in (cfg.ik_control, prop):
        _move_keys(obj, 12)
        obj.delta_location.x -= .28
    bpy.context.scene.frame_end = 72
    cfg.attach_frame += 12
    cfg.release_frame += 12
    for marker in bpy.context.scene.timeline_markers:
        marker.frame += 12


def _save(path, notes):
    scene = bpy.context.scene
    scene.frame_set(scene.frame_start)
    instructions = bpy.data.texts.get("START HERE") or bpy.data.texts.new("START HERE")
    instructions.clear()
    instructions.write(notes)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False)


def _manual_pin(cfg):
    con = cfg.ik_control.constraints.new("COPY_LOCATION")
    con.name = "Manual Native Pin"
    con.target = cfg.prop_anchor
    for frame, weight in ((cfg.attach_frame - 1, 0), (cfg.attach_frame, 1), (cfg.release_frame, 0)):
        con.influence = weight
        con.keyframe_insert("influence", frame=frame)
    data = cfg.ik_control.animation_data
    bag = data.action.layers[0].strips[0].channelbag(data.action_slot)
    for key in bag.fcurves.find(con.path_from_id("influence")).keyframe_points:
        key.interpolation = "CONSTANT"


def _manual_reference(wing, output):
    rig, cfg, prop = wing._make_demo()
    _camera()
    _manual_pin(cfg)
    _save(output / "Wing-Manual-Before.blend",
          "Native comparator: Copy Location on Wing Control with manually keyed stepped influence.\n"
          "Ready to play. The same shot edit is saved in the revised native comparator.")
    start = perf_counter()
    _revise(cfg, prop)
    elapsed = perf_counter() - start
    samples, error = _sample(wing, rig, cfg)
    _save(output / "Wing-Manual-Revised.blend",
          "Native comparator after a 12-frame retime and a 0.28-unit anchor shift.\n"
          "The prop, free-pose keys and manually keyed constraint influence share the revised timing.")
    return samples, error, elapsed


def _built_reference(wing, output):
    rig, cfg, prop = wing._make_demo()
    _camera()
    wing._replan_ok(rig, cfg)
    _save(output / "Wing-Courier.blend",
          "Select Courier | Wing Rig and open BoneCraft > Mechanisms > Wing Contact.\n"
          "Play frames 1–60. Contact begins at 12 and releases at 30. The wing folds by 42.\n"
          "Change the prop and free-pose keys, then use Replan Wing Contact. Align the free pose at the seams.")
    start = perf_counter()
    _revise(cfg, prop)
    wing._replan_ok(rig, cfg)
    elapsed = perf_counter() - start
    samples, error = _sample(wing, rig, cfg)
    _save(output / "Wing-Courier-Revised.blend",
          "Equivalent shot edit: 12-frame contact retime and a 0.28-unit anchor shift.\n"
          "Replan replaces the generated pin Action while preserving the artist's keys.")
    return samples, error, elapsed


def _second_wing(wing, output):
    rig, cfg, _ = wing._make_demo(shoulder_y=.48, span_scale=.86, anchor_y=.12, three_bones=True)
    rig.name = "Surveyor | Wing Rig"
    _camera()
    wing._replan_ok(rig, cfg)
    _, error = _sample(wing, rig, cfg)
    _save(output / "Wing-Surveyor.blend",
          "Second asset: A shorter three-segment wing and a displaced contact anchor.\n"
          "Select Surveyor | Wing Rig and use the same Wing Contact panel and Replan.")
    return error


def _bake(wing, output):
    rig, cfg, _ = wing._make_demo()
    wing._replan_ok(rig, cfg)
    _camera()
    scene = bpy.context.scene
    frames = tuple(range(scene.frame_start, scene.frame_end + 1))
    def evaluated_bones(frame):
        scene.frame_set(frame)
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [tuple(v for row in (evaluated.matrix_world @ bone.matrix) for v in row)
                for bone in evaluated.pose.bones]

    expected = {frame: evaluated_bones(frame) for frame in frames}
    wing._select_rig(rig)
    bpy.ops.object.mode_set(mode="POSE")
    result = bpy.ops.nla.bake(frame_start=scene.frame_start, frame_end=scene.frame_end,
                              step=1, only_selected=False, visual_keying=True,
                              clear_constraints=True, use_current_action=False, bake_types={"POSE"})
    assert result == {"FINISHED"}, result
    bpy.ops.object.mode_set(mode="OBJECT")
    maximum = max(abs(value - original) for frame in frames
                  for matrix, accepted in zip(evaluated_bones(frame), expected[frame], strict=True)
                  for value, original in zip(matrix, accepted, strict=True))
    assert maximum < .007, maximum
    if cfg.accepted_helper:
        from boneforge.mechanisms import wing_contact
        con = cfg.ik_control.constraints.get(cfg.accepted_constraint)
        if con is not None:
            wing_contact._remove_constraint(cfg.ik_control, con)
        wing_contact._drop_helper(cfg.accepted_helper)
        cfg.accepted_constraint = ""
        cfg.accepted_target = None
    _save(output / "Wing-Courier-Playback.blend",
          "Visual pose bake of the original Wing Courier.\n"
          "All wing poses are native keys on the armature. Use Wing-Courier.blend for editing and Replan.")
    return maximum


def _build_wings(output):
    import test_wing_contact_host as wing
    manual, native_error, native_seconds = _manual_reference(wing, output)
    built, recipe_error, recipe_seconds = _built_reference(wing, output)
    assert [entry[0] for entry in manual] == [entry[0] for entry in built], "Mismatched comparison frames"
    delta = max(sum((a[i] - b[i]) ** 2 for i in (1, 2, 3)) ** .5
                for a, b in zip(manual, built, strict=True))
    assert recipe_error < .007 and native_error < .007 and delta < .007, (native_error, recipe_error, delta)
    second_error = _second_wing(wing, output)
    assert second_error < .007, second_error
    bake_error = _bake(wing, output)
    evidence = {
        "host": bpy.app.version_string,
        "retime_frames": 12,
        "anchor_shift_scene_units": .28,
        "maximum_tip_difference_native_vs_recipe": delta,
        "maximum_native_pin_error": native_error,
        "maximum_recipe_pin_error": recipe_error,
        "maximum_second_asset_pin_error": second_error,
        "maximum_pose_bake_matrix_element_error_at_whole_frames": bake_error,
        "scripted_native_edit_seconds": native_seconds,
        "scripted_recipe_edit_and_validation_seconds": recipe_seconds,
        "human_revision_timing": "pending user review",
        "native_tip_samples": manual,
        "recipe_tip_samples": built,
    }
    (output / "Wing-Comparison.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print("PASS: manual and automated wing revisions, second wing asset, pose bake", flush=True)


def _record_revisions(output):
    for source, name in (("Wing-Manual-Before.blend", "Wing-Before"),
                         ("Wing-Courier-Revised.blend", "Wing-After")):
        bpy.ops.wm.open_mainfile(filepath=str(output / source), use_scripts=False)
        scene = bpy.context.scene
        scene.render.resolution_percentage = 65
        scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        destination = output / (name + ".mp4")
        with TemporaryDirectory(prefix="bonecraft-render-", dir=output) as temporary:
            scene.render.filepath = str(Path(temporary) / name)
            result = bpy.ops.render.render(animation=True)
            assert result == {"FINISHED"}, result
            clips = list(Path(temporary).glob(name + "*.mp4"))
            assert len(clips) == 1, clips
            clips[0].rename(destination)
        print(f"PASS: recorded {destination.name}", flush=True)


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--package", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--wing-only", action="store_true")
    modes.add_argument("--record-only", action="store_true")
    args = parser.parse_args(argv)
    if not bpy.app.background or "--factory-startup" not in sys.argv[:sys.argv.index("--")]:
        parser.error("Run in a new Bforartists process with --background --factory-startup")
    if args.record_only:
        filenames = ("Wing-Before.mp4", "Wing-After.mp4")
    else:
        filenames = ("Wing-Manual-Before.blend", "Wing-Manual-Revised.blend", "Wing-Courier.blend",
                     "Wing-Courier-Revised.blend", "Wing-Surveyor.blend", "Wing-Courier-Playback.blend",
                     "Wing-Comparison.json")
        if not args.wing_only:
            filenames += ("Humanoid-Revision-Cast.blend", "BoneCraft-Hero-Dialogue.blend", "BoneCraft-Hero-Body.blend")
    for filename in filenames:
        if (args.output / filename).exists():
            parser.error(f"Output already exists: {args.output / filename}")
    args.output.mkdir(parents=True, exist_ok=True)
    _enable(args.package)
    if args.record_only:
        _record_revisions(args.output)
        return
    _build_wings(args.output)
    if not args.wing_only:
        import test_hero_expression_host as hero
        import test_rig_revision_host as revision
        hero.generate_examples(args.output)
        cast_scene = bpy.data.scenes.new("Rig Revision Cast")
        bpy.context.window.scene = cast_scene
        for scene in tuple(bpy.data.scenes):
            if scene != cast_scene:
                bpy.data.scenes.remove(scene)
        os.environ["BC_CAST_OUT"] = str(args.output / "Humanoid-Revision-Cast.blend")
        revision.run()


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
