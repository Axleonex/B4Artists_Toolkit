"""Prepare loose mesh islands as named rigid objects before building a rig."""
from array import array
from collections import defaultdict
from hashlib import blake2b

import bmesh
import bpy
from bpy.props import (CollectionProperty, EnumProperty, FloatVectorProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy.types import Operator, PropertyGroup, UIList
from mathutils import Matrix, Vector

from boneforge.i18n import T
from boneforge.mechanisms import parts, records

ORIGINS = (("BOUNDS", "Bounds Center", "Center each output object's mesh bounds"),
           ("CURSOR", "3D Cursor", "Place the output origins at the 3D cursor"))


def input_mesh(context):
    obj = context.active_object
    if (obj is not None and obj.type == 'MESH' and obj.library is None and obj.data.library is None
            and parts.PREPARED_SOURCE not in obj and context.mode in {'OBJECT', 'EDIT_MESH'}
            and records.active_rig(context) is None):
        return obj
    return None


def topology(mesh):
    edges = array('i', [0]) * (2 * len(mesh.edges))
    mesh.edges.foreach_get("vertices", edges)
    return f"{len(mesh.vertices)}:{blake2b(edges, digest_size=16).hexdigest()}"


def island_ids(row):
    return [int(index) for index in row.islands.split(",")]


def current_plan(context):
    plan = context.window_manager.bonecraft_mech_prep
    obj = input_mesh(context)
    return plan if obj is not None and plan.source == obj and plan.rows else None


def checked_islands(obj, plan):
    if obj.mode == 'EDIT':
        obj.update_from_editmode()
    if topology(obj.data) != plan.topology:
        raise ValueError("The mesh topology changed. Scan Loose Parts again.")
    return parts.islands(obj.data)


class BC_PG_mech_prep_row(PropertyGroup):
    name: StringProperty(name="Part Name")
    islands: StringProperty()
    origin: EnumProperty(name="Origin", items=(
        ("DEFAULT", "Use Default", "Use the origin setting for this preview"),
        *ORIGINS,
        ("POINT", "Picked Point", "Use a point captured for this part"),
    ))
    point: FloatVectorProperty(name="World Position", subtype='XYZ')


class BC_PG_mech_prep_plan(PropertyGroup):
    source: PointerProperty(type=bpy.types.Object)
    topology: StringProperty()
    rows: CollectionProperty(type=BC_PG_mech_prep_row)
    index: IntProperty(min=0)
    count: IntProperty(min=0)
    origin: EnumProperty(name="Default Origin", items=ORIGINS)


class BC_UL_mech_prep(UIList):
    def draw_item(self, _context, layout, _data, item, _icon, _active, _prop, _index):
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False, icon='MESH_DATA')
        if "," in item.islands:
            row.label(text=str(item.islands.count(",") + 1), icon='GROUP')


class BC_OT_mech_scan_parts(Operator):
    bl_idname = "boneforge.mech_scan_parts"
    bl_label = "Scan Loose Parts"
    bl_description = "Preview connected pieces and their output origins before separating the mesh"

    @classmethod
    def poll(cls, context):
        return input_mesh(context) is not None

    def execute(self, context):
        obj = input_mesh(context)
        if obj.modifiers or obj.data.shape_keys or obj.animation_data or obj.constraints:
            self.report({'ERROR'}, "Prepare an unanimated mesh without modifiers, constraints or shape keys.")
            return {'CANCELLED'}
        if obj.mode == 'EDIT':
            obj.update_from_editmode()
        islands = parts.islands(obj.data)
        if not islands:
            self.report({'ERROR'}, "The mesh has no vertices.")
            return {'CANCELLED'}
        plan = context.window_manager.bonecraft_mech_prep
        plan.source = obj
        plan.topology = topology(obj.data)
        plan.rows.clear()
        plan.index = 0
        plan.count = len(islands)
        plan.origin = 'BOUNDS'
        for index in range(len(islands)):
            row = plan.rows.add()
            row.name = f"{obj.name} Part {index + 1:03d}"
            row.islands = str(index)
            row.origin = 'DEFAULT'
        return {'FINISHED'}


class BC_OT_mech_prep_select(Operator):
    bl_idname = "boneforge.mech_prep_select"
    bl_label = "Select Part Geometry"
    bl_description = "Highlight the active preview part in Mesh Edit Mode"
    bl_options = {'UNDO'}

    def execute(self, context):
        plan = current_plan(context)
        if plan is None:
            return {'CANCELLED'}
        obj = plan.source
        if obj.mode == 'EDIT' and len(context.objects_in_mode) != 1:
            self.report({'ERROR'}, "Edit just the source mesh to preview a part.")
            return {'CANCELLED'}
        try:
            islands = checked_islands(obj, plan)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if obj.mode == 'OBJECT':
            for other in context.selected_objects:
                if other != obj:
                    other.select_set(False)
            bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.mesh.select_mode(type='VERT')
        for index in island_ids(plan.rows[plan.index]):
            for vertex in islands[index]:
                if not bm.verts[vertex].hide:
                    bm.verts[vertex].select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        return {'FINISHED'}


class BC_OT_mech_prep_group(Operator):
    bl_idname = "boneforge.mech_prep_group"
    bl_label = "Group Selected Islands"
    bl_description = "Use every island touched by the edit selection as one rigid output part"

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and current_plan(context) is not None

    def execute(self, context):
        plan = current_plan(context)
        obj = plan.source
        try:
            islands = checked_islands(obj, plan)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        selected = {v.index for v in obj.data.vertices if v.select and not v.hide}
        touched = {i for i, verts in enumerate(islands) if not selected.isdisjoint(verts)}
        rows = [i for i, row in enumerate(plan.rows) if touched.intersection(island_ids(row))]
        if len(rows) < 2:
            self.report({'ERROR'}, "Select geometry from at least two preview parts.")
            return {'CANCELLED'}
        first = plan.index if plan.index in rows else rows[0]
        row = plan.rows[first]
        combined = {i for j in rows for i in island_ids(plan.rows[j])}
        row.islands = ",".join(map(str, sorted(combined)))
        for index in reversed(rows):
            if index != first:
                plan.rows.remove(index)
        plan.index = first - sum(index < first for index in rows)
        return {'FINISHED'}


class BC_OT_mech_prep_ungroup(Operator):
    bl_idname = "boneforge.mech_prep_ungroup"
    bl_label = "Ungroup Part"
    bl_description = "Restore the active group's islands as individual output parts"

    def execute(self, context):
        plan = current_plan(context)
        if plan is None:
            return {'CANCELLED'}
        indices = island_ids(plan.rows[plan.index])
        if len(indices) < 2:
            return {'CANCELLED'}
        position = plan.index
        plan.rows.remove(position)
        for offset, index in enumerate(indices):
            row = plan.rows.add()
            row.name = f"{plan.source.name} Part {index + 1:03d}"
            row.islands = str(index)
            row.origin = 'DEFAULT'
            plan.rows.move(len(plan.rows) - 1, position + offset)
        return {'FINISHED'}


class BC_OT_mech_prep_origin(Operator):
    bl_idname = "boneforge.mech_prep_origin"
    bl_label = "Capture Origin"
    bl_description = "Store the cursor or selected geometry's center as this part's origin"

    from_selection: bpy.props.BoolProperty(default=False)

    def execute(self, context):
        plan = current_plan(context)
        if plan is None:
            return {'CANCELLED'}
        obj = plan.source
        point = context.scene.cursor.location.copy()
        if self.from_selection:
            if obj.mode != 'EDIT':
                return {'CANCELLED'}
            obj.update_from_editmode()
            selected = [v.co for v in obj.data.vertices if v.select and not v.hide]
            if not selected:
                self.report({'ERROR'}, "Select some geometry first.")
                return {'CANCELLED'}
            point = obj.matrix_world @ (sum(selected, Vector()) / len(selected))
        row = plan.rows[plan.index]
        row.point = point
        row.origin = 'POINT'
        return {'FINISHED'}


def _place_origin(obj, world_point):
    matrix = obj.matrix_world.copy()
    if world_point is None:
        bounds = list(obj.bound_box)
        local = sum((Vector(corner) for corner in bounds), Vector()) / len(bounds)
    else:
        local = matrix.inverted() @ Vector(world_point)
    obj.data.transform(Matrix.Translation(-local))
    obj.matrix_world = matrix @ Matrix.Translation(local)
    obj.data.update()


def _select_objects(context, objects):
    for obj in context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    context.view_layer.objects.active = objects[0]


def _split_copy(context, source, groups, islands):
    staging = source.copy()
    staging.data = source.data.copy()
    context.scene.collection.objects.link(staging)
    if context.space_data is not None and context.space_data.type == 'VIEW_3D' and context.space_data.local_view:
        staging.local_view_set(context.space_data, True)
    _select_objects(context, [staging])
    context.view_layer.update()

    if len(groups) == 1:
        return [staging]

    attr = staging.data.attributes.new(name=".bonecraft_output_part", type='INT', domain='POINT')
    attr_name = attr.name
    values = array('i', [0]) * len(staging.data.vertices)
    for group_index, (_name, indices, _point) in enumerate(groups):
        for island in indices:
            for vertex in islands[island]:
                values[vertex] = group_index
    attr.data.foreach_set("value", values)

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.reveal(select=True)
    bpy.ops.mesh.select_all(action='SELECT')
    result = bpy.ops.mesh.separate(type='LOOSE')
    bpy.ops.object.mode_set(mode='OBJECT')
    if 'FINISHED' not in result:
        raise RuntimeError("Blender could not separate the loose pieces.")

    separated = defaultdict(list)
    for obj in context.selected_objects:
        marker = obj.data.attributes.get(attr_name)
        if marker is None or not marker.data:
            raise RuntimeError("A separated piece lost its part assignment.")
        separated[marker.data[0].value].append(obj)
        obj.data.attributes.remove(marker)
    if set(separated) != set(range(len(groups))):
        raise RuntimeError("Some output parts are missing.")

    outputs = []
    for index in range(len(groups)):
        objects = separated[index]
        if len(objects) > 1:
            _select_objects(context, objects)
            if 'FINISHED' not in bpy.ops.object.join():
                raise RuntimeError("Blender could not combine the grouped pieces.")
        outputs.append(objects[0])
    return outputs


class BC_OT_mech_separate_parts(Operator):
    bl_idname = "boneforge.mech_separate_parts"
    bl_label = "Separate Loose Parts"
    bl_description = "Create the previewed parts in place and retain the source mesh hidden in the scene"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return current_plan(context) is not None

    def execute(self, context):
        plan = current_plan(context)
        source = plan.source
        if source.modifiers or source.data.shape_keys or source.animation_data or source.constraints:
            self.report({'ERROR'}, "Prepare an unanimated mesh without modifiers, constraints or shape keys.")
            return {'CANCELLED'}
        if source.mode == 'EDIT' and len(context.objects_in_mode) != 1:
            self.report({'ERROR'}, "Exit multi-object Edit Mode before separating the source mesh.")
            return {'CANCELLED'}
        try:
            islands = checked_islands(source, plan)
            source.matrix_world.inverted()
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        groups = []
        for row in plan.rows:
            placement = plan.origin if row.origin == 'DEFAULT' else row.origin
            point = row.point.copy() if placement == 'POINT' else None
            if placement == 'CURSOR':
                point = context.scene.cursor.location.copy()
            groups.append((row.name.strip(), island_ids(row), point))

        if sorted(i for _name, indices, _point in groups for i in indices) != list(range(len(islands))):
            self.report({'ERROR'}, "The preview no longer matches the mesh. Scan Loose Parts again.")
            return {'CANCELLED'}
        was_editing = source.mode == 'EDIT'
        selection = list(context.selected_objects)
        before_objects = set(bpy.data.objects)
        before_meshes = set(bpy.data.meshes)
        output = []
        try:
            if was_editing:
                bpy.ops.object.mode_set(mode='OBJECT')
            output = _split_copy(context, source, groups, islands)
            context.view_layer.update()
            for obj, (name, _indices, point) in zip(output, groups):
                obj.name = name or "Mechanical Part"
                obj.data.name = obj.name
                _place_origin(obj, point)
                obj[parts.PREPARED_SOURCE] = source
            _select_objects(context, output)
        except (RuntimeError, ValueError, ReferenceError, TypeError) as exc:
            if context.mode == 'EDIT_MESH':
                bpy.ops.object.mode_set(mode='OBJECT')
            for obj in set(bpy.data.objects) - before_objects:
                bpy.data.objects.remove(obj, do_unlink=True)
            for mesh in set(bpy.data.meshes) - before_meshes:
                if mesh.users == 0:
                    bpy.data.meshes.remove(mesh)
            _select_objects(context, [source] + [obj for obj in selection if obj != source])
            if was_editing:
                bpy.ops.object.mode_set(mode='EDIT')
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        for mesh in set(bpy.data.meshes) - before_meshes:
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        source.hide_set(True)
        source.hide_render = True
        self.report({'INFO'}, f"Created {len(output)} rigid part objects. Source retained hidden.")
        return {'FINISHED'}


def can_draw(context):
    return hasattr(context.window_manager, 'bonecraft_mech_prep') and input_mesh(context) is not None


def draw_entry(layout, context):
    if current_plan(context) is None:
        layout.operator(BC_OT_mech_scan_parts.bl_idname, text=T("Scan for Mechanical Parts"),
                        icon='MOD_BUILD')
    else:
        layout.label(text=T("Continue the parts preview in BoneCraft → Mechanisms."), icon='INFO')
    return True


def draw(layout, context):
    if input_mesh(context) is None:
        return
    plan = current_plan(context)
    layout.operator(BC_OT_mech_scan_parts.bl_idname, icon='MOD_BUILD',
                    text=T("Rescan Loose Parts") if plan else T("Scan Loose Parts"))
    if plan is None:
        return
    layout.label(text=T("{pieces} loose pieces → {parts} output parts").format(
        pieces=plan.count, parts=len(plan.rows)))
    layout.prop(plan, "origin")
    layout.template_list("BC_UL_mech_prep", "", plan, "rows", plan, "index", rows=4)
    row = plan.rows[plan.index]
    layout.operator(BC_OT_mech_prep_select.bl_idname, icon='RESTRICT_SELECT_OFF')
    if context.mode == 'EDIT_MESH':
        layout.operator(BC_OT_mech_prep_group.bl_idname, icon='GROUP')
    else:
        layout.label(text=T("Use Edit Mode to group pieces."), icon='INFO')
    if "," in row.islands:
        layout.operator(BC_OT_mech_prep_ungroup.bl_idname)
    layout.prop(row, "origin", text=T("Part Origin"))
    layout.operator(BC_OT_mech_prep_origin.bl_idname, text=T("Capture Cursor for Part"),
                    icon='PIVOT_CURSOR').from_selection = False
    if context.mode == 'EDIT_MESH':
        layout.operator(BC_OT_mech_prep_origin.bl_idname,
                        text=T("Capture Selection Center")).from_selection = True
    if row.origin == 'POINT':
        layout.prop(row, "point", text="")
    layout.operator(BC_OT_mech_separate_parts.bl_idname, icon='CHECKMARK')


classes = (BC_PG_mech_prep_row, BC_PG_mech_prep_plan, BC_UL_mech_prep, BC_OT_mech_scan_parts,
           BC_OT_mech_prep_select, BC_OT_mech_prep_group, BC_OT_mech_prep_ungroup,
           BC_OT_mech_prep_origin, BC_OT_mech_separate_parts)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.bonecraft_mech_prep = PointerProperty(
        type=BC_PG_mech_prep_plan, options={'SKIP_SAVE'})


def unregister():
    del bpy.types.WindowManager.bonecraft_mech_prep
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
