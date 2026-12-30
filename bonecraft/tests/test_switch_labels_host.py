"""Exercise IK/FK labels, handles, persistence and per-chain isolation in Bforartists."""
from pathlib import Path
from tempfile import TemporaryDirectory
import bpy
import boneforge


def run():
    boneforge.register()
    from boneforge.taskboard import ik_chain as ik
    ctx, op = bpy.context, bpy.ops.boneforge
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    arm.name = "Switch test"
    eb = arm.data.edit_bones
    a = eb[0]
    a.name = "A"
    a.head, a.tail = (0, 0, 0), (1, 0, 1)
    for base, tip, x in (("A", "A2", 0), ("B", "B2", 4)):
        root = eb.get(base) or eb.new(base)
        root.head, root.tail = (x, 0, 0), (x+1, 0, 1)
        b = eb.new(tip)
        b.head, b.tail, b.parent = root.tail, (x+2, 0, 0), root
        b.use_connect = True
    bpy.ops.object.mode_set(mode="POSE")
    opts = ctx.window_manager.bc_ik_setup
    opts.fk_label, opts.ik_label = "Manual A", "Reach!"
    opts.knob = "Diamond"
    before = len(bpy.data.curves)
    ik.fk._select(arm, ["A", "A2"])
    assert op.create_ik_chain() == {'FINISHED'}
    first = ik._active(ctx)
    ik.fk._select(arm, ["B", "B2"])
    assert op.add_ik_fk_handles() == {'FINISHED'}
    second = ik._active(ctx)
    _, p = ik._parts(arm, first)
    _, q = ik._parts(arm, second)
    rail = p["Guide"].custom_shape
    assert rail == q["Guide"].custom_shape and not rail.users_collection
    assert len(rail.data.edges) > 40 and not rail.data.polygons
    assert q["Slider"].custom_shape.get("_bc_fk_widget") == "Diamond"
    assert abs(q["Slider"].custom_shape_rotation_euler.x - 1.5707963) < 1e-5
    assert "Manual A" in rail["_bc_switch_text"] and "Reach!" in rail["_bc_switch_text"]
    assert len(bpy.data.curves) == before

    def apply():
        assert op.ik_chain_action(action="Style") == {'FINISHED'}
        ctx.view_layer.update()

    slider = q["Slider"]
    style = slider.bc_switch_style
    slider.location.x = .42*slider[ik.WIDTH]
    ctx.view_layer.update()
    initial = arm.pose.bones["B2"].tail.copy()
    style.fk_label, style.ik_label = "Wrist 01", ""
    style.label_size = .8
    apply()
    updated = q["Guide"].custom_shape
    assert updated != rail and "Wrist 01" in updated["_bc_switch_text"]
    assert "Reach!" not in updated["_bc_switch_text"]
    assert p["Guide"].custom_shape == rail and p["Slider"].bc_switch_style.fk_label == "Manual A"
    assert opts.fk_label == "Manual A"
    assert abs(slider.location.x / slider[ik.WIDTH] - .42) < 1e-5
    assert (arm.pose.bones["B2"].tail - initial).length < 1e-5
    assert max(v.co.x for v in updated.data.vertices[6:]) < -.12
    style.labels = False
    apply()
    assert len(q["Guide"].custom_shape.data.edges) == 3
    style.labels = True
    style.vertical = True
    style.ik_label = "Reach"
    style.knob = "Mesh"
    old = slider.custom_shape
    assert op.ik_chain_action(action="Style") == {'CANCELLED'} and slider.custom_shape == old
    mesh = bpy.data.meshes.new("Triangle")
    mesh.from_pydata([(0,0,0), (2,0,0), (0,0,2)], [(0,1), (1,2), (2,0)], [])
    src = bpy.data.objects.new("My handle", mesh)
    ctx.scene.collection.objects.link(src)
    style.knob_mesh = src
    style.knob_size = 1.25
    style.target_shape, style.pole_shape = "Arrow", "Box"
    apply()
    assert not slider.custom_shape.users_collection and slider.custom_shape.data != mesh
    assert len(slider.custom_shape.data.edges) == 3 and abs(slider.custom_shape_scale_xyz.x-.10625)<1e-5
    assert q["Target"].custom_shape["_bc_fk_widget"] == "Arrow"
    assert q["Pole"].custom_shape["_bc_fk_widget"] == "Box"
    assert tuple(src.data.vertices[2].co) == (0,0,2)
    assert len(bpy.data.curves) == before
    print("PASS labels, blanks, mesh copy, pole, target, isolation and pose")
    from test_ik_creator_host import Panel
    assert not style.live_appearance and "Apply Appearance" in Panel(ctx).text
    style.ik_label = "Pending"
    assert "Pending" not in q["Guide"].custom_shape["_bc_switch_text"]
    style.live_appearance = True
    assert not style.live_error and "Pending" in q["Guide"].custom_shape["_bc_switch_text"]
    assert "Apply Appearance" not in Panel(ctx).text and "live_appearance" in Panel(ctx).props
    assert not p["Slider"].bc_switch_style.live_appearance and not opts.live_appearance
    style.ik_label = "Reach"
    assert "Reach" in q["Guide"].custom_shape["_bc_switch_text"]
    wire = slider.custom_shape
    guide = q["Guide"].custom_shape
    style.target_shape = "Ring"
    style.pole_shape = "Arrow"
    style.pole_size = 2
    style.target_size = 1.5
    style.target = (.4, .5, .6)
    style.length = 1.2
    assert abs(q["Target"].color.custom.normal[2] - .6) < 1e-5
    assert q["Target"].custom_shape["_bc_fk_widget"] == "Ring"
    assert q["Pole"].custom_shape["_bc_fk_widget"] == "Arrow"
    assert abs(q["Pole"].custom_shape_scale_xyz.x - .3) < 1e-5
    assert abs(q["Target"].custom_shape_scale_xyz.x - .33) < 1e-5
    assert abs(q["Guide"].scale.x - 1.2) < 1e-5
    assert slider.custom_shape == wire and q["Guide"].custom_shape == guide
    assert p["Guide"].custom_shape == rail
    ctx.view_layer.update()
    assert (arm.pose.bones["B2"].tail - initial).length < 1e-5
    old_shape = q["Target"].custom_shape
    style.target_shape = "Mesh"
    assert style.live_error and q["Target"].custom_shape == old_shape
    style.target_mesh = src
    assert not style.live_error and q["Target"].custom_shape.get("_bc_switch_copy")
    style.target_shape = "Arrow"
    style.snap = True
    ctx.view_layer.update()
    assert slider["_bc_snap"] and ik._mix(slider) == 0
    style.snap = False
    assert not slider["_bc_snap"]
    style.live_appearance = False
    style.ik_label = "Manual only"
    assert "Reach" in q["Guide"].custom_shape["_bc_switch_text"]
    apply()
    assert "Manual only" in q["Guide"].custom_shape["_bc_switch_text"]
    style.ik_label = "Reach"
    style.live_appearance = True
    assert not style.live_error
    print("PASS manual and live edits, pending draft, shape validation, mesh reuse, snap and isolation")
    with TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "labels.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        arm = bpy.data.objects["Switch test"]
        _, p = ik._parts(arm, first)
        _, q = ik._parts(arm, second)
        style = q["Slider"].bc_switch_style
        assert style.fk_label == "Wrist 01" and style.ik_label == "Reach"
        assert style.knob_mesh.name == "My handle" and style.vertical
        assert style.live_appearance and not p["Slider"].bc_switch_style.live_appearance
        assert "Wrist 01" in q["Guide"].custom_shape["_bc_switch_text"]
        bpy.data.objects.remove(style.knob_mesh, do_unlink=True)
        previous_shape = q["Slider"].custom_shape
        style.ik_label = "End 2"
        apply()
        assert q["Slider"].custom_shape == previous_shape
        assert "End 2" in q["Guide"].custom_shape["_bc_switch_text"]
        assert p["Slider"].bc_switch_style.fk_label == "Manual A"
        ik.fk._select(arm, [p["Slider"].name])
        del p["Slider"]["_bc_style_saved"]
        p["Slider"].property_unset("bc_switch_style")
        assert op.ik_chain_action(action="Load") == {'FINISHED'}
        assert p["Slider"].bc_switch_style.knob == "Diamond"
        p["Slider"].bc_switch_style.ik_label = "Move"
        apply()
        assert "Move" in p["Guide"].custom_shape["_bc_switch_text"]
        assert op.ik_chain_action(action="IK") == {'FINISHED'}
        assert op.ik_chain_action(action="FK") == {'FINISHED'}
        assert op.ik_chain_action(action="Remove") == {'FINISHED'}
        print("PASS reopen, independent style, legacy switch, IK/FK and removal")


if __name__ == "__main__":
    run()
