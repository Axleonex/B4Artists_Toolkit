"""Setup and posing views for the IK/FK Rigging panel and its Properties copy."""

from boneforge.core.helpers import draw_helper, draw_wrapped
from boneforge.i18n import T
from . import ik_chain as ik, ik_picker as picker, ik_preview


def _fold(layout, key, title, closed=True):
    head, body = layout.panel("bc_ik_" + key, default_closed=closed)
    head.label(text=T(title))
    return body


def _setup(layout, ctx):
    opts = ctx.window_manager.bc_ik_setup
    path = ik._path(ctx)
    chain = ik._effective(path, opts)
    selected = ctx.active_pose_bone
    if opts.parents and selected and ik._selection(ctx):
        draw_wrapped(layout, ctx, T("Last Bone") + " · " + (path[-1] if path else selected).name)
    elif path:
        draw_wrapped(layout, ctx, path[0].name + " → " + path[-1].name)
    layout.prop(opts, "parents", text=T("From Active Bone"))
    if opts.parents:
        layout.prop(opts, "count", text=T("Number of Bones"))
        draw_helper(layout, ctx, T("Count the last bone first, then its parents."))
    else:
        draw_helper(layout, ctx, T("Select consecutive bones or use From Active Bone."))
    if chain:
        head, body = layout.panel("bc_ik_affected", default_closed=True)
        head.label(text=T("Affected Bones") + f" ({len(chain)})")
        if body:
            for bone in chain:
                draw_wrapped(body, ctx, bone.name, icon='BONE_DATA')
    if chain or ik_preview.enabled(ctx):
        ik_preview.toggle(layout, ctx)
    layout.prop(opts, "endpoint", text=T("Target Position"))
    if opts.endpoint == 'POINT':
        layout.prop(opts, "position")
    elif opts.endpoint == 'HEAD' and chain:
        draw_helper(layout, ctx, T("Head excludes the last bone. Select at least three."))
    elif opts.endpoint == 'TAIL' and chain:
        draw_helper(layout, ctx, T("Target at tip") + " · " + chain[-1].name)
    layout.prop(opts, "pole", text=T("Elbow Guide (Pole)"))
    pole = ik._uses_pole(chain, opts.pole)
    if chain and opts.pole == "AUTO":
        draw_wrapped(layout, ctx, T("Auto · Elbow guide" if pole else "Auto · No elbow guide"))
    if pole:
        draw_helper(layout, ctx, T("Move the guide to steer the bend."))
    layout.prop(opts, "limits", text=T("Respect Joint Limits"))
    layout.prop(opts, "stretch", text=T("Allow Stretching"))
    if pole or opts.stretch:
        advanced = _fold(layout, "options", "Advanced Settings")
        if advanced:
            if pole:
                _pole_options(advanced, opts)
            if opts.stretch:
                for key in ("amount", "maximum", "volume"):
                    advanced.prop(opts, key)
    handles = _fold(layout, "create_handles", "Customize Handles")
    if handles:
        ik._handle_options(handles, opts, "target", "Target Shape")
        handles.prop(opts, "target")
        if pole:
            ik._handle_options(handles, opts, "pole", "Pole Shape")
            handles.prop(opts, "elbow")
    ik._switch_panel(layout, opts)
    why = ik._problem(ctx, chain)
    if why:
        if not chain and opts.endpoint == "HEAD" and path:
            why = "Head excludes the last bone. Select at least three."
        elif not chain and opts.parents and not path and ik._selection(ctx):
            why = "Too few parents. Reduce Number of Bones."
        draw_wrapped(layout, ctx, T(why), icon='INFO')
    layout.operator(ik.BF_OT_create_ik_chain.bl_idname, text=T("Create IK/FK Rig"))


def _pole_options(layout, opts):
    layout.prop(opts, "distance", text=T("Pole Distance"))
    layout.prop(opts, "direction")


def _edit_controls(layout, ctx, chain, parts, solo):
    slider = parts.get("Slider")
    style = slider.bc_switch_style if slider and slider.get("_bc_style_saved") else None
    target = parts["Target"]
    body = _fold(layout, "target", "Edit IK Target")
    if body:
        draw_wrapped(body, ctx, target.name)
        ik._action(body, "Target")
        body.prop(target, "location")
        if slider and ik._mix(slider) == 0:
            ik._action(body, "Match")
        if style:
            ik._handle_options(body, style, "target", "Target Shape")
            body.prop(style, "target")
    pole = parts.get("Pole")
    guide = _fold(layout, "pole", "Edit Elbow Guide") if pole else None
    if guide:
        ik._action(guide, "Pole")
        guide.prop(pole, "location")
        draft = target.bc_switch_style
        if target.get("_bc_pole_settings"):
            _pole_options(guide, draft)
            ik._action(guide, "Recalc")
        else:
            ik._action(guide, "LoadPole")
        row = guide.row(align=True)
        for key in ("Minus", "Plus", "Flip"):
            ik._action(row, key)
        ik._action(guide, "Reset")
        last = parts.get(f"M{len(chain)-1}")
        if last and last.constraints and last.constraints[0].type == 'IK':
            guide.prop(last.constraints[0], "pole_angle")
        if style:
            ik._handle_options(guide, style, "pole", "Pole Shape")
            guide.prop(style, "elbow")
    if not solo:
        switch_open = ik._switch_panel(layout, slider.bc_switch_style, parts)
        if style and (body or guide or switch_open):
            layout.prop(style, "live_appearance", text=T("Live Appearance"))
            if not style.live_appearance:
                ik._action(layout, "Style", "Apply Appearance")
            elif style.live_error:
                draw_wrapped(layout, ctx, style.live_error, icon='ERROR')
    behavior = _fold(layout, "adjust", "Edit Joint Behavior")
    if behavior:
        draw_helper(behavior, ctx, T("Refresh after changing joint locks or limits."))
        ik._action(behavior, "Refresh")


def _buttons(layout, ctx):
    if ctx.region and ctx.region.width < 240 * ctx.preferences.system.ui_scale:
        return layout.column(align=True)
    return layout.row(align=True)


def _pose(layout, ctx, mix):
    body = _fold(layout, "pose", "Pose Controls", closed=False)
    if not body:
        return
    if mix is None:
        draw_helper(body, ctx, T("IK only. Select the target and press G to move it."))
        ik._action(body, "Target")
        return
    buttons = _buttons(body, ctx)
    for key, label in (("FK", "FK · Rotate"), ("IK", "IK · Reach")):
        buttons.operator(ik.BF_OT_ik_chain_action.bl_idname, text=T(label),
                         depress=mix == int(key == "IK")).action = key
    body.progress(factor=mix, text=f"IK {mix:.0%}")
    if mix == 0:
        draw_helper(body, ctx, T("Select one FK control or bone. Press R to rotate."))
        ik._action(body, "MatchIK")
    elif mix == 1:
        draw_helper(body, ctx, T("Select the target. Press G to move the tip."))
        ik._action(body, "Snap", "Keep Pose → FK")
    else:
        draw_helper(body, ctx, T("Blending. Move the switch to an end to match poses."))


def _editor(layout, ctx, uid):
    chain, parts = ik._parts(ctx.object, uid) if uid else ([], {})
    target = parts.get("Target")
    name = target.get(picker.NAME) if target else None
    layout.label(text=T("Active IK/FK Rig"))
    title = name or (picker.span(chain) if chain else T("Choose Rig"))
    # Keep long bone names readable below the menu on narrow shelves.
    long = len(title) > 25
    layout.menu("BF_MT_ik_rigs", text=T("Choose Rig") if long else title, translate=False)
    if long:
        draw_wrapped(layout, ctx, title)
    if not uid:
        if ik_preview.enabled(ctx):
            ik_preview.toggle(layout, ctx, existing=True)
        if not any(p.get(ik.ROLE) == "Target" for p in ctx.object.pose.bones):
            draw_wrapped(layout, ctx, T("No rigs on this armature."), icon='INFO')
        return
    solo = target and target.get(ik.SOLO)
    slider = parts.get("Slider")
    if not chain or not target or (not solo and (
            not slider or not slider.get(ik.WIDTH) or "Guide" not in parts)):
        if ik_preview.enabled(ctx):
            ik_preview.toggle(layout, ctx, existing=True)
        draw_wrapped(layout, ctx, T(ik.BUSY))
        return
    if name:
        draw_wrapped(layout, ctx, picker.span(chain))
    row = _buttons(layout, ctx)
    row.operator("boneforge.pick_ik_rig", text=T("Select Rig")).select_all = True
    ik_preview.toggle(row, ctx, existing=True)
    layout.operator("boneforge.rename_ik_rig", text=T("Rename Rig"))
    mix = None if solo else ik._mix(slider)
    _pose(layout, ctx, mix)
    body = _fold(layout, "find", "Find Controls")
    if body:
        draw_helper(body, ctx, T("Selection alone keeps the current mode."))
        for key in ("Slider", "Target", "Pole", "Source"):
            if key in parts or (key == "Source" and not solo):
                ik._action(body, key)
        if not ctx.object.show_in_front:
            body.prop(ctx.object, "show_in_front", text=T("In Front"))
        if not ctx.object.data.show_bone_custom_shapes:
            body.prop(ctx.object.data, "show_bone_custom_shapes")
    _edit_controls(layout, ctx, chain, parts, solo)
    layout.operator("boneforge.bake_handles", text=T("Bake Rig")).chain_uid = uid
    body = _fold(layout, "remove", "Remove Rig")
    if body:
        draw_wrapped(body, ctx, T("Removes IK controls and links. Original bones and FK handles stay."
                                if solo else "Removes the switch, IK controls and links. Original bones and FK handles stay."), icon='INFO')
        if mix:
            draw_wrapped(body, ctx, T("Returns to the stored FK pose."))
            if mix == 1:
                ik._action(body, "Snap", "Keep Pose → FK")
        ik._action(body, "Remove", "Remove IK Handle" if solo else "Remove IK/FK")


def draw(layout, ctx):
    uid = ik._active(ctx)
    editing = picker.editing(ctx, uid)
    row = _buttons(layout, ctx)
    for edit, label in ((False, "Create New"), (True, "Edit Existing")):
        row.operator("boneforge.ik_tab", text=T(label), depress=editing == edit).edit = edit
    if not ik.fk._editable(ctx):
        draw_wrapped(layout, ctx, T("Use one editable, single-user armature in Pose Mode."))
    elif editing:
        _editor(layout, ctx, uid)
    elif uid:
        if ik_preview.enabled(ctx):
            ik_preview.toggle(layout, ctx)
        draw_wrapped(layout, ctx, T(ik.OVERLAP), icon='INFO')
    else:
        _setup(layout, ctx)
