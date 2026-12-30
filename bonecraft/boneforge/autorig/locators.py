"""Temporary native Move targets. Only the wizard session owns fitted positions."""
import math
from uuid import uuid4

import bpy
import gpu
from bpy.app.handlers import persistent
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

_GROUP = "_bonecraft_guides"
_OWNER = "_bonecraft_owner"
_KEY = "_bonecraft_joint"
_FLAGS = ('show_gizmo', 'show_gizmo_tool', 'show_gizmo_object_translate',
          'show_gizmo_object_rotate', 'show_gizmo_object_scale')
_views = {}
_tools = {}
_saved = {}
_busy = False


def _group(s):
    col = s.get(_GROUP)
    if isinstance(col, bpy.types.Collection) and col.get(_OWNER) == s.get(_OWNER) and s.get(_OWNER):
        return col


def objects(s):
    col = _group(s)
    if not col:
        return {}
    token = col[_OWNER]
    return {o[_KEY]: o for o in col.objects
            if o.type == 'EMPTY' and o.get(_OWNER) == token and o.get(_KEY)}


def active_name(c):
    o = c.view_layer.objects.active
    if o and o.type == 'EMPTY' and o.get(_KEY) and o.select_get():
        if o == objects(c.scene.boneforge_autorig_session).get(o[_KEY]):
            return o[_KEY]


def _viewport(c, enable):
    # Select tools can use the object gizmo directly. A conflicting active
    # tool (e.g. Rotate) needs to yield to Move until placement ends.
    screen = getattr(c, 'screen', None)
    if bpy.app.background or not screen:
        return
    workspace = c.workspace
    area = next((a for a in screen.areas if a.type == 'VIEW_3D'), None)
    if area and c.mode == 'OBJECT':
        tool = workspace.tools.from_space_view3d_mode('OBJECT', create=False)
        previous = tool.idname if tool else None
        target = None
        if enable and previous and not previous.startswith(('builtin.select', 'builtin.move')):
            _tools.setdefault(workspace.name, previous)
            target = 'builtin.move'
        elif not enable:
            target = _tools.pop(workspace.name, None)
        if target and target != previous:
            with c.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
                bpy.ops.wm.tool_set_by_id(name=target)
    if enable:
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            space = area.spaces.active
            _views.setdefault(space, tuple(getattr(space, f) for f in _FLAGS))
            for f, v in zip(_FLAGS, (True, True, True, False, False)):
                setattr(space, f, v)
    else:
        for space, values in list(_views.items()):
            try:
                for f, v in zip(_FLAGS, values):
                    setattr(space, f, v)
            except ReferenceError:
                pass
        _views.clear()


def select(c, name):
    o = objects(c.scene.boneforge_autorig_session).get(name)
    if not o or o.name not in c.view_layer.objects:
        return False
    for other in c.selected_objects:
        other.select_set(False)
    o.select_set(True)
    c.view_layer.objects.active = o
    return True


def _locks(s):
    return (s.marker_lock_x, s.marker_lock_y, s.marker_lock_z)


def update_locks(s):
    for o in objects(s).values():
        o.lock_location = _locks(s)


def refresh(c):
    """Push manual resets, eyedropper placement and guesses to native targets."""
    from . import wizard as w
    s = c.scene.boneforge_autorig_session
    col = _group(s)
    mesh = c.scene.objects.get(s.mesh_object_name)
    if not col or not mesh:
        return
    kind = w._STEP_KIND[s.wizard_step]
    current = objects(s)
    created = False
    for key in w._guide_names(s):
        m = w.marker_for_type(s, kind, key)
        if not m or not (m.confirmed or w.is_position_placed(m.position)):
            continue
        o = current.pop(key, None)
        if o is None:
            o = bpy.data.objects.new("BC · " + w._joint_label(key), None)
            o[_OWNER], o[_KEY] = col[_OWNER], key
            o.show_in_front = True
            o.hide_render = True
            o.empty_display_type = 'PLAIN_AXES'
            o.empty_display_size = max(.0001, mesh.dimensions.z * (.008 if kind == 'BODY' else .002))
            o.lock_rotation = o.lock_scale = (True, True, True)
            o.lock_location = _locks(s)
            col.objects.link(o)
            created = True
        if (o.location - Vector(m.position)).length_squared > 1.e-14:
            o.location = m.position
    for o in current.values():
        bpy.data.objects.remove(o, do_unlink=True)
    if current or created:
        c.view_layer.update()


def build(c):
    from . import wizard as w
    s = c.scene.boneforge_autorig_session
    mesh = c.scene.objects.get(s.mesh_object_name)
    if not (s.is_active and mesh and w._guide_names(s)) or _group(s):
        return
    col = bpy.data.collections.new("BoneCraft · Wizard Points")
    c.scene.collection.children.link(col)
    s[_GROUP] = col
    s[_OWNER] = col[_OWNER] = uuid4().hex
    col['target'] = mesh
    col['protected'] = mesh.hide_select
    col['pivot'] = c.scene.tool_settings.transform_pivot_point
    c.scene.tool_settings.transform_pivot_point = 'ACTIVE_ELEMENT'
    for obj in c.selected_objects:
        obj.select_set(False)
    c.view_layer.objects.active = None
    mesh.hide_select = True
    _viewport(c, True)
    refresh(c)


def clear(c):
    s = c.scene.boneforge_autorig_session
    col = _group(s)
    if not col:
        return
    _viewport(c, False)
    mesh = col.get('target')
    c.scene.tool_settings.transform_pivot_point = col['pivot']
    owned = tuple(objects(s).values())
    del s[_GROUP], s[_OWNER]
    for o in owned:
        bpy.data.objects.remove(o, do_unlink=True)
    if mesh:
        mesh.hide_select = bool(col['protected'])
        if mesh.name in c.view_layer.objects and not mesh.hide_select:
            mesh.select_set(True)
            c.view_layer.objects.active = mesh
    if not col.objects and not col.children:
        bpy.data.collections.remove(col)
    else:
        for k in (_OWNER, 'target', 'protected', 'pivot'):
            del col[k]


@persistent
def _sync(scene, graph):
    """Translate only changed locators. One mirror update per pair per evaluation."""
    global _busy
    if _busy or not graph.id_type_updated('OBJECT') or scene != bpy.context.scene:
        return
    s = getattr(scene, 'boneforge_autorig_session', None)
    if not s or not _group(s):
        return
    from . import wizard as w
    kind = w._STEP_KIND.get(s.wizard_step)
    if not s.is_active or not kind or s.mesh_object_name not in scene.objects:
        _schedule()
        return
    token = s[_OWNER]
    changed = set()
    for update in graph.updates:
        if update.is_updated_transform and isinstance(update.id, bpy.types.Object):
            obj = update.id.original
            if obj.get(_OWNER) == token:
                changed.add(obj)
    if not changed:
        return
    _busy = True
    try:
        targets = objects(s)
        active = bpy.context.view_layer.objects.active
        done = set()
        for o in sorted(changed, key=lambda item: item != active):
            key = o.get(_KEY)
            if key in done or targets.get(key) != o:
                continue
            m = w.marker_for_type(s, kind, key)
            if not m or (o.location - Vector(m.position)).length_squared < 1.e-14:
                continue
            w._move_marker(bpy.context, s, kind, key, o.location.copy(), drag=True)
            for name in (key, w._mirror_partner(s, kind, key)):
                if not name:
                    continue
                done.add(name)
                point = w.marker_for_type(s, kind, name)
                point.confirmed = True
                obj = targets.get(name)
                if obj and (obj.location - Vector(point.position)).length_squared > 1.e-14:
                    obj.location = point.position
    finally:
        _busy = False


_RING = [(math.cos(i*math.tau/16), math.sin(i*math.tau/16)) for i in range(16)]


def draw(c, s):
    """Two batches, no custom hit testing or drag math."""
    from . import wizard as w
    if not c.space_data.show_gizmo or not _group(s):
        return
    selected = active_name(c)
    size = (6.5 if s.wizard_step == w.STEP_BODY_MARKERS else 4.5) * c.preferences.system.ui_scale
    points = [location_3d_to_region_2d(c.region, c.region_data, o.location)
              for key, o in objects(s).items() if key != selected]
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    for radius, color in ((size+1.5, (.02,.01,.005,1.)), (size, (1.,.33,.035,1.))):
        vertices, triangles = [], []
        for p in points:
            if p is None:
                continue
            j = len(vertices)
            vertices.extend((p.x+x*radius, p.y+y*radius) for x,y in _RING)
            triangles.extend((j,j+i,j+i+1) for i in range(1,15))
        if vertices:
            batch = batch_for_shader(shader, 'TRIS', {'pos':vertices}, indices=triangles)
            shader.bind()
            shader.uniform_float('color', color)
            batch.draw(shader)


@persistent
def _save(*_):
    from .session import save_session_backup
    c = bpy.context
    for scene in bpy.data.scenes:
        if not _group(scene.boneforge_autorig_session):
            continue
        with c.temp_override(scene=scene, view_layer=scene.view_layers[0] if scene != c.scene else c.view_layer):
            _saved[scene.name] = active_name(c)
            save_session_backup(scene)
            clear(c)


@persistent
def _resume(*_):
    c = bpy.context
    for name, key in list(_saved.items()):
        scene = bpy.data.scenes.get(name)
        if scene:
            with c.temp_override(scene=scene, view_layer=scene.view_layers[0] if scene != c.scene else c.view_layer):
                build(c)
                if key:
                    select(c, key)
        del _saved[name]


def _restore():
    from . import wizard as w
    c = bpy.context
    if not getattr(c, 'scene', None):
        return
    s = c.scene.boneforge_autorig_session
    if not s.is_active or not w._guide_names(s) or s.mesh_object_name not in c.scene.objects:
        clear(c)
        _viewport(c, False)
    elif _group(s):
        _viewport(c, True)
        refresh(c)
    else:
        _viewport(c, False)
        build(c)


@persistent
def _schedule(*_):
    if not bpy.app.timers.is_registered(_restore):
        bpy.app.timers.register(_restore, first_interval=.01)


@persistent
def _load(*_):
    _views.clear()
    _tools.clear()
    _saved.clear()
    _schedule()


_handlers = dict(depsgraph_update_post=_sync, save_pre=_save, save_post=_resume,
                 save_post_fail=_resume, load_post=_load, undo_post=_schedule, redo_post=_schedule)


def register():
    for event, callback in _handlers.items():
        handlers = getattr(bpy.app.handlers, event)
        if callback not in handlers:
            handlers.append(callback)
    _schedule()


def unregister():
    for event, callback in _handlers.items():
        handlers = getattr(bpy.app.handlers, event)
        if callback in handlers:
            handlers.remove(callback)
    if bpy.app.timers.is_registered(_restore):
        bpy.app.timers.unregister(_restore)
    if getattr(bpy.context, 'scene', None):
        _save()
        _saved.clear()
    _viewport(bpy.context, False)
