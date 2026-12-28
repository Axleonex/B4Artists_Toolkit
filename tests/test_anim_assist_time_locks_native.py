"""Run with Bforartists --background --factory-startup --disable-autoexec
--python-exit-code 1 --python tests/test_anim_assist_time_locks_native.py.
"""
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import anim_assist
from anim_assist.core.fcurve_compat import get_fcurves

anim_assist.register()

def fixture():
    obj = bpy.data.objects.new("time-lock-fixture", None)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    for idx, group in enumerate(("editable", "locked_curve", "locked_group")):
        for frame in (1, 7, 12, 20):
            obj.location[idx] = frame + idx
            obj.keyframe_insert(data_path="location", index=idx, frame=frame, group=group)
    curves = sorted(get_fcurves(obj.animation_data.action, anim_data=obj.animation_data),
                    key=lambda fc: fc.array_index)
    curves[1].lock = True
    curves[2].group.lock = True
    assert curves[1].lock and curves[2].group.lock
    bpy.context.scene.frame_set(5)
    for curve in curves:
        for kp in curve.keyframe_points:
            kp.handle_left_type = kp.handle_right_type = "FREE"
            kp.handle_left.x = kp.co.x - .25
            kp.handle_right.x = kp.co.x + .25
        curve.update()
    return curves

def snapshot(fc):
    return [(tuple(kp.co), tuple(kp.handle_left), tuple(kp.handle_right))
            for kp in fc.keyframe_points]

for name, kwargs, expected in (
    ("p6_insert_time", {"insert_frames": 4}, [1, 11, 16, 24]),
    ("p6_remove_time", {"remove_frames": 4}, [1, 8, 16]),
):
    curves = fixture()
    before = [snapshot(fc) for fc in curves]
    op = getattr(bpy.ops.animassist, name)
    assert op(**kwargs) == {"FINISHED"}
    assert [kp.co.x for kp in curves[0].keyframe_points] == expected
    for kp in curves[0].keyframe_points:
        assert abs(kp.handle_left.x - kp.co.x + .25) < 1e-5
        assert abs(kp.handle_right.x - kp.co.x - .25) < 1e-5
    assert snapshot(curves[1]) == before[1], (name, "locked curve changed")
    assert snapshot(curves[2]) == before[2], (name, "locked group changed")
    curves[0].lock = True
    before_locked = [snapshot(fc) for fc in curves]
    assert op(**kwargs) == {"CANCELLED"}, (name, "all locked must cancel")
    assert [snapshot(fc) for fc in curves] == before_locked
    print(name, "PASS: handles, curve/group locks, cancellation", flush=True)
print("TIME_LOCKS_PASS", flush=True)
