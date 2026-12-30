"""Exercise a full wizard on a disposable copy of the selected mesh_17 fixture."""
import bpy
from mathutils import Vector


def run():
    import addon_utils
    assert addon_utils.enable('boneforge', default_set=True)
    from boneforge.autorig import wizard as w, tools, session as state
    from boneforge.taskboard import sidebar
    from test_rb_compact_draw_host import Rec, FakePanel
    from test_hand_fit_host import CAPS, DIGITS
    c = bpy.context
    s, mesh = c.scene.boneforge_autorig_session, c.active_object
    mesh.select_set(True)
    ops = bpy.ops.boneforge

    def drag(kind, name, position):
        assert w.locators.select(c, name)
        obj = c.active_object
        assert tuple(obj.lock_location) == w.locators._locks(s)
        obj.location = position
        c.view_layer.update()
        c.view_layer.update()
        assert (obj.location - Vector(w.marker_for_type(s,kind,name).position)).length < 1e-6

    def check(kind, expected):
        assert w._STEP_KIND[s.wizard_step] == kind
        names = w._guide_names(s)
        assert len(names) == expected, names
        assert set(w.locators.objects(s)) == set(names)
        missing = [n for n in names if not w.marker_for_type(s,kind,n).confirmed]
        assert not missing, missing
        log = []
        sidebar.BF_PT_sb_wizard.draw(FakePanel(Rec(log)),c)
        assert 'Draw error -- see console' not in str(log)
        assert all('marker_lock_'+a in str(log) for a in 'xyz') if expected else True
        assert 'boneforge.autorig_wizard_next' in str(log)
        print('PASS', kind, expected, 'points, Next and lock toolbar')

    def move(kind, name):
        m = w.marker_for_type(s,kind,name)
        old = Vector(m.position)
        delta = Vector((.015, .017, .019))
        for i, axis in enumerate('xyz'):
            key = 'marker_lock_'+axis
            setattr(s,key,True)
            assert not getattr(s,'placement_axis_'+axis)
            drag(kind,name,old+delta)
            want = old+delta
            want[i] = old[i]
            assert (Vector(m.position)-want).length < 1e-5,(name,axis,m.position[:],want)
            setattr(s,key,False)
            drag(kind,name,old+delta)
            assert (Vector(m.position)-old-delta).length < 1e-5
            drag(kind,name,old)
        print('PASS lock then unlock X/Y/Z',name)

    assert ops.autorig_wizard_start() == {'FINISHED'}
    check('BODY', 19)
    for name, label in (('ANKLE_RIGHT', 'Right Ankle'), ('TOE_LEFT', 'Left Toe'),
                        ('HEEL_RIGHT', 'Right Heel'), ('ELBOW_LEFT', 'Left Elbow'),
                        ('FINGER_RING_TIP_R', 'Right Ring Tip'), ('FINGER_TIP_L', 'Left Finger Tip'),
                        ('CHIN', 'Chin'), ('HEAD_TOP', 'Head Top')):
        assert w._joint_label(name) == label, name
    move('BODY','PELVIS')
    move('BODY','NECK_BASE')
    s.body_symmetry_enabled = False
    other = state.get_body_marker(s,'WRIST_RIGHT')
    orig = tuple(other.position)
    move('BODY','WRIST_LEFT')
    assert tuple(other.position) == orig
    s.body_symmetry_enabled = True
    s.marker_lock_y = True
    old = Vector(state.get_body_marker(s,'PELVIS').position)
    drag('BODY','PELVIS', old+Vector((.02,.01,0)))
    changed = tuple(state.get_body_marker(s,'PELVIS').position)
    assert changed[1]==old.y and changed[0]!=old.x
    assert ops.autorig_wizard_next()=={'FINISHED'}
    check('FINGER',22)
    assert s.marker_lock_y
    s.marker_lock_y=False
    for side in 'LR':
        for digit, ids in zip(DIGITS, CAPS[side]):
            centre = sum((mesh.matrix_world @ mesh.data.vertices[i].co for i in ids),Vector())/len(ids)
            tip = state.get_finger_marker(s, 'FINGER_'+digit.upper()+'_TIP_'+side)
            assert (Vector(tip.position)-centre).length < .04, (side,digit,tip.position[:],centre)
    move('FINGER','FINGER_RING_TIP_R')
    for count,n in [(0,0),(1,4),(2,8),(3,12),(5,22)]:
        assert ops.autorig_set_finger_count(finger_count=count)=={'FINISHED'}
        check('FINGER',n)
        if count==1:
            move('FINGER','FINGER_TIP_R')
    assert ops.autorig_wizard_back()=={'FINISHED'}
    assert tuple(state.get_body_marker(s,'PELVIS').position)==changed
    assert ops.autorig_wizard_next()=={'FINISHED'}
    assert ops.autorig_wizard_next()=={'FINISHED'}
    check('FACE',len(w.FACE_MARKERS))
    move('FACE','CHIN')
    assert ops.autorig_wizard_next()=={'FINISHED'} and s.wizard_step==w.STEP_REVIEW
    assert not mesh.find_armature()
    assert ops.autorig_wizard_cancel()=={'FINISHED'}
    s.rig_type='FACE_ONLY'
    assert ops.autorig_wizard_start()=={'FINISHED'}
    check('FACE',len(w.FACE_MARKERS))
    assert ops.autorig_wizard_cancel()=={'FINISHED'}
    s.rig_type='BODY_ONLY'
    assert ops.autorig_wizard_start()=={'FINISHED'}
    check('BODY',19)
    assert ops.autorig_wizard_back()=={'FINISHED'}
    assert ops.autorig_wizard_back()=={'FINISHED'}
    other_mesh = mesh.copy()
    c.scene.collection.objects.link(other_mesh)
    other_mesh.location.x += 5
    c.view_layer.update()
    assert ops.autorig_select_mesh(mesh_name=other_mesh.name)=={'FINISHED'}
    assert ops.autorig_wizard_next()=={'FINISHED'} and ops.autorig_wizard_next()=={'FINISHED'}
    assert abs(state.get_body_marker(s,'PELVIS').position[0]-old.x-5)<.001
    assert ops.autorig_wizard_cancel()=={'FINISHED'}
    print('PASS navigation, preserved edits, selected target change and cancel')
    bpy.data.objects.remove(other_mesh, do_unlink=True)
    c.view_layer.objects.active=mesh
    mesh.select_set(True)
    s.rig_type='BODY_AND_FACE'
    assert ops.autorig_wizard_start()=={'FINISHED'}
    for step in (w.STEP_FINGER_MARKERS,w.STEP_FACE_MARKERS,w.STEP_REVIEW):
        assert ops.autorig_wizard_next()=={'FINISHED'} and s.wizard_step==step
    assert ops.autorig_generate()=={'FINISHED'}
    assert s.wizard_step==w.STEP_DONE and mesh.find_armature()
    print('PASS generated and bound full wizard rig on mesh_17')
