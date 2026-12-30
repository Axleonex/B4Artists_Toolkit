"""In-Bforartists layout test: Import / Export lives on the CATS tab.

Registers the whole add-on, then checks the registered panel classes:

* the Import / Export hub (``BF_PT_sb_io``) is a CATS-tab section placed
  after the VRChat section, closed by default;
* every child panel of the hub is on the CATS tab too (a child left on
  another tab would draw nowhere);
* negative control: no BoneCraft-tab panel is visible-and-top-level as
  Import / Export any more.
"""
import bpy

import boneforge

_IO_CHILDREN = ("BONEFORGE_PT_profile_export", "BONEFORGE_PT_vrm", "BONEFORGE_PT_mmd")


def _registered(name):
    cls = getattr(bpy.types, name, None)
    assert cls is not None, "panel not registered: %s" % name
    return cls


def _check_viewport_controls():
    from types import SimpleNamespace
    from mech_draw_stubs import Rec

    assert getattr(bpy.types, "BF_PT_sb_viewport", None) is None
    panel = _registered("BF_PT_sb_overview")
    setup = _registered("BF_PT_sb_setup")
    assert panel.bl_category == setup.bl_category == "BoneCraft"
    assert not getattr(panel, "bl_parent_id", "") and "HIDE_HEADER" not in getattr(panel, "bl_options", set())
    assert panel.bl_order < setup.bl_order

    ctx = bpy.context
    active = ctx.view_layer.objects
    original = active.active
    locked = ctx.tool_settings.lock_object_mode
    rig = bpy.data.objects.new("Viewport rig", bpy.data.armatures.new("Viewport rig"))
    mesh = bpy.data.objects.new("Viewport part", bpy.data.meshes.new("Viewport part"))
    ctx.scene.collection.objects.link(rig)
    ctx.scene.collection.objects.link(mesh)
    toggle = bpy.ops.boneforge.toggle_in_front
    prefs = ctx.preferences.addons['boneforge'].preferences
    old_lock = prefs.lock_in_front
    second = bpy.data.objects.new('Second rig', bpy.data.armatures.new('Second rig'))
    ctx.scene.collection.objects.link(second)

    def draw(cls):
        log = []
        cls.draw(SimpleNamespace(layout=Rec(log)), ctx)
        return log

    try:
        active.active = mesh
        assert not toggle.poll()
        active.active = None
        prefs.lock_in_front = False
        rig.show_in_front = second.show_in_front = False
        prefs.lock_in_front = True
        assert rig.show_in_front and second.show_in_front and not mesh.show_in_front
        def check_front(log, icon):
            buttons = [(a[0], k) for n, a, k in log if n == "operator"]
            assert buttons[0][0] == "wm.context_toggle"
            assert buttons[0][1]["text"] == "Show in Front"
            assert buttons[0][1]["icon"] == icon
            assert buttons[0][1]["depress"] == (icon == "LOCKED")
            path = 'preferences.addons["boneforge"].preferences.lock_in_front'
            assert log.count(("set", "data_path", path)) == 1
            assert not any(n == "prop" and a[1] == "lock_in_front" for n, a, _ in log)
            assert all(op != "boneforge.toggle_in_front" for op, _ in buttons)

        check_front(draw(panel), 'LOCKED')
        active.active = rig
        assert not toggle.poll()
        prefs.lock_in_front = False
        assert not rig.show_in_front and second.show_in_front
        check_front(draw(panel), 'UNLOCKED')
        assert toggle() == {'FINISHED'} and rig.show_in_front and second.show_in_front
        active.active = None
        print('PASS scene-wide lock, no selection, unlock and per-rig toggle')
        assert ("set", "data_path", "tool_settings.lock_object_mode") in draw(panel)
        active.active = mesh
        mesh.parent = rig
        rig.show_in_front = mesh.show_in_front = False
        assert toggle() == {"FINISHED"}
        assert rig.show_in_front and not mesh.show_in_front and ctx.object == mesh
        active.active = rig
        for state in (True, False):
            ctx.tool_settings.lock_object_mode = state
            log = draw(panel)
            buttons = [(a[0], k) for n, a, k in log if n == "operator"]
            ops = [op for op, _ in buttons]
            check_front(log, 'UNLOCKED')
            assert ops[:2] == ["wm.context_toggle", "wm.context_toggle"]
            assert "boneforge.taskboard_refresh" in ops
            assert buttons[1][1]["text"] == ("Unlock Object Modes" if state else "Lock Object Modes")
            assert ("set", "data_path", "tool_settings.lock_object_mode") in log
            assert toggle() == {"FINISHED"} and ctx.tool_settings.lock_object_mode == state
        assert not any(n == "operator" and a[0] in {"boneforge.toggle_in_front", "wm.context_toggle"}
                       for n, a, k in draw(setup))
        mesh.parent = None
        mesh.modifiers.new("Rig", "ARMATURE").object = rig
        active.active = mesh
        assert toggle() == {"FINISHED"}
        assert not rig.show_in_front and not mesh.show_in_front
        prefs.lock_in_front = True
        assert rig.show_in_front and second.show_in_front
        prefs.lock_in_front = False
        assert not rig.show_in_front and second.show_in_front and not mesh.show_in_front
        print('PASS single Show in Front toggle, lock icons and bound mesh')
    finally:
        bpy.data.armatures.remove(second.data, do_unlink=True)
        prefs.lock_in_front = old_lock
        ctx.tool_settings.lock_object_mode = locked
        active.active = original
        bpy.data.meshes.remove(mesh.data, do_unlink=True)
        bpy.data.armatures.remove(rig.data, do_unlink=True)


def run():
    boneforge.register()
    try:
        _check_viewport_controls()
        for suffix in ("", "_Prop"):
            panels = [_registered(name + suffix) for name in (
                "BF_PT_sb_joints", "BF_PT_sb_ik_chain", "BF_PT_sb_control_rig",
                "BONEFORGE_PT_bone_merge", "BF_PT_sb_management", "BF_PT_sb_advanced",
            )]
            assert all(p.bl_parent_id == "BF_PT_sb_setup" + suffix for p in panels)
            order = [p.bl_order for p in panels]
            assert order == sorted(set(order)), (suffix, order)
        io = _registered("BF_PT_sb_io")
        assert io.bl_category == "CATS", io.bl_category
        assert "DEFAULT_CLOSED" in getattr(io, "bl_options", set())
        vrchat = _registered("BF_PT_sb_vrchat")
        assert io.bl_order > vrchat.bl_order, (io.bl_order, vrchat.bl_order)

        for name in _IO_CHILDREN:
            child = _registered(name)
            assert child.bl_parent_id == "BF_PT_sb_io", (name, child.bl_parent_id)
            assert child.bl_category == "CATS", (name, child.bl_category)

        bone_tab_io = [
            cls.__name__ for cls in bpy.types.Panel.__subclasses__()
            if getattr(cls, "bl_category", "") == "BoneCraft"
            and getattr(cls, "bl_parent_id", "") in ("", "BF_PT_sb_io")
            and cls.__name__ in ("BF_PT_sb_io",) + _IO_CHILDREN
        ]
        assert bone_tab_io == [], bone_tab_io
    finally:
        boneforge.unregister()
    print("PASS sidebar layout: Rigging order, Overview toggles and CATS Import / Export")


if __name__ == "__main__":
    run()
