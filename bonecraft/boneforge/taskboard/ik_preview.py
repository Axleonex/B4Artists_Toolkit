"""Session-only IK highlight. No scene, bone color or selection edits."""
import bpy
from boneforge.i18n import T

_handle = None
_owner = None
_names = ()
_last = None


def _identity(arm):
    return getattr(arm, "session_uid", arm.as_pointer())


def enabled(ctx):
    return _owner is not None and bool(ctx.active_object) and _identity(ctx.active_object) == _owner


def toggle(layout, ctx, existing=False):
    on = enabled(ctx)
    label = "Highlight Rig" if existing else "Highlight Affected Bones"
    button = layout.operator("boneforge.highlight_ik_chain", text=T(label), depress=on,
                             icon='CHECKBOX_HLT' if on else 'CHECKBOX_DEHLT')
    button.existing = existing


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'PROPERTIES'}:
                area.tag_redraw()


def stop(*_args):
    global _handle, _owner, _names, _last
    _owner, _names, _last = None, (), None
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
        _redraw()
    if stop in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(stop)


def _current(ctx):
    """Follow the next valid chain, keeping the previous one on deselection."""
    global _last, _names
    if ctx.mode != 'POSE' or not enabled(ctx):
        return ()
    active = ctx.active_pose_bone
    if not active or not getattr(active, "select", getattr(active.bone, 'select', False)):
        return _names
    from . import ik_chain as ik
    opts = ctx.window_manager.bc_ik_setup
    uid = active.get(ik.ID)
    # A rig or an automatic parent chain needs only the active bone. Resolve
    # the whole rig and its FK pairs only when the selection or setup changes.
    picked = () if uid or opts.parents else tuple(p.name for p in ctx.selected_pose_bones or ())
    key = (active.name, uid, opts.parents, opts.count, opts.endpoint, picked)
    if key != _last:
        _last = key
        uid = uid or ik._active(ctx)
        chain = ik._parts(ctx.object, uid)[0] if uid else ik._sources(ctx)
        if chain:
            _names = tuple(b.name for b in chain)
    return _names


def _draw():
    import gpu
    from gpu_extras.batch import batch_for_shader

    ctx = bpy.context
    if not ctx.space_data.overlay.show_overlays:
        return
    names = _current(ctx)
    if not names:
        return
    arm = ctx.active_object
    lines = []
    for name in names:
        bone = arm.pose.bones.get(name)
        if not bone:
            return
        lines.extend((arm.matrix_world @ bone.head, arm.matrix_world @ bone.tail))
    shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    batch = batch_for_shader(shader, "LINES", {"pos": lines})
    depth = gpu.state.depth_test_get()
    try:
        gpu.state.depth_test_set('NONE')
        shader.bind()
        shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        for width, color in ((8, (.05, .09, .12, 1)), (5, (1, .65, .045, 1))):
            shader.uniform_float("lineWidth", width * ctx.preferences.system.ui_scale)
            shader.uniform_float("color", color)
            batch.draw(shader)
    finally:
        gpu.state.depth_test_set(depth)


class BF_OT_highlight_ik_chain(bpy.types.Operator):
    bl_idname = "boneforge.highlight_ik_chain"
    bl_label = "Highlight Affected Bones"
    bl_description = "Toggle highlighting. Click again to turn it off. Selection stays unchanged"
    existing: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T(cls.bl_description)

    @classmethod
    def poll(cls, context):
        from . import control_rig as fk
        if enabled(context):
            return True
        if not fk._editable(context) or not context.active_pose_bone:
            cls.poll_message_set(T("Select a parent chain of two or more bones."))
            return False
        return True

    def execute(self, context):
        global _handle, _owner, _names
        from . import ik_chain as ik
        if enabled(context):
            stop()
            return {'FINISHED'}
        uid = ik._active(context)
        if self.existing:
            chain = ik._parts(context.object, uid)[0] if uid else []
        else:
            chain = [] if uid else ik._sources(context)
        if not chain:
            self.report({'WARNING'}, T(ik.NEED))
            return {'CANCELLED'}
        stop()
        _owner = _identity(context.object)
        _names = tuple(b.name for b in chain)
        bpy.app.handlers.load_pre.append(stop)
        if not bpy.app.background:
            _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
            _redraw()
        return {'FINISHED'}
