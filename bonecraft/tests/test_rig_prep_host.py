"""Run in a factory Bforartists scene. PREP_CLIP optionally points to CesiumMan.glb."""
import math
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import bpy
from mathutils import Matrix, Quaternion
import boneforge

C = bpy.context
ops = bpy.ops.boneforge
work = Path(os.environ.get("PREP_WORK") or tempfile.mkdtemp())


def active(obj):
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    C.view_layer.update()


def armature(name, bones):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    C.collection.objects.link(rig)
    active(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    for bone, parent, head, tail, deform in bones:
        eb = rig.data.edit_bones.new(bone)
        eb.head, eb.tail, eb.use_deform = head, tail, deform
        eb.roll = 0.31
        if parent:
            eb.parent = rig.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig


def pose(rig, name):
    ev = rig.evaluated_get(C.evaluated_depsgraph_get())
    return ev.matrix_world @ ev.pose.bones[name].matrix


def error(a, b):
    return max(abs(x - y) for u, v in zip(a, b) for x, y in zip(u, v))


def skin(rig):
    mesh = bpy.data.meshes.new("Skin")
    mesh.from_pydata([(0, 0, 1), (0.5, 0, 2), (-0.5, 0, 2)], [], [(0, 1, 2)])
    ob = bpy.data.objects.new("Skin", mesh)
    C.collection.objects.link(ob)
    ob.parent = rig
    for i, name in enumerate(("hips", "upperarm.def-L", "upperarm.def-R")):
        ob.vertex_groups.new(name=name).add([i], 1, 'REPLACE')
    ob.modifiers.new("Bind", 'ARMATURE').object = rig
    C.view_layer.update()
    return ob


def test_operators(rp, dc):
    state = C.scene.bonecraft_prep
    assert not ops.prep_match.poll() and not ops.prep_copy.poll()
    source = armature("Stretch", [
        ("root.x", "", (0, 0, 1), (0, 0, 2), True),
        ("arm_stretch.l", "root.x", (0.1, 0, 2), (1.1, 0, 2), True),
        ("arm_stretch.r", "root.x", (-0.1, 0, 2), (-1.1, 0, 2), True),
        ("c_root_master.x", "", (0, 0, 0), (0, 0.3, 0), False)])
    source.rotation_euler.z = math.pi / 2
    source.location.x = 4
    for frame, value in ((1, 0), (5, 0.5)):
        root = source.pose.bones["root.x"]
        root.location.y = value
        root.keyframe_insert("location", frame=frame)
        arm = source.pose.bones["arm_stretch.l"]
        arm.rotation_quaternion = Quaternion((0, 1, 0), value)
        arm.keyframe_insert("rotation_quaternion", frame=frame)
    target = armature("A pose", [
        ("hips", "", (0, 0, 1), (0, 0, 2), True),
        ("helper", "hips", (0, 0, 1), (0, 0, 1.2), False),
        ("upperarm.def-L", "helper", (0.1, 0, 2), (0.9, 0, 1.4), True),
        ("upperarm.def-R", "helper", (-0.1, 0, 2), (-0.9, 0, 1.4), True),
        ("extra", "hips", (0, 0, 1), (0, 1, 1), True)])
    target.location.x = -2
    mesh = skin(target)
    state.source = target
    assert not ops.prep_match.poll()
    state.source = source
    assert ops.prep_match() == {'FINISHED'}
    pair = rp._pair(C)
    assert rp._issues(pair) == {"extra": "Missing"}
    assert not ops.prep_preview.poll() and not ops.prep_bake.poll()
    assert ops.prep_skip_missing() == {'FINISHED'}
    rows = {r.target: r for r in pair.rows}
    rows["upperarm.def-L"].source = "arm_stretch.r"
    assert set(rp._issues(pair).values()) == {"Duplicate"} and not ops.prep_bake.poll()
    rows["upperarm.def-R"].source = "arm_stretch.l"
    assert ops.prep_match() == {'FINISHED'}
    assert rp._mapping(pair)["upperarm.def-L"] == "arm_stretch.r"
    for r in pair.rows:
        r.source = r.original
    assert len(state.pairs) == 1 and not rp._issues(pair)
    assert dc.deform_names(source) == ["root.x", "arm_stretch.l", "arm_stretch.r"]
    _, _, yaw, angle = dc.calibration(source, target, rp._mapping(pair), 0)
    assert abs(yaw + math.pi / 2) < 1e-5 and 36 < math.degrees(angle) < 38
    C.scene.frame_set(5)
    before = (pose(source, "arm_stretch.l"), pose(target, "upperarm.def-L"))
    old = set(C.scene.objects)
    assert ops.prep_preview() == {'FINISHED'}
    preview, = set(C.scene.objects) - old
    assert not preview.animation_data and not preview.children
    assert ops.prep_bake() == {'FINISHED'}
    out = state.result
    assert out.data.bones["upperarm.def-L"].parent.name == "hips"
    assert "helper" not in out.data.bones and out.animation_data.action
    assert error(pose(preview, "upperarm.def-L"), pose(out, "upperarm.def-L")) < 1e-4
    assert abs(out.pose.bones["hips"].head.z - 1.5) < 1e-4
    assert C.scene.frame_current == 5 and C.active_object == target
    assert not target.animation_data and len(target.data.bones) == 5 and mesh.parent == target
    assert error(pose(source, "arm_stretch.l"), before[0]) < 1e-5
    assert error(pose(target, "upperarm.def-L"), before[1]) < 1e-5
    assert not mesh.data == out.children[0].data and out.children[0].find_armature() == out
    assert out.children[0].vertex_groups["hips"].weight(0) == 1
    C.scene.frame_set(1)
    for b in out.data.bones:
        assert error(out.pose.bones[b.name].matrix, b.matrix_local) < 1e-5
    old = set(C.scene.objects), set(bpy.data.collections), set(bpy.data.actions)
    with patch.object(dc, "_sample", side_effect=ValueError("injected")):
        try:
            dc.build(C, target, bake=True)
        except ValueError as exc:
            assert str(exc) == "injected"
        else:
            raise AssertionError("injected failure ignored")
    assert old == (set(C.scene.objects), set(bpy.data.collections), set(bpy.data.actions))
    assert C.active_object == target
    for frame, x in ((1, 0.0), (5, 0.7)):
        pb = target.pose.bones["helper"]
        pb.rotation_quaternion = Quaternion((0, 0, 1), x)
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        target.location.x = -2 + x
        target.keyframe_insert("location", frame=frame)
    C.scene.frame_set(3)
    assert ops.prep_copy(bake=True) == {'FINISHED'}
    direct = state.result
    for frame in (1, 3, 5):
        C.scene.frame_set(frame)
        for name in direct.data.bones.keys():
            assert error(pose(target, name), pose(direct, name)) < 1e-4, (name, frame)
    assert ops.prep_select() == {'FINISHED'}
    assert set(C.selected_objects) == {direct, *direct.children}
    active(target)
    assert ops.prep_copy(bake=False, skins=False) == {'FINISHED'}
    assert not state.result.children and not state.result.animation_data
    active(source)
    assert ops.prep_copy(bake=True) == {'FINISHED'}
    assert "c_root_master.x" not in state.result.data.bones
    active(target)
    print("PASS rig pairs, ARP-style fixture, rest calibration, helper bake, selection, rollback")
    return target, out


def round_trip(out):
    active(out)
    out.children[0].select_set(True)
    path = str(work / "deform.fbx")
    C.scene.frame_start, C.scene.frame_end = 1, 5
    assert bpy.ops.export_scene.fbx(filepath=path, use_selection=True, add_leaf_bones=False,
                                   bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                                   bake_anim_simplify_factor=0) == {'FINISHED'}
    old = set(C.scene.objects)
    assert bpy.ops.import_scene.fbx(filepath=path, anim_offset=0) == {'FINISHED'}
    imported = set(C.scene.objects) - old
    rig = next(o for o in imported if o.type == 'ARMATURE')
    mesh = next(o for o in imported if o.type == 'MESH')
    assert mesh.find_armature() == rig and mesh.vertex_groups["hips"].weight(0) > 0.999
    assert set(out.data.bones.keys()) == set(rig.data.bones.keys())
    assert rig.data.bones["upperarm.def-L"].parent.name == "hips"
    for frame in (1, 3, 5):
        C.scene.frame_set(frame)
        for name in out.data.bones.keys():
            diff = error(pose(out, name), pose(rig, name))
            assert diff < 0.002, (frame, name, diff)
    print("PASS FBX round trip, weights, hierarchy, root motion and sampled transforms")


def real_clip(rp):
    path = os.environ.get("PREP_CLIP")
    if not path:
        print("SKIP optional CesiumMan clip")
        return
    old = set(C.scene.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    src = next(o for o in set(C.scene.objects) - old if o.type == 'ARMATURE')
    active(src)
    assert ops.prep_copy(bake=True) == {'FINISHED'}
    target = C.scene.bonecraft_prep.result
    for frame in (1, 12, 24, 36, 48):
        C.scene.frame_set(frame)
        for n in src.data.bones.keys():
            assert error(pose(src, n), pose(target, n)) < 0.0001, (frame, n)
    active(target)
    C.scene.bonecraft_prep.source = src
    assert ops.prep_match() == {'FINISHED'} and len(rp._mapping(rp._pair(C))) == 19
    assert ops.prep_bake() == {'FINISHED'}
    result = C.scene.bonecraft_prep.result
    assert result.animation_data.action.frame_range[:] == (1.0, 48.0)
    worst = 0
    for frame in range(1, 49):
        C.scene.frame_set(frame)
        for n in src.data.bones.keys():
            a, b = pose(src, n).to_quaternion(), pose(result, n).to_quaternion()
            worst = max(worst, 1 - abs(a.dot(b)))
    assert worst < 1e-5, worst
    print("PASS CesiumMan clip 48 frames x 19 rotations, worst quaternion dot error", worst)


def rigify(rp, dc):
    assert bpy.ops.preferences.addon_enable(module="rigify") == {'FINISHED'}
    bpy.ops.object.armature_human_metarig_add()
    assert not ops.prep_copy.poll()
    assert bpy.ops.pose.rigify_generate() == {'FINISHED'}
    rig = C.active_object
    assert ops.prep_copy() == {'FINISHED'}
    copy = C.scene.bonecraft_prep.result
    assert len(copy.data.bones) > 50 and all(b.name.startswith("DEF-") for b in copy.data.bones)
    C.scene.bonecraft_prep.source = bpy.data.objects["Stretch"]
    assert ops.prep_match() == {'FINISHED'}
    assert rp._mapping(rp._pair(C))["DEF-upper_arm.L"] == "arm_stretch.l"
    assert ops.prep_skip_missing() == {'FINISHED'}
    assert ops.prep_bake() == {'FINISHED'}
    print("PASS generated Rigify", len(copy.data.bones), "deform bones")


def real_arp(rp, dc):
    """Optional vendor sample. Keep external scripts disabled and never resave it."""
    path = os.environ.get("PREP_MIKE")
    if not path:
        print("SKIP optional Mike character")
        return
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
    if C.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    mike = bpy.data.objects["mike_rig"]
    active(mike)
    assert rp.prep_map.family(mike.data.bones.keys()) == "Auto-Rig Pro"
    for frame, offset in ((94, 0), (95, 0.25)):
        mike.location.x = offset
        mike.keyframe_insert("location", frame=frame)
    assert ops.prep_copy(bake=True) == {'FINISHED'}
    out = C.scene.bonecraft_prep.result
    assert set(out.data.bones.keys()) == {b.name for b in mike.data.bones if b.use_deform}
    roots = [b.name for b in out.data.bones if not b.parent]
    assert roots == ["c_root_bend.x"], roots
    assert len(out.children) == 9 and all(m.find_armature() == out for m in out.children)
    for frame in (94, 95):
        C.scene.frame_set(frame)
        worst = 0
        for name in out.data.bones.keys():
            ref, got = pose(mike, name), pose(out, name)
            shear = error(ref, Matrix.LocRotScale(*ref.decompose()))
            assert error(ref, got) < 0.002 + shear, name
            assert (ref.translation - got.translation).length < 1e-5, name
            worst = max(worst, error(ref, got))
        graph = C.evaluated_depsgraph_get()
        skin_a = bpy.data.objects["mike_body"].evaluated_get(graph)
        skin_b = next(m for m in out.children if m.name.startswith("mike_body")).evaluated_get(graph)
        assert len(skin_a.data.vertices) == len(skin_b.data.vertices)
        distance = max((skin_a.matrix_world @ a.co - skin_b.matrix_world @ b.co).length
                       for a, b in zip(skin_a.data.vertices, skin_b.data.vertices))
        print("CHECK Mike", frame, "matrix", worst, "skin", distance, flush=True)
        assert distance < 0.001, distance
    active(out)
    C.scene.bonecraft_prep.source = mike
    assert ops.prep_match() == {'FINISHED'}
    assert not rp._issues(rp._pair(C)) and ops.prep_bake() == {'FINISHED'}
    assert len(C.scene.bonecraft_prep.result.children) == 9
    # Map the real weighted segments to a generated Rigify body as well.
    if not hasattr(bpy.ops.object, "armature_human_metarig_add"):
        bpy.ops.preferences.addon_enable(module="rigify")
    bpy.ops.object.armature_human_metarig_add()
    assert bpy.ops.pose.rigify_generate() == {'FINISHED'}
    assert ops.prep_match() == {'FINISHED'}
    mapped = rp._mapping(rp._pair(C))
    assert mapped["DEF-spine"] == "c_root_bend.x"
    assert mapped["DEF-upper_arm.L"] == "c_arm_twist.l"
    assert mapped["DEF-forearm.R"] == "c_forearm_stretch.r"
    assert len(mapped) >= 18, mapped
    assert ops.prep_skip_missing() == {'FINISHED'}
    assert ops.prep_preview() == {'FINISHED'}
    assert ops.prep_bake() == {'FINISHED'}
    print("PASS Mike to Rigify", len(mapped), "mapped bones")
    print("PASS Mike ARP", len(out.data.bones), "deform bones, 9 meshes, direct and mapped bake")


def ui(rp):
    class Draw:
        def __init__(self):
            self.ops = set()

        def operator(self, name, **kw):
            self.ops.add(name)
            return self

        def panel(self, *args, **kw):
            return self, self

        def __getattr__(self, name):
            return lambda *args, **kw: self

    assert bpy.types.BF_PT_rig_preparation.bl_parent_id == "BF_PT_sb_retarget"
    layout = Draw()
    rp.draw_prep(layout, C)
    rp.BF_MT_RigPrep.draw(SimpleNamespace(layout=layout), C)
    for op in rp._OPERATORS:
        assert op.bl_idname in layout.ops and op.bl_description and 'UNDO' in op.bl_options
        assert getattr(ops, op.bl_idname.split(".")[1]).get_rna_type()
    print("PASS menu, draw and operator metadata")


def run():
    boneforge.register()
    from boneforge.autorig import rig_prep as rp, deform_copy as dc
    target, out = test_operators(rp, dc)
    ui(rp)
    round_trip(out)
    real_clip(rp)
    rigify(rp, dc)
    active(target)
    C.scene.bonecraft_prep.source = bpy.data.objects["Stretch"]
    pair = rp._pair(C)
    pair.offset = 0.15
    pair.rows[0].source = "c_root_master.x"
    path = str(work / "review.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    restored = rp._pair(C)
    assert restored.rows[0].source == "c_root_master.x" and abs(restored.offset - 0.15) < 1e-6
    assert ops.prep_match() == {'FINISHED'} and restored.rows[0].source == "c_root_master.x"
    rp.unregister()
    rp.register()
    assert ops.prep_match.poll()
    print("PASS saved overrides, angle and reload")
    real_arp(rp, dc)


if __name__ == "__main__":
    run()
