"""Overview recommendations and the full Rig Validator popup."""
import bpy
from bpy.types import Panel, Operator

from boneforge.core import find_avatar_armature
from boneforge.i18n import T
from .analyzer import invalidate, invalidate_all
from . import overview


class BF_OT_InvalidateAllTaskCache(Operator):
    """Clear the Task Board cache for all armatures."""
    bl_idname  = "boneforge.taskboard_refresh_all"
    bl_label   = "Refresh All"
    bl_options = {'REGISTER'}

    def execute(self, context):
        invalidate_all()
        overview._clear()
        self.report({'INFO'}, "Task Board cache cleared.")
        return {'FINISHED'}


class BF_OT_OpenHealthCheck(Operator):
    """Run the avatar's rig checks and display the results."""
    bl_idname = "boneforge.open_health_check"
    bl_label = "Open Health Check"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        from boneforge.core import find_avatar_armature
        if find_avatar_armature(context) is None:
            cls.poll_message_set(T("Select an armature or a mesh bound to one."))
            return False
        return True

    def execute(self, context):
        from boneforge.core import find_avatar_armature
        from boneforge.core.tool_registry import get_registry
        armature = find_avatar_armature(context)
        if armature is None:
            self.report({'WARNING'}, T("Select an armature or a mesh bound to one."))
            return {'CANCELLED'}
        if not get_registry().is_enabled("phase2c_advanced"):
            self.report({'WARNING'}, T("Enable Advanced Rigging Systems in add-on preferences."))
            return {'CANCELLED'}
        try:
            bpy.ops.boneforge.run_validation.get_rna_type()
        except (AttributeError, KeyError, RuntimeError):
            self.report({'ERROR'}, T("Rig Validator failed to register. Check the console for details."))
            return {'CANCELLED'}
        with context.temp_override(active_object=armature, object=armature):
            result = bpy.ops.boneforge.run_validation()
        invalidate(armature.name)
        return result

    def invoke(self, context, event):
        result = self.execute(context)
        if result != {'FINISHED'}:
            return result
        return context.window_manager.invoke_popup(self, width=480)

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager
        layout.label(text=T("Rig Validator"))
        if not hasattr(wm, "boneforge_validation_results"):
            layout.label(text=T("Enable Advanced Rigging Systems in add-on preferences."), icon='INFO')
            return
        results = wm.boneforge_validation_results
        failed = sum(item.status == 'fail' for item in results)
        warnings = sum(item.status == 'warn' for item in results)
        layout.label(text=T("Failed checks: {count}").format(count=failed))
        layout.label(text=T("Warnings: {count}").format(count=warnings))
        layout.template_list("BONEFORGE_UL_ValidationResults", "health_check_results", wm,
                             "boneforge_validation_results", wm, "boneforge_validation_index", rows=8)
        layout.operator_context = 'EXEC_DEFAULT'
        layout.operator("boneforge.open_health_check", text=T("Refresh Results"), icon='FILE_REFRESH')


# ── Main panel ────────────────────────────────────────────────

class BONEFORGE_PT_taskboard(Panel):
    """Details for the most recent rig check."""
    bl_label       = " "
    bl_idname      = "BONEFORGE_PT_taskboard"
    bl_space_type  = "VIEW_3D"
    bl_region_type = "UI"
    bl_category    = "BoneCraft"
    bl_parent_id   = "BF_PT_sb_overview"
    bl_options     = {"DEFAULT_CLOSED"}
    bl_order       = 1                     # Overview: Task Board first, then Rig Notes

    def draw_header(self, context):
        self.layout.label(text=T("Recommendations"))

    @classmethod
    def poll(cls, context):
        arm = find_avatar_armature(context)
        return bool(arm and not context.mode.startswith("EDIT") and overview._results(arm, context.scene))

    def draw(self, context):
        arm = find_avatar_armature(context)
        if arm:
            overview.draw_results(self.layout, context, arm)


class BF_OT_ToggleTaskCategory(Operator):
    """Toggle collapse state for a task category in the Task Board."""
    bl_idname  = "boneforge.taskboard_toggle_category"
    bl_label   = "Toggle Category"
    bl_options = {'REGISTER', 'INTERNAL'}

    category: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'}, default="")

    def execute(self, context):
        if not self.category:
            return {'CANCELLED'}
        prop_key = f"boneforge_taskboard_collapsed_{self.category}"
        current  = context.scene.get(prop_key, False)
        context.scene[prop_key] = not current
        return {'FINISHED'}


# ── Registration ────────────────────────────────────────────

_CLASSES = (
    BF_OT_InvalidateAllTaskCache,
    BF_OT_OpenHealthCheck,
    BF_OT_ToggleTaskCategory,
    BONEFORGE_PT_taskboard,
)


def register():
    overview.register()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
    overview.unregister()
