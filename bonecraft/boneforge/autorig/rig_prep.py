"""One-time rig preparation procedures for Retarget and the Object menu."""
import math

import bpy
from bpy.props import BoolProperty, CollectionProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from boneforge.core.helpers import draw_wrapped, draw_wrapped_operator
from boneforge.i18n import T
from . import deform_copy as dc
from . import prep_map


class BF_PG_PrepRow(bpy.types.PropertyGroup):
    target: StringProperty()
    source: StringProperty(name="Source bone", description="Bone to read from the motion rig")
    original: StringProperty()
    candidates: IntProperty()
    skip: BoolProperty(name="Skip", description="Follow the parent without copying this bone's motion")


class BF_PG_PrepPair(bpy.types.PropertyGroup):
    source: PointerProperty(type=bpy.types.Object)
    target: PointerProperty(type=bpy.types.Object)
    rows: CollectionProperty(type=BF_PG_PrepRow)
    index: IntProperty()
    offset: FloatProperty(name="Facing correction", subtype='ANGLE', min=-math.pi, max=math.pi,
                          description="Adjust the automatic facing angle around the vertical axis")


class BF_PG_Prep(bpy.types.PropertyGroup):
    source: PointerProperty(name="Motion rig", type=bpy.types.Object,
                            description="Armature supplying motion for the selected character",
                            poll=lambda self, ob: ob.type == 'ARMATURE')
    pairs: CollectionProperty(type=BF_PG_PrepPair)
    result: PointerProperty(type=bpy.types.Object)
    character: PointerProperty(type=bpy.types.Object)


def _pair(context):
    state = context.scene.bonecraft_prep
    return next((p for p in state.pairs if p.source == state.source and
                 p.target == context.active_object), None) if state.source else None


def _mapping(pair):
    return {r.target: r.source for r in pair.rows if not r.skip and r.source}


def _issues(pair):
    return prep_map.problems(pair.rows, set(pair.source.data.bones.keys()))


def _summary(pair, issues):
    if issues:
        return T("Review {n} of {total} bones").format(n=len(issues), total=len(pair.rows))
    return T("{n} mapped, {skip} skipped").format(
        n=len(_mapping(pair)), skip=sum(row.skip for row in pair.rows))


def _current(pair, target):
    return pair and {r.target for r in pair.rows} == set(dc.deform_names(target))


def _reason(context, stage):
    target = context.active_object
    if not target or target.type != 'ARMATURE' or context.mode != 'OBJECT':
        return "Select a character rig in Object Mode."
    if stage == 'SELECT':
        state = context.scene.bonecraft_prep
        if (target != state.character or not state.result or
                state.result.name not in context.view_layer.objects):
            return "Create a deform copy first."
        return
    if dc.is_metarig(target):
        return "Select the generated Rigify rig."
    if not dc.deform_names(target):
        return "Enable Deform on the skin bones."
    if stage == 'COPY':
        return
    src = context.scene.bonecraft_prep.source
    if not src or src == target or src.name not in context.view_layer.objects:
        return "Choose a different motion rig in this view layer."
    if dc.is_metarig(src):
        return "Select the generated Rigify rig."
    if stage == 'MATCH':
        return
    pair = _pair(context)
    if not _current(pair, target):
        return "Match bones first."
    if stage == 'SKIP':
        if not any(not r.source and not r.skip and r.candidates == 0 for r in pair.rows):
            return "No missing bones."
        return
    if _issues(pair) or not _mapping(pair):
        return "Resolve or skip unmatched bones and keep at least one match."


class _Procedure:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        reason = _reason(context, cls.stage)
        if reason:
            cls.poll_message_set(T(reason))
        return not reason

    @classmethod
    def description(cls, context, properties):
        return T(cls.bl_description)


class BF_OT_PrepMatch(_Procedure, bpy.types.Operator):
    bl_idname = "boneforge.prep_match"
    bl_label = "Match Bones"
    bl_description = "Match deform bones and keep your corrections for this rig pair"
    stage = 'MATCH'

    def execute(self, context):
        state = context.scene.bonecraft_prep
        source, target = state.source, context.active_object
        names = dc.deform_names(source) or source.data.bones.keys()
        targets = dc.deform_names(target)
        choices = prep_map.suggest(names, targets)
        pair = _pair(context) or state.pairs.add()
        pair.source, pair.target = source, target
        edits = {r.target: (r.source, r.skip) for r in pair.rows
                 if r.skip or r.source != r.original}
        pair.rows.clear()
        for name, (suggestion, count) in choices.items():
            row = pair.rows.add()
            row.target, row.original, row.candidates = name, suggestion, count
            row.source, row.skip = edits.get(name, (suggestion, False))
        issues = _issues(pair)
        pair.index = next((i for i, r in enumerate(pair.rows) if r.target in issues), 0)
        self.report({'INFO'}, _summary(pair, issues))
        return {'FINISHED'}


class BF_OT_PrepSkip(_Procedure, bpy.types.Operator):
    bl_idname = "boneforge.prep_skip_missing"
    bl_label = "Skip Missing"
    bl_description = "Skip bones without candidates and keep ambiguous matches open for review"
    stage = 'SKIP'

    def execute(self, context):
        pair = _pair(context)
        for row in pair.rows:
            if not row.source and not row.candidates:
                row.skip = True
        issues = _issues(pair)
        pair.index = next((i for i, r in enumerate(pair.rows) if r.target in issues), 0)
        return {'FINISHED'}


def _create(op, context, **options):
    try:
        obj = dc.build(context, context.active_object, **options)
    except (RuntimeError, ValueError, KeyError) as exc:
        op.report({'ERROR'}, str(exc))
        return {'CANCELLED'}
    if not options.get("preview"):
        state = context.scene.bonecraft_prep
        state.result, state.character = obj, context.active_object
    op.report({'INFO'}, T("Created {name}").format(name=obj.name))
    return {'FINISHED'}


class BF_OT_PrepSelect(_Procedure, bpy.types.Operator):
    bl_idname = "boneforge.prep_select"
    bl_label = "Select Copy"
    bl_description = "Select the latest deform skeleton and its meshes together for export"
    stage = 'SELECT'

    def execute(self, context):
        obj = context.scene.bonecraft_prep.result
        for item in context.selected_objects:
            item.select_set(False)
        for item in (obj, *obj.children):
            if item.name in context.view_layer.objects and (item == obj or item.type == 'MESH'):
                item.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class BF_OT_PrepCopy(_Procedure, bpy.types.Operator):
    bl_idname = "boneforge.prep_copy"
    bl_label = "Create Deform Copy"
    bl_description = "Copy the active rig and its skinned meshes without controls. Bake its own motion in Adjust Last Operation"
    stage = 'COPY'
    bake: BoolProperty(name="Bake motion", description="Sample this character's active action or the scene range")
    skins: BoolProperty(name="Copy meshes", default=True, description="Duplicate bound meshes and their weights")

    def draw(self, context):
        self.layout.prop(self, "bake", text=T("Bake motion"))
        self.layout.prop(self, "skins", text=T("Copy meshes"))

    def execute(self, context):
        return _create(self, context, bake=self.bake, skins=self.skins)


class BF_OT_PrepPreview(_Procedure, bpy.types.Operator):
    bl_idname = "boneforge.prep_preview"
    bl_label = "Preview Pose"
    bl_description = "Create a stick skeleton at this frame with rest angles corrected. Undo to remove it"
    stage = 'PREVIEW'

    def execute(self, context):
        pair = _pair(context)
        return _create(self, context, source=pair.source, mapping=_mapping(pair),
                       offset=pair.offset, preview=True)


class BF_OT_PrepBake(_Procedure, bpy.types.Operator):
    bl_idname = "boneforge.prep_bake"
    bl_label = "Bake Mapped Motion"
    bl_description = "Transfer motion onto a new deform copy over the motion rig's action or the scene range"
    stage = 'BAKE'
    skins: BoolProperty(name="Copy meshes", default=True, description="Duplicate bound meshes and their weights")

    def draw(self, context):
        self.layout.prop(self, "skins", text=T("Copy meshes"))

    def execute(self, context):
        pair = _pair(context)
        return _create(self, context, source=pair.source, mapping=_mapping(pair),
                       offset=pair.offset, bake=True, skins=self.skins)


class BF_UL_PrepBones(bpy.types.UIList):
    # Pass status to the visible rows once per redraw. Prioritize problems on long rigs.
    _labels = ("", "Missing", "Ambiguous", "Duplicate")

    def filter_items(self, context, data, propname):
        issues = _issues(data)
        flags = [self.bitflag_filter_item | self._labels.index(issues.get(r.target, ""))
                 for r in data.rows]
        order = sorted(range(len(flags)), key=lambda i: not (flags[i] & 3))
        positions = [0] * len(flags)
        for pos, index in enumerate(order):
            positions[index] = pos
        return flags, positions

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname,
                  index, flt_flag):
        issue = self._labels[flt_flag & 3]
        row = layout.row(align=True)
        row.label(text=item.target, translate=False,
                  icon='ERROR' if issue else ('X' if item.skip else 'CHECKMARK'))
        if issue:
            row.label(text=T(issue))


def _button(layout, context, operator):
    draw_wrapped_operator(layout, context, operator.bl_idname, T(operator.bl_label))


class BF_PT_RigPrep(bpy.types.Panel):
    bl_label = " "
    bl_idname = "BF_PT_rig_preparation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = "BF_PT_sb_retarget"
    bl_category = "BoneCraft"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text=T("Rig Preparation"))

    def draw(self, context):
        draw_prep(self.layout, context)


def draw_prep(body, context):
    state = context.scene.bonecraft_prep
    target = context.active_object
    if not target or target.type != 'ARMATURE':
        from boneforge.core import needs
        needs.draw(body, context, "Select an armature to use this.", ('ARMATURE',))
        return
    reason = _reason(context, 'COPY')
    if reason:
        draw_wrapped(body, context, T(reason))
        return
    kind = prep_map.family(target.data.bones.keys())
    draw_wrapped(body, context, T("Character") + "  " + target.name + (" · " + kind if kind else ""))
    _button(body, context, BF_OT_PrepCopy)
    if not _reason(context, 'SELECT'):
        draw_wrapped(body, context, state.result.name, icon='ARMATURE_DATA')
        _button(body, context, BF_OT_PrepSelect)
    body.separator()
    body.label(text=T("Motion rig"))
    body.prop(state, "source", text="")
    reason = _reason(context, 'MATCH')
    if reason:
        draw_wrapped(body, context, T(reason))
        return
    source_kind = prep_map.family(state.source.data.bones.keys())
    if source_kind:
        body.label(text=source_kind, translate=False)
    _button(body, context, BF_OT_PrepMatch)
    pair = _pair(context)
    if not _current(pair, target):
        return
    issues = _issues(pair)
    draw_wrapped(body, context, _summary(pair, issues))
    body.template_list("BF_UL_PrepBones", "", pair, "rows", pair, "index", rows=4)
    row = pair.rows[max(0, min(pair.index, len(pair.rows) - 1))]
    draw_wrapped(body, context, row.target, icon='BONE_DATA')
    if row.target in issues:
        draw_wrapped(body, context, T(issues[row.target]), icon='ERROR')
    body.prop(row, "skip", text=T("Skip"))
    if not row.skip:
        body.label(text=T("Source bone"))
        body.prop_search(row, "source", pair.source.data, "bones", text="")
    if not _reason(context, 'SKIP'):
        _button(body, context, BF_OT_PrepSkip)
    reason = _reason(context, 'PREVIEW')
    if reason:
        draw_wrapped(body, context, T(reason))
        return
    _, _, yaw, angle = dc.calibration(pair.source, target, _mapping(pair), pair.offset)
    draw_wrapped(body, context, T("Facing") + "  " + (
        f"{math.degrees(yaw + pair.offset):.1f}°" if yaw is not None else T("Manual")))
    if angle is not None:
        draw_wrapped(body, context, T("Arm correction") + f"  {math.degrees(angle):.1f}°")
    _button(body, context, BF_OT_PrepPreview)
    _button(body, context, BF_OT_PrepBake)
    head, options = body.panel("bonecraft_prep_options", default_closed=True)
    head.label(text=T("Options"))
    if options:
        draw_wrapped(options, context, T("Facing correction"))
        options.prop(pair, "offset", text="")


_OPERATORS = (BF_OT_PrepCopy, BF_OT_PrepMatch, BF_OT_PrepSkip, BF_OT_PrepPreview, BF_OT_PrepBake, BF_OT_PrepSelect)


class BF_MT_RigPrep(bpy.types.Menu):
    bl_label = "Rig Preparation"
    bl_idname = "BF_MT_rig_prep"

    def draw(self, context):
        for op in _OPERATORS:
            self.layout.operator(op.bl_idname, text=T(op.bl_label))


def _menu(self, context):
    self.layout.menu(BF_MT_RigPrep.bl_idname, text=T("Rig Preparation"))


_CLASSES = (BF_PG_PrepRow, BF_PG_PrepPair, BF_PG_Prep, BF_UL_PrepBones, *_OPERATORS, BF_MT_RigPrep, BF_PT_RigPrep)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bonecraft_prep = PointerProperty(type=BF_PG_Prep)
    bpy.types.VIEW3D_MT_object.append(_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_menu)
    del bpy.types.Scene.bonecraft_prep
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
