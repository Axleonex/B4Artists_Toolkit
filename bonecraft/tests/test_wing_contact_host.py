"""Run in Bforartists. Set BC_WING_DEMO_OUT to save the editable preview scene."""
import os

import addon_utils
import bpy


def _object(name, display, size, position):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.empty_display_type = display
    obj.empty_display_size = size
    obj.location = position
    return obj


def _keys(obj, points):
    for frame, location in points:
        obj.location = location
        obj.keyframe_insert("location", frame=frame)
    data = obj.animation_data
    bag = data.action.layers[0].strips[0].channelbag(data.action_slot)
    for curve in bag.fcurves:
        for key in curve.keyframe_points:
            key.interpolation = 'LINEAR'


def _material(name, rgba):
    material = bpy.data.materials.new(name)
    material.diffuse_color = rgba
    return material


def _panel(name, outline, material, rig=None, bone=""):
    count = len(outline)
    vertices = [(x, y, z) for z in (-0.035, 0.035) for x, y in outline]
    faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    faces += [(index, (index + 1) % count, (index + 1) % count + count, index + count)
              for index in range(count)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    bevel = obj.modifiers.new("Soft edges", 'BEVEL')
    bevel.width = 0.035
    bevel.segments = 3
    if rig:
        obj.vertex_groups.new(name=bone).add(list(range(len(vertices))), 1.0, 'REPLACE')
        skin = obj.modifiers.new("Wing flex", 'ARMATURE')
        skin.object = rig
    return obj


def _select_rig(rig):
    if bpy.context.object is not None and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig


def _make_demo(shoulder_y=0.30, span_scale=1.0, anchor_y=0.0, three_bones=False):
    scene = bpy.context.scene
    for obj in tuple(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.timeline_markers.clear()
    scene.frame_start = 1
    scene.frame_end = 60
    data = bpy.data.armatures.new("Courier Wing")
    rig = bpy.data.objects.new("Courier | Wing Rig", data)
    bpy.context.collection.objects.link(rig)
    rig.show_in_front = True
    rig.data.display_type = 'STICK'
    _select_rig(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    shoulder = data.edit_bones.new("Wing Shoulder")
    shoulder.head, shoulder.tail = (0, 0, 0), (1.45 * span_scale, shoulder_y, 0)
    tip_parent = shoulder
    if three_bones:
        tip_parent = data.edit_bones.new("Wing Mid")
        tip_parent.head, tip_parent.tail = shoulder.tail, (2.1 * span_scale, shoulder_y * .65, 0)
        tip_parent.parent, tip_parent.use_connect = shoulder, True
    tip = data.edit_bones.new("Wing Tip")
    tip.head, tip.tail = tip_parent.tail, (2.8 * span_scale, 0, 0)
    tip.parent, tip.use_connect = tip_parent, True
    bpy.ops.object.mode_set(mode='OBJECT')

    control = _object("Wing Control | Free Pose", 'CIRCLE', 0.17, (2.50, 0.20, 0))
    control.show_name = True
    prop = _object("Moving Prop", 'PLAIN_AXES', 0.10, (2.50, 0.20, 0))
    anchor = _object("Prop Contact Anchor", 'SPHERE', 0.11, (0, 0, 0))
    anchor.parent = prop
    anchor.show_name = True
    box = _object("Clearance Box", 'CUBE', 0.16, (1.55, -0.74, 0))
    box.scale = (1.0, 2.0, 2.0)

    wing = rig.pose.bones["Wing Tip"]
    ik = wing.constraints.new('IK')
    ik.name = "Native Wing IK"
    ik.chain_count = 3 if three_bones else 2
    ik.target = control
    ik.use_stretch = False
    ik.iterations = 100
    for bone in rig.pose.bones:
        bone.rotation_mode = 'XYZ'
        bone.lock_ik_x, bone.lock_ik_y = True, True
        bone.ik_stretch = 0.0

    def trajectory(obj, points):
        _keys(obj, [(frame, (x * span_scale, y + anchor_y, z)) for frame, (x, y, z) in points])

    trajectory(control, [(1, (2.50, .20, 0)), (12, (2.50, .20, 0)), (29, (2.62, .20, 0)),
                    (30, (2.62, .20, 0)), (42, (1.32, .65, 0)), (60, (1.32, .65, 0))])
    trajectory(prop, [(1, (2.50, .20, 0)), (12, (2.50, .20, 0)), (20, (2.36, .43, 0)),
                 (27, (2.62, .20, 0)), (30, (2.62, .20, 0)), (42, (2.92, -.18, 0)),
                 (60, (3.08, -.28, 0))])

    graphite = _material("Courier · Graphite", (0.10, 0.15, 0.22, 1))
    teal = _material("Courier · Teal", (0.06, 0.55, 0.61, 1))
    aqua = _material("Courier · Aqua", (0.19, 0.85, 0.75, 1))
    sand = _material("Prop · Amber", (0.97, 0.48, 0.18, 1))
    _panel("Courier shoulder housing", [(-.82, -.23), (-.49, -.46), (.11, -.31),
                                       (.22, .12), (-.13, .39), (-.62, .32)], graphite)
    shoulder_panel = _panel("Wing inboard panel", [(x * span_scale, y) for x, y in
                            [(0, -.09), (1.39, shoulder_y - .12), (1.57, shoulder_y + .02),
                             (.63, .58), (.03, .14)]], teal, rig, "Wing Shoulder")
    if three_bones:
        middle_panel = _panel("Wing middle panel", [(x * span_scale, y) for x, y in
                              [(1.43, shoulder_y - .07), (2.10, shoulder_y * .65 - .08),
                               (2.17, shoulder_y * .65 + .07), (1.56, shoulder_y + .14)]],
                              teal, rig, "Wing Mid")
        middle_panel.hide_select = True
    outer_start = 2.10 if three_bones else 1.42
    outer_panel = _panel("Wing outboard panel", [(x * span_scale, y) for x, y in
                         [(outer_start, shoulder_y * .65 - .08), (2.8, -.05), (2.81, .05),
                          (2.25 if three_bones else 2.07, .40), (outer_start + .11, shoulder_y + .16)]],
                         aqua, rig, "Wing Tip")
    pad = _panel("Prop amber contact pad", [(-.04, -.07), (.29, -.13), (.36, -.02), (.22, .10)], sand)
    pad.parent = prop
    sill = _panel("Clearance barrier", [(-.15, -.31), (.15, -.31), (.15, .31), (-.15, .31)], graphite)
    sill.location = box.location.copy()
    for obj in (shoulder_panel, outer_panel, sill, pad):
        obj.hide_select = True

    cfg = rig.bonecraft_wing_contact
    cfg.tip_bone = "Wing Tip"
    cfg.ik_control = control
    cfg.prop_anchor = anchor
    cfg.clearance = box
    cfg.attach_frame, cfg.release_frame = 12, 30
    scene.timeline_markers.new("ATTACH", frame=12)
    scene.timeline_markers.new("FIRST FREE", frame=30)
    scene.timeline_markers.new("FOLDED", frame=42)
    _select_rig(rig)
    scene.frame_set(1)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
                space.region_3d.view_rotation = (1, 0, 0, 0)
                space.region_3d.view_perspective = 'ORTHO'
                space.region_3d.view_location = (1.25, 0.0, 0.0)
                space.region_3d.view_distance = 5.5
                space.show_region_ui = True
    return rig, cfg, prop


def _position(rig, frame):
    integer = int(frame)
    bpy.context.scene.frame_set(integer, subframe=frame - integer)
    deps = bpy.context.evaluated_depsgraph_get()
    evaluated = rig.evaluated_get(deps)
    return evaluated.matrix_world @ evaluated.pose.bones["Wing Tip"].tail


def _replan_ok(rig, cfg):
    _select_rig(rig)
    assert bpy.ops.boneforge.wing_replan() == {'FINISHED'}
    assert not cfg.issue_message, (cfg.issue_frame, cfg.issue_message)
    assert cfg.accepted_helper.animation_data.action.get("bc_mech_id") == "wing-contact"


def _save_demo(path):
    instructions = bpy.data.texts.new("START HERE - Wing Contact")
    instructions.write(
        "BONECRAFT WING CONTACT PREVIEW\n\n"
        "Select Courier | Wing Rig. In BoneCraft > Mechanisms > Wing Contact, choose Replan Wing Contact.\n"
        "Play frames 1 to 60. The wing pins at 12, becomes free at 30, and folds by 42.\n"
        "Edit Moving Prop or Wing Control | Free Pose, adjust the contact frames, and Replan.\n"
        "If a revision fails, Go to First Conflict takes you to the frame with the problem.\n"
        "Keep the free pose aligned with the prop at attach and release to avoid a visible jump.\n"
    )
    bpy.ops.wm.save_as_mainfile(filepath=path)


def run():
    addon_utils.enable("boneforge", default_set=True)
    assert bpy.context.preferences.addons.get("boneforge"), "BoneCraft failed to enable"
    rig, cfg, prop = _make_demo()
    assert bpy.types.BF_PT_mech_wing.poll(bpy.context)
    _replan_ok(rig, cfg)
    output = os.environ.get("BC_WING_DEMO_OUT")
    if output:
        _save_demo(output)

    for frame in (12, 16.5, 23.5, 29.5):
        tip = _position(rig, frame)
        anchor = cfg.prop_anchor.evaluated_get(bpy.context.evaluated_depsgraph_get())
        assert (tip - anchor.matrix_world.translation).length < 0.007, frame
    print("PASS wing: pin held at whole and half frames")

    free = _position(rig, 30)
    helper = cfg.accepted_helper
    helper.delta_location.x = 4.0
    assert (_position(rig, 30) - free).length < 1e-5
    assert (_position(rig, 29.5) - free).length > 0.1
    helper.delta_location.x = 0.0
    print("PASS wing: moving prop is decoupled on first free frame")

    accepted = cfg.accepted_helper
    original_action = cfg.ik_control.animation_data.action
    count = len(bpy.data.objects), len(bpy.data.actions)
    accepted_position = _position(rig, 20.5)
    prop.delta_location.x = 6.0
    assert bpy.ops.boneforge.wing_replan() == {'FINISHED'}
    assert "Pin error" in cfg.issue_message, cfg.issue_message
    assert cfg.accepted_helper == accepted and cfg.ik_control.animation_data.action == original_action
    assert (len(bpy.data.objects), len(bpy.data.actions)) == count
    assert (_position(rig, 20.5) - accepted_position).length < 1e-5
    assert bpy.ops.boneforge.wing_go_to_conflict() == {'FINISHED'}
    assert bpy.context.scene.frame_current + bpy.context.scene.frame_subframe == cfg.issue_frame
    prop.delta_location.x = 0.0
    print("PASS wing: unreachable pin preserves artist Action and accepted helper, jump reaches first conflict")

    for pose in rig.pose.bones:
        pose.lock_ik_z = True
    bpy.ops.boneforge.wing_replan()
    assert "Pin error" in cfg.issue_message, cfg.issue_message
    assert cfg.accepted_helper == accepted
    bpy.ops.boneforge.wing_go_to_conflict()
    assert rig.data.bones.active.name == cfg.tip_bone
    for pose in rig.pose.bones:
        pose.lock_ik_z = False
    print("PASS wing: locked segments give a first-conflict frame and select the affected control")

    _select_rig(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    rig.data.edit_bones["Wing Tip"].roll += 0.5
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.boneforge.wing_replan()
    assert "basis changed" in cfg.issue_message, cfg.issue_message
    assert cfg.accepted_helper == accepted
    bpy.ops.object.mode_set(mode='EDIT')
    rig.data.edit_bones["Wing Tip"].roll -= 0.5
    bpy.ops.object.mode_set(mode='OBJECT')
    print("PASS wing: unchanged bone path with changed rest roll is rejected")

    _position(rig, 20.5)
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    wing = evaluated.pose.bones["Wing Tip"]
    midpoint = evaluated.matrix_world @ wing.head.lerp(wing.tail, .5)
    box = cfg.clearance
    original = box.location.copy()
    box.scale = (0.3, 0.3, 0.3)
    _keys(box, [(1, original), (20, original), (20.5, midpoint), (21, original)])
    bpy.ops.boneforge.wing_replan()
    assert cfg.issue_frame == 20.5 and "clearance box" in cfg.issue_message, (cfg.issue_frame, cfg.issue_message)
    assert cfg.accepted_helper == accepted
    box.animation_data_clear()
    box.location = original
    print("PASS wing: collision at frame 20.5 rejects a replan whose neighboring whole frames are clear")

    previous_name = accepted.name
    _replan_ok(rig, cfg)
    assert previous_name not in bpy.data.objects
    assert cfg.ik_control.animation_data.action == original_action
    print("PASS wing: successful Replan retires previous generated data and retains the artist Action")



    scene = bpy.context.scene
    for obj in (cfg.ik_control, prop):
        data = obj.animation_data
        curves = data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves
        for curve in curves:
            for key in curve.keyframe_points:
                key.co.x += 12
            curve.update()
        obj.delta_location.x -= 0.28
    scene.frame_end = 72
    cfg.attach_frame += 12
    cfg.release_frame += 12
    _replan_ok(rig, cfg)
    tip = _position(rig, 33.5)
    live = cfg.prop_anchor.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation
    assert (live - tip).length < 0.007
    assert cfg.ik_control.animation_data.action == original_action
    print("PASS wing: 12-frame retime and 10%-span anchor change rebuild with the same artist Action")

    rig, cfg, prop = _make_demo(shoulder_y=.48, span_scale=.86, anchor_y=.12, three_bones=True)
    _replan_ok(rig, cfg)
    tip = _position(rig, 20.5)
    anchor = cfg.prop_anchor.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation
    assert (anchor - tip).length < 0.007
    assert rig.pose.bones["Wing Tip"].constraints[0].chain_count == 3
    print("PASS wing: a second asset with three joints, shorter span and a displaced anchor replans")
