"""Measure finger placement against independently identified fingertip caps on mesh_17."""
import bpy
from mathutils import Vector

# Vertex IDs belong only to the mesh_17 regression fixture. The detector never reads them.
CAPS = {
    'L': [(1855,1854,1970,1973,1971,1972,1853), (1666,1667,1668,1669,1997,1998),
          (1676,1677,1678,1679,1991,1994), (1672,1673,1674,1675,1985,1988),
          (1684,1685,1686,1687,1980,1982)],
    'R': [(1012,1013,1128,1131,1129,1130,1011), (824,825,826,827,1154,1156),
          (834,835,836,837,1148,1150), (830,831,832,833,1142,1144),
          (845,843,1137,1139,844,842)]}
DIGITS = ('thumb','index','middle','ring','pinky')


def run():
    import addon_utils
    assert addon_utils.enable('boneforge',default_set=True)
    from boneforge.autorig import custom_rig as cr, simple_rig as sr, wizard
    c = bpy.context
    s, mesh = c.scene, c.active_object
    assert mesh.name == 'mesh_17' and len(mesh.data.vertices)==3713
    s.bc_quick_fingers = 'FULL'
    s.bc_quick_mode = 'FK_ONLY'
    draft = s.bc_simple_fit
    sr._detect(c,mesh,draft)
    guesses = {}
    for side, full in [('L','LEFT'), ('R','RIGHT')]:
        guesses.update(wizard._guess_finger_markers_from_mesh(
            mesh,cr._pos(draft,'WRIST_'+full),side=='L',cr._pos(draft,'ELBOW_'+full)))
    sr.session.reset_session(draft)
    assert bpy.ops.boneforge.custom_rig(variant='HANDS')=={'FINISHED'}
    assert c.mode=='POSE' and not draft.is_active
    rig = mesh.find_armature()

    def tips(side):
        c.view_layer.update()
        obj = mesh.evaluated_get(c.evaluated_depsgraph_get())
        return [sum((obj.matrix_world @ obj.data.vertices[i].co for i in cap),Vector())/len(cap)
                for cap in CAPS[side]]

    errors, wizard_errors, leakage, moves = [], [], [], []
    for side in 'LR':
        for i, digit in enumerate(DIGITS):
            name = 'thumb' if i==0 else 'f_'+digit
            last = name+('.02.' if i==0 else '.03.')+side
            tip = rig.matrix_world @ rig.data.bones[last].tail_local
            before = tips(side)
            errors.append((tip-before[i]).length)
            wizard_errors.append((guesses['FINGER_'+digit.upper()+'_TIP_'+side]-before[i]).length)
            control = rig.pose.bones[name+'.01.'+side]
            control.rotation_mode = 'XYZ'
            control.rotation_euler.x = .5
            delta = [(x-y).length for x,y in zip(before,tips(side))]
            control.rotation_euler.x = 0
            leak = max(d for j,d in enumerate(delta) if j!=i) / max(1e-8,delta[i])
            moves.append(delta[i])
            leakage.append(leak)
            print('DIGIT', digit, side, 'tip error', round(errors[-1],5),
                  'wizard',round(wizard_errors[-1],5),'movement', [round(d,4) for d in delta])
    print('METRICS mean',sum(errors)/10,'worst',max(errors),'wizard mean',sum(wizard_errors)/10,
          'worst neighboring motion ratio',max(leakage))

    assert max(errors+wizard_errors) < mesh.dimensions.z*.003
    assert min(moves) > mesh.dimensions.z*.015 and max(leakage)<.05
    print('PASS motion reaches each of ten fingertips independently')

    # Check the same mesh as a plain surface with no weights and rotated axes.
    from boneforge.autorig import hand_fit
    from mathutils import Matrix
    rot = Matrix.Rotation(.78,3,'Y') @ Matrix.Rotation(.44,3,'X')
    pts = [tuple(rot @ (mesh.matrix_world @ v.co)) for v in mesh.data.vertices]
    for side, full in [('L','LEFT'), ('R','RIGHT')]:
        wrist = rig.matrix_world @ rig.data.bones['hand.'+side].head_local
        elbow = rig.matrix_world @ rig.data.bones['forearm.'+side].head_local
        found = hand_fit.trace(pts, mesh.data.edges, rot @ wrist, rot @ elbow, side)
        assert found
        for digit in DIGITS:
            k = 'FINGER_'+digit.upper()+'_TIP_'+side
            assert (Vector(found[k])-rot @ guesses[k]).length < .005*mesh.dimensions.z, k
        assert not hand_fit.trace(pts, [], rot @ wrist, rot @ elbow, side)
    print('PASS rotated hands, no weight hints, disconnected fallback')
