"""Portable wire shapes. The catalog never executes imported content."""
import hashlib
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import bpy
import bpy.utils.previews
from boneforge.i18n import T
from . import handle_style

GROUPS = {"Basic": ("circle", "square", "diamond", "cube_wire", "locator_cross", "root"),
          "Mechanical": ("hinge", "gear", "cylinder_wire", "arrow_double", "arrow_curved"),
          "Anatomy": ("hand_flat", "hand_grip", "foot", "hip", "chest", "eye", "head_shape")}
CATALOG = {}
FAVORITES = set()
_icons = None
_load_error = False
MAX_BYTES = 4000000


def _path():
    return Path(bpy.utils.user_resource('CONFIG', path="bonecraft", create=True)) / "handles.json"


def _validate(item):
    name, folder = item["name"], item["folder"]
    verts, edges = item["verts"], item["edges"]
    if not all(isinstance(s, str) and 0 < len(s) <= 48 and s.isprintable() for s in (name, folder)):
        raise ValueError("Invalid shape name")
    if not 2 <= len(verts) <= 4096 or not 1 <= len(edges) <= 8192:
        raise ValueError("Invalid wire size")
    if any(len(v) != 3 or any(type(x) not in (float, int) or not -1e5 <= x <= 1e5 for x in v) for v in verts):
        raise ValueError("Invalid vertex")
    if any(len(e) != 2 or e[0] == e[1] or any(type(i) != int or not 0 <= i < len(verts) for i in e)
           for e in edges):
        raise ValueError("Invalid edge")
    return dict(name=name, folder=folder, verts=verts, edges=edges, group="Custom")


def _read(path):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Library too large")
    raw = json.loads(path.read_text(encoding="utf8"))
    if raw["format"] != "BoneCraft-Wire-1" or len(raw["shapes"]) > 128:
        raise ValueError("Invalid library")
    items = [_validate(v) for v in raw["shapes"]]
    return {"Custom/" + v["folder"] + "/" + v["name"]: v for v in items}, set(raw["favorites"])


def _write(path, items, favorites):
    shapes = [v for v in items.values() if v["group"] == "Custom"]
    raw = json.dumps(dict(format="BoneCraft-Wire-1", shapes=shapes, favorites=sorted(favorites))).encode()
    if len(raw) > MAX_BYTES or len(shapes) > 128:
        raise ValueError("Library too large")
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(raw)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def _thumbnail(key, item):
    if key in _icons:
        return _icons[key].icon_id
    pts = [(x - z*.43, y + z*.55) for x, y, z in item["verts"]]
    xs, ys = zip(*pts)
    cx, cy = (max(xs)+min(xs))/2, (max(ys)+min(ys))/2
    scale = 52/max(max(xs)-min(xs), max(ys)-min(ys), 1e-6)
    pts = [(32+(x-cx)*scale, 32+(y-cy)*scale) for x, y in pts]
    pixels = [0.] * (64*64*4)
    for a, b in item["edges"]:
        x, y = pts[a]
        u, v = pts[b]
        steps = max(1, math.ceil(math.hypot(u-x, v-y)))
        for i in range(steps+1):
            j = 4*(64*round(y+(v-y)*i/steps) + round(x+(u-x)*i/steps))
            for off in (j, j+4, j+256, j+260):
                pixels[off:off+4] = [.36, .88, 1., 1.]
    icon = _icons.new(key)
    icon.image_size = (64, 64)
    icon.image_pixels_float = pixels
    return icon.icon_id


def _widget(item):
    tag = hashlib.sha256(json.dumps(item).encode()).hexdigest()
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj.get("_bc_wire") == tag:
            return obj
    mesh = bpy.data.meshes.new("WGT-" + item["name"])
    mesh.from_pydata(item["verts"], item["edges"], [])
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    obj["_bc_wire"] = tag
    return obj


class BF_PG_catalog(bpy.types.PropertyGroup):
    group: bpy.props.EnumProperty(items=[(k, k, k) for k in ("All", *GROUPS, "Custom")])
    search: bpy.props.StringProperty(name="Search")
    favorites: bpy.props.BoolProperty(name="Favorites")
    folder: bpy.props.StringProperty(name="Folder", default="My Shapes", maxlen=48)
    name_input: bpy.props.StringProperty(name="Name", default="Handle", maxlen=48)


class BF_OT_catalog(bpy.types.Operator):
    bl_idname = "boneforge.catalog"
    bl_label = "Shape Library"
    bl_description = "Apply a wire shape to the selected handles or manage your shape library"
    bl_options = {'UNDO'}
    action: bpy.props.EnumProperty(items=[(k, k, k) for k in ("Apply", "Favorite", "Save", "Import", "Export", "Delete")])
    key: bpy.props.StringProperty(options={"SKIP_SAVE"})
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.json", options={'HIDDEN'})
    check_existing: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

    def invoke(self, context, event):
        if self.action in {"Import", "Export"}:
            self.check_existing = self.action == "Export"
            if self.check_existing:
                self.filepath = "BoneCraft-shapes.json"
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        if self.action == "Delete":
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        from . import control_rig as fk
        opts = context.window_manager.bc_catalog
        if _load_error and self.action not in ("Apply", "Export"):
            self.report({'WARNING'}, "Repair the unreadable shape library first")
            return {'CANCELLED'}
        items, favorites = CATALOG.copy(), FAVORITES.copy()
        try:
            if self.action == "Apply":
                if not fk._editable(context) or not fk._shape_targets(context):
                    return {'CANCELLED'}
                widget = _widget(items[self.key])
                for pb in fk._shape_targets(context):
                    handle_style.remember(pb)
                    pb.custom_shape = widget
                return {'FINISHED'}
            if self.action == "Export":
                path = Path(bpy.path.abspath(self.filepath))
                if path.suffix.lower() != ".json":
                    raise ValueError("Choose a .json file")
                _write(path, items, favorites)
                return {'FINISHED'}
            if self.action == "Import":
                new, stars = _read(Path(bpy.path.abspath(self.filepath)))
                for k, v in new.items():
                    if k in items and json.dumps(items[k], sort_keys=True) != json.dumps(v, sort_keys=True):
                        raise ValueError("Name already used · " + k)
                    items[k] = v
                favorites.update(stars & items.keys())
            elif self.action == "Save":
                active = fk._active_shape(context) if fk._editable(context) and context.active_pose_bone else None
                obj = active.custom_shape if active else None
                if not obj or obj.type != 'MESH':
                    raise ValueError("Select a handle with a mesh shape")
                entry = _validate(dict(name=opts.name_input.strip(), folder=opts.folder.strip(),
                                       verts=[list(v.co) for v in obj.data.vertices],
                                       edges=[list(e.vertices) for e in obj.data.edges]))
                key = "Custom/" + entry["folder"] + "/" + entry["name"]
                if key in items:
                    raise ValueError("Name already used")
                items[key] = entry
            elif self.action == "Delete" and items[self.key]["group"] == "Custom":
                del items[self.key]
                favorites.discard(self.key)
                if self.key in _icons:
                    del _icons[self.key]
            elif self.action == "Favorite" and self.key in items:
                favorites.symmetric_difference_update({self.key})
            _write(_path(), items, favorites)
        except (TypeError, KeyError, IndexError, ValueError, OSError, RecursionError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        CATALOG.clear()
        CATALOG.update(items)
        FAVORITES.clear()
        FAVORITES.update(favorites)
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


def _button(row, action, key="", text="", icon='NONE'):
    op = row.operator("boneforge.catalog", text=T(text) if text else "", icon=icon)
    op.action, op.key = action, key


def draw(layout, context):
    head, body = layout.panel("bc_shape_grid", default_closed=True)
    head.label(text=T("Shape Library"))
    if not body:
        return
    opts = context.window_manager.bc_catalog
    row = body.row(align=True)
    row.prop(opts, "group", text="")
    row.prop(opts, "favorites", text="", icon='SOLO_ON')
    body.prop(opts, "search", text="", icon='VIEWZOOM')
    grid = body.grid_flow(row_major=True, columns=2, even_columns=True)
    for key, item in CATALOG.items():
        if (opts.group not in ("All", item["group"]) or (opts.favorites and key not in FAVORITES)
                or opts.search.casefold() not in key.casefold()):
            continue
        col = grid.column(align=True)
        col.template_icon(icon_value=_thumbnail(key, item), scale=3)
        row = col.row(align=True)
        _button(row, "Apply", key, item["name"])
        _button(row, "Favorite", key, icon='SOLO_ON' if key in FAVORITES else 'SOLO_OFF')
        if item["group"] == "Custom":
            row = col.row(align=True)
            row.label(text=item["folder"])
            _button(row, "Delete", key, icon='X')
    body.prop(opts, "folder")
    body.prop(opts, "name_input")
    _button(body, "Save", text="Save Active Shape")
    row = body.row(align=True)
    for k in ("Import", "Export"):
        _button(row, k, text=k)


def register():
    global _icons, _load_error
    _load_error = False
    from boneforge.weights import shapes
    for group, generators in GROUPS.items():
        for name in generators:
            vertices, edges = getattr(shapes, "generate_" + name)()
            size = max(abs(x) for v in vertices for x in v) or 1
            entry = _validate(dict(name=name.replace("_", " ").title(), folder=group,
                                   verts=[[x/size for x in v] for v in vertices], edges=edges))
            entry["group"] = group
            CATALOG[group + "/" + name] = entry
    try:
        items, stars = _read(_path())
        CATALOG.update(items)
        FAVORITES.update(stars & CATALOG.keys())
    except FileNotFoundError:
        pass
    except (OSError, TypeError, ValueError, KeyError, IndexError, RecursionError) as exc:
        _load_error = True
        print("BoneCraft shape library:", exc)
    _icons = bpy.utils.previews.new()
    bpy.utils.register_class(BF_PG_catalog)
    bpy.utils.register_class(BF_OT_catalog)
    bpy.types.WindowManager.bc_catalog = bpy.props.PointerProperty(type=BF_PG_catalog)


def unregister():
    del bpy.types.WindowManager.bc_catalog
    bpy.utils.unregister_class(BF_OT_catalog)
    bpy.utils.unregister_class(BF_PG_catalog)
    bpy.utils.previews.remove(_icons)
    CATALOG.clear()
    FAVORITES.clear()
