"""Build and verify the editable BoneCraft Courier hero shots in Bforartists.

Run through tests/run_one_host.py. Set BC_HERO_OUT to retain both .blend files.
The actor, sets, lights, and animation are generated with native Blender data.
"""

import json
import math
import os
from pathlib import Path
import statistics
import time
from unittest.mock import patch

import addon_utils
import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from boneforge.autorig import hero_expression as hero
from boneforge.autorig import joint_correctives
from boneforge.autorig.rig_build import RigSpec, build_control_rig


def _material(name, color, metallic=0.0, roughness=0.4):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1.0)
    material.use_nodes = True
    shader = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    return material


def _ellipsoid(bm, center, radii, material_index):
    result = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1)
    for vertex in result["verts"]:
        vertex.co = Vector(center) + Vector(a * b for a, b in zip(vertex.co, radii))
    vertices = set(result["verts"])
    for face in {face for vertex in vertices for face in vertex.link_faces}:
        face.material_index = material_index
        face.smooth = True
    return vertices


def _surface(name, bm, parts, rig, materials):
    bm.verts.index_update()
    groups = {part: [vertex.index for vertex in vertices] for part, vertices in parts.items()}
    data = bpy.data.meshes.new(f"{name} Mesh")
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    for material in materials:
        obj.data.materials.append(material)
    mod = obj.modifiers.new(name="BoneCraft Skin", type="ARMATURE")
    mod.object = rig
    return obj, groups


def _face(rig, materials):
    bm = bmesh.new()
    parts = {}
    parts["shell"] = _ellipsoid(bm, (0, .003, 1.682), (.119, .102, .130), 0)
    parts["nose"] = _ellipsoid(bm, (0, -.099, 1.684), (.022, .019, .028), 0)
    parts["jaw"] = _ellipsoid(bm, (0, -.043, 1.602), (.091, .053, .052), 1)
    parts["mouth"] = _ellipsoid(bm, (0, -.102, 1.643), (.045, .011, .009), 2)
    parts["upper"] = _ellipsoid(bm, (0, -.112, 1.651), (.043, .009, .004), 3)
    parts["lower"] = _ellipsoid(bm, (0, -.108, 1.636), (.041, .008, .0045), 3)
    for side, sign in (("L", 1), ("R", -1)):
        x = .046 * sign
        parts[f"eye.{side}"] = _ellipsoid(bm, (x, -.103, 1.717), (.029, .023, .024), 4)
        parts[f"iris.{side}"] = _ellipsoid(bm, (x, -.123, 1.716), (.014, .008, .016), 2)
        parts[f"glint.{side}"] = _ellipsoid(bm, (x - .004, -.130, 1.723), (.0043, .003, .0044), 4)
        parts[f"brow.{side}"] = _ellipsoid(bm, (x, -.108, 1.754), (.032, .009, .005), 1)
        parts[f"temple.{side}"] = _ellipsoid(bm, (sign * .114, -.005, 1.683), (.010, .031, .044), 1)
    obj, groups = _surface("Courier Face", bm, parts, rig, materials)
    obj.vertex_groups.new(name="head").add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    obj.shape_key_add(name="Basis")
    surface = obj.modifiers.new(name=hero.SURFACE_NAME, type="SUBSURF")
    surface.levels = 0
    surface.render_levels = 1
    basis = obj.data.shape_keys.reference_key

    def sculpt(name, offsets):
        key = obj.shape_key_add(name=name, from_mix=False)
        for group, transform in offsets.items():
            for index in groups[group]:
                key.data[index].co = transform(basis.data[index].co.copy())

    def shift(dx=0.0, dy=0.0, dz=0.0):
        return lambda point: point + Vector((dx, dy, dz))

    def squeeze(z, factor):
        return lambda point: Vector((point.x, point.y, z + (point.z - z) * factor))

    def round_lips(point):
        return Vector((point.x * .56, point.y - .006, 1.643 + (point.z - 1.643) * 1.25))

    def lower_shell(point):
        influence = max(0, min(1, (1.668 - point.z) / .086))
        return point + Vector((0, 0, -.024 * influence))

    sculpt("BC Hero Jaw Open", {
        "shell": lower_shell, "jaw": shift(dz=-.030), "lower": shift(dz=-.027),
        "mouth": lambda p: Vector((p.x, p.y, 1.632 + (p.z - 1.643) * 2.35)),
    })
    sculpt("BC Hero Lip Seal", {"mouth": squeeze(1.6445, .07), "upper": shift(dz=-.0025),
                               "lower": shift(dz=.004)})
    sculpt("BC Hero Lip Round", dict.fromkeys(("mouth", "upper", "lower"), round_lips))
    for side, sign in (("L", 1), ("R", -1)):
        def smile(p, sign=sign):
            prominence = max(0, min(1, sign * p.x / .042))
            return p + Vector((sign * prominence * .006, 0, prominence * .008))

        def corner(p, sign=sign):
            prominence = max(0, min(1, sign * p.x / .042))
            return p + Vector((-sign * prominence * .004, -.003 * prominence, .007 * prominence))

        sculpt(f"BC Hero Smile.{side}", dict.fromkeys(("mouth", "upper", "lower"), smile))
        sculpt(f"BC Hero Corner Corrective.{side}", {"mouth": corner, "lower": corner})
        sculpt(f"BC Hero Brow.{side}", {f"brow.{side}": shift(dz=.016)})
        sculpt(f"BC Hero Blink.{side}", {
            f"{part}.{side}": squeeze(1.716, .04) for part in ("eye", "iris", "glint")
        })
    eye_details = [f"{part}.{side}" for part in ("iris", "glint") for side in ("L", "R")]
    sculpt("BC Hero Gaze Left", dict.fromkeys(eye_details, shift(dx=-.010)))
    sculpt("BC Hero Gaze Right", dict.fromkeys(eye_details, shift(dx=.010)))
    return obj, groups


def _body(rig, colors):
    bm = bmesh.new()
    groups = {
        "chest": _ellipsoid(bm, (0, 0, 1.353), (.186, .118, .200), 0),
        "spine.01": _ellipsoid(bm, (0, 0, 1.11), (.122, .086, .171), 1),
        "hips": _ellipsoid(bm, (0, 0, 1.002), (.151, .108, .090), 0),
    }
    groups["chest"] |= _ellipsoid(bm, (0, -.103, 1.377), (.073, .018, .070), 2)
    groups["neck"] = _ellipsoid(bm, (0, 0, 1.53), (.059, .057, .060), 1)
    for side, sign in (("L", 1), ("R", -1)):
        groups[f"clavicle.fk-{side}"] = _ellipsoid(
            bm, (sign * .16, .002, 1.442), (.065, .073, .061), 2)
        if side == "R":
            groups[f"upperarm.def-{side}"] = _ellipsoid(
                bm, (sign * .294, .001, 1.45), (.146, .052, .052), 0)
            groups[f"forearm.def-{side}"] = _ellipsoid(
                bm, (sign * .574, .001, 1.45), (.133, .044, .046), 0)
        groups[f"hand.def-{side}"] = _ellipsoid(
            bm, (sign * .763, .001, 1.45), (.082, .042, .045), 1)
        groups[f"thigh.def-{side}"] = _ellipsoid(
            bm, (sign * .11, 0, .749), (.070, .076, .228), 0)
        groups[f"shin.def-{side}"] = _ellipsoid(
            bm, (sign * .115, .002, .303), (.058, .063, .225), 0)
        groups[f"foot.def-{side}"] = _ellipsoid(
            bm, (sign * .12, .087, .058), (.062, .119, .054), 1)
        groups[f"shin.def-{side}"] |= _ellipsoid(
            bm, (sign * .115, -.044, .518), (.056, .033, .065), 2)
    obj, indices = _surface("Courier Suit", bm, groups, rig, colors)
    for bone, verts in indices.items():
        obj.vertex_groups.new(name=bone).add(verts, 1.0, "REPLACE")
    return obj


def _sleeve(rig, material):
    # A closed span with blended weights across the elbow supplies a genuine
    # skin volume for BoneCraft's existing joint corrective generator.
    vertices, faces = [], []
    divisions = 20
    for ring in range(divisions + 1):
        x = .16 + .54 * ring / divisions
        radius = .050 - .010 * ring / divisions
        for spoke in range(16):
            angle = math.tau * spoke / 16
            vertices.append((x, radius * math.cos(angle), 1.45 + radius * math.sin(angle)))
    for ring in range(divisions):
        for spoke in range(16):
            a = 16 * ring + spoke
            b = 16 * ring + (spoke + 1) % 16
            faces.append((a, b, b + 16, a + 16))
    faces += [list(reversed(range(16))), list(range(16 * divisions, 16 * (divisions + 1)))]
    mesh = bpy.data.meshes.new("Courier Sleeve Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new("Courier Corrected Sleeve", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    upper = obj.vertex_groups.new(name="upperarm.def-L")
    lower = obj.vertex_groups.new(name="forearm.def-L")
    for vertex in mesh.vertices:
        t = max(0, min(1, (vertex.co.x - .38) / .14))
        upper.add([vertex.index], 1 - t, "REPLACE")
        lower.add([vertex.index], t, "REPLACE")
    mod = obj.modifiers.new(name="BoneCraft Skin", type="ARMATURE")
    mod.object = rig
    surface = obj.modifiers.new(name=hero.SURFACE_NAME, type="SUBSURF")
    surface.levels = 0
    surface.render_levels = 1
    return obj


def _camera(name, position, target, lens):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def _light(name, position, target, power, color, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _controls(rig, frame, **values):
    for name in hero.CHANNELS:
        rig[f"bc_hero_{name}"] = float(values.get(name, 0))
        rig.keyframe_insert(data_path=hero.property_path(name), frame=frame, group="Hero Face")


def _body_keys(rig, frame, shoulder, elbow, chest, knee, sign):
    channels = {
        "upperarm.fk-L": (shoulder, 0.0, 0.0),
        "upperarm.fk-R": (-52, 0.0, 0.0),
        "forearm.fk-L": (sign * elbow, 0.0, 0.0),
        "forearm.fk-R": (16, 0.0, 0.0),
        "chest": (0.0, chest, chest / 3),
        "head": (0.0, chest / 2, -chest / 3),
        "shin.fk-L": (-knee, 0.0, 0.0),
    }
    for name, values in channels.items():
        bone = rig.pose.bones[name]
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = tuple(math.radians(value) for value in values)
        bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=name)


def _make_scene():
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.world.color = (.12, .15, .21)
    if scene.world.use_nodes:
        background = next(node for node in scene.world.node_tree.nodes if node.type == "BACKGROUND")
        background.inputs["Color"].default_value = (.12, .15, .21, 1)
        background.inputs["Strength"].default_value = .4

    rig = bpy.data.objects.new("Courier Hero", bpy.data.armatures.new("Courier Performance Rig"))
    scene.collection.objects.link(rig)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    build_control_rig(rig, RigSpec(fingers=False, stretch=False), bpy.context)
    bonecraft = bpy.context.preferences.addons.get("boneforge")
    if bonecraft is None:
        raise AssertionError("BoneCraft needs to be enabled before building the hero.")
    alloy = _material("Champagne Shell", (.66, .47, .27), .55, .32)
    dark = _material("Oxide Trim", (.075, .028, .034), .42)
    deep = _material("Optics and Mouth", (.009, .023, .034), .32)
    lip = _material("Copper Lip Trim", (.29, .056, .058), .30)
    enamel = _material("Eye Ceramic", (.77, .88, .89), .10, .21)
    suit = _material("Courier Suit Teal", (.025, .235, .236), .55, .33)
    accent = _material("Signal Amber", (.83, .317, .055), .45, .26)

    face, groups = _face(rig, [alloy, dark, deep, lip, enamel])
    _body(rig, [suit, deep, accent])
    sleeve = _sleeve(rig, suit)
    assert bpy.ops.boneforge.add_hero_expression() == {"FINISHED"}
    assert "bc_hero_expression" in rig

    shape, data = joint_correctives.generate_joint_corrective(sleeve, rig, "elbow", "L")
    assert shape, data

    for frame, values in (
        (1, {}),
        (12, dict(jaw=.78, smile_l=.62, brow_l=.59, blink_r=.79, gaze_x=-.60)),
        (22, dict(seal=1.0, brow_l=.49, brow_r=.14)),
        (35, dict(jaw=.45, round=.93, brow_r=.62, gaze_x=.78)),
        (47, dict(jaw=.90, smile_l=.56, smile_r=.31, brow_l=.31)),
        (55, dict(blink_l=.96, gaze_x=-.80)),
        (59, dict(blink_l=.99, blink_r=.99)),
        (63, dict(blink_l=.96, gaze_x=.80)),
        (72, {}),
        (98, dict(brow_l=.76, smile_r=.42, gaze_x=-.67)),
        (118, dict(jaw=.78, smile_l=.47, brow_r=.53)),
        (144, dict(seal=.66, blink_l=.70)),
        (152, {}),
    ):
        _controls(rig, frame, **values)

    for frame, shoulder, elbow, chest, knee in (
        (1, 58, 12, 0, 0),
        (70, 57, 24, -8, 0),
        (80, 55, 15, -3, 0),
        (98, 26, 60, 14, 15),
        (118, 9, 105, 20, 38),
        (135, 39, 66, -11, 16),
        (152, 55, 15, -3, 0),
    ):
        _body_keys(rig, frame, shoulder, elbow, chest, knee, data["bend_sign"])

    # A simple curved-horizon look from a wide floor and broad studio lights.
    floor = bpy.data.meshes.new("Studio Floor")
    floor.from_pydata([(-200, -200, -.07), (200, -200, -.07),
                     (200, 200, -.07), (-200, 200, -.07)], [], [(0, 1, 2, 3)])
    floor_ob = bpy.data.objects.new("Studio Floor", floor)
    scene.collection.objects.link(floor_ob)
    floor.materials.append(_material("Charcoal Stage", (.019, .032, .049), .08, .56))
    _light("Warm Key", (-1.9, -2.8, 3.6), (0, 0, 1.3), 400, (1., .73, .49), 2.6)
    _light("Cool Fill", (2, -1.5, 2.2), (0, 0, 1.1), 330, (.42, .72, 1.), 2.0)
    _light("Back Light", (.7, 1.45, 2.8), (0, 0, 1.23), 500, (.37, .68, .95), 1.35)
    close = _camera("Dialogue Close-up", (.12, -.71, 1.714), (0, -.025, 1.666), 46)
    wide = _camera("Full-body Performance", (1.17, -4.28, 2.34), (0, 0, .94), 42)
    for name, frame in (
        ("Open vowel + asymmetric expression", 12), ("Closed lips", 22),
        ("Rounded vowel", 35), ("Wide vowel", 47), ("Blink", 59),
        ("Body move", 80), ("Weight shift", 98), ("Elbow stress pose", 118),
        ("Settle", 152),
    ):
        scene.timeline_markers.new(name, frame=frame)
    rig.name = "Courier Hero"
    if rig.animation_data and rig.animation_data.action:
        rig.animation_data.action.name = "Courier Hero - Dialogue and Gesture"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    return scene, rig, face, groups, sleeve, shape, close, wide


def _samples(obj, window):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [evaluated.data.vertices[index].co.copy() for index in window]


def _rest_axis(rig, axis):
    head = rig.pose.bones["head"]
    local = head.bone.matrix_local.to_3x3().inverted() @ Vector(axis)
    return (head.matrix.to_3x3() @ local).normalized()


def _lip_gap(rig, face, groups):
    up = _rest_axis(rig, (0, 0, 1))
    upper = min(point.dot(up) for point in _samples(face, groups["upper"]))
    lower = max(point.dot(up) for point in _samples(face, groups["lower"]))
    return upper - lower


def _eye_height(rig, face, indices):
    axis = _rest_axis(rig, (0, 0, 1))
    values = [point.dot(axis) for point in _samples(face, indices)]
    return max(values) - min(values)


def _gaze_offset(rig, face, groups):
    axis = _rest_axis(rig, (1, 0, 0))
    pupil = statistics.mean(point.dot(axis) for point in _samples(face, groups["iris.L"]))
    center = statistics.mean(point.dot(axis) for point in _samples(face, groups["eye.L"]))
    return pupil - center


def _verify(scene, rig, face, groups, sleeve, shape):
    eyes = groups["eye.R"]
    scene.frame_set(1)
    neutral = _samples(face, groups["lower"])
    neutral_eye = _samples(face, eyes)
    neutral_gap = _lip_gap(rig, face, groups)
    open_eye = _eye_height(rig, face, groups["eye.L"])
    scene.frame_set(12)
    assert max((a-b).length for a,b in zip(_samples(face, groups["lower"]), neutral)) > .013
    assert max((a-b).length for a,b in zip(_samples(face, eyes), neutral_eye)) > .013
    keys = face.data.shape_keys.key_blocks
    assert abs(keys["BC Hero Corner Corrective.L"].value - .78 * .62) < .015
    assert keys["BC Hero Corner Corrective.R"].value < .01
    assert keys["BC Hero Blink.L"].value < .01 and keys["BC Hero Blink.R"].value > .7
    scene.frame_set(22)
    assert keys["BC Hero Lip Seal"].value > .99 and keys["BC Hero Jaw Open"].value < .01
    sealed_gap = _lip_gap(rig, face, groups)
    assert neutral_gap > .004 and abs(sealed_gap) < .0015, (neutral_gap, sealed_gap)
    scene.frame_set(35)
    assert keys["BC Hero Lip Round"].value > .9
    gaze = []
    for frame in (55, 59, 63):
        scene.frame_set(frame)
        assert _eye_height(rig, face, groups["eye.L"]) < .20 * open_eye
        gaze.append(_gaze_offset(rig, face, groups))
    assert gaze[0] < gaze[1] - .006 and gaze[2] > gaze[1] + .006, gaze
    scene.frame_set(118)
    corrective = sleeve.data.shape_keys.key_blocks[shape]
    assert corrective.value > .8
    indices = range(len(sleeve.data.vertices))
    corrected = _samples(sleeve, indices)
    corrective.mute = True
    sleeve.data.shape_keys.update_tag()
    bpy.context.view_layer.update()
    uncorrected = _samples(sleeve, indices)
    corrective.mute = False
    sleeve.data.shape_keys.update_tag()
    bpy.context.view_layer.update()
    max_sleeve_delta = max((a - b).length for a, b in zip(corrected, uncorrected))
    assert max_sleeve_delta > .001, max_sleeve_delta
    print(f"PASS hero geometry: lip gap {neutral_gap:.4f} -> {sealed_gap:.4f} m, "
          f"blink closure at three gaze positions, sleeve correction {max_sleeve_delta:.4f} m")
    action = rig.animation_data.action
    body_path = rig.pose.bones["forearm.fk-L"].path_from_id("rotation_euler")
    pose = rig.pose.bones["forearm.fk-L"].rotation_euler.copy()
    rig.boneforge_hero_preview = False
    scene.frame_set(118)
    assert rig.animation_data.action == action and rig.path_resolve(body_path) == pose
    assert face.modifiers[hero.SURFACE_NAME].levels == 1
    rig.boneforge_hero_preview = True
    assert face.modifiers[hero.SURFACE_NAME].levels == 0
    # Rebinding is idempotent and authored slider animation remains in the same Action.
    assert hero.setup_expression(rig, [face]) == 0 and rig.animation_data.action == action
    assert all(curve.driver.is_simple_expression for curve in face.data.shape_keys.animation_data.drivers)
    print("PASS hero: asymmetric facial deformation, jaw/smile combination, seal, round, elbow corrective, and shared preview/render controls")


def _verify_framing(scene, camera, objects, frames):
    for frame in frames:
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            points = [world_to_camera_view(scene, camera, evaluated.matrix_world @ vertex.co)
                      for vertex in evaluated.data.vertices]
            assert all(.01 < point.x < .99 and .01 < point.y < .99 for point in points), (
                camera.name, frame, obj.name,
                tuple((round(min(point[i] for point in points), 3),
                       round(max(point[i] for point in points), 3)) for i in (0, 1)),
            )


def _verify_bind_rollback(face):
    data = bpy.data.armatures.new("Bind Rollback Fixture")
    rig = bpy.data.objects.new("Bind Rollback Fixture", data)
    bpy.context.scene.collection.objects.link(rig)
    mesh, _groups = _face(rig, list(face.data.materials))
    mesh_data = mesh.data
    try:
        rig["bc_hero_jaw"] = "authored text"
        try:
            hero.setup_expression(rig, [mesh, mesh])
        except ValueError as exc:
            assert "nonnumeric" in str(exc)
        else:
            raise AssertionError("Non-numeric authored property was accepted")
        assert set(rig.keys()) == {"bc_hero_jaw"}
        assert rig["bc_hero_jaw"] == "authored text"
        del rig["bc_hero_jaw"]

        actual_bind = hero._configure_driver
        calls = 0

        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("Injected late driver setup failure")
            actual_bind(*args)

        with patch.object(hero, "_configure_driver", side_effect=fail_second):
            try:
                hero.setup_expression(rig, [mesh, mesh])
            except RuntimeError as exc:
                assert "Injected" in str(exc)
            else:
                raise AssertionError("Injected late failure was swallowed")
        assert calls == 2 and not list(rig.keys())
        assert not list(mesh.data.shape_keys.animation_data.drivers)
        assert hero.setup_expression(rig, [mesh, mesh]) == len(hero.SHAPES)
        assert len(mesh.data.shape_keys.animation_data.drivers) == len(hero.SHAPES)
    finally:
        bpy.data.objects.remove(mesh, do_unlink=True)
        bpy.data.meshes.remove(mesh_data)
        bpy.data.objects.remove(rig, do_unlink=True)
        bpy.data.armatures.remove(data)
    print("PASS hero: preflight preserves authored values and a late binding failure rolls back drivers and properties")


def _profile(scene, rig, first, last):
    times = {}
    for mode in (True, False):
        rig.boneforge_hero_preview = mode
        timings = []
        for frame in range(first, last + 1):
            tick = time.perf_counter()
            scene.frame_set(frame)
            bpy.context.evaluated_depsgraph_get()
            timings.append(1000 * (time.perf_counter() - tick))
        times["preview" if mode else "render_detail"] = {
            "frames": len(timings), "median_ms": round(statistics.median(timings), 2),
            "p95_ms": round(sorted(timings)[math.ceil(len(timings) * .95)-1], 2),
        }
    rig.boneforge_hero_preview = True
    return times


def _save(path, scene, camera, first, last, frame):
    scene.camera = camera
    scene.frame_start, scene.frame_end = first, last
    scene.frame_set(frame)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.region_3d.view_perspective = "CAMERA"
                space.shading.color_type = "MATERIAL"
                space.overlay.show_overlays = False
                space.show_region_ui = True
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


def generate_examples(output):
    output = Path(output) if output else None
    scene, rig, face, groups, sleeve, shape, close, wide = _make_scene()
    _verify(scene, rig, face, groups, sleeve, shape)
    _verify_bind_rollback(face)
    _verify_framing(scene, close, [face], (1, 12, 22, 35, 47, 55, 59, 63, 72))
    body_objects = [bpy.data.objects["Courier Suit"], face, sleeve]
    _verify_framing(scene, wide, body_objects, (80, 98, 118, 135, 152))
    print("PASS hero: facial and full-body silhouettes fit the cameras at the authored poses")
    timing = _profile(scene, rig, 98, 118)
    print(f"HERO PERFORMANCE {json.dumps(timing, sort_keys=True)}")
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        dialogue = output / "BoneCraft-Hero-Dialogue.blend"
        body = output / "BoneCraft-Hero-Body.blend"
        _save(dialogue, scene, close, 1, 72, 12)
        _save(body, scene, wide, 80, 152, 118)
        for path, frame in ((dialogue, 12), (body, 118)):
            bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
            bpy.context.scene.frame_set(frame)
            loaded = bpy.data.objects["Courier Hero"]
            assert loaded.animation_data.action and "bc_hero_jaw" in loaded
            face = bpy.data.objects["Courier Face"]
            assert face.data.shape_keys.key_blocks["BC Hero Jaw Open"].value > .25
            if frame == 118:
                sleeve = bpy.data.objects["Courier Corrected Sleeve"]
                assert sleeve.data.shape_keys.key_blocks[shape].value > .8
        print("PASS hero: both editable shots reopen, retain native expressions and evaluate the body corrective")


def run():
    addon_utils.enable("boneforge", default_set=True)
    generate_examples(os.environ.get("BC_HERO_OUT"))
