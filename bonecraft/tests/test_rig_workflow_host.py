"""Run against an isolated Bforartists process and a temporary shape library."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import bpy
import boneforge
from mathutils import Vector
from test_joint_presets_host import RecordingLayout


def check_quick(arm, ctx, op, fk, ik):
    buttons = ["boneforge.create_fk_controls", "boneforge.add_ik_handle",
               "boneforge.add_ik_fk_handles"]
    for name in ("BF_PT_sb_control_rig", "BF_PT_sb_control_rig_Prop", "BF_MT_control_rig"):
        layout = RecordingLayout()
        getattr(bpy.types, name).draw(SimpleNamespace(layout=layout), ctx)
        assert layout.buttons[:3] == buttons, (name, layout.buttons)
    fk._select(arm, ["Bone"])
    assert not op.add_ik_handle.poll() and not op.add_ik_fk_handles.poll()
    fk._select(arm, ["Tip"])
    opts = ctx.window_manager.bc_ik_setup
    opts.parents, opts.count, opts.endpoint, opts.stretch = True, 5, "HEAD", True
    assert op.add_ik_handle() == {'FINISHED'}
    uid = ik._active(ctx)
    chain, parts = ik._parts(arm, uid)
    assert set(parts) == {"Target", "Pole", "M0", "M1"}
    assert ctx.active_pose_bone == parts["Target"]
    assert not arm.animation_data or not arm.animation_data.drivers
    assert not op.add_ik_handle.poll()
    parts["Target"].location += Vector((-.32, 0, .33))
    ctx.view_layer.update()
    assert (chain[-1].tail-parts["Target"].head).length < .001
    assert op.ik_chain_action(action="Refresh") == {'FINISHED'}
    assert op.ik_chain_action(action="FK") == {'CANCELLED'}
    assert op.ik_chain_action(action="Remove") == {'FINISHED'}
    assert len(arm.pose.bones) == 2 and not fk._pairs(arm)
    assert (opts.parents,opts.count,opts.endpoint,opts.stretch) == (True,5,"HEAD",True)
    opts.parents, opts.count, opts.endpoint, opts.stretch = False, 2, "TAIL", False
    print("PASS three quick buttons, selected tip, target motion and removal without a switch")
    fk._select(arm, ["Tip"])
    assert op.create_fk_controls() == {'FINISHED'}
    ctrl_name = ctx.active_pose_bone.name
    tag = ctx.active_pose_bone[fk._TAG]
    setup = ik._match
    def fail_setup(*args):
        raise ValueError("Simulated IK setup failure")
    ik._match = fail_setup
    try:
        assert op.add_ik_fk_handles() == {'CANCELLED'}
        assert len(arm.pose.bones) == 3
        assert ctx.active_pose_bone.name == ctrl_name
        assert ctx.active_pose_bone[fk._TAG] == tag
        assert len(fk._pairs(arm)) == 2
    finally:
        ik._match = setup
    assert op.add_ik_fk_handles() == {'FINISHED'}
    uid = ik._active(ctx)
    chain, parts = ik._parts(arm, uid)
    assert len(fk._pairs(arm)) == 4 and arm.pose.bones[ctrl_name][fk._TAG] == tag
    assert ctx.active_pose_bone == parts["Slider"] and parts["Slider"].location.x == 0
    assert not op.add_ik_fk_handles.poll()
    for action in ("IK", "FK", "Remove"):
        assert op.ik_chain_action(action=action) == {'FINISHED'}
    assert op.remove_fk_controls() == {'FINISHED'}
    assert len(arm.pose.bones) == 2
    fk._select(arm, ["Bone","Tip"])
    print("PASS partial FK reuse, rollback, IK/FK switching and cleanup")


def run():
    from boneforge.taskboard import handle_library as library, control_rig as fk, ik_chain as ik
    ctx, op = bpy.context, bpy.ops.boneforge
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    a = arm.data.edit_bones[0]
    a.head, a.tail = (0,0,0), (1,0,1)
    b = arm.data.edit_bones.new("Tip")
    b.head, b.tail, b.parent = a.tail, (2,0,0), a
    b.use_connect = True
    bpy.ops.object.mode_set(mode='POSE')
    fk._select(arm, ['Bone', 'Tip'])
    opts = ctx.window_manager.bc_ik_setup
    check_quick(arm, ctx, op, fk, ik)
    assert op.create_fk_controls() == {'FINISHED'}
    for k in ("LARGER", "SMALLER", "SIZE", "MATCH", "FIT", "RESET"):
        assert op.handle_style(action=k) == {'FINISHED'}
    assert abs(ctx.active_pose_bone.custom_shape_scale_xyz.x-.21) < .0001
    with TemporaryDirectory() as tmp:
        path, original = Path(tmp), library._path
        library._path = lambda: path/"catalog.json"
        try:
            assert op.catalog(action='Apply', key="Mechanical/gear") == {'FINISHED'}
            assert op.catalog(action='Save') == {'FINISHED'}
            key = "Custom/My Shapes/Handle"
            assert op.catalog(action='Favorite', key=key) == {'FINISHED'}
            assert op.catalog(action='Export', filepath=str(path/"test.json")) == {'FINISHED'}
            assert op.catalog(action='Delete', key=key) == {'FINISHED'}
            assert op.catalog(action='Import', filepath=str(path/"test.json")) == {'FINISHED'}
            assert key in library.FAVORITES and key in library.CATALOG
            (path/"bad.json").write_text('{"format":"BoneCraft-Wire-1","shapes":[{}]}')
            assert op.catalog(action='Import', filepath=str(path/"bad.json")) == {'CANCELLED'}
            assert key in library.CATALOG
        finally:
            library._path = original
    print("PASS controller styles, catalog favorites, import, export and bad data rejection")
    for name, button in (("BF_PT_sb_management","boneforge.bone_axes"),
                         ("BF_PT_sb_advanced","boneforge.chain_tool"),
                         ("BF_PT_mech","boneforge.bone_piston"),
                         ("BF_PT_sb_control_rig","boneforge.catalog")):
        for suffix in (("",) if name == "BF_PT_mech" else ("","_Prop")):
            layout = RecordingLayout()
            getattr(bpy.types, name+suffix).draw(SimpleNamespace(layout=layout), ctx)
            assert button in layout.buttons, (name, suffix, layout.buttons)
    print("PASS sidebar and Properties copies")
    opts.stretch = opts.volume = opts.vertical = True
    opts.parents = True
    fk._select(arm, [fk._pairs(arm)["Tip"][1].name])
    assert op.create_ik_chain() == {'FINISHED'}
    uid = ik._active(ctx)
    chain, parts = ik._parts(arm, uid)
    parts["Slider"].bc_switch_style.snap = True
    for k in ("Refresh","Style","Plus","Minus","Flip","Reset","Recalc","IK"):
        assert op.ik_chain_action(action=k) == {'FINISHED'}
    s = parts['Slider']
    s.location.x = .6*s[ik.WIDTH]
    ctx.view_layer.update()
    assert chain[0].constraints[1].influence > .999
    t = parts['Target']
    t.keyframe_insert('location', frame=1)
    t.location.x += 1.1
    t.keyframe_insert('location', frame=5)
    ctx.scene.frame_set(5)
    assert (t.head-chain[-1].tail).length < .01
    saved = chain[-1].tail.copy()
    assert ik._safe(arm, uid, chain, parts, baking=True)
    assert op.bake_handles(start=5, end=1, whole=True) == {'CANCELLED'}
    assert len(arm.pose.bones) > 2
    from boneforge.taskboard import control_bake
    action = arm.animation_data.action
    key = control_bake._key
    def wrong_pose(pb, matrix, frame):
        wrong = matrix.copy()
        wrong.translation.x += 1
        key(pb, wrong, frame)
    control_bake._key = wrong_pose
    try:
        assert op.bake_handles(start=1, end=5, whole=True) == {'CANCELLED'}
        assert arm.animation_data.action == action
        assert not any(c.mute for p in chain for c in p.constraints)
        assert (arm.pose.bones["Tip"].tail-saved).length < .001
    finally:
        control_bake._key = key
    print("PASS deliberate bake mismatch restores original motion and links")
    assert op.bake_handles(start=1, end=5, whole=True) == {'FINISHED'}
    assert len(arm.pose.bones) == 2 and (arm.pose.bones["Tip"].tail-saved).length < .001
    assert any('Before Bake' in obj.name and obj.hide_viewport for obj in bpy.data.objects)
    print("PASS automatic parents, pole tools, switch snapping, stretch and verified bake")
    assert op.bone_axes(action='CHECK') == {'FINISHED'}
    assert op.bone_axes(action='ROLL', preview=False) == {'CANCELLED'}
    assert op.bone_axes(action='ALIGN') == {'FINISHED'}
    assert ctx.object != arm
    arm = ctx.object
    assert op.bone_axes(action='ROLL', preview=False) == {'FINISHED'}
    assert op.bone_piston() == {'FINISHED'}
    piston = ctx.active_pose_bone
    assert piston.constraints[0].type == "DAMPED_TRACK"
    assert op.bone_piston(remove=True) == {'FINISHED'}
    fk._select(arm, ['Bone', 'Tip'])
    assert op.bone_piston(stretch=True) == {'FINISHED'}
    assert any(c.type == 'STRETCH_TO' for p in arm.pose.bones for c in p.constraints)
    assert op.bone_piston(remove=True) == {'FINISHED'}
    print("PASS orientation copy, protected edit, rigid and stretching pistons")
    fk._select(arm, ['Bone', 'Tip'])
    for p in arm.pose.bones:
        p.rotation_mode = 'XYZ'
    assert op.chain_tool(action='DISTRIBUTE', angle=.8) == {'FINISHED'}
    assert all(abs(p.rotation_euler.y-.4)<.001 for p in arm.pose.bones)
    assert op.chain_tool(action='DISTRIBUTE', live=True, angle=.2) == {'FINISHED'}
    ctx.scene.frame_set(6)
    assert all(abs(p.rotation_euler.y-.5)<.001 for p in arm.pose.bones)
    fk._select(arm,['Bone'])
    mesh = bpy.data.meshes.new('Mesh')
    mesh.from_pydata([(.5,0,.5)], [], [])
    obj = bpy.data.objects.new('Mesh',mesh)
    ctx.scene.collection.objects.link(obj)
    obj.matrix_world = arm.matrix_world
    obj.modifiers.new("Armature","ARMATURE").object = arm
    obj.vertex_groups.new(name="Bone").add([0],.75,'REPLACE')
    assert op.chain_tool(action='TWIST', count=2, weights=True) == {'FINISHED'}
    assert len(arm.pose.bones) == 4
    assert abs(sum(g.weight for g in mesh.vertices[0].groups)-.75)<1e-5
    assert len(mesh.vertices[0].groups) == 2
    assert op.bone_axes(action='FLIP') == {'FINISHED'}
    print("PASS rotation split, live driver, twist bones and conserved weights")


if __name__ == "__main__":
    boneforge.register()
    try:
        run()
    finally:
        boneforge.unregister()
