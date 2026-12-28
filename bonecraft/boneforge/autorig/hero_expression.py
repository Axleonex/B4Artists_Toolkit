"""Native, keyable expression controls for authored Hero shape keys."""

import math

import bpy
from bpy.props import BoolProperty

from boneforge.i18n import T


# The shape names are the authoring contract. Sliders are per Armature Object,
# so their Actions and driver targets stay independent across the cast.
CHANNELS = {
    "jaw": "Jaw Open",
    "seal": "Lip Seal",
    "round": "Lip Round",
    "smile_l": "Smile Left",
    "smile_r": "Smile Right",
    "brow_l": "Brow Lift Left",
    "brow_r": "Brow Lift Right",
    "blink_l": "Blink Left",
    "blink_r": "Blink Right",
    "gaze_x": "Horizontal Gaze",
}
SHAPES = {
    "BC Hero Jaw Open": ("a*(1-b)", ("jaw", "seal")),
    "BC Hero Lip Seal": ("a", ("seal",)),
    "BC Hero Lip Round": ("a", ("round",)),
    "BC Hero Smile.L": ("a", ("smile_l",)),
    "BC Hero Smile.R": ("a", ("smile_r",)),
    "BC Hero Brow.L": ("a", ("brow_l",)),
    "BC Hero Brow.R": ("a", ("brow_r",)),
    "BC Hero Blink.L": ("a", ("blink_l",)),
    "BC Hero Blink.R": ("a", ("blink_r",)),
    "BC Hero Gaze Left": ("-min(0,a)", ("gaze_x",)),
    "BC Hero Gaze Right": ("max(0,a)", ("gaze_x",)),
    "BC Hero Corner Corrective.L": ("a*(1-b)*c", ("jaw", "seal", "smile_l")),
    "BC Hero Corner Corrective.R": ("a*(1-b)*c", ("jaw", "seal", "smile_r")),
}
SURFACE_NAME = "Hero Render Surface"
_MARKER = "bc_hero_expression"


def property_path(channel):
    return f'["bc_hero_{channel}"]'


def actor_for(obj):
    if obj is None:
        return None
    return obj if obj.type == "ARMATURE" else obj.find_armature()


def _face_meshes(rig, scene):
    return [ob for ob in scene.objects
            if ob.type == "MESH" and ob.data.shape_keys and ob.find_armature() == rig]


def _iter_action_slots(animation):
    if animation.action and animation.action_slot:
        yield animation.action, animation.action_slot
    strips = [strip for track in animation.nla_tracks for strip in track.strips]
    while strips:
        strip = strips.pop()
        if strip.action and strip.action_slot:
            yield strip.action, strip.action_slot
        strips.extend(getattr(strip, "strips", ()))


def _animated_paths(key_data):
    animation = key_data.animation_data
    paths = set()
    if animation is not None:
        for action, slot in _iter_action_slots(animation):
            for layer in action.layers:
                for strip in layer.strips:
                    if strip.type != "KEYFRAME":
                        continue
                    bag = strip.channelbag(slot)
                    if bag:
                        paths.update(curve.data_path for curve in bag.fcurves)
    return paths


def _is_hero_driver(curve, rig, expression, channels):
    driver = curve.driver
    variables = list(driver.variables)
    if (driver.type != "SCRIPTED" or driver.expression != expression
            or len(variables) != len(channels)):
        return False
    return all(var.name == chr(97 + index) and var.type == "SINGLE_PROP"
               and var.targets[0].id == rig
               and var.targets[0].data_path == property_path(channel)
               for index, (var, channel) in enumerate(zip(variables, channels)))


def _configure_driver(driver, rig, expression, channels):
    driver.type = "SCRIPTED"
    for index, channel in enumerate(channels):
        var = driver.variables.new()
        var.name = chr(97 + index)
        var.type = "SINGLE_PROP"
        var.targets[0].id = rig
        var.targets[0].data_path = property_path(channel)
    driver.expression = expression


def setup_expression(rig, meshes):
    """Bind available Hero shapes and preserve unrelated or animated channels."""
    if rig.library or not rig.is_editable:
        raise ValueError("The actor rig must be local and editable.")
    planned = []
    found = set()
    seen = set()
    for mesh in meshes:
        keys = mesh.data.shape_keys
        if keys is None or keys.as_pointer() in seen:
            continue
        matches = set(SHAPES) & set(keys.key_blocks.keys())
        if not matches:
            continue
        if mesh.data.users != 1 or keys.library or not keys.is_editable or not keys.use_relative:
            raise ValueError(f"{mesh.name} needs a local, single-user relative shape-key mesh.")
        seen.add(keys.as_pointer())
        animation = keys.animation_data
        driven = {curve.data_path: curve for curve in animation.drivers} if animation else {}
        animated = _animated_paths(keys)
        for name, (expression, channels) in SHAPES.items():
            if name not in matches:
                continue
            key = keys.key_blocks[name]
            path = key.path_from_id("value")
            if path in animated:
                raise ValueError(f"{mesh.name} already has animated keys for {name}.")
            curve = driven.get(path)
            if curve is not None and not _is_hero_driver(curve, rig, expression, channels):
                raise ValueError(f"{mesh.name} already has a driver for {name}.")
            if curve is None:
                planned.append((key, expression, channels))
            found.update(channels)
    if not found:
        raise ValueError("No bound mesh has recognized BC Hero shape keys.")

    missing = []
    for channel, label in CHANNELS.items():
        if channel not in found:
            continue
        prop = f"bc_hero_{channel}"
        if prop not in rig:
            missing.append((channel, prop, label))
        elif type(rig[prop]) not in (float, int) or not math.isfinite(rig[prop]):
            raise ValueError(f"{prop} already exists with a nonnumeric or invalid value.")

    added_properties = []
    added_drivers = []
    try:
        for channel, prop, label in missing:
            rig[prop] = 0.0
            added_properties.append(prop)
            minimum = -1.0 if channel == "gaze_x" else 0.0
            rig.id_properties_ui(prop).update(min=minimum, max=1.0, soft_min=minimum,
                                              soft_max=1.0, description=label)
        for key, expression, channels in planned:
            driver = key.driver_add("value").driver
            added_drivers.append(key)
            _configure_driver(driver, rig, expression, channels)
    except Exception:
        for key in reversed(added_drivers):
            key.driver_remove("value")
        for prop in reversed(added_properties):
            del rig[prop]
        rig.update_tag()
        raise
    rig[_MARKER] = True
    rig.update_tag()
    return len(planned)


def _update_preview(rig, context):
    # The character's native armature, weights and animation are shared. This
    # toggle only changes subdivision on the explicitly named detail modifiers.
    if rig.type == "ARMATURE" and context.scene:
        for obj in context.scene.objects:
            if obj.type == "MESH" and obj.find_armature() == rig:
                mod = obj.modifiers.get(SURFACE_NAME)
                if mod is not None and mod.type == "SUBSURF":
                    mod.levels = 0 if rig.boneforge_hero_preview else mod.render_levels


class BF_OT_AddHeroExpression(bpy.types.Operator):
    """Connect editable facial sliders to an actor's authored BC Hero shapes."""

    bl_idname = "boneforge.add_hero_expression"
    bl_label = "Bind Hero Expression Controls"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return actor_for(context.active_object) is not None and context.mode in {"OBJECT", "POSE"}

    def execute(self, context):
        rig = actor_for(context.active_object)
        try:
            installed = setup_expression(rig, _face_meshes(rig, context.scene))
        except (RuntimeError, ValueError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Hero expression controls bound") if installed
                    else T("Hero expression controls already bound"))
        return {"FINISHED"}


class BF_PT_HeroExpression(bpy.types.Panel):
    bl_label = "Hero Expression"
    bl_idname = "BF_PT_HeroExpression"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "BoneCraft"
    bl_parent_id = "BF_PT_sb_skin"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return actor_for(context.active_object) is not None

    def draw(self, context):
        rig = actor_for(context.active_object)
        if not rig.get(_MARKER):
            self.layout.operator(BF_OT_AddHeroExpression.bl_idname)
            return
        self.layout.prop(rig, "boneforge_hero_preview", text=T("Lightweight Viewport"))
        for name, label in CHANNELS.items():
            if f"bc_hero_{name}" in rig:
                self.layout.prop(rig, property_path(name), text=T(label), slider=True)


def _draw_menu(menu, context):
    if actor_for(context.active_object) is not None:
        menu.layout.operator(BF_OT_AddHeroExpression.bl_idname)


def register():
    for cls in (BF_OT_AddHeroExpression, BF_PT_HeroExpression):
        bpy.utils.register_class(cls)
    bpy.types.Object.boneforge_hero_preview = BoolProperty(
        name="Lightweight Viewport", description="Keep full detail for final renders",
        default=True, update=_update_preview)
    bpy.types.VIEW3D_MT_object.append(_draw_menu)
    bpy.types.VIEW3D_MT_pose.append(_draw_menu)


def unregister():
    bpy.types.VIEW3D_MT_pose.remove(_draw_menu)
    bpy.types.VIEW3D_MT_object.remove(_draw_menu)
    del bpy.types.Object.boneforge_hero_preview
    for cls in (BF_PT_HeroExpression, BF_OT_AddHeroExpression):
        bpy.utils.unregister_class(cls)
