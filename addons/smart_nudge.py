# SPDX-License-Identifier: GPL-3.0-or-later
"""Smart Nudge: move the selection with the arrow keys in the 3D Viewport."""

bl_info = {
    "name": "Smart Nudge",
    "author": "bang ki (kibang)",
    "version": (1, 1, 6),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Smart Nudge; Arrow keys in the 3D View",
    "description": (
        "Move the selection with the arrow keys in the 3D Viewport, along the "
        "nearest world axis of the current view. Shift = large step, Ctrl = fine. "
        "PageUp/PageDown move straight toward/away from the current view along the "
        "true view depth (not snapped to a world axis; not a scene camera). When nothing is "
        "selected (or the mouse is in another editor), arrows still step frames. "
        "Does not use Alt (so it will not clash with Smart Home View)."
    ),
    "category": "3D View",
}

import bpy
import bmesh
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    PointerProperty,
)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup
from mathutils import Vector


_ADDON_ID = __name__ if __name__ != "__main__" else "smart_nudge"

# ---------------------------------------------------------------------------
# Language: Korean / English UI  (언어: 한국어 / 영어)
# ---------------------------------------------------------------------------
# Auto (default): Korean when Blender's interface language is Korean (with
# "Translate Interface" on), English otherwise. The add-on preferences can
# force English or 한국어. Text drawn in panels, menus and messages switches
# immediately; class-level text (operator / panel names, property names and
# tooltips) is re-registered automatically about a second after a change.

_I18N_CTX = "SmartNudge"  # own translation context: Blender's catalog never re-translates our text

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
    "Step": "기본",
    "Distance for a plain arrow key, in meters": "방향키만 눌렀을 때 이동 거리 (미터)",
    "Shift (Large)": "Shift (크게)",
    "Distance for Shift + arrow, in meters": "Shift + 방향키 이동 거리 (미터)",
    "Ctrl (Fine)": "Ctrl (미세)",
    "Distance for Ctrl + arrow, in meters": "Ctrl + 방향키 이동 거리 (미터)",
    "Enable": "사용",
    "On: arrow keys nudge the selection in the 3D View. Off: arrows revert to Blender defaults (frame / keyframe stepping)":
        "켜면: 3D 뷰에서 방향키로 선택한 것을 이동. 끄면: 방향키가 블렌더 기본 동작(프레임 / 키프레임 이동)으로 돌아감",
    "Move the selection by a fixed step: arrows along the nearest world axis, PageUp/PageDown along the true view depth":
        "선택한 것을 정해진 거리만큼 이동: 방향키는 가장 가까운 월드 축으로, PageUp/PageDown은 실제 화면 깊이 방향으로",
    "Direction": "방향",
    "Step Size": "이동 단계",
    "Left": "왼쪽", "Against the view's right axis": "화면 오른쪽 축의 반대 방향",
    "Right": "오른쪽", "Along the view's right axis": "화면 오른쪽 축 방향",
    "Up": "위", "Along the view's up axis": "화면 위쪽 축 방향",
    "Down": "아래", "Against the view's up axis": "화면 위쪽 축의 반대 방향",
    "Toward View": "화면 쪽으로", "Toward the camera (PageUp)": "보는 쪽으로 가까이 (PageUp)",
    "Away from View": "화면 안쪽으로", "Away from the camera (PageDown)": "보는 쪽에서 멀리 (PageDown)",
    "Normal": "기본", "Plain arrow: default 0.1 m": "방향키만: 기본 0.1 m",
    "Large": "크게", "Shift + arrow: default 1.0 m": "Shift + 방향키: 기본 1.0 m",
    "Fine": "미세", "Ctrl + arrow: default 0.01 m": "Ctrl + 방향키: 기본 0.01 m",
    # Reports
    "No 3D view": "3D 뷰가 없어요",
    "No selected vertices": "선택한 점이 없어요",
    "Nothing to move": "이동할 게 없어요",
    "Nudge %s  %s": "이동 %s  %s",
    # Panel
    "Settings unavailable": "설정을 불러올 수 없어요",
    "Shift": "Shift 크게",
    "Ctrl": "Ctrl 미세",
    "Shortcuts": "단축키",
    "Arrow : nudge": "방향키 : 이동",
    "Shift + Arrow : large": "Shift + 방향키 : 크게",
    "Ctrl + Arrow : fine": "Ctrl + 방향키 : 미세",
    "toward view (screen side)": "가까이 (화면 쪽)",
    "away from view (into screen)": "멀리 (화면 안쪽)",
    "Arrows: snap to nearest X/Y/Z axis": "방향키: 가장 가까운 X/Y/Z 축에 스냅",
    "No selection: arrows step frames": "선택 없을 땐 방향키 = 프레임 이동",
}


# Keymaps we own, as (KeyMap, KeyMapItem) pairs.
addon_keymaps = []

# 6 directions x 3 step sizes. No Alt combos (Smart Home View uses Alt+Up/Down).
_KEY_DIRECTIONS = (
    ("LEFT", "LEFT_ARROW"),
    ("RIGHT", "RIGHT_ARROW"),
    ("UP", "UP_ARROW"),
    ("DOWN", "DOWN_ARROW"),
    ("IN", "PAGE_UP"),      # toward the camera
    ("OUT", "PAGE_DOWN"),   # away from the camera
)
_STEP_MODS = (
    # (step id, shift, ctrl)
    ("NORMAL", False, False),
    ("LARGE", True, False),
    ("FINE", False, True),
)

_AXIS_LABELS = (
    (Vector((1.0, 0.0, 0.0)), "+X"),
    (Vector((-1.0, 0.0, 0.0)), "-X"),
    (Vector((0.0, 1.0, 0.0)), "+Y"),
    (Vector((0.0, -1.0, 0.0)), "-Y"),
    (Vector((0.0, 0.0, 1.0)), "+Z"),
    (Vector((0.0, 0.0, -1.0)), "-Z"),
)


# ---------------------------------------------------------------------------
# View-axis mapping (pure functions, safe to unit-test without a 3D region)
# ---------------------------------------------------------------------------

def snap_to_world_axis(vec):
    """Snap a vector to the nearest world axis, keeping its sign.

    Ties prefer X, then Y, then Z.
    """
    if vec.length_squared == 0.0:
        return Vector((1.0, 0.0, 0.0))
    x, y, z = vec.x, vec.y, vec.z
    ax, ay, az = abs(x), abs(y), abs(z)
    if ax >= ay and ax >= az:
        return Vector((1.0 if x >= 0.0 else -1.0, 0.0, 0.0))
    if ay >= az:
        return Vector((0.0, 1.0 if y >= 0.0 else -1.0, 0.0))
    return Vector((0.0, 0.0, 1.0 if z >= 0.0 else -1.0))


def view_depth_vector(rotation):
    """True view-depth unit vector pointing toward the viewer (not snapped).

    `rotation` is RegionView3D.view_rotation (view/camera space -> world).
    Camera +Z points toward the camera / the viewer.
    """
    vec = rotation @ Vector((0.0, 0.0, 1.0))
    if vec.length_squared == 0.0:
        return Vector((0.0, 0.0, 1.0))
    return vec.normalized()


def axes_from_view_rotation(rotation):
    """Return (right, up, toward_camera) unit vectors.

    `rotation` is RegionView3D.view_rotation (view/camera space -> world).
    Camera +X is right, +Y is up, +Z points toward the camera / the viewer.

    right and up are snapped to the nearest world axis (arrow keys).
    toward_camera is the true view-depth vector (PageUp / PageDown).
    """
    right = snap_to_world_axis(rotation @ Vector((1.0, 0.0, 0.0)))
    up = snap_to_world_axis(rotation @ Vector((0.0, 1.0, 0.0)))
    toward = view_depth_vector(rotation)
    return right, up, toward


def axis_name(vec, direction=None):
    """Label for a movement vector.

    Returns '+X', '-Y', ... when `vec` is aligned to a world axis.
    On an angled view, PageUp / PageDown use 'View +' / 'View -'.
    Never returns '?'.
    """
    if vec is not None and vec.length_squared > 0.0:
        unit = vec.normalized()
        snapped = snap_to_world_axis(unit)
        if (unit - snapped).length <= 1e-5:
            for axis, name in _AXIS_LABELS:
                if snapped.dot(axis) > 0.5:
                    return name
    if direction == "IN":
        return "View +"
    if direction == "OUT":
        return "View -"
    return "View"


def mapping_rows(rotation):
    """Axis mapping as three (left, right) pairs of (key_icon, key_text, axis).

    Left / Down / PgDn are the negative sides of right / up / toward-view.
    """
    right, up, toward = axes_from_view_rotation(rotation)
    return (
        (
            ("EVENT_LEFT_ARROW", "", axis_name(-right)),
            ("EVENT_RIGHT_ARROW", "", axis_name(right)),
        ),
        (
            ("EVENT_DOWN_ARROW", "", axis_name(-up)),
            ("EVENT_UP_ARROW", "", axis_name(up)),
        ),
        (
            ("EVENT_PAGEDOWN", "PgDn", axis_name(-toward, "OUT")),
            ("EVENT_PAGEUP", "PgUp", axis_name(toward, "IN")),
        ),
    )


def mapping_text(rotation):
    """Compact readable map, e.g. '← -X | → +X / ↓ -Z | ↑ +Z / PgDn +Y | PgUp -Y'."""
    parts = []
    labels = (("←", "→"), ("↓", "↑"), ("PgDn", "PgUp"))
    for (l, r), (lk, rk) in zip(mapping_rows(rotation), labels):
        parts.append(f"{lk} {l[2]}  |  {rk} {r[2]}")
    return "  /  ".join(parts)


def world_delta_from_view(rotation, direction, amount):
    """World-space translation for a nudge direction and step length."""
    right, up, toward = axes_from_view_rotation(rotation)
    if direction == "RIGHT":
        return right * amount
    if direction == "LEFT":
        return -right * amount
    if direction == "UP":
        return up * amount
    if direction == "DOWN":
        return -up * amount
    if direction == "IN":
        return toward * amount
    if direction == "OUT":
        return -toward * amount
    return Vector((0.0, 0.0, 0.0))


def meters_to_blender_units(scene, meters):
    """Convert a distance in meters to Blender units, honoring unit scale.

    With the default unit scale of 1.0, 1 Blender unit = 1 meter.
    """
    scale = 1.0
    if scene is not None:
        scale = getattr(scene.unit_settings, "scale_length", 1.0) or 1.0
    return meters / scale


# ---------------------------------------------------------------------------
# Settings (addon preferences when enabled, WindowManager fallback otherwise)
# ---------------------------------------------------------------------------

def _update_enabled(self, context):
    set_keymaps_active(bool(self.enabled))


def _step_normal():
    return FloatProperty(
        name="Step",
        description="Distance for a plain arrow key, in meters",
        default=0.1,
        min=1e-6,
        soft_min=0.001,
        soft_max=10.0,
        precision=4,
        unit="LENGTH",
    )


def _step_large():
    return FloatProperty(
        name="Shift (Large)",
        description="Distance for Shift + arrow, in meters",
        default=1.0,
        min=1e-6,
        soft_min=0.01,
        soft_max=100.0,
        precision=4,
        unit="LENGTH",
    )


def _step_fine():
    return FloatProperty(
        name="Ctrl (Fine)",
        description="Distance for Ctrl + arrow, in meters",
        default=0.01,
        min=1e-6,
        soft_min=0.0001,
        soft_max=1.0,
        precision=5,
        unit="LENGTH",
    )


class SMARTNUDGE_Preferences(AddonPreferences):
    bl_idname = _ADDON_ID

    enabled: BoolProperty(
        name="Enable",
        description=(
            "On: arrow keys nudge the selection in the 3D View. "
            "Off: arrows revert to Blender defaults (frame / keyframe stepping)"
        ),
        default=True,
        update=_update_enabled,
    )
    step_normal: _step_normal()
    step_large: _step_large()
    step_fine: _step_fine()
    ui_language: ui_language_prop()

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "ui_language")
        layout.prop(self, "enabled")
        col = layout.column(align=True)
        col.enabled = bool(self.enabled)
        col.prop(self, "step_normal")
        col.prop(self, "step_large")
        col.prop(self, "step_fine")


class SMARTNUDGE_Settings(PropertyGroup):
    enabled: BoolProperty(
        name="Enable",
        description=(
            "On: arrow keys nudge the selection in the 3D View. "
            "Off: arrows revert to Blender defaults (frame / keyframe stepping)"
        ),
        default=True,
        update=_update_enabled,
    )
    step_normal: _step_normal()
    step_large: _step_large()
    step_fine: _step_fine()


def get_settings(context=None):
    """Addon preferences if this addon is enabled, else the WindowManager copy."""
    context = context or bpy.context
    addons = getattr(getattr(context, "preferences", None), "addons", None)
    if addons is not None:
        for name in (_ADDON_ID, "smart_nudge"):
            addon = addons.get(name)
            if addon is not None and getattr(addon, "preferences", None) is not None:
                if hasattr(addon.preferences, "enabled"):
                    return addon.preferences
    wm = getattr(context, "window_manager", None)
    if wm is not None and hasattr(wm, "smart_nudge"):
        return wm.smart_nudge
    return None


def step_meters(settings, step_id):
    if settings is None:
        return {"NORMAL": 0.1, "LARGE": 1.0, "FINE": 0.01}.get(step_id, 0.1)
    if step_id == "LARGE":
        return float(settings.step_large)
    if step_id == "FINE":
        return float(settings.step_fine)
    return float(settings.step_normal)


# ---------------------------------------------------------------------------
# Apply a world-space translation
# ---------------------------------------------------------------------------

def _view_rotation(context):
    region_data = getattr(context, "region_data", None)
    if region_data is None:
        space = getattr(context, "space_data", None)
        region_data = getattr(space, "region_3d", None)
    if region_data is None:
        area = getattr(context, "area", None)
        if area is not None and getattr(area, "type", None) == "VIEW_3D" and area.spaces:
            space = area.spaces.active if getattr(area.spaces, "active", None) else area.spaces[0]
            region_data = getattr(space, "region_3d", None)
    if region_data is None:
        return None
    return region_data.view_rotation.copy()


def translate_objects_world(objects, world_delta):
    """Move objects by a world-space delta, honoring location locks and parents."""
    moved = 0
    dx, dy, dz = world_delta.x, world_delta.y, world_delta.z
    for ob in objects:
        if getattr(ob, "library", None) is not None:
            continue
        delta = Vector((
            0.0 if ob.lock_location[0] else dx,
            0.0 if ob.lock_location[1] else dy,
            0.0 if ob.lock_location[2] else dz,
        ))
        if delta.length_squared == 0.0:
            continue
        # matrix_world assignment keeps parented local location correct.
        mw = ob.matrix_world.copy()
        mw.translation += delta
        ob.matrix_world = mw
        moved += 1
    return moved


def translate_edit_verts_world(objects, world_delta):
    """Move selected vertices of mesh objects that are in edit mode."""
    moved = 0
    for ob in objects:
        if ob.type != "MESH" or getattr(ob, "library", None) is not None:
            continue
        lin = ob.matrix_world.inverted().to_3x3()
        local_delta = lin @ world_delta
        if local_delta.length_squared == 0.0:
            continue
        bm = bmesh.from_edit_mesh(ob.data)
        count = 0
        for v in bm.verts:
            if v.select:
                v.co += local_delta
                count += 1
        if count:
            bmesh.update_edit_mesh(ob.data)
            moved += count
    return moved


def _movable_in_object_mode(context):
    return bool(getattr(context, "selected_objects", None))


def _movable_in_edit_mesh(context):
    objs = getattr(context, "objects_in_mode", None) or []
    for ob in objs:
        if ob.type != "MESH":
            continue
        bm = bmesh.from_edit_mesh(ob.data)
        if any(v.select for v in bm.verts):
            return True
    return False


# ---------------------------------------------------------------------------
# Operator
# ---------------------------------------------------------------------------

class VIEW3D_OT_smart_nudge(Operator):
    bl_idname = "view3d.smart_nudge"
    bl_label = "Smart Nudge"
    bl_description = (
        "Move the selection by a fixed step: arrows along the nearest world axis, "
        "PageUp/PageDown along the true view depth"
    )
    bl_options = {"REGISTER", "UNDO"}

    direction: EnumProperty(
        name="Direction",
        items=(
            ("LEFT", "Left", "Against the view's right axis"),
            ("RIGHT", "Right", "Along the view's right axis"),
            ("UP", "Up", "Along the view's up axis"),
            ("DOWN", "Down", "Against the view's up axis"),
            ("IN", "Toward View", "Toward the camera (PageUp)"),
            ("OUT", "Away from View", "Away from the camera (PageDown)"),
        ),
        default="RIGHT",
    )
    step: EnumProperty(
        name="Step Size",
        items=(
            ("NORMAL", "Normal", "Plain arrow: default 0.1 m"),
            ("LARGE", "Large", "Shift + arrow: default 1.0 m"),
            ("FINE", "Fine", "Ctrl + arrow: default 0.01 m"),
        ),
        default="NORMAL",
    )

    @classmethod
    def poll(cls, context):
        settings = get_settings(context)
        if settings is not None and not settings.enabled:
            return False
        # Only the 3D View's WINDOW region (not the N-panel, header, or other editors).
        # When this fails, Blender falls through to screen.frame_offset / keyframe_jump.
        area = getattr(context, "area", None)
        if area is None or area.type != "VIEW_3D":
            return False
        region = getattr(context, "region", None)
        if region is not None and region.type != "WINDOW":
            return False
        if _view_rotation(context) is None:
            return False
        mode = getattr(context, "mode", "")
        if mode == "EDIT_MESH":
            return _movable_in_edit_mesh(context)
        if mode == "OBJECT":
            return _movable_in_object_mode(context)
        return False

    def execute(self, context):
        rotation = _view_rotation(context)
        if rotation is None:
            self.report({"WARNING"}, T("No 3D view"))
            return {"CANCELLED"}
        settings = get_settings(context)
        amount = meters_to_blender_units(
            context.scene, step_meters(settings, self.step)
        )
        delta = world_delta_from_view(rotation, self.direction, amount)
        if delta.length_squared == 0.0:
            return {"CANCELLED"}

        mode = getattr(context, "mode", "")
        if mode == "EDIT_MESH":
            objs = list(getattr(context, "objects_in_mode", None) or [])
            moved = translate_edit_verts_world(objs, delta)
            if not moved:
                self.report({"WARNING"}, T("No selected vertices"))
                return {"CANCELLED"}
        else:
            moved = translate_objects_world(context.selected_objects, delta)
            if not moved:
                self.report({"WARNING"}, T("Nothing to move"))
                return {"CANCELLED"}

        axis = axis_name(delta.normalized(), self.direction)
        self.report({"INFO"}, T("Nudge %s  %s") % (axis, f"{amount:g}"))
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

class VIEW3D_PT_smart_nudge(Panel):
    bl_label = "Smart Nudge"
    bl_idname = "VIEW3D_PT_smart_nudge"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Smart Nudge"

    def draw(self, context):
        layout = self.layout
        settings = get_settings(context)
        if settings is None:
            layout.label(text=T("Settings unavailable"), translate=False)
            return

        layout.prop(settings, "enabled", text=T("Enable"), translate=False)
        col = layout.column(align=True)
        col.enabled = bool(settings.enabled)
        col.prop(settings, "step_normal", text=T("Step"), translate=False)
        col.prop(settings, "step_large", text=T("Shift"), translate=False)
        col.prop(settings, "step_fine", text=T("Ctrl"), translate=False)

        help_box = layout.box()
        help_box.label(text=T("Shortcuts"), translate=False)
        col = help_box.column(align=True)
        col.label(text=T("Arrow : nudge"), translate=False)
        col.label(text=T("Shift + Arrow : large"), translate=False)
        col.label(text=T("Ctrl + Arrow : fine"), translate=False)
        # Page-key icons replace the "PgUp :" / "PgDn :" prefix so the row
        # still fits a standard N-panel width.
        col.label(text=T("toward view (screen side)"), icon="EVENT_PAGEUP", translate=False)
        col.label(text=T("away from view (into screen)"), icon="EVENT_PAGEDOWN", translate=False)
        col.label(text=T("Arrows: snap to nearest X/Y/Z axis"), translate=False)
        col.label(text=T("No selection: arrows step frames"), translate=False)


# ---------------------------------------------------------------------------
# Keymaps
# ---------------------------------------------------------------------------

def set_keymaps_active(active):
    for _km, kmi in addon_keymaps:
        try:
            kmi.active = bool(active)
        except ReferenceError:
            pass


# "3D View" alone is not enough: Blender binds Left/Right/Up/Down on the
# "Frames" keymap (screen.frame_offset / screen.keyframe_jump), which is
# active in every editor including the 3D View and wins over an add-on
# keymap of the same keys in "3D View". Registering on "Frames" (plus the
# mode maps) lets our poll run first: when it fails, frame stepping still
# works. No Alt combos — Smart Home View uses Alt+Up/Down.
_KEYMAP_SPECS = (
    ("3D View", {"space_type": "VIEW_3D"}),
    ("Frames", {"space_type": "EMPTY"}),
    ("Object Mode", {"space_type": "EMPTY"}),
    ("Mesh", {"space_type": "EMPTY"}),
)


def register_keymaps():
    unregister_keymaps()
    kc = bpy.context.window_manager.keyconfigs.addon
    if not kc:
        return
    settings = get_settings()
    active = True if settings is None else bool(settings.enabled)
    for name, kwargs in _KEYMAP_SPECS:
        km = kc.keymaps.new(name=name, **kwargs)
        for direction, key in _KEY_DIRECTIONS:
            for step, shift, ctrl in _STEP_MODS:
                kmi = km.keymap_items.new(
                    VIEW3D_OT_smart_nudge.bl_idname,
                    key,
                    "PRESS",
                    shift=shift,
                    ctrl=ctrl,
                    alt=False,
                    repeat=True,
                    head=True,
                )
                kmi.properties.direction = direction
                kmi.properties.step = step
                kmi.active = active
                addon_keymaps.append((km, kmi))


def unregister_keymaps():
    for km, kmi in addon_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    addon_keymaps.clear()


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

classes = (
    SMARTNUDGE_Preferences,
    SMARTNUDGE_Settings,
    VIEW3D_OT_smart_nudge,
    VIEW3D_PT_smart_nudge,
)


def register():
    i18n_register_classes(classes)
    bpy.types.WindowManager.smart_nudge = PointerProperty(type=SMARTNUDGE_Settings)
    register_keymaps()


def unregister():
    unregister_keymaps()
    if hasattr(bpy.types.WindowManager, "smart_nudge"):
        del bpy.types.WindowManager.smart_nudge
    i18n_unregister_classes(classes)


if __name__ == "__main__":
    register()
