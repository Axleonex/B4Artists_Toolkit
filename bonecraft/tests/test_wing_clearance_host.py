"""Host proof for one fixed obstacle on two genuinely different two-bone wings."""
import json
import os
from pathlib import Path

import addon_utils
import bpy

import test_wing_contact_host as wing
from boneforge.mechanisms import wing_contact as motion
from boneforge.mechanisms.recipes.wing_contact import segment_hits_box


def _measure(rig, cfg):
    scene = bpy.context.scene
    hits, pin_errors = [], []
    for tick in range(2 * scene.frame_start, 2 * scene.frame_end + 1):
        frame = tick / 2
        motion._frame(scene, frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = rig.evaluated_get(depsgraph)
        tip = evaluated.pose.bones[cfg.tip_bone]
        transform, minimum, maximum = motion._clearance_box(cfg.clearance.evaluated_get(depsgraph))
        if any(segment_hits_box(transform @ (evaluated.matrix_world @ joint.head),
                                transform @ (evaluated.matrix_world @ joint.tail), minimum, maximum)
               for joint in (tip, tip.parent)):
            hits.append(frame)
        if cfg.attach_frame <= frame < cfg.release_frame:
            anchor = cfg.prop_anchor.evaluated_get(depsgraph).matrix_world.translation
            pin_errors.append(((evaluated.matrix_world @ tip.tail) - anchor).length)
    return hits, max(pin_errors)


def _elbow(rig, frame):
    motion._frame(bpy.context.scene, frame)
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.matrix_world @ evaluated.pose.bones["Wing Tip"].head


def _stock_pin(cfg):
    native = cfg.ik_control.constraints.new("COPY_LOCATION")
    native.name = "Stock pin to moving anchor"
    native.target = cfg.prop_anchor
    for frame, weight in ((cfg.attach_frame - 1, 0), (cfg.attach_frame, 1), (cfg.release_frame, 0)):
        native.influence = weight
        native.keyframe_insert(data_path="influence", frame=frame)
    data = cfg.ik_control.animation_data
    bag = data.action.layers[0].strips[0].channelbag(data.action_slot)
    curve = bag.fcurves.find(native.path_from_id("influence"))
    for key in curve.keyframe_points:
        key.interpolation = "CONSTANT"
    return native, bag, curve


def _fixture(name, span, shoulder_y, anchor_y, output):
    rig, cfg, prop = wing._make_demo(shoulder_y=shoulder_y, span_scale=span, anchor_y=anchor_y)
    rig.name = f"{name} Wing Clearance"
    pole = wing._object("Artist Bend Pole", "SPHERE", .08, (1.25 * span, -2, 0))
    wing._keys(pole, [(1, (1.25 * span, -2, 0)), (32, (1.12 * span, -2.10, 0)),
                      (60, (1.25 * span, -2, 0))])
    pole_action = pole.animation_data.action
    pole_bag = pole_action.layers[0].strips[0].channelbag(pole.animation_data.action_slot)
    pole_keys = [tuple(tuple(key.co) for key in curve.keyframe_points) for curve in pole_bag.fcurves]
    rig.pose.bones[cfg.tip_bone].constraints[0].pole_target = pole
    native, bag, curve = _stock_pin(cfg)
    box = cfg.clearance
    box.location = _elbow(rig, 20.5)
    box.scale = (1, 1, 1)
    box.empty_display_size = .14
    bpy.data.objects["Clearance barrier"].location = box.location.copy()
    native_hits, native_error = _measure(rig, cfg)
    assert 20.5 in native_hits, native_hits
    assert native_error < .007, native_error
    if output:
        bpy.context.scene.frame_set(20)
        bpy.ops.wm.save_as_mainfile(filepath=str(output / f"{name}-Native.blend"))

    bag.fcurves.remove(curve)
    cfg.ik_control.constraints.remove(native)
    source_action = cfg.ik_control.animation_data.action
    ctrl_keys = tuple((f.data_path, f.array_index, tuple(tuple(k.co) for k in f.keyframe_points)) for f in bag.fcurves)
    wings = motion.replan(bpy.context, rig)
    assert wings is not None and wings.clearance, wings
    cfg.try_alternate_bend = True
    issue = motion.replan(bpy.context, rig)
    assert issue is None, issue
    assert cfg.accepted_bend_helper
    safe_hits, safe_error = _measure(rig, cfg)
    assert not safe_hits and safe_error < .007, (safe_hits, safe_error)
    assert cfg.ik_control.animation_data.action == source_action
    assert pole.animation_data.action == pole_action
    assert pole_keys == [tuple(tuple(key.co) for key in f.keyframe_points) for f in pole_bag.fcurves]
    assert ctrl_keys == tuple((f.data_path, f.array_index, tuple(tuple(k.co) for k in f.keyframe_points))
                              for f in bag.fcurves)
    if output:
        bpy.context.scene.frame_set(20)
        bpy.ops.wm.save_as_mainfile(filepath=str(output / f"{name}-BoneCraft.blend"))
    first_pin, first_bend = cfg.accepted_helper.name, cfg.accepted_bend_helper.name
    assert motion.replan(bpy.context, rig) is None
    assert first_pin not in bpy.data.objects and first_bend not in bpy.data.objects
    accepted_pin, accepted_bend = cfg.accepted_helper, cfg.accepted_bend_helper
    elbow = _elbow(rig, 20.5)
    box.location = (0, 0, 0)
    box.empty_display_size = 1.0
    issue = motion.replan(bpy.context, rig)
    assert issue is not None and issue.clearance, issue
    assert cfg.accepted_helper == accepted_pin and cfg.accepted_bend_helper == accepted_bend
    assert (_elbow(rig, 20.5) - elbow).length < 1e-5
    return {
        "whole_and_half_frame_samples": 119,
        "native_contact_error": native_error,
        "native_collision_samples": len(native_hits),
        "native_first_collision": native_hits[0],
        "bonecraft_contact_error": safe_error,
        "bonecraft_collision_samples": len(safe_hits),
        "artist_keys_preserved": True,
        "both_routes_blocked_rolls_back": True,
    }


def run():
    assert addon_utils.enable("boneforge", default_set=True)
    output = os.environ.get("BC_WING_CLEARANCE_OUT")
    output = Path(output) if output else None
    if output:
        output.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    result = {
        "Courier": _fixture("Courier", 1.0, .30, 0.0, output),
        "Scout": _fixture("Scout", .86, .47, .13, output),
    }
    if output:
        (output / "wing-clearance-result.json").write_text(json.dumps(result, indent=2)+"\n",encoding="utf-8")
    print("PASS clearance comparison", json.dumps(result), flush=True)
