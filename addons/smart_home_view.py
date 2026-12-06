bl_info = {
    "name": "Smart Home View",
    "author": "bang ki (kibang)",
    "version": (2, 2, 6),
    "blender": (4, 2, 0),
    "location": "3D Viewport > View menu / Alt + ` (grave); Outliner object menu / Alt+Up/Down, Ctrl+Alt+Up/Down",
    "description": "One key: nothing selected -> Blender startup view; selection -> startup angle framed on the selection (all selected objects together). Outliner: move the active object one row up/down (or to top/bottom) in the displayed collection order (Blender 4.2+; turns off alphabetical sort so the order is visible; stops at the ends, no wrap).",
    "category": "3D View",
}

import os
import re
import sys
import ctypes

import bpy
import bmesh
from mathutils import Quaternion, Vector

# ---------------------------------------------------------------------------
# Smart Home View (unchanged from 2.0.0)
# ---------------------------------------------------------------------------

# Blender factory startup (Layout workspace) 3D view values
ROT = Quaternion((0.7123758792877197, 0.4410620927810669, 0.28735825419425964, 0.4641229212284088))
LOC = Vector((-0.020693248137831688, -0.04602546989917755, 0.0006694307667203248))
DIST = 18.38804817199707

VERSION = bl_info["version"]
VERSION_LABEL = "Smart Home View " + ".".join(str(n) for n in VERSION)

_ADDON_ID = "smart_home_view"


# ---------------------------------------------------------------------------
# Language: Korean / English UI  (언어: 한국어 / 영어)
# ---------------------------------------------------------------------------
# Auto (default): Korean when Blender's interface language is Korean (with
# "Translate Interface" on), English otherwise. The add-on preferences can
# force English or 한국어. Text drawn in panels, menus and messages switches
# immediately; class-level text (operator / panel names, property names and
# tooltips) is re-registered automatically about a second after a change.

_I18N_CTX = "SmartHomeView"  # own translation context: Blender's catalog never re-translates our text

LANG_ITEMS = (
    ("AUTO", "Auto (Blender language) / 자동", "Follow Blender's interface language / 블렌더 인터페이스 언어를 따라감"),
    ("EN", "English", "Always show this add-on in English / 항상 영어"),
    ("KO", "한국어 (Korean)", "Always show this add-on in Korean / 항상 한국어"),
)

# Set to "en" / "ko" from tests or scripts to force a language.
LANG_FORCE = None

_i18n_state = {"lang": None, "relabeling": False}


def _blender_ui_lang():
    try:
        view = bpy.context.preferences.view
        if not getattr(view, "use_translate_interface", True):
            return "en"
        loc = bpy.app.translations.locale or ""
    except Exception:
        return "en"
    return "ko" if loc.lower().startswith("ko") else "en"


def _lang_pref():
    try:
        addon = bpy.context.preferences.addons.get(_ADDON_ID)
        prefs = getattr(addon, "preferences", None) if addon is not None else None
        return getattr(prefs, "ui_language", "AUTO") or "AUTO"
    except Exception:
        return "AUTO"


def ui_lang():
    """'ko' or 'en' for this add-on's UI right now."""
    if LANG_FORCE in ("en", "ko"):
        return LANG_FORCE
    pref = _lang_pref()
    if pref == "EN":
        return "en"
    if pref == "KO":
        return "ko"
    return _blender_ui_lang()


def _tr(text, lang):
    if lang == "ko" and isinstance(text, str):
        return KO.get(text, text)
    return text


def T(text):
    """Translate an English UI string to the current add-on language."""
    return _tr(text, ui_lang())


def _tr_prop(deferred, lang):
    fn = getattr(deferred, "function", None)
    kw = getattr(deferred, "keywords", None)
    if fn is None or kw is None:
        return deferred
    kw = dict(kw)
    for key in ("name", "description"):
        if isinstance(kw.get(key), str):
            kw[key] = _tr(kw[key], lang)
    items = kw.get("items")
    if isinstance(items, (list, tuple)):
        kw["items"] = tuple(
            (it[0], _tr(it[1], lang), _tr(it[2], lang)) + tuple(it[3:])
            if isinstance(it, tuple) and len(it) >= 3 else it
            for it in items
        )
    kw.setdefault("translation_context", _I18N_CTX)
    try:
        return fn(**kw)
    except TypeError:
        kw.pop("translation_context", None)
        return fn(**kw)


def _is_own_class(klass):
    mod = getattr(klass, "__module__", "") or ""
    return klass is not object and not mod.startswith(("bpy", "_bpy", "builtins"))


def i18n_apply(classes, lang):
    """Rewrite class-level strings (bl_label, bl_description, property
    names / tooltips / enum items) to `lang`. Call on unregistered classes."""
    for cls in classes:
        for klass in cls.__mro__:
            if not _is_own_class(klass):
                continue
            d = klass.__dict__
            orig = d.get("_i18n_orig")
            if orig is None:
                orig = {a: d[a] for a in ("bl_label", "bl_description") if a in d}
                orig["__ann__"] = dict(d.get("__annotations__", {}) or {})
                klass._i18n_orig = orig
            for a in ("bl_label", "bl_description"):
                if a in orig:
                    setattr(klass, a, _tr(orig[a], lang))
            if orig["__ann__"]:
                ann = klass.__dict__["__annotations__"]
                for k, v in orig["__ann__"].items():
                    ann[k] = _tr_prop(v, lang)
        if issubclass(cls, (bpy.types.Operator, bpy.types.Panel, bpy.types.Menu)):
            if "bl_translation_context" not in cls.__dict__:
                cls.bl_translation_context = _I18N_CTX


def _i18n_watch():
    """Timer: re-register class-level text when the language changes."""
    try:
        if not _i18n_state["relabeling"] and ui_lang() != _i18n_state["lang"]:
            i18n_relabel()
    except Exception as exc:  # never kill the timer
        print("i18n watch:", exc)
    return 1.0


def _i18n_timer_start():
    if not bpy.app.timers.is_registered(_i18n_watch):
        bpy.app.timers.register(_i18n_watch, first_interval=1.0, persistent=True)


def _i18n_timer_stop():
    if bpy.app.timers.is_registered(_i18n_watch):
        bpy.app.timers.unregister(_i18n_watch)


def i18n_register_classes(classes):
    """Register `classes` with text in the current language. The add-on
    preferences class goes first, since it holds the language choice."""
    prefs = [c for c in classes if issubclass(c, bpy.types.AddonPreferences)]
    rest = [c for c in classes if c not in prefs]
    guess = LANG_FORCE if LANG_FORCE in ("en", "ko") else (_i18n_state["lang"] or _blender_ui_lang())
    for cls in prefs:
        i18n_apply([cls], guess)
        _safe_register(cls)
    lang = ui_lang()
    if lang != guess:
        for cls in prefs:  # values survive a re-register
            _safe_unregister(cls)
            i18n_apply([cls], lang)
            _safe_register(cls)
    i18n_apply(rest, lang)
    for cls in rest:
        _safe_register(cls)
    _i18n_state["lang"] = lang
    if not _i18n_state["relabeling"]:
        _i18n_timer_start()


def i18n_unregister_classes(classes):
    if not _i18n_state["relabeling"]:
        _i18n_timer_stop()
    for cls in reversed(list(classes)):
        _safe_unregister(cls)


def _safe_register(cls):
    try:
        bpy.utils.register_class(cls)
    except ValueError:
        # Already registered (script re-run, or enable after a previous register()).
        pass


def _safe_unregister(cls):
    try:
        bpy.utils.unregister_class(cls)
    except Exception:
        pass


def i18n_relabel():
    """Re-register the add-on so names / tooltips use the current language."""
    _i18n_state["relabeling"] = True
    try:
        unregister()
        register()
    finally:
        _i18n_state["relabeling"] = False
    for win in getattr(bpy.context.window_manager, "windows", []):
        for area in win.screen.areas:
            area.tag_redraw()


def _i18n_kick():
    _i18n_watch()
    return None


def _update_ui_language(self, context):
    # Draw-time text updates on the next redraw; names / tooltips follow
    # from a timer (never re-register inside a property update).
    try:
        if not bpy.app.timers.is_registered(_i18n_kick):
            bpy.app.timers.register(_i18n_kick, first_interval=0.05)
    except Exception:
        pass


def ui_language_prop():
    return bpy.props.EnumProperty(
        name="Language / 언어",
        description="Language of this add-on's interface / 애드온 화면 언어",
        items=LANG_ITEMS,
        default="AUTO",
        update=_update_ui_language,
    )


KO = {
    "Nothing selected: Blender startup view. Selected: startup angle, zoomed to selection":
        "선택 없음: 블렌더 시작 화면으로. 선택 있음: 시작 화면 각도로 선택한 것에 맞춰 줌",
    "Move in Outliner": "아웃라이너에서 이동",
    "Move the active object one row up or down (or to the top/bottom) in the Outliner collection list":
        "활성 오브젝트를 아웃라이너 컬렉션 목록에서 한 칸 위/아래(또는 맨 위/맨 아래)로 이동",
    "Direction": "방향",
    "Up": "위로", "Move the active object up one row": "활성 오브젝트를 한 칸 위로",
    "Down": "아래로", "Move the active object down one row": "활성 오브젝트를 한 칸 아래로",
    "To Top": "맨 위로", "Move the active object to the top": "활성 오브젝트를 맨 위로",
    "To Bottom": "맨 아래로", "Move the active object to the bottom": "활성 오브젝트를 맨 아래로",
    "Move Up": "위로 이동",
    "Move Down": "아래로 이동",
    "Move to Top": "맨 위로 이동",
    "Move to Bottom": "맨 아래로 이동",
    # Reports
    "Turned off alphabetical sort to change the order": "알파벳 정렬을 꺼서 순서를 바꿈",
    "No active object": "활성 오브젝트가 없어요",
    "Active object is not in a collection": "활성 오브젝트가 컬렉션에 없어요",
    "Already at the top": "이미 맨 위예요",
    "Already at the bottom": "이미 맨 아래예요",
    "Order unchanged": "순서 그대로예요",
    "Outliner order updated": "아웃라이너 순서를 갱신함",
    "Moved %d object(s) up": "오브젝트 %d개를 위로 옮김",
    "Moved %d object(s) down": "오브젝트 %d개를 아래로 옮김",
    "Moved %d object(s) to the top": "오브젝트 %d개를 맨 위로 옮김",
    "Moved %d object(s) to the bottom": "오브젝트 %d개를 맨 아래로 옮김",
    " (%(obj)s in %(col)s)": " (%(col)s 안의 %(obj)s)",
    " (%(obj)s is %(i)d of %(n)d in %(col)s: %(names)s)": " (%(obj)s: %(col)s에서 %(n)d개 중 %(i)d번째 · %(names)s)",
    # Preferences
    "Warning: more than one Smart Home View file is installed.": "경고: Smart Home View 파일이 두 개 이상 설치돼 있어요.",
    "  (version %s)": "  (버전 %s)",
    "Disable/remove the older copy and restart Blender.": "옛날 파일을 끄거나 지운 뒤 블렌더를 다시 시작하세요.",
}


def has_selection(context):
    if context.mode == 'OBJECT':
        return len(context.selected_objects) > 0
    # Edit modes: check selected elements of meshes being edited
    objs = getattr(context, "objects_in_mode", None) or ([context.edit_object] if context.edit_object else [])
    for ob in objs:
        if ob.type == 'MESH':
            bm = bmesh.from_edit_mesh(ob.data)
            if any(v.select for v in bm.verts):
                return True
        else:
            return True  # curves, armatures etc.: let Blender frame what is selected
    # sculpt / paint modes: frame the active object
    return context.active_object is not None and context.mode != 'OBJECT' and not objs


class VIEW3D_OT_smart_home_view(bpy.types.Operator):
    bl_idname = "view3d.smart_home_view"
    bl_label = "Smart Home View"
    bl_description = "Nothing selected: Blender startup view. Selected: startup angle, zoomed to selection"

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D' and context.region_data is not None

    def execute(self, context):
        r3d = context.region_data
        if r3d.view_perspective == 'CAMERA' or r3d.is_orthographic_side_view:
            r3d.view_perspective = 'PERSP'
        r3d.view_perspective = 'PERSP'
        r3d.view_rotation = ROT
        if has_selection(context):
            bpy.ops.view3d.view_selected(use_all_regions=False)
        else:
            r3d.view_location = LOC
            r3d.view_distance = DIST
        return {'FINISHED'}


def menu_func(self, context):
    self.layout.separator()
    self.layout.operator(VIEW3D_OT_smart_home_view.bl_idname, icon='HOME')


# ---------------------------------------------------------------------------
# Outliner manual object order
# ---------------------------------------------------------------------------

# Blender 5.3+ stores the visible Outliner order on CollectionObject.sort_index
# / CollectionChild.sort_index (Custom sort). 5.2 and earlier may expose
# collection_objects / collection_children (e.g. light linking) without those
# attributes — always use hasattr/getattr. When sort_index is missing, reorder
# only via collection.objects unlink/relink, and turn off alphabetical sort.

def _get_sort_index(wrapper, default=-1):
    if wrapper is None or not hasattr(wrapper, "sort_index"):
        return default
    idx = wrapper.sort_index
    return default if idx is None else idx


def _set_sort_index(wrapper, value):
    if wrapper is None or not hasattr(wrapper, "sort_index"):
        return False
    if wrapper.sort_index != value:
        wrapper.sort_index = value
    return True


def _get_parented_sort_index(wrapper, default=-1):
    if wrapper is None or not hasattr(wrapper, "parented_sort_index"):
        return default
    idx = wrapper.parented_sort_index
    return default if idx is None else idx


def _set_parented_sort_index(wrapper, value):
    if wrapper is None or not hasattr(wrapper, "parented_sort_index"):
        return False
    if wrapper.parented_sort_index != value:
        wrapper.parented_sort_index = value
    return True


def _object_in_collection(collection, obj):
    """collection.objects only supports name-string membership."""
    found = collection.objects.get(obj.name)
    return found is obj


def _object_entries(collection):
    """Parallel (Object, CollectionObject-or-None) pairs in link order."""
    objs = list(collection.objects)
    wrappers = getattr(collection, "collection_objects", None)
    if wrappers is not None and len(wrappers) == len(objs):
        return [(obj, wrappers[i]) for i, obj in enumerate(objs)]
    return [(obj, None) for obj in objs]


def _child_collection_entries(collection):
    children = list(collection.children)
    wrappers = getattr(collection, "collection_children", None)
    if wrappers is not None and len(wrappers) == len(children):
        return [(child, wrappers[i]) for i, child in enumerate(children)]
    return [(child, None) for child in children]


def _is_nested_child(obj, collection):
    """True if this object is shown under its parent inside this collection."""
    parent = obj.parent
    if parent is None:
        return False
    return _object_in_collection(collection, parent)


def _sort_key(wrapper, fallback):
    idx = _get_sort_index(wrapper, default=-1)
    if idx < 0:
        return (1, fallback)
    return (0, idx)



def _natural_sort_key(name):
    """Approximate Blender's BLI_strcasecmp_natural (case-insensitive, numeric chunks)."""
    parts = re.split(r'(\d+)', name or "")
    key = []
    for part in parts:
        if part.isdigit():
            key.append((1, int(part)))
        else:
            key.append((0, part.casefold()))
    return tuple(key)


def _apply_alpha_visual_order(items):
    """Match Outliner alphabetical sort: child collections stay in front (unsorted), objects by natural name."""
    cols = [e for e in items if e["kind"] == "collection"]
    objs = [e for e in items if e["kind"] == "object"]
    objs.sort(key=lambda e: _natural_sort_key(e["item"].name))
    return cols + objs


def _iter_outliner_spaces(context):
    spaces = []
    wm = getattr(context, "window_manager", None)
    windows = list(wm.windows) if wm is not None else []
    if not windows and getattr(context, "window", None) is not None:
        windows = [context.window]
    for win in windows:
        screen = getattr(win, "screen", None)
        if screen is None:
            continue
        for area in screen.areas:
            if area.type != 'OUTLINER':
                continue
            for space in area.spaces:
                if space.type == 'OUTLINER':
                    spaces.append(space)
    return spaces


def _space_alpha_on(space):
    if space is None:
        return False
    if hasattr(space, "sort_method"):
        return space.sort_method == 'ALPHA'
    for attr in ("use_sort_alpha", "use_sort_alphabetically"):
        if hasattr(space, attr):
            return bool(getattr(space, attr))
    return False


def outliner_alpha_sort_on(context):
    """True if the focused (or any) Outliner is sorting alphabetically."""
    space = getattr(context, "space_data", None)
    if space is not None and getattr(space, "type", None) == 'OUTLINER':
        return _space_alpha_on(space)
    return any(_space_alpha_on(s) for s in _iter_outliner_spaces(context))


def _materialize_top_level(collection, write_indices=False):
    """Items shown at this collection's top level: child collections + un-nested objects.

    Returns a list of dicts: {kind, item, wrapper}. Assigns compact sort_index
    values when any are missing, using existing indices first, then link order.
    """
    items = []
    # Child collections are only part of the visible custom-sort list when
    # CollectionChild.sort_index exists (5.3+). On 5.2, collection_children
    # exists but has no sort_index — including those wrappers used to crash.
    child_entries = _child_collection_entries(collection)
    if any(hasattr(w, "sort_index") for _c, w in child_entries if w is not None):
        for fallback, (child, wrapper) in enumerate(child_entries):
            items.append({
                "kind": "collection",
                "item": child,
                "wrapper": wrapper,
                "fallback": fallback,
            })
    obj_fallback_base = len(items)
    for fallback, (obj, wrapper) in enumerate(_object_entries(collection)):
        if _is_nested_child(obj, collection):
            continue
        items.append({
            "kind": "object",
            "item": obj,
            "wrapper": wrapper,
            "fallback": obj_fallback_base + fallback,
        })

    items.sort(key=lambda e: _sort_key(e["wrapper"], e["fallback"]))
    if write_indices:
        _write_sort_indices(items)
    return items


def _materialize_siblings(collection, parent, write_indices=False):
    """Child objects of `parent` that live in this collection, in parented order."""
    items = []
    for fallback, (obj, wrapper) in enumerate(_object_entries(collection)):
        if obj.parent != parent:
            continue
        items.append({
            "kind": "object",
            "item": obj,
            "wrapper": wrapper,
            "fallback": fallback,
        })

    def sib_key(e):
        idx = _get_parented_sort_index(e["wrapper"], default=-1)
        if idx < 0:
            return (1, e["fallback"])
        return (0, idx)

    items.sort(key=sib_key)
    if write_indices:
        _write_parented_indices(items)
    return items


def _write_sort_indices(items):
    for i, entry in enumerate(items):
        _set_sort_index(entry["wrapper"], i)


def _write_parented_indices(items):
    for i, entry in enumerate(items):
        _set_parented_sort_index(entry["wrapper"], i)




# ---------------------------------------------------------------------------
# Outliner visual-tree reader (ctypes, version-specific DNA offsets)
#
# When use_sort_alpha is off, Blender builds the Outliner from
# collection->gobject (same ListBase as list(collection.objects)). It does
# NOT iterate gobject_hash. But the on-screen tree is a cache: it is only
# rebuilt on a real region redraw. Immediately after objects.link/unlink,
# list(collection.objects) is already the new order while
# SpaceOutliner.runtime.tree (and often view_layer.objects) still shows the
# previous order. v2.2.3 moved and reported positions from gobject, so a
# second Alt+Down before the tree rebuilt — or a stale tree after
# already-at-end — could print "Cube is 3 of 3 in Collection: Camera, Light,
# Cube" while the Outliner still showed Light, Cube, Camera.
#
# Offsets measured on official 64-bit builds:
#   4.2.23: runtime 192, tree ListBase at runtime+32, name 72, subtree 32
#   5.2.5:  runtime 288, tree ListBase at runtime+16, name 80, subtree 32
#   5.3.0:  runtime 296, tree ListBase at runtime+16, name 80, subtree 32
# ---------------------------------------------------------------------------

# Prefer the exact layout for this Blender version. Unknown versions are
# not probed on Windows. Memory reads never use raw from_address/string_at:
# Linux uses /proc/self/mem; Windows uses ReadProcessMemory (fails safely
# on a bad address instead of crashing).
_OUTLINER_TREE_OFFSETS = {
    (4, 2): (192, 32, 72, 32),
    (5, 2): (288, 16, 80, 32),
    (5, 3): (296, 16, 80, 32),
}

_MEM_FD = None
_MEM_MAPS = None
_WIN_RPM = None       # kernel32.ReadProcessMemory, or False if unavailable
_WIN_PROCESS = None   # GetCurrentProcess() pseudo-handle
_VISUAL_SNAPSHOT = None  # {"objects": {Collection: [Object, ...]}, "siblings": {Object: [Object, ...]}}


def _mem_maps_load():
    global _MEM_FD, _MEM_MAPS
    maps_path = "/proc/self/maps"
    mem_path = "/proc/self/mem"
    if not os.path.exists(maps_path) or not os.path.exists(mem_path):
        _MEM_MAPS = False
        return False
    pairs = []
    try:
        with open(maps_path, "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) < 2 or "r" not in parts[1]:
                    continue
                a, b = parts[0].split("-")
                pairs.append((int(a, 16), int(b, 16)))
        if _MEM_FD is None:
            _MEM_FD = open(mem_path, "rb", buffering=0)
        _MEM_MAPS = pairs
        return True
    except Exception:
        _MEM_MAPS = False
        return False


def _mem_readable(addr, n=1):
    if not addr or addr <= 0x10000:
        return False
    if not _MEM_MAPS:
        # No /proc maps (Windows, or Linux probe failed). Address is not
        # proven mapped; callers must use a safe read that can fail.
        return True
    end = addr + n
    for a, b in _MEM_MAPS:
        if a <= addr and end <= b:
            return True
    return False


def _win_rpm_init():
    """Bind kernel32.ReadProcessMemory with 64-bit pointer types. Lazy, once."""
    global _WIN_RPM, _WIN_PROCESS
    if _WIN_RPM is not None:
        return _WIN_RPM is not False
    if sys.platform != "win32":
        _WIN_RPM = False
        return False
    try:
        k32 = ctypes.windll.kernel32
        get_cur = k32.GetCurrentProcess
        get_cur.argtypes = []
        get_cur.restype = ctypes.c_void_p  # HANDLE is pointer-sized
        rpm = k32.ReadProcessMemory
        rpm.argtypes = [
            ctypes.c_void_p,                  # hProcess
            ctypes.c_void_p,                  # lpBaseAddress
            ctypes.c_void_p,                  # lpBuffer
            ctypes.c_size_t,                  # nSize (SIZE_T)
            ctypes.POINTER(ctypes.c_size_t),  # lpNumberOfBytesRead
        ]
        rpm.restype = ctypes.c_int  # BOOL
        _WIN_PROCESS = get_cur()
        _WIN_RPM = rpm
        return True
    except Exception:
        _WIN_RPM = False
        _WIN_PROCESS = None
        return False


def _win_read_bytes(addr, n):
    """Read n bytes via ReadProcessMemory. Returns bytes or None.

    RPM returns 0 on an unmapped address instead of raising an access
    violation. If a request crosses a page boundary into unmapped memory,
    retry with the remainder of the current page (needed for C strings).
    """
    if not _win_rpm_init() or n <= 0:
        return None
    page = 0x1000
    remain = page - (addr & (page - 1))
    sizes = [n]
    if remain < n:
        sizes.append(remain)
    for size in sizes:
        if size <= 0:
            continue
        buf = ctypes.create_string_buffer(size)
        nread = ctypes.c_size_t(0)
        try:
            ok = _WIN_RPM(
                ctypes.c_void_p(_WIN_PROCESS),
                ctypes.c_void_p(addr),
                ctypes.c_void_p(ctypes.addressof(buf)),
                ctypes.c_size_t(size),
                ctypes.byref(nread),
            )
        except Exception:
            return None
        if ok and nread.value:
            return buf.raw[: nread.value]
    return None


def _safe_read_bytes(addr, n):
    """Read n bytes from this process without crashing on a bad pointer.

    Linux: /proc/self/mem. Windows: ReadProcessMemory. Anywhere else, or
    if those fail: None. Never uses ctypes.from_address or string_at.
    """
    addr = int(addr or 0)
    if not addr or addr <= 0x10000 or n <= 0:
        return None
    if _MEM_FD is not None:
        if not _mem_readable(addr, 1):
            return None
        try:
            span = n
            if _MEM_MAPS:
                for a, b in _MEM_MAPS:
                    if a <= addr < b:
                        span = min(n, b - addr)
                        break
            _MEM_FD.seek(addr)
            raw = _MEM_FD.read(span)
            return raw if raw else None
        except Exception:
            return None
    if sys.platform == "win32":
        return _win_read_bytes(addr, n)
    return None


def _read_u64(addr):
    raw = _safe_read_bytes(addr, 8)
    if not raw or len(raw) < 8:
        return 0
    return int.from_bytes(raw, "little")


def _read_cstr(addr, n=80):
    raw = _safe_read_bytes(addr, n)
    if raw is None:
        return None
    s = raw.split(b"\x00", 1)[0]
    try:
        return s.decode("utf-8") if s else ""
    except Exception:
        return None


def _looks_id_name(s):
    return bool(s) and 1 <= len(s) <= 63 and all(ch.isalnum() or ch in " ._-+" for ch in s)


def _walk_listbase(first, limit=200):
    nodes = []
    seen = set()
    p = first
    while p and p not in seen and len(nodes) < limit:
        if p & 7:
            break
        seen.add(p)
        nodes.append(p)
        p = _read_u64(p)
    return nodes


def _tree_offsets_for_this_blender():
    ver = tuple(bpy.app.version[:2])
    exact = _OUTLINER_TREE_OFFSETS.get(ver)
    if exact is not None:
        return [exact]
    # Closest known layout: 4.3–4.x like 4.2, 5.0–5.1 try 5.2 then 4.2,
    # 5.4+ like 5.3. Only used when /proc maps can reject bad pointers.
    if _MEM_MAPS:
        if ver[0] == 4:
            return [_OUTLINER_TREE_OFFSETS[(4, 2)]]
        if ver[0] == 5 and ver[1] < 3:
            return [_OUTLINER_TREE_OFFSETS[(5, 2)], _OUTLINER_TREE_OFFSETS[(4, 2)]]
        return [_OUTLINER_TREE_OFFSETS[(5, 3)], _OUTLINER_TREE_OFFSETS[(5, 2)]]
    return []


def _walk_tree_rows(first, name_off, subtree_off, depth=0, limit=6, seen=None):
    if seen is None:
        seen = set()
    rows = []
    for p in _walk_listbase(first):
        if p in seen:
            continue
        seen.add(p)
        name = _read_cstr(_read_u64(p + name_off))
        if not _looks_id_name(name):
            name = None
        rows.append((depth, name))
        if subtree_off is not None and depth < limit:
            sub = _read_u64(p + subtree_off)
            if sub:
                rows.extend(_walk_tree_rows(sub, name_off, subtree_off, depth + 1, limit, seen))
    return rows


def _resolve_collection_name(name):
    if not name:
        return None
    col = bpy.data.collections.get(name)
    if col is not None:
        return col
    for scene in bpy.data.scenes:
        sc = getattr(scene, "collection", None)
        if sc is not None and sc.name == name:
            return sc
    return None


def _rows_to_visual_maps(rows):
    """Build collection->top-level objects and parent->child objects from tree rows."""
    object_names = set(bpy.data.objects.keys())
    col_map = {}
    sib_map = {}
    for i, (depth, name) in enumerate(rows):
        if not name:
            continue
        col = _resolve_collection_name(name)
        if col is not None:
            objs = []
            for d2, n2 in rows[i + 1:]:
                if d2 <= depth:
                    break
                if d2 == depth + 1 and n2 in object_names:
                    objs.append(bpy.data.objects[n2])
            col_map[col] = objs
            continue
        if name in object_names:
            parent = bpy.data.objects[name]
            children = []
            for d2, n2 in rows[i + 1:]:
                if d2 <= depth:
                    break
                if d2 == depth + 1 and n2 in object_names:
                    children.append(bpy.data.objects[n2])
            if children:
                sib_map[parent] = children
    return {"objects": col_map, "siblings": sib_map}


def _read_outliner_tree_rows(space):
    try:
        sp = int(space.as_pointer())
    except Exception:
        return None
    if not sp:
        return None
    if _MEM_MAPS is None:
        _mem_maps_load()
    for runtime_off, lb_off, name_off, subtree_off in _tree_offsets_for_this_blender():
        runtime = _read_u64(sp + runtime_off)
        if not runtime or (runtime & 7):
            continue
        first = _read_u64(runtime + lb_off)
        if not first or (first & 7):
            continue
        rows = _walk_tree_rows(first, name_off, subtree_off)
        names = [n for _d, n in rows if n]
        if not names:
            continue
        # Must see at least one real object or collection from this file.
        known = set(bpy.data.objects.keys()) | set(bpy.data.collections.keys())
        if any(n in known for n in names):
            return rows
    return None


def snapshot_outliner_visual(context):
    """Read the on-screen Outliner tree. Returns a map or None if unreadable."""
    spaces = _iter_outliner_spaces(context)
    # Prefer the focused Outliner when the operator ran from there.
    space = getattr(context, "space_data", None)
    if space is not None and getattr(space, "type", None) == "OUTLINER":
        spaces = [space] + [s for s in spaces if s.as_pointer() != space.as_pointer()]
    for space in spaces:
        rows = _read_outliner_tree_rows(space)
        if not rows:
            continue
        maps = _rows_to_visual_maps(rows)
        if maps["objects"] or maps["siblings"]:
            return maps
    return None


def begin_outliner_visual_snapshot(context):
    """Cache the on-screen order for this operator execution."""
    global _VISUAL_SNAPSHOT
    _VISUAL_SNAPSHOT = snapshot_outliner_visual(context)
    return _VISUAL_SNAPSHOT


def end_outliner_visual_snapshot():
    global _VISUAL_SNAPSHOT
    _VISUAL_SNAPSHOT = None


def _visual_items_for(collection, parent=None):
    """displayed_items-shaped list from the cached Outliner tree, or None."""
    snap = _VISUAL_SNAPSHOT
    if not snap:
        return None
    if parent is not None:
        objs = snap["siblings"].get(parent)
        if not objs:
            return None
        in_col = [o for o in objs if _object_in_collection(collection, o)]
        if not in_col:
            return None
        return [{"kind": "object", "item": o, "wrapper": None, "fallback": i} for i, o in enumerate(in_col)]
    objs = snap["objects"].get(collection)
    if not objs:
        return None
    return [{"kind": "object", "item": o, "wrapper": None, "fallback": i} for i, o in enumerate(objs)]


def displayed_items(collection, use_alpha=False, parent=None):
    """Rows the Outliner shows for this collection (or under `parent`).

    Each item is {kind, item, wrapper, fallback}. Does not write indices.
    On 5.3+, top-level rows interleave child collections and un-nested objects
    by sort_index. On 4.2/5.2, only objects are in the custom-order list.

    When a live Outliner tree snapshot is available, that on-screen order
    wins — even if list(collection.objects) has already changed, or
    use_alpha would theoretically re-sort a tree that has not rebuilt yet.
    """
    visual = _visual_items_for(collection, parent=parent)
    if visual:
        # Keep child-collection rows from 5.3 custom sort when the tree
        # snapshot only listed objects (object-data children are skipped).
        if parent is None:
            link_items = _materialize_top_level(collection, write_indices=False)
            cols = [e for e in link_items if e["kind"] == "collection"]
            if cols and not any(e["kind"] == "collection" for e in visual):
                # Tree walk lists objects only; 5.3 child collections stay
                # in front in their stored order (4.2/5.2 have none).
                visual = cols + visual
        return visual
    if parent is not None:
        items = _materialize_siblings(collection, parent, write_indices=False)
        if use_alpha:
            items = sorted(items, key=lambda e: _natural_sort_key(e["item"].name))
        elif outliner_needs_ucrt_qsort_compensation():
            items = _ucrt_all_equal_visual_items(items)
        return items
    items = _materialize_top_level(collection, write_indices=False)
    if use_alpha:
        items = _apply_alpha_visual_order(items)
    elif outliner_needs_ucrt_qsort_compensation():
        # No live tree snapshot: infer the on-screen order from gobject
        # after Windows UCRT qsort (see outliner_needs_ucrt_qsort_compensation).
        items = _ucrt_all_equal_visual_items(items)
    return items


def displayed_names(collection, use_alpha=False, parent=None):
    """Display-row names; child collections are prefixed with 'COL:'."""
    names = []
    for e in displayed_items(collection, use_alpha=use_alpha, parent=parent):
        if e["kind"] == "collection":
            names.append("COL:" + e["item"].name)
        else:
            names.append(e["item"].name)
    return names


def _move_one(identities, target, direction):
    """Move `target` one displayed row, or to the end of the list. No wrap.

    `identities` and `target` are the item objects (Object or Collection).
    Returns (new_list, reason, moved_count).
    """
    new = list(identities)
    try:
        i = next(n for n, x in enumerate(new) if x == target)
    except StopIteration:
        return new, "not_in_list", 0
    n = len(new)
    if direction == "DOWN":
        if i >= n - 1:
            return new, "already_at_end", 0
        new[i], new[i + 1] = new[i + 1], new[i]
        return new, "ok", 1
    if direction == "UP":
        if i <= 0:
            return new, "already_at_end", 0
        new[i], new[i - 1] = new[i - 1], new[i]
        return new, "ok", 1
    if direction == "TOP":
        if i == 0:
            return new, "already_at_end", 0
        item = new.pop(i)
        new.insert(0, item)
        return new, "ok", 1
    if direction == "BOTTOM":
        if i == n - 1:
            return new, "already_at_end", 0
        item = new.pop(i)
        new.append(item)
        return new, "ok", 1
    return new, "ok", 0



# ---------------------------------------------------------------------------
# Windows Blender 5.2 (and 4.2) Outliner qsort compensation
#
# When use_sort_alpha is off, Blender 5.2 outliner_build_tree calls
# outliner_collections_children_sort, which qsort()s each object list with
# treesort_child_not_in_collection. That comparator returns 0 for every
# in-collection object, so qsort is asked to "sort" equal keys while
# "respecting the original order" (see the comment in outliner_tree.cc).
#
# qsort is not required to be stable:
#   - glibc (Linux): merge sort in practice, order preserved. Our 5.2.5
#     tests therefore see visual == list(collection.objects).
#   - Microsoft UCRT (Windows Blender): official qsort.cpp uses shortsort
#     (selection-sort of the max) when n <= 8. For all-equal keys, max is
#     always the first element and is swapped to the end on each pass, so
#     the array is LEFT-ROTATED by 1. Example: writing
#     [Light, Cube, Camera] is drawn as [Cube, Camera, Light] — Cube appears
#     not to move, and Light/Camera swap. For n >= 9 the introsort path
#     leaves an all-equal array unchanged.
#
# Blender 5.3 replaced this with std::stable_sort by sort_index (CUSTOM)
# or no extra sort (NONE). No compensation there.
# ---------------------------------------------------------------------------

# UCRT qsort.cpp CUTOFF: arrays of this length or shorter use shortsort.
_UCRT_QSORT_CUTOFF = 8


def outliner_needs_ucrt_qsort_compensation():
    """True on Windows Blender before 5.3, where sort-off uses unstable qsort."""
    if sys.platform != "win32":
        return False
    ver = getattr(bpy.app, "version", (0, 0, 0))
    return tuple(ver[:2]) < (5, 3)


def _ucrt_all_equal_visual_items(items):
    """On-screen order UCRT qsort produces from this all-equal item list."""
    n = len(items)
    if n <= 1 or n > _UCRT_QSORT_CUTOFF:
        return items
    return items[1:] + items[:1]


def gobject_link_order_to_realize_visual(objects):
    """collection.objects order to write so the Windows 5.2 Outliner shows `objects`.

    Inverse of UCRT shortsort's all-equal permutation (right-rotate by 1
    for 2..8 items). On Linux / Blender 5.3+ this is a no-op.
    """
    objs = list(objects)
    if not outliner_needs_ucrt_qsort_compensation():
        return objs
    n = len(objs)
    if n <= 1 or n > _UCRT_QSORT_CUTOFF:
        return objs
    return objs[-1:] + objs[:-1]


def _apply_object_link_order(collection, new_objects):
    """Unlink and relink so the Outliner will display new_objects.

    Relinking resets sort_index on Blender 5.3, so callers must rewrite
    indices afterwards. Other collection memberships are left alone.
    On Windows Blender 5.2 / 4.2, the link order is compensated for
    UCRT qsort (see gobject_link_order_to_realize_visual).
    Returns True if the link order changed.
    """
    new_objects = gobject_link_order_to_realize_visual(new_objects)
    current = list(collection.objects)
    if current == list(new_objects):
        return False
    if set(current) != set(new_objects) or len(current) != len(new_objects):
        return False
    for obj in current:
        collection.objects.unlink(obj)
    try:
        for obj in new_objects:
            collection.objects.link(obj)
    except Exception:
        already = {o for o in collection.objects}
        for obj in current:
            if obj not in already:
                try:
                    collection.objects.link(obj)
                except Exception:
                    pass
        raise
    return True


def _restore_selection(view_layer, selected, active):
    if view_layer is None:
        return
    for obj in list(view_layer.objects):
        try:
            obj.select_set(obj in selected)
        except Exception:
            pass
    if active is not None:
        try:
            view_layer.objects.active = active
        except Exception:
            pass


def context_active_object(context):
    """The highlighted (active) object — this is what Alt+Up/Down moves."""
    vl = getattr(context, "view_layer", None)
    if vl is not None and getattr(vl.objects, "active", None) is not None:
        return vl.objects.active
    active = getattr(context, "active_object", None)
    if isinstance(active, bpy.types.Object):
        return active
    return None


def context_selected_objects(context):
    """Objects selected in the Outliner (selected_ids) or the 3D View."""
    result = []
    seen = set()
    ids = getattr(context, "selected_ids", None)
    if ids:
        for item in ids:
            if isinstance(item, bpy.types.Object):
                key = item.as_pointer()
                if key not in seen:
                    seen.add(key)
                    result.append(item)
    if not result:
        for obj in context.selected_objects:
            key = obj.as_pointer()
            if key not in seen:
                seen.add(key)
                result.append(obj)
    if not result:
        active = context_active_object(context)
        if active is not None:
            result.append(active)
    return result


def _preferred_collections(context):
    cols = []
    col = getattr(context, "collection", None)
    if col is not None:
        cols.append(col)
    vl = getattr(context, "view_layer", None)
    if vl is not None and vl.active_layer_collection is not None:
        active = vl.active_layer_collection.collection
        if active not in cols:
            cols.append(active)
    return cols


def group_objects_by_collection(context, objects):
    """Return [(collection, [objects])] for direct memberships."""
    remaining = list(objects)
    groups = []
    for col in _preferred_collections(context):
        group = [o for o in remaining if _object_in_collection(col, o)]
        if group:
            groups.append((col, group))
            remaining = [o for o in remaining if o not in group]
    leftover = {}
    leftover_order = []
    for obj in remaining:
        users = list(obj.users_collection)
        if not users:
            continue
        col = users[0]
        if col not in leftover:
            leftover[col] = []
            leftover_order.append(col)
        leftover[col].append(obj)
    for col in leftover_order:
        groups.append((col, leftover[col]))
    return groups


def _all_sibling_groups(collection, extra=None):
    groups = list(extra or [])
    have = {p for p, _ in groups}
    for obj, _w in _object_entries(collection):
        if _is_nested_child(obj, collection) and obj.parent not in have:
            groups.append(
                (obj.parent, _materialize_siblings(collection, obj.parent, write_indices=False))
            )
            have.add(obj.parent)
    return groups


def _flat_objects_from_display(collection, top_items, sibling_groups):
    """Object link order matching the displayed top-level list.

    Nested children stay immediately after their parent, in sibling order.
    """
    sibling_map = {parent: [e["item"] for e in items] for parent, items in sibling_groups}
    children_of = {}
    for obj, _w in _object_entries(collection):
        if _is_nested_child(obj, collection):
            children_of.setdefault(obj.parent, []).append(obj)
    flat = []
    placed = set()
    for entry in top_items:
        if entry["kind"] != "object":
            continue
        obj = entry["item"]
        flat.append(obj)
        placed.add(obj)
        kids = sibling_map.get(obj)
        if kids is None:
            kids = children_of.get(obj, [])
        for ch in kids:
            if ch not in placed:
                flat.append(ch)
                placed.add(ch)
    for obj, _w in _object_entries(collection):
        if obj not in placed:
            flat.append(obj)
    return flat


def _rewrite_indices_after_relink(collection, top_items, sibling_groups):
    """collection_objects wrappers are new after relink; rewrite indices by item."""
    obj_wrap = {obj: wrapper for obj, wrapper in _object_entries(collection)}
    child_wrap = {child: wrapper for child, wrapper in _child_collection_entries(collection)}
    for i, entry in enumerate(top_items):
        if entry["kind"] == "object":
            w = obj_wrap.get(entry["item"])
        else:
            w = child_wrap.get(entry["item"])
        entry["wrapper"] = w
        _set_sort_index(w, i)
    for parent, items in sibling_groups:
        for i, entry in enumerate(items):
            w = obj_wrap.get(entry["item"])
            entry["wrapper"] = w
            _set_parented_sort_index(w, i)


def _persist_display(collection, top_items, sibling_groups, view_layer, saved_sel, saved_active):
    """Write displayed order to link order + sort_index, then restore selection."""
    groups = _all_sibling_groups(collection, sibling_groups)
    new_flat = _flat_objects_from_display(collection, top_items, groups)
    _apply_object_link_order(collection, new_flat)
    _rewrite_indices_after_relink(collection, top_items, groups)
    _restore_selection(view_layer, saved_sel, saved_active)


def _resolve_target(collection, selected_objects, view_layer, active):
    """The single object that will move: the active (highlighted) one.

    The operator always passes `active`. Core callers may pass a one-object
    list and omit `active`; that object is used, so a stale view-layer
    active does not steal the move.
    """
    if active is not None and _object_in_collection(collection, active):
        return active
    in_col = [o for o in selected_objects if _object_in_collection(collection, o)]
    if len(in_col) == 1:
        return in_col[0]
    if view_layer is not None:
        vl_active = view_layer.objects.active
        if vl_active is not None and _object_in_collection(collection, vl_active):
            return vl_active
    return None


def reorder_objects_in_collection(collection, selected_objects, direction, view_layer=None, use_alpha=False, active=None):
    """Move the active object one displayed row inside `collection`.

    Leftover multi-selection is ignored. Alt+Down / Alt+Up swap with the
    next / previous displayed row (object or, on 5.3+, a child collection).
    Stops at the first or last row; no wrap-around. Parenting and other
    collection memberships are preserved. If use_alpha is True, start from
    the Outliner's alphabetical visual order so turning sort off does not
    jump the list, then persist the result.
    """
    target = _resolve_target(collection, selected_objects, view_layer, active)
    if target is None:
        return {"changed": False, "reason": "not_in_collection", "moved": 0}

    vl = view_layer
    saved_sel = set()
    saved_active = None
    if vl is not None:
        saved_sel = {o for o in vl.objects if o.select_get()}
        saved_active = vl.objects.active

    sibling_move = _is_nested_child(target, collection)
    parent = target.parent if sibling_move else None
    items = displayed_items(collection, use_alpha=use_alpha, parent=parent)
    identities = [e["item"] for e in items]
    new_ids, reason, moved = _move_one(identities, target, direction)
    if reason == "not_in_list":
        return {"changed": False, "reason": "not_in_collection", "moved": 0}

    if new_ids == identities and not use_alpha:
        return {"changed": False, "reason": "already_at_end", "moved": 0}

    id_index = {e["item"]: e for e in items}
    new_items = [id_index[i] for i in new_ids]

    if sibling_move:
        top_items = displayed_items(collection, use_alpha=use_alpha, parent=None)
        # Even when starting from alpha, top-level rows must be persisted so
        # turning sort off keeps the same visual list around the siblings.
        sibling_groups = [(parent, new_items)]
        _persist_display(collection, top_items, sibling_groups, vl, saved_sel, saved_active)
    else:
        _persist_display(collection, new_items, [], vl, saved_sel, saved_active)

    if moved == 0:
        return {"changed": True, "reason": "synced_alpha", "moved": 0}
    return {"changed": True, "reason": "ok", "moved": moved}


def tag_outliner_redraw(context):
    """Force every Outliner area to redraw so the new order is visible."""
    wm = getattr(context, "window_manager", None)
    windows = list(wm.windows) if wm is not None else []
    if not windows and getattr(context, "window", None) is not None:
        windows = [context.window]
    for win in windows:
        screen = getattr(win, "screen", None)
        if screen is None:
            continue
        for area in screen.areas:
            if area.type == "OUTLINER":
                area.tag_redraw()


def force_outliner_tree_rebuild(context):
    """Synchronously rebuild the Outliner tree so it matches gobject.

    area.tag_redraw() only marks the region dirty; the tree is still the
    previous order until the next draw. The next Alt+Down can fire first
    (keymap repeat). wm.redraw_timer(DRAW_WIN_SWAP) forces that draw now.
    Also syncs view_layer.object bases, which lag collection.objects
    immediately after unlink/link.
    """
    vl = getattr(context, "view_layer", None)
    if vl is not None:
        try:
            vl.update()
        except Exception:
            pass
    tag_outliner_redraw(context)
    try:
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
    except Exception:
        pass


def ensure_outliner_manual_sort(context):
    """Turn off alphabetical Outliner sort so the new order is visible.

    Blender 5.3+: SpaceOutliner.sort_method ('ALPHA' -> 'CUSTOM').
    4.2–5.2: SpaceOutliner.use_sort_alpha = False.
    Returns a list of human-readable change notes.
    """
    notes = []
    wm = getattr(context, "window_manager", None)
    windows = list(wm.windows) if wm is not None else []
    if not windows and getattr(context, "window", None) is not None:
        windows = [context.window]
    for win in windows:
        screen = win.screen
        if screen is None:
            continue
        for area in screen.areas:
            if area.type != "OUTLINER":
                continue
            for space in area.spaces:
                if space.type != "OUTLINER":
                    continue
                if hasattr(space, "sort_method"):
                    if space.sort_method == "ALPHA":
                        space.sort_method = "CUSTOM"
                        notes.append(T("Turned off alphabetical sort to change the order"))
                else:
                    for attr in ("use_sort_alpha", "use_sort_alphabetically"):
                        if hasattr(space, attr) and getattr(space, attr):
                            setattr(space, attr, False)
                            notes.append(T("Turned off alphabetical sort to change the order"))
                            break
            area.tag_redraw()
    return list(dict.fromkeys(notes))




def _position_phrase(context, obj):
    """' (Camera is 2 of 3 in Collection)' or empty."""
    if obj is None:
        return ""
    groups = group_objects_by_collection(context, [obj])
    if not groups:
        return ""
    collection, _g = groups[0]
    parent = obj.parent if _is_nested_child(obj, collection) else None
    names_ = displayed_names(collection, use_alpha=False, parent=parent)
    if obj.name not in names_:
        return T(" (%(obj)s in %(col)s)") % {"obj": obj.name, "col": collection.name}
    i = names_.index(obj.name) + 1
    # Include the actual top-to-bottom list so "already at the end" is
    # unambiguous (e.g. factory Cube+Circle+Sphere is visually
    # "Circle, Cube, Sphere" with Sphere last, not Cube below Sphere).
    return T(" (%(obj)s is %(i)d of %(n)d in %(col)s: %(names)s)") % {
        "obj": obj.name, "i": i, "n": len(names_), "col": collection.name, "names": ", ".join(names_),
    }


def _status(msg):
    """Status-bar text that always names this add-on version once."""
    if msg.startswith(VERSION_LABEL):
        return msg
    return VERSION_LABEL + ": " + msg


def find_smart_home_view_copies():
    """Every smart_home_view*.py on Blender's add-on search path (duplicates included)."""
    found = []
    seen = set()
    paths = list(bpy.utils.script_paths())
    try:
        user = bpy.utils.user_resource("SCRIPTS")
        if user:
            paths.append(user)
    except Exception:
        pass
    for root in paths:
        for folder in (os.path.join(root, "addons"), os.path.join(root, "addons_core"), root):
            if not os.path.isdir(folder):
                continue
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                low = name.lower()
                if not (low.startswith("smart_home_view") and (low.endswith(".py") or os.path.isdir(os.path.join(folder, name)))):
                    continue
                path = os.path.realpath(os.path.join(folder, name))
                if path in seen:
                    continue
                seen.add(path)
                ver = None
                if path.endswith(".py"):
                    try:
                        with open(path, "r", encoding="utf-8") as fh:
                            head = fh.read(4000)
                        import re as _re
                        m = _re.search(r'"version"\s*:\s*\(([^)]+)\)', head)
                        if m:
                            ver = m.group(1)
                    except Exception:
                        pass
                found.append({"path": path, "name": name, "version": ver})
    return found


def duplicate_object_order_keymaps():
    """Count registered outliner.object_order items (more than 8 means a leftover register)."""
    n = 0
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return 0
    for cfg in wm.keyconfigs:
        for km in cfg.keymaps:
            for kmi in km.keymap_items:
                if kmi.idname == "outliner.object_order":
                    n += 1
    return n



class SMART_HOME_VIEW_Preferences(bpy.types.AddonPreferences):
    bl_idname = "smart_home_view"

    ui_language: ui_language_prop()

    def draw(self, context):
        layout = self.layout
        layout.label(text=VERSION_LABEL, translate=False)
        layout.prop(self, "ui_language")
        copies = find_smart_home_view_copies()
        if len(copies) > 1:
            box = layout.box()
            box.label(text=T("Warning: more than one Smart Home View file is installed."), icon="ERROR", translate=False)
            for c in copies:
                box.label(text=c["path"] + ((T("  (version %s)") % c["version"]) if c["version"] else ""), translate=False)
            box.label(text=T("Disable/remove the older copy and restart Blender."), translate=False)


class OUTLINER_OT_object_order(bpy.types.Operator):
    bl_idname = "outliner.object_order"
    bl_label = "Move in Outliner"
    bl_description = "Move the active object one row up or down (or to the top/bottom) in the Outliner collection list"
    bl_options = {"REGISTER", "UNDO"}

    direction: bpy.props.EnumProperty(
        name="Direction",
        items=(
            ("UP", "Up", "Move the active object up one row"),
            ("DOWN", "Down", "Move the active object down one row"),
            ("TOP", "To Top", "Move the active object to the top"),
            ("BOTTOM", "To Bottom", "Move the active object to the bottom"),
        ),
        default="UP",
    )

    @classmethod
    def poll(cls, context):
        return context_active_object(context) is not None or bool(context_selected_objects(context))

    def execute(self, context):
        vl = getattr(context, "view_layer", None)
        active = context_active_object(context)
        if active is None:
            self.report({"WARNING"}, _status(T("No active object")))
            return {"CANCELLED"}

        # Read the on-screen Outliner tree BEFORE turning sort off or
        # relinking, so a stale tree (user-visible order != gobject) is
        # what we move in.
        begin_outliner_visual_snapshot(context)
        try:
            # Snapshot the visible (alphabetical) order before turning sort off,
            # then persist that order and apply the move so the list does not jump.
            # The tree snapshot, when present, already is that visible order.
            use_alpha = outliner_alpha_sort_on(context)
            sort_notes = ensure_outliner_manual_sort(context)
            if sort_notes:
                sort_notes = [T("Turned off alphabetical sort to change the order")]

            groups = group_objects_by_collection(context, [active])
            if not groups:
                self.report({"WARNING"}, _status(T("Active object is not in a collection")))
                force_outliner_tree_rebuild(context)
                return {"CANCELLED"}

            changed = False
            moved = 0
            synced = False
            already = 0
            for collection, group in groups:
                result = reorder_objects_in_collection(
                    collection, group, self.direction, view_layer=vl, use_alpha=use_alpha, active=active,
                )
                if result["changed"]:
                    changed = True
                    moved += result["moved"]
                    if result["reason"] == "synced_alpha":
                        synced = True
                elif result["reason"] == "already_at_end":
                    already += 1

            # Drop the stale-tree cache, then force a real rebuild so the
            # pixels and the next key-repeat see the order we just wrote.
            end_outliner_visual_snapshot()
            force_outliner_tree_rebuild(context)
        finally:
            end_outliner_visual_snapshot()

        if not changed:
            if sort_notes:
                self.report({"INFO"}, _status(sort_notes[0]))
                return {"FINISHED"}
            ends = {
                "UP": "Already at the top",
                "DOWN": "Already at the bottom",
                "TOP": "Already at the top",
                "BOTTOM": "Already at the bottom",
            }
            detail = _position_phrase(context, active)
            base = T(ends.get(self.direction, "Order unchanged"))
            self.report({"INFO"}, _status(base + detail))
            return {"CANCELLED"}

        if synced and moved == 0:
            msg = sort_notes[0] if sort_notes else T("Outliner order updated")
        else:
            verb = {
                "UP": "up",
                "DOWN": "down",
                "TOP": "to the top",
                "BOTTOM": "to the bottom",
            }[self.direction]
            msg = T("Moved %d object(s) " + verb) % moved
            if sort_notes:
                msg += " · " + sort_notes[0]
        self.report({"INFO"}, _status(msg))
        return {"FINISHED"}


def outliner_object_menu(self, context):
    layout = self.layout
    layout.separator()
    layout.label(text=VERSION_LABEL, translate=False)
    op = layout.operator(OUTLINER_OT_object_order.bl_idname, text=T("Move Up"), icon="TRIA_UP", translate=False)
    op.direction = "UP"
    op = layout.operator(OUTLINER_OT_object_order.bl_idname, text=T("Move Down"), icon="TRIA_DOWN", translate=False)
    op.direction = "DOWN"
    op = layout.operator(OUTLINER_OT_object_order.bl_idname, text=T("Move to Top"), icon="TRIA_UP_BAR", translate=False)
    op.direction = "TOP"
    op = layout.operator(OUTLINER_OT_object_order.bl_idname, text=T("Move to Bottom"), icon="TRIA_DOWN_BAR", translate=False)
    op.direction = "BOTTOM"


addon_keymaps = []

# Outliner: Alt+Up/Down = one step, Ctrl+Alt+Up/Down = top/bottom.
# Verified against the full default keymap (generate_keymaps, 3157 items):
# these combos are free in the Outliner, Window, Screen, and 3D View maps.
# (File Browser Alt+Up and Font Alt+Up/Down live in other editors only.
#  Walk Modal binds arrow RELEASE with any=True only while walking.)
_OUTLINER_ORDER_KEYS = (
    # (direction, type, ctrl, alt)
    ("UP", "UP_ARROW", False, True),
    ("DOWN", "DOWN_ARROW", False, True),
    ("TOP", "UP_ARROW", True, True),
    ("BOTTOM", "DOWN_ARROW", True, True),
)


classes = (
    VIEW3D_OT_smart_home_view,
    OUTLINER_OT_object_order,
    SMART_HOME_VIEW_Preferences,
)


def register():
    i18n_register_classes(classes)
    bpy.types.VIEW3D_MT_view.append(menu_func)
    bpy.types.OUTLINER_MT_object.append(outliner_object_menu)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km_view = kc.keymaps.new(name="3D View", space_type="VIEW_3D")
        kmi = km_view.keymap_items.new(
            VIEW3D_OT_smart_home_view.bl_idname, "ACCENT_GRAVE", "PRESS", alt=True,
        )
        addon_keymaps.append((km_view, kmi))
        km_out = kc.keymaps.new(name="Outliner", space_type="OUTLINER")
        for km in (km_out, km_view):
            for direction, key, ctrl, alt in _OUTLINER_ORDER_KEYS:
                kmi = km.keymap_items.new(
                    OUTLINER_OT_object_order.bl_idname,
                    key,
                    "PRESS",
                    ctrl=ctrl,
                    alt=alt,
                    repeat=True,
                    head=True,
                )
                kmi.properties.direction = direction
                addon_keymaps.append((km, kmi))
    copies = find_smart_home_view_copies()
    if len(copies) > 1:
        print(VERSION_LABEL + ": WARNING: multiple Smart Home View files found:")
        for c in copies:
            print("   ", c["path"], c.get("version"))
        print("    Disable the extra copy or Blender may keep running the old one.")
    n = duplicate_object_order_keymaps()
    if n > 8:
        print(VERSION_LABEL + f": WARNING: {n} outliner.object_order keymap items "
              "(a leftover register from another copy?). Restart Blender after removing extras.")


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    bpy.types.OUTLINER_MT_object.remove(outliner_object_menu)
    bpy.types.VIEW3D_MT_view.remove(menu_func)
    i18n_unregister_classes(classes)


if __name__ == "__main__":
    register()
