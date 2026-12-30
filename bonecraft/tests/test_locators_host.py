"""Exercise native marker ownership and file round trips in a disposable host."""
from pathlib import Path
import tempfile

import bpy
from mathutils import Vector


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import wizard as w, locators as loc
    c = bpy.context
    s, mesh = c.scene.boneforge_autorig_session, c.active_object
    mesh_name = mesh.name
    mesh.select_set(True)
    ops = bpy.ops.boneforge
    original = bpy.data.collections.new("BoneCraft · Wizard Points")
    c.scene.collection.children.link(original)
    unrelated = bpy.data.objects.new("BC · Pelvis", None)
    original.objects.link(unrelated)
    foreign = unrelated.name
    s.rig_type = 'BODY_AND_FACE'
    assert ops.autorig_wizard_start() == {'FINISHED'}
    assert mesh.hide_select and len(loc.objects(s)) == 19
    assert ops.autorig_select_point(marker_name='PELVIS') == {'FINISHED'}
    assert loc.active_name(c) == 'PELVIS' and c.active_object != unrelated
    assert ops.autorig_reset_marker(marker_type='BODY', marker_name='PELVIS') == {'FINISHED'}
    assert 'PELVIS' not in loc.objects(s)
    m = w.marker_for_type(s, 'BODY', 'WRIST_LEFT')
    assert ops.autorig_select_point(marker_name='WRIST_LEFT') == {'FINISHED'}
    c.active_object.location.z += .125
    c.view_layer.update()
    c.view_layer.update()
    expect = Vector(m.position)
    assert (expect-c.active_object.location).length < 1.e-6
    loc._save()
    assert not loc.objects(s) and not mesh.hide_select and c.active_object == mesh
    loc._resume()
    assert len(loc.objects(s)) == 18 and loc.active_name(c) == 'WRIST_LEFT'
    print('PASS reset, named selection, failed-save recovery')
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / 'session.blend')
        assert bpy.ops.wm.save_as_mainfile(filepath=path, copy=True) == {'FINISHED'}
        assert len(loc.objects(s)) == 18 and loc.active_name(c) == 'WRIST_LEFT'
        with bpy.data.libraries.load(path) as (lib, unused):
            assert len(lib.objects) == 2, lib.objects
            assert len([k for k in lib.collections if 'Wizard Points' in k]) == 1
        assert bpy.ops.wm.open_mainfile(filepath=path) == {'FINISHED'}
        s = c.scene.boneforge_autorig_session
        assert s.is_active
        loc._restore()  # background mode runs no interactive timers
        assert len(loc.objects(s)) == 18
        assert (loc.objects(s)['WRIST_LEFT'].location-expect).length < 1.e-6
        mesh = c.scene.objects[mesh_name]
        assert mesh.hide_select
        assert ops.autorig_wizard_cancel() == {'FINISHED'}
        assert len(c.scene.objects) == 2 and foreign in c.scene.objects
        assert not mesh.hide_select and c.active_object == mesh
        print('PASS saved file excludes helpers, reopening preserves edits, scoped cleanup')
        assert ops.autorig_wizard_start() == {'FINISHED'}
        loc.unregister()
        assert not mesh.hide_select and len(c.scene.objects) == 2
        loc.register()
        loc._restore()
        assert len(loc.objects(s)) == 19
        assert ops.autorig_wizard_cancel() == {'FINISHED'}
        print('PASS teardown and restart')
