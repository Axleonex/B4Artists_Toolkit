"""Shared availability for starting a rig. Never hide a panel to enforce it."""
from boneforge.i18n import T


def start_reason(context):
    scene = context.scene
    if getattr(context, 'mode', 'OBJECT') != 'OBJECT':
        return "Switch to Object Mode."
    if getattr(getattr(scene, 'bc_simple_fit', None), 'is_active', False):
        return "Finish or cancel the current fit."
    if getattr(getattr(scene, 'boneforge_autorig_session', None), 'is_active', False):
        return "Finish or cancel the wizard first."
    return ""


def can_start(cls, context):
    reason = start_reason(context)
    if reason:
        cls.poll_message_set(T(reason))
    return not reason


def note(layout, context, reason):
    # Required instructions must survive Show Helpers being switched off.
    if reason:
        from boneforge.core.helpers import draw_wrapped
        draw_wrapped(layout, context, T(reason), icon='INFO')


def actions(layout, context, reason):
    """Keep the message readable. Disable only the actions it describes."""
    if not reason:
        return layout
    note(layout, context, reason)
    column = layout.column(align=True)
    column.enabled = False
    return column
