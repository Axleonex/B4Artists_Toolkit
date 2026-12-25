"""Mechanisms checks in the Rig Validator (and so the Task Board), spec §8."""
from collections import defaultdict

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from boneforge.i18n import T
from boneforge.mechanisms import build, checks, parts, records


def rig_checks(arm_obj):
    """[(status, message, bone)]: record checks plus what only the armature can show."""
    if not records.has_records(arm_obj.data):
        return []                                      # not a Mechanisms rig: leave its drivers and constraints alone
    out = checks.record_checks(records.to_model(arm_obj))
    ad = arm_obj.animation_data
    drivers = list(ad.drivers) if ad is not None else []
    for fc in drivers:
        if fc.driver.type == 'SCRIPTED' and not fc.driver.is_simple_expression:
            out.append(("fail", f"The driver on {fc.data_path} needs Python ('Auto Run Python Scripts'); "
                                "use a simple expression so the rig works without scripts.", ""))
    for (rid, role), name in build.bone_tags(arm_obj).items():
        if role != "DEF":
            continue
        extra = [c.name for c in arm_obj.pose.bones[name].constraints if build.tag_of(c.name) is None]
        if extra:
            out.append(("warn", f"{name} is moved by constraints BoneCraft did not add ({', '.join(extra)}); "
                                "engines receive DEF bones.", name))
        if any(fc.data_path.startswith(f'pose.bones["{name}"]') for fc in drivers):
            out.append(("warn", f"{name} has drivers BoneCraft did not add; engines receive DEF bones.", name))
    return out


def check_mechanisms(armature_obj):
    from boneforge.advanced_rigging.rig_validator import ValidationResult
    found = rig_checks(armature_obj)
    results = [ValidationResult(check_name="mechanisms", status=s, affected_bone=b, message=m) for s, m, b in found]
    if not results and records.has_records(armature_obj.data):
        results.append(ValidationResult(check_name="mechanisms", status="pass", message="Mechanisms: no problems found."))
    return results



def _coverage(context, arm):
    """Find prepared objects left out of this rig and loose vertices with no mechanism weight."""
    prepared_sources = set()
    bound_objects = set()
    groups = defaultdict(set)
    parents = []
    rec = arm.data.bonecraft_mech
    by_id = {p.id: p for p in rec.parts}
    for part in rec.parts:
        obj = records.part_object(part)
        if obj is not None:
            bound_objects.add(obj)
            if (source := obj.get(parts.PREPARED_SOURCE)) is not None:
                prepared_sources.add(source)
            if part.kind == 'LOOSE':
                groups[obj].add(part.vertex_group)
        if part.parent and part.parent not in by_id:
            parents.append((part.name, obj))
    nearby = [obj for obj in context.view_layer.objects
              if obj not in bound_objects and obj.get(parts.PREPARED_SOURCE) in prepared_sources
              and obj.parent_type != 'BONE'
              and not any(m.type == 'ARMATURE' and m.object is not None for m in obj.modifiers)]
    loose = {}
    for obj, names in groups.items():
        indices = {g.index for g in obj.vertex_groups if g.name in names}
        loose[obj] = [v.index for v in obj.data.vertices
                      if not any(g.group in indices and g.weight > 0 for g in v.groups)]
    return nearby, parents, {obj: indices for obj, indices in loose.items() if indices}


class BC_OT_mech_review_pick(Operator):
    bl_idname = "boneforge.mech_review_pick"
    bl_label = "Inspect Mechanical Part"
    bl_description = "Select the flagged part or its unassigned vertices in the viewport"
    bl_options = {'UNDO'}

    object_name: StringProperty(options={'HIDDEN'})
    rig_name: StringProperty(options={'HIDDEN'})
    unweighted: BoolProperty(options={'HIDDEN'})

    def execute(self, context):
        obj = context.view_layer.objects.get(self.object_name)
        arm = context.view_layer.objects.get(self.rig_name)
        if obj is None or arm is None or not obj.visible_get():
            self.report({'WARNING'}, "Unhide the flagged part in the viewport first.")
            return {'CANCELLED'}
        indices = _coverage(context, arm)[2].get(obj, []) if self.unweighted else []
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for selected in context.selected_objects:
            selected.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        if indices:
            bpy.ops.object.mode_set(mode='EDIT')
            bm = bmesh.from_edit_mesh(obj.data)
            bm.verts.ensure_lookup_table()
            bpy.ops.mesh.select_all(action='DESELECT')
            bpy.ops.mesh.select_mode(type='VERT')
            for index in indices:
                if not bm.verts[index].hide:
                    bm.verts[index].select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        return {'FINISHED'}


class BC_OT_mech_review(Operator):
    bl_idname = "boneforge.mech_review"
    bl_label = "Check Mechanical Rig"
    bl_description = "Find unassigned prepared pieces, missing parent parts and unweighted loose vertices"

    page: IntProperty(name="Page", min=1, default=1, options={'SKIP_SAVE'})

    def check(self, _context):
        return True

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'POSE'} and records.active_rig(context) is not None

    def invoke(self, context, _event):
        self.arm = records.active_rig(context)
        self.result = _coverage(context, self.arm)
        self.page = 1
        return context.window_manager.invoke_props_dialog(self, width=480)

    def draw(self, _context):
        nearby, parents, loose = self.result
        if not any(self.result):
            self.layout.label(text=T("No missing parents or unassigned geometry found."), icon='CHECKMARK')
        if nearby:
            self.layout.label(text=T("Prepared parts outside this rig: ") + str(len(nearby)), icon='ERROR')
        if parents:
            self.layout.label(text=T("Missing parent parts: ") + str(len(parents)), icon='ERROR')
        issues = ([(obj.name, obj, False) for obj in nearby]
                  + [(name, obj, False) for name, obj in parents]
                  + [(f"{obj.name} ({len(indices)} unweighted vertices)", obj, True)
                     for obj, indices in loose.items()])
        per_page = 8
        pages = (len(issues) + per_page - 1) // per_page
        page = min(self.page, pages) if pages else 1
        if pages > 1:
            self.layout.prop(self, "page", text=f"Page {page} of {pages}")
        for label, obj, unweighted in issues[(page - 1) * per_page:page * per_page]:
            if obj is None:
                self.layout.label(text=label, icon='ERROR')
            else:
                op = self.layout.operator(BC_OT_mech_review_pick.bl_idname, text=label,
                                          icon='RESTRICT_SELECT_OFF')
                op.object_name, op.rig_name, op.unweighted = obj.name, self.arm.name, unweighted

    def execute(self, context):
        nearby, parents, loose = _coverage(context, records.active_rig(context))
        self.report({'INFO'}, f"{len(nearby)} unassigned prepared parts, {len(parents)} missing parents, "
                    f"{sum(map(len, loose.values()))} unweighted loose vertices.")
        return {'FINISHED'}


def draw_review(layout, _context, arm):
    rec = arm.data.bonecraft_mech
    box = layout.box()
    box.operator(BC_OT_mech_review.bl_idname, icon='CHECKMARK')
    if rec.mechanisms:
        box.template_list("UI_UL_list", "mechanical_review", rec, "mechanisms", rec, "active_mech", rows=2)
    if 0 <= rec.active_mech < len(rec.mechanisms):
        mechanism = rec.mechanisms[rec.active_mech]
        box.operator("boneforge.mech_test", text=T("Test ") + mechanism.name,
                     icon='PLAY').target = mechanism.id
    if rec.forms:
        box.template_list("BC_UL_mech_forms", "review", rec, "forms", rec, "active_form", rows=2)
        if 0 <= rec.active_form < len(rec.forms):
            form = rec.forms[rec.active_form]
            box.operator("boneforge.mech_go_to_form", icon='PLAY').name = form.name


classes = (BC_OT_mech_review_pick, BC_OT_mech_review)

def register():
    from boneforge.advanced_rigging import rig_validator
    rig_validator.register_custom_check("mechanisms", check_mechanisms)
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    try:
        from boneforge.advanced_rigging import rig_validator
        rig_validator._custom_checks.pop("mechanisms", None)
    except ImportError:
        pass
