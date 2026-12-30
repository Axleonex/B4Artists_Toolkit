"""Attach an existing fitted skeleton without creating another armature."""
from math import isfinite
from types import SimpleNamespace

import bpy

from boneforge.core.helpers import draw_wrapped
from boneforge.i18n import T


def mesh_poll(self, obj):
    return obj.type == 'MESH'


def _pair(context):
    rig = context.active_object
    if not rig or rig.type != 'ARMATURE':
        return None, None
    mesh = rig.bc_skin_mesh
    if not mesh:
        selected = [ob for ob in context.selected_objects if ob.type == 'MESH']
        if len(selected) == 1:
            mesh = selected[0]
    return rig, mesh


def _problem(context, rig, mesh):
    from .simple_rig import _problem as mesh_problem
    from .builder_access import start_reason
    reason = start_reason(context)
    if reason:
        return reason
    if not rig:
        return "Select a fitted skeleton."
    if not mesh or context.view_layer.objects.get(mesh.name) != mesh:
        return "Choose a mesh in this view layer."
    reason = mesh_problem(mesh)
    if reason:
        return reason
    deform = {b.name for b in rig.data.bones if b.use_deform}
    if not deform:
        return "This skeleton has no deform bones."
    if deform.intersection(mesh.vertex_groups.keys()):
        return "Matching weights already exist."
    return ""


def add_groups(mesh, rows, added):
    groups = {}
    for index, row in enumerate(rows):
        for name, weight in row.items():
            if name not in groups:
                group = mesh.vertex_groups.new(name=name)
                added.append(group)
                groups[name] = group
            groups[name].add([index], weight, 'REPLACE')


def bind(context, rig, mesh):
    from .simple_rig import _skin_rows
    selected = list(context.selected_objects)
    active = context.view_layer.objects.active
    original_group = mesh.vertex_groups.active_index
    added = []
    modifier = None
    try:
        # Use the actual fitted rest bones, never the preset Mixamo name map.
        rows = _skin_rows(context, mesh, rig, SimpleNamespace(rig_type='BODY_ONLY'), reuse=False)
        if (len(rows) != len(mesh.data.vertices) or
                any(not row or not isfinite(sum(row.values())) for row in rows)):
            raise ValueError(T("Incomplete weights. Check the fit."))
        add_groups(mesh, rows, added)
        modifier = mesh.modifiers.new("Quick Skin", 'ARMATURE')
        modifier.object = rig
    except Exception:
        if modifier is not None:
            mesh.modifiers.remove(modifier)
        for group in reversed(added):
            mesh.vertex_groups.remove(group)
        raise
    finally:
        if mesh.vertex_groups:
            mesh.vertex_groups.active_index = original_group
        for ob in context.selected_objects:
            if ob not in selected:
                ob.select_set(False)
        for ob in selected:
            ob.select_set(True)
        context.view_layer.objects.active = active


class BC_OT_quick_skin(bpy.types.Operator):
    bl_idname = "boneforge.quick_skin"
    bl_label = "Quick Skin"
    bl_description = "Attach the mesh to the active skeleton using automatic weights. Fit the bones first"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        reason = _problem(context, *_pair(context))
        if reason:
            cls.poll_message_set(T(reason))
        return not reason

    def execute(self, context):
        rig, mesh = _pair(context)
        try:
            bind(context, rig, mesh)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, f"{T('Quick Skin')} — {mesh.name} → {rig.name}")
        return {'FINISHED'}


def draw_skin(layout, context):
    rig, mesh = _pair(context)
    box = layout.box()
    if rig:
        draw_wrapped(box, context, rig.name, icon='ARMATURE_DATA')
        if mesh and not rig.bc_skin_mesh:
            draw_wrapped(box, context, mesh.name, icon='MESH_DATA')
        else:
            box.prop(rig, 'bc_skin_mesh', text=T("Mesh"))
    reason = _problem(context, rig, mesh)
    if reason:
        draw_wrapped(box, context, T(reason))
    elif not rig.data.get("rig_id") and any(getattr(p, 'rigify_type', '') for p in rig.pose.bones):
        draw_wrapped(box, context, T("Binds directly to these bones. For controls, generate the rig first."))
    box.operator("boneforge.quick_skin", text=T("Quick Skin"), icon='MOD_ARMATURE')


def menu(self, context):
    self.layout.operator("boneforge.quick_skin", text=T("Quick Skin"), icon='MOD_ARMATURE')
