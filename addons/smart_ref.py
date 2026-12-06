# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "Smart Ref",
    "author": "bang ki (kibang)",
    "version": (1, 2, 1),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Smart Ref; Add > Image > Smart Ref",
    "description": "Place 1-view through 6-view reference sheets (single image, row, or 2-row grid) as Front/Right/Back/Left/Top/Bottom image empties, aligned at the floor and centered, one empty per view.",
    "category": "3D View",
}

import math
import os

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from mathutils import Euler

try:
    import numpy as np
except ImportError:  # pragma: no cover - Blender 4.2+ ships numpy
    np = None

_ADDON_ID = __name__ if __name__ != "__main__" else "smart_ref"


# ---------------------------------------------------------------------------
# Language: Korean / English UI  (언어: 한국어 / 영어)
# ---------------------------------------------------------------------------
# Auto (default): Korean when Blender's interface language is Korean (with
# "Translate Interface" on), English otherwise. The add-on preferences can
# force English or 한국어. Text drawn in panels, menus and messages switches
# immediately; class-level text (operator / panel names, property names and
# tooltips) is re-registered automatically about a second after a change.

_I18N_CTX = "SmartRef"  # own translation context: Blender's catalog never re-translates our text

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
    # View-order layouts
    "Front, Right, Back, Left": "정면, 오른쪽, 뒤, 왼쪽",
    "4-view T-turnaround (default)": "4면 T자 턴어라운드 (기본)",
    "Front, Right, Back, Left, Top": "정면, 오른쪽, 뒤, 왼쪽, 위",
    "5-view row: Front, Right, Back, Left, Top": "5면 한 줄: 정면, 오른쪽, 뒤, 왼쪽, 위",
    "Front, Right, Back, Left, Top, Bottom": "정면, 오른쪽, 뒤, 왼쪽, 위, 아래",
    "6-view row: Front, Right, Back, Left, Top, Bottom": "6면 한 줄: 정면, 오른쪽, 뒤, 왼쪽, 위, 아래",
    "Grid 3x2 (Front/Right/Back + Left/Top/Bottom)": "3x2 격자 (정면/오른쪽/뒤 + 왼쪽/위/아래)",
    "2-row grid: Front, Right, Back on top; Left, Top, Bottom below": "2줄 격자: 윗줄 정면, 오른쪽, 뒤 / 아랫줄 왼쪽, 위, 아래",
    "Grid 2x2 (Front/Right + Back/Left)": "2x2 격자 (정면/오른쪽 + 뒤/왼쪽)",
    "2-row grid: Front, Right on top; Back, Left below": "2줄 격자: 윗줄 정면, 오른쪽 / 아랫줄 뒤, 왼쪽",
    "Front, Side, Back (mirror Left)": "정면, 옆, 뒤 (왼쪽은 반전)",
    "3-panel sheet; the side panel is used for Right and flipped for Left (4 empties)": "3칸 시트. 옆면 그림을 오른쪽에 쓰고, 좌우 반전해서 왼쪽에도 씀 (엠프티 4개)",
    "Front, Side (mirror Left)": "정면, 옆 (왼쪽은 반전)",
    "2-panel sheet; the side panel is used for Right and flipped for Left (3 empties)": "2칸 시트. 옆면 그림을 오른쪽에 쓰고, 좌우 반전해서 왼쪽에도 씀 (엠프티 3개)",
    "Front (1-view)": "정면 (1면)",
    "Single Front image; no panel split. Floor at Z=0, facing Numpad 1": "정면 그림 한 장, 나누지 않음. 바닥 Z=0, 넘패드 1 방향",
    "Back (1-view)": "뒤 (1면)",
    "Single Back image; no panel split. Floor at Z=0, facing Ctrl+Numpad 1": "뒷면 그림 한 장, 나누지 않음. 바닥 Z=0, Ctrl+넘패드 1 방향",
    "Right (1-view)": "오른쪽 (1면)",
    "Single Right image; no panel split. Floor at Z=0, facing Numpad 3": "오른쪽 그림 한 장, 나누지 않음. 바닥 Z=0, 넘패드 3 방향",
    "Left (1-view)": "왼쪽 (1면)",
    "Single Left image; no panel split. Floor at Z=0, facing Ctrl+Numpad 3": "왼쪽 그림 한 장, 나누지 않음. 바닥 Z=0, Ctrl+넘패드 3 방향",
    "Top (1-view)": "위 (1면)",
    "Single Top image; no panel split. Centered on XY at Z=0, facing Numpad 7": "위에서 본 그림 한 장, 나누지 않음. XY 가운데, Z=0, 넘패드 7 방향",
    "Bottom (1-view)": "아래 (1면)",
    "Single Bottom image; no panel split. Centered on XY at Z=0, facing Ctrl+Numpad 7": "아래에서 본 그림 한 장, 나누지 않음. XY 가운데, Z=0, Ctrl+넘패드 7 방향",
    "Front + Right (2-view)": "정면 + 오른쪽 (2면)",
    "Horizontal 2-panel sheet: Front, Right": "가로 2칸 시트: 정면, 오른쪽",
    "Front + Left (2-view)": "정면 + 왼쪽 (2면)",
    "Horizontal 2-panel sheet: Front, Left": "가로 2칸 시트: 정면, 왼쪽",
    "Front + Back (2-view)": "정면 + 뒤 (2면)",
    "Horizontal 2-panel sheet: Front, Back": "가로 2칸 시트: 정면, 뒤",
    "Right + Left (2-view)": "오른쪽 + 왼쪽 (2면)",
    "Horizontal 2-panel sheet: Right, Left": "가로 2칸 시트: 오른쪽, 왼쪽",
    "Top + Bottom (2-view)": "위 + 아래 (2면)",
    "Horizontal 2-panel sheet: Top, Bottom. Both centered on XY at Z=0": "가로 2칸 시트: 위, 아래. 둘 다 XY 가운데, Z=0",
    "Front + Right + Back (3-view)": "정면 + 오른쪽 + 뒤 (3면)",
    "Horizontal 3-panel sheet: Front, Right, Back": "가로 3칸 시트: 정면, 오른쪽, 뒤",
    "Front + Left + Back (3-view)": "정면 + 왼쪽 + 뒤 (3면)",
    "Horizontal 3-panel sheet: Front, Left, Back": "가로 3칸 시트: 정면, 왼쪽, 뒤",
    "Front + Right + Top (3-view)": "정면 + 오른쪽 + 위 (3면)",
    "Horizontal 3-panel sheet: Front, Right, Top": "가로 3칸 시트: 정면, 오른쪽, 위",
    # Properties
    "View Order": "뷰 순서",
    "How the views are arranged in the sheet (1-view through 6-view, or a 2-row grid), left to right": "시트에 그림이 놓인 순서 (1면~6면 또는 2줄 격자), 왼쪽에서 오른쪽으로",
    "Background Threshold": "배경 구분 강도",
    "How different a pixel must be from the border color to count as the character (0 = pick up faint edges, 1 = only strong contrast)": "테두리 색과 얼마나 달라야 캐릭터로 볼지 (0 = 흐린 가장자리도 잡음, 1 = 대비가 강한 부분만)",
    "Target Height": "목표 키",
    "Height of the tallest detected character, in metres. All views share this scale": "찾은 캐릭터 중 가장 큰 캐릭터의 키 (미터). 모든 뷰가 같은 배율을 씀",
    "Depth Offset": "뒤로 띄우기",
    "How far behind the model each reference sits, along that view's axis": "각 참고 그림을 그 뷰 방향으로 모델 뒤에 얼마나 떨어뜨릴지",
    "Opacity": "불투명도",
    "Reference image opacity": "참고 그림의 불투명도",
    "Transparent Background": "배경 투명하게",
    "Punch the detected background out of each crop so the viewport grid shows through": "찾은 배경을 잘라내서 뷰포트 격자가 비쳐 보이게 함",
    "Only in Axis View": "축 뷰에서만 보기",
    "Hide a reference unless the viewport is looking straight at it (front ref in front/back views, and so on)": "뷰포트가 그 그림을 똑바로 볼 때만 보임 (정면 그림은 정면/뒤 뷰에서만, 나머지도 같은 방식)",
    "Padding": "여백",
    "Extra margin around each character, as a fraction of its size": "캐릭터 둘레에 줄 여백 (캐릭터 크기 대비 비율)",
    "Image": "이미지",
    # Operators / panel
    "Create Front/Right/Back/Left/Top/Bottom reference empties from a 1- to 6-view sheet, feet on the floor, centered": "1~6면 시트로 정면/오른쪽/뒤/왼쪽/위/아래 참고 엠프티를 만듦. 발은 바닥에, 가운데 정렬",
    "Smart Ref from Selected": "선택한 이미지로 Smart Ref",
    "Use the image on the selected Image Empty (or the active image datablock) as the turnaround sheet": "선택한 이미지 엠프티(또는 활성 이미지)의 그림을 턴어라운드 시트로 사용",
    "Create from Image File": "이미지 파일로 만들기",
    "Create from Selected Empty": "선택한 엠프티로 만들기",
    "Language / 언어": "Language / 언어",
    # Messages
    "Smart Ref: %s  (split: %s, %d views)": "Smart Ref: %s  (나누기: %s, %d면)",
    "Select an Image Empty, or an image in the Image Editor.": "이미지 엠프티를 선택하거나, 이미지 에디터에서 이미지를 여세요.",
    "Smart Ref needs numpy (bundled with Blender 4.2+).": "Smart Ref는 numpy가 필요해요 (블렌더 4.2 이상에 포함).",
    "Image '%s' has no pixels (missing file?). Pack it or pick a valid path.": "이미지 '%s'에 픽셀이 없어요 (파일이 없나요?). 팩하거나 올바른 경로를 고르세요.",
    "Image '%s' is missing. Its path is: %s": "이미지 '%s'를 찾을 수 없어요. 경로: %s",
    "No image file selected.": "이미지 파일을 고르지 않았어요.",
    "Image file not found: %s": "이미지 파일이 없어요: %s",
    "Expected %d views, detected %d. Try a different threshold or layout.": "%d면이 필요한데 %d개만 찾았어요. 배경 구분 강도나 뷰 순서를 바꿔 보세요.",
}


# ---------------------------------------------------------------------------
# View layouts
# ---------------------------------------------------------------------------

# Each entry: (id, label, description, unique source slots in sheet order)
# Unique slot names are what we crop from the sheet, left to right.
LAYOUTS = {
    "FRONT_RIGHT_BACK_LEFT": {
        "label": "Front, Right, Back, Left",
        "description": "4-view T-turnaround (default)",
        "slots": ("FRONT", "RIGHT", "BACK", "LEFT"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("BACK", "BACK", False),
            ("LEFT", "LEFT", False),
        ),
    },
    "FRONT_RIGHT_BACK_LEFT_TOP": {
        "label": "Front, Right, Back, Left, Top",
        "description": "5-view row: Front, Right, Back, Left, Top",
        "slots": ("FRONT", "RIGHT", "BACK", "LEFT", "TOP"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("BACK", "BACK", False),
            ("LEFT", "LEFT", False),
            ("TOP", "TOP", False),
        ),
    },
    "FRONT_RIGHT_BACK_LEFT_TOP_BOTTOM": {
        "label": "Front, Right, Back, Left, Top, Bottom",
        "description": "6-view row: Front, Right, Back, Left, Top, Bottom",
        "slots": ("FRONT", "RIGHT", "BACK", "LEFT", "TOP", "BOTTOM"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("BACK", "BACK", False),
            ("LEFT", "LEFT", False),
            ("TOP", "TOP", False),
            ("BOTTOM", "BOTTOM", False),
        ),
    },
    "GRID_3X2_FRBLTB": {
        "label": "Grid 3x2 (Front/Right/Back + Left/Top/Bottom)",
        "description": "2-row grid: Front, Right, Back on top; Left, Top, Bottom below",
        "slots": ("FRONT", "RIGHT", "BACK", "LEFT", "TOP", "BOTTOM"),
        "rows": (("FRONT", "RIGHT", "BACK"), ("LEFT", "TOP", "BOTTOM")),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("BACK", "BACK", False),
            ("LEFT", "LEFT", False),
            ("TOP", "TOP", False),
            ("BOTTOM", "BOTTOM", False),
        ),
    },
    "GRID_2X2_FRBL": {
        "label": "Grid 2x2 (Front/Right + Back/Left)",
        "description": "2-row grid: Front, Right on top; Back, Left below",
        "slots": ("FRONT", "RIGHT", "BACK", "LEFT"),
        "rows": (("FRONT", "RIGHT"), ("BACK", "LEFT")),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("BACK", "BACK", False),
            ("LEFT", "LEFT", False),
        ),
    },
    "FRONT_SIDE_BACK": {
        "label": "Front, Side, Back (mirror Left)",
        "description": "3-panel sheet; the side panel is used for Right and flipped for Left (4 empties)",
        "slots": ("FRONT", "SIDE", "BACK"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "SIDE", False),
            ("BACK", "BACK", False),
            ("LEFT", "SIDE", True),
        ),
    },
    "FRONT_SIDE": {
        "label": "Front, Side (mirror Left)",
        "description": "2-panel sheet; the side panel is used for Right and flipped for Left (3 empties)",
        "slots": ("FRONT", "SIDE"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "SIDE", False),
            ("LEFT", "SIDE", True),
        ),
    },
    # --- 1-view (single image, no panel split) ---
    "SINGLE_FRONT": {
        "label": "Front (1-view)",
        "description": "Single Front image; no panel split. Floor at Z=0, facing Numpad 1",
        "slots": ("FRONT",),
        "outputs": (("FRONT", "FRONT", False),),
    },
    "SINGLE_BACK": {
        "label": "Back (1-view)",
        "description": "Single Back image; no panel split. Floor at Z=0, facing Ctrl+Numpad 1",
        "slots": ("BACK",),
        "outputs": (("BACK", "BACK", False),),
    },
    "SINGLE_RIGHT": {
        "label": "Right (1-view)",
        "description": "Single Right image; no panel split. Floor at Z=0, facing Numpad 3",
        "slots": ("RIGHT",),
        "outputs": (("RIGHT", "RIGHT", False),),
    },
    "SINGLE_LEFT": {
        "label": "Left (1-view)",
        "description": "Single Left image; no panel split. Floor at Z=0, facing Ctrl+Numpad 3",
        "slots": ("LEFT",),
        "outputs": (("LEFT", "LEFT", False),),
    },
    "SINGLE_TOP": {
        "label": "Top (1-view)",
        "description": "Single Top image; no panel split. Centered on XY at Z=0, facing Numpad 7",
        "slots": ("TOP",),
        "outputs": (("TOP", "TOP", False),),
        "plan_at_origin": True,
    },
    "SINGLE_BOTTOM": {
        "label": "Bottom (1-view)",
        "description": "Single Bottom image; no panel split. Centered on XY at Z=0, facing Ctrl+Numpad 7",
        "slots": ("BOTTOM",),
        "outputs": (("BOTTOM", "BOTTOM", False),),
        "plan_at_origin": True,
    },
    # --- 2-view (horizontal 2-panel split) ---
    "FRONT_RIGHT": {
        "label": "Front + Right (2-view)",
        "description": "Horizontal 2-panel sheet: Front, Right",
        "slots": ("FRONT", "RIGHT"),
        "outputs": (("FRONT", "FRONT", False), ("RIGHT", "RIGHT", False)),
    },
    "FRONT_LEFT": {
        "label": "Front + Left (2-view)",
        "description": "Horizontal 2-panel sheet: Front, Left",
        "slots": ("FRONT", "LEFT"),
        "outputs": (("FRONT", "FRONT", False), ("LEFT", "LEFT", False)),
    },
    "FRONT_BACK": {
        "label": "Front + Back (2-view)",
        "description": "Horizontal 2-panel sheet: Front, Back",
        "slots": ("FRONT", "BACK"),
        "outputs": (("FRONT", "FRONT", False), ("BACK", "BACK", False)),
    },
    "RIGHT_LEFT": {
        "label": "Right + Left (2-view)",
        "description": "Horizontal 2-panel sheet: Right, Left",
        "slots": ("RIGHT", "LEFT"),
        "outputs": (("RIGHT", "RIGHT", False), ("LEFT", "LEFT", False)),
    },
    "TOP_BOTTOM": {
        "label": "Top + Bottom (2-view)",
        "description": "Horizontal 2-panel sheet: Top, Bottom. Both centered on XY at Z=0",
        "slots": ("TOP", "BOTTOM"),
        "outputs": (("TOP", "TOP", False), ("BOTTOM", "BOTTOM", False)),
        "plan_at_origin": True,
    },
    # --- 3-view (horizontal 3-panel split) ---
    "FRONT_RIGHT_BACK": {
        "label": "Front + Right + Back (3-view)",
        "description": "Horizontal 3-panel sheet: Front, Right, Back",
        "slots": ("FRONT", "RIGHT", "BACK"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("BACK", "BACK", False),
        ),
    },
    "FRONT_LEFT_BACK": {
        "label": "Front + Left + Back (3-view)",
        "description": "Horizontal 3-panel sheet: Front, Left, Back",
        "slots": ("FRONT", "LEFT", "BACK"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("LEFT", "LEFT", False),
            ("BACK", "BACK", False),
        ),
    },
    "FRONT_RIGHT_TOP": {
        "label": "Front + Right + Top (3-view)",
        "description": "Horizontal 3-panel sheet: Front, Right, Top",
        "slots": ("FRONT", "RIGHT", "TOP"),
        "outputs": (
            ("FRONT", "FRONT", False),
            ("RIGHT", "RIGHT", False),
            ("TOP", "TOP", False),
        ),
    },
}

OUTPUT_INDEX = {"FRONT": 1, "RIGHT": 2, "BACK": 3, "LEFT": 4, "TOP": 5, "BOTTOM": 6}
OUTPUT_LABEL = {"FRONT": "FRONT", "RIGHT": "RIGHT", "BACK": "BACK", "LEFT": "LEFT", "TOP": "TOP", "BOTTOM": "BOTTOM"}

# Image empty rotations so the picture faces the matching ortho view
# (Numpad 1 / 3 / Ctrl+1 / Ctrl+3). Local XY holds the image, +Y is up.
VIEW_ROTATION = {
    "FRONT": (math.pi / 2.0, 0.0, 0.0),
    "BACK": (math.pi / 2.0, 0.0, math.pi),
    "RIGHT": (math.pi / 2.0, 0.0, math.pi / 2.0),
    "LEFT": (math.pi / 2.0, 0.0, -math.pi / 2.0),
    # Top: image on the XY plane, facing +Z (Numpad 7).
    "TOP": (0.0, 0.0, 0.0),
    # Bottom: flipped around X so the image faces -Z (Ctrl+Numpad 7).
    "BOTTOM": (math.pi, 0.0, 0.0),
}

# Place the empty *behind* the character when looking from that view.
# Front view looks from +Y, so the front ref sits at -Y, etc.
VIEW_OFFSET_AXIS = {
    "FRONT": (0.0, -1.0, 0.0),
    "BACK": (0.0, 1.0, 0.0),
    "RIGHT": (-1.0, 0.0, 0.0),
    "LEFT": (1.0, 0.0, 0.0),
}

# Standing views used to compute a shared pixels-per-metre scale.
STANDING_SLOTS = frozenset(("FRONT", "RIGHT", "BACK", "LEFT", "SIDE"))
PLAN_VIEWS = frozenset(("TOP", "BOTTOM"))


def ref_location(view, depth_offset, target_height, plan_at_origin=False):
    """World location of a reference empty. Feet of standing views sit at z=0."""
    if view == "TOP":
        if plan_at_origin:
            # 1-view Top (and Top+Bottom sheets): sit on the XY plane at Z=0.
            return (0.0, 0.0, 0.0)
        # Behind the character from a top view (camera at +Z): below the feet.
        return (0.0, 0.0, -float(depth_offset))
    if view == "BOTTOM":
        if plan_at_origin:
            # 1-view Bottom (and Top+Bottom sheets): sit on the XY plane at Z=0.
            return (0.0, 0.0, 0.0)
        # Behind the character from a bottom view (camera at -Z): above the head.
        return (0.0, 0.0, float(target_height) + float(depth_offset))
    axis = VIEW_OFFSET_AXIS[view]
    return (axis[0] * depth_offset, axis[1] * depth_offset, 0.0)


# ---------------------------------------------------------------------------
# Detection (numpy, top-left origin, pixels as float RGBA 0-1)
# ---------------------------------------------------------------------------

def _require_numpy():
    if np is None:
        raise RuntimeError(T("Smart Ref needs numpy (bundled with Blender 4.2+)."))


def sample_background_color(rgba, border=8):
    """Median RGB of a border frame. rgba: (H, W, 4) float, y=0 at top."""
    h, w = rgba.shape[:2]
    b = max(1, min(int(border), h // 4, w // 4))
    strips = [
        rgba[:b, :, :3].reshape(-1, 3),
        rgba[-b:, :, :3].reshape(-1, 3),
        rgba[b:-b, :b, :3].reshape(-1, 3),
        rgba[b:-b, -b:, :3].reshape(-1, 3),
    ]
    border_px = np.concatenate(strips, axis=0)
    return np.median(border_px, axis=0)


def foreground_mask(rgba, bg_rgb, threshold):
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    dist = np.sqrt(((rgb - bg_rgb.reshape(1, 1, 3)) ** 2).sum(axis=2))
    return (dist >= float(threshold)) & (alpha > 0.1)


def _smooth_1d(values, radius):
    radius = max(1, int(radius))
    kernel = np.ones(radius * 2 + 1, dtype=np.float64)
    kernel /= kernel.size
    return np.convolve(values.astype(np.float64), kernel, mode="same")


def split_columns(mask, count):
    """Split a foreground mask into `count` left-to-right regions.

    Tries gap-finding on a vertical projection; falls back to equal widths.
    Returns (list[(x0, x1), ...], method_name).
    """
    h, w = mask.shape
    if count <= 1:
        return [(0, w)], "single"

    col_sum = mask.sum(axis=0).astype(np.float64)
    smooth = _smooth_1d(col_sum, max(2, w // 200))
    peak = float(smooth.max())
    if peak <= 1.0:
        eq = [(int(round(i * w / count)), int(round((i + 1) * w / count))) for i in range(count)]
        return eq, "equal"

    is_content = smooth >= max(1.0, peak * 0.02)
    regions = []
    i = 0
    while i < w:
        if is_content[i]:
            j = i + 1
            while j < w and is_content[j]:
                j += 1
            regions.append((i, j))
            i = j
        else:
            i += 1

    min_w = w / (count * 6.0)
    regions = [r for r in regions if (r[1] - r[0]) >= min_w]
    if len(regions) == count:
        return regions, "projection"
    if len(regions) > count:
        regions = sorted(regions, key=lambda r: r[1] - r[0], reverse=True)[:count]
        regions = sorted(regions, key=lambda r: r[0])
        return regions, "projection-topn"

    eq = [(int(round(i * w / count)), int(round((i + 1) * w / count))) for i in range(count)]
    return eq, "equal"


def split_rows(mask, count):
    """Split a foreground mask into `count` top-to-bottom bands (y0, y1)."""
    ranges, method = split_columns(mask.T, count)
    return ranges, "row-" + method


def trim_band_labels(mask, y0, y1, view_count):
    """Tighten a horizontal band by dropping small text blobs at its bottom."""
    h, w = mask.shape
    y0 = max(0, int(y0))
    y1 = min(h, int(y1))
    if y1 <= y0:
        return y0, y1
    sub = mask[y0:y1]
    _labels, comps = connected_components(sub)
    band_h = y1 - y0
    chars = []
    for c in comps.values():
        # comps are in band-local y
        if not _is_text_blob(c, band_h, w, max(1, view_count)):
            chars.append(c)
    if not chars:
        return y0, y1
    top = min(c[0] for c in chars)
    bot = max(c[2] for c in chars) + 1
    return y0 + int(top), y0 + int(bot)


def connected_components(mask):
    """4-connected component labels. Returns (label_image, comps).

    comps: id -> (ymin, xmin, ymax, xmax, area)  inclusive pixel bounds.
    """
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    parent = [0]

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    next_id = 1
    for y in range(h):
        row = mask[y]
        prev = labels[y - 1] if y else None
        lab = labels[y]
        for x in range(w):
            if not row[x]:
                continue
            up = prev[x] if prev is not None else 0
            left = lab[x - 1] if x else 0
            if up and left:
                lab[x] = up
                if up != left:
                    union(int(up), int(left))
            elif up:
                lab[x] = up
            elif left:
                lab[x] = left
            else:
                parent.append(next_id)
                lab[x] = next_id
                next_id += 1

    ys, xs = np.nonzero(labels)
    remap = {}
    nid = 1
    comps = {}
    out = np.zeros_like(labels)
    for y, x in zip(ys.tolist(), xs.tolist()):
        root = find(int(labels[y, x]))
        lid = remap.get(root)
        if lid is None:
            lid = nid
            remap[root] = lid
            nid += 1
            comps[lid] = [y, x, y, x, 1]
        else:
            c = comps[lid]
            if y < c[0]:
                c[0] = y
            if x < c[1]:
                c[1] = x
            if y > c[2]:
                c[2] = y
            if x > c[3]:
                c[3] = x
            c[4] += 1
        out[y, x] = lid
    return out, comps


def _is_text_blob(comp, image_h, image_w, view_count):
    ymin, xmin, ymax, xmax, area = comp
    height = ymax - ymin + 1
    in_bottom = ymin > image_h * 0.62
    small = area < (image_h * image_w) / (view_count * 20.0)
    short = height < image_h * 0.18
    return in_bottom and (small or short)


def pick_character(comps, x0, x1, image_h, image_w, view_count, mask):
    """Largest non-text blob whose center x falls in [x0, x1). Fallback: column fg."""
    cands = []
    for comp in comps.values():
        ymin, xmin, ymax, xmax, area = comp
        cx = (xmin + xmax) * 0.5
        if x0 <= cx < x1:
            cands.append(comp)

    chars = [c for c in cands if not _is_text_blob(c, image_h, image_w, view_count)]
    if not chars and cands:
        chars = [max(cands, key=lambda c: c[4])]

    if chars:
        c = max(chars, key=lambda c: c[4])
        ymin, xmin, ymax, xmax, _area = c
        return (int(xmin), int(ymin), int(xmax) + 1, int(ymax) + 1), "blob"

    # Fallback: all foreground in this column, ignoring the lower 20% (labels).
    y_cut = int(image_h * 0.80)
    sub = mask[:y_cut, x0:x1]
    ys, xs = np.nonzero(sub)
    if ys.size == 0:
        return (int(x0), 0, int(x1), int(image_h)), "column-empty"
    return (
        int(x0 + xs.min()),
        int(ys.min()),
        int(x0 + xs.max()) + 1,
        int(ys.max()) + 1,
    ), "column"


def _clamp_row_crops(views):
    """Stop neighboring crops in the same row from overlapping."""
    for i in range(1, len(views)):
        prev, cur = views[i - 1], views[i]
        mid = (prev["char"][2] + cur["char"][0]) // 2
        px0, py0, px1, py1 = prev["crop"]
        cx0, cy0, cx1, cy1 = cur["crop"]
        prev["crop"] = (px0, py0, min(px1, mid), py1)
        cur["crop"] = (max(cx0, mid), cy0, cx1, cy1)
    return views


def _clamp_band_crops(row_views):
    """Stop crops in stacked rows from crossing the mid-gap between bands."""
    if len(row_views) < 2:
        return
    # Mid y between the lowest feet of row i and the highest head of row i+1.
    for i in range(len(row_views) - 1):
        upper, lower = row_views[i], row_views[i + 1]
        max_feet = max(v["char"][3] for v in upper)
        min_head = min(v["char"][1] for v in lower)
        mid = (max_feet + min_head) // 2
        for v in upper:
            x0, y0, x1, y1 = v["crop"]
            v["crop"] = (x0, y0, x1, min(y1, mid))
        for v in lower:
            x0, y0, x1, y1 = v["crop"]
            v["crop"] = (x0, max(y0, mid), x1, y1)


def detect_views(rgba, view_count, threshold, pad_ratio=0.04, pad_min=8, row_counts=None, bg=None):
    """Detect one character bbox per cell in a turnaround sheet.

    rgba: (H, W, 4) float 0-1, y=0 at the top.
    row_counts: optional tuple of column counts per row, e.g. (3, 3) for a
    3x2 grid. When omitted (or a single row), the sheet is treated as one
    horizontal row of `view_count` views.
    Returns dict with bg, split method, and views: list of
      {char: (x0,y0,x1,y1), crop: (x0,y0,x1,y1), source, column}.
    Bounds are half-open, top-left origin.
    """
    _require_numpy()
    h, w = rgba.shape[:2]
    view_count = max(1, int(view_count))
    if bg is None:
        bg = sample_background_color(rgba)
    mask = foreground_mask(rgba, bg, threshold)

    if row_counts is not None:
        row_counts = tuple(int(n) for n in row_counts)
        if len(row_counts) <= 1:
            row_counts = None
        elif sum(row_counts) != view_count:
            # Prefer the explicit grid; view_count is only a fallback total.
            view_count = sum(row_counts)

    if row_counts and len(row_counts) > 1:
        bands, row_method = split_rows(mask, len(row_counts))
        tightened = []
        for (y0, y1), n_cols in zip(bands, row_counts):
            tightened.append(trim_band_labels(mask, y0, y1, n_cols))
        bands = tightened
        all_views = []
        methods = [row_method]
        row_groups = []
        for (y0, y1), n_cols in zip(bands, row_counts):
            y0 = max(0, int(y0))
            y1 = min(h, int(y1))
            if y1 <= y0:
                y0, y1 = 0, h
            band_rgba = rgba[y0:y1, :, :]
            sub = detect_views(
                band_rgba,
                n_cols,
                threshold,
                pad_ratio=pad_ratio,
                pad_min=pad_min,
                row_counts=None,
                bg=bg,
            )
            methods.append(sub["split"])
            group = []
            for v in sub["views"]:
                c, cr, col = v["char"], v["crop"], v["column"]
                shifted = {
                    "char": (c[0], c[1] + y0, c[2], c[3] + y0),
                    "crop": (cr[0], cr[1] + y0, cr[2], cr[3] + y0),
                    "source": v["source"],
                    "column": col,
                    "row": (y0, y1),
                }
                group.append(shifted)
                all_views.append(shifted)
            row_groups.append(group)
        _clamp_band_crops(row_groups)
        return {
            "bg": bg,
            "split": "+".join(methods),
            "threshold": float(threshold),
            "size": (w, h),
            "views": all_views,
            "bands": bands,
            "row_counts": row_counts,
        }

    columns, split_method = split_columns(mask, view_count)
    _labels, comps = connected_components(mask)

    views = []
    for col_i, (cx0, cx1) in enumerate(columns):
        char, source = pick_character(comps, cx0, cx1, h, w, view_count, mask)
        x0, y0, x1, y1 = char
        char_h = max(1, y1 - y0)
        char_w = max(1, x1 - x0)
        pad = max(int(pad_min), int(round(pad_ratio * max(char_h, char_w))))
        crop = (
            max(0, x0 - pad),
            max(0, y0 - pad),
            min(w, x1 + pad),
            min(h, y1 + pad),
        )
        views.append({
            "char": char,
            "crop": crop,
            "source": source,
            "column": (int(cx0), int(cx1)),
        })
    _clamp_row_crops(views)
    return {
        "bg": bg,
        "split": split_method,
        "threshold": float(threshold),
        "size": (w, h),
        "views": views,
    }


# ---------------------------------------------------------------------------
# Blender image helpers
# ---------------------------------------------------------------------------

def _pixels_top_origin(image):
    """Read a Blender image into (H, W, 4) float array, y=0 at top."""
    _require_numpy()
    w, h = int(image.size[0]), int(image.size[1])
    if w <= 0 or h <= 0:
        raise RuntimeError(
            T("Image '%s' has no pixels (missing file?). Pack it or pick a valid path.")
            % image.name
        )
    buf = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)  # Blender: y=0 at bottom
    return np.flipud(arr).copy()


def _make_packed_image(name, crop_top, dest_dir=None):
    """Create a packed PNG datablock from a top-origin RGBA crop (H, W, 4) float."""
    _require_numpy()
    h, w = crop_top.shape[:2]
    # Blender images are bottom-origin
    bottom = np.flipud(np.ascontiguousarray(crop_top, dtype=np.float32))
    if name in bpy.data.images:
        old = bpy.data.images[name]
        bpy.data.images.remove(old)
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "sRGB"
    flat = np.ascontiguousarray(bottom.reshape(-1))
    img.pixels.foreach_set(flat)
    img.pack()
    if dest_dir:
        os.makedirs(dest_dir, exist_ok=True)
        path = os.path.join(dest_dir, name + ".png")
        img.filepath_raw = path
        img.file_format = "PNG"
        try:
            img.save()
            img.pack()
        except Exception:
            # Unsaved blend or no write permission: packed data is enough.
            pass
    img.update()
    return img


def _transparent_background(crop, bg_rgb, threshold):
    dist = np.sqrt(((crop[:, :, :3] - bg_rgb.reshape(1, 1, 3)) ** 2).sum(axis=2))
    out = crop.copy()
    out[dist < float(threshold), 3] = 0.0
    return out


def _load_source_image(filepath=None, image=None):
    """Return a Blender image datablock for the given path or existing image."""
    if image is not None:
        if tuple(image.size) == (0, 0) and image.filepath:
            # Try to reload a missing-linked image.
            try:
                image.reload()
            except Exception:
                pass
        if tuple(image.size) == (0, 0):
            raise RuntimeError(
                T("Image '%s' is missing. Its path is: %s")
                % (image.name, image.filepath)
            )
        return image

    if not filepath:
        raise RuntimeError(T("No image file selected."))
    path = bpy.path.abspath(filepath)
    if not os.path.isfile(path):
        raise RuntimeError(T("Image file not found: %s") % path)
    # Reuse an already-loaded image with the same path when possible.
    for img in bpy.data.images:
        if bpy.path.abspath(img.filepath) == path and tuple(img.size) != (0, 0):
            return img
    return bpy.data.images.load(path, check_existing=True)


# ---------------------------------------------------------------------------
# Scene construction
# ---------------------------------------------------------------------------

COLLECTION_NAME = "References"


def _ensure_collection(context):
    if COLLECTION_NAME in bpy.data.collections:
        coll = bpy.data.collections[COLLECTION_NAME]
    else:
        coll = bpy.data.collections.new(COLLECTION_NAME)
    scene = context.scene
    # Link under the scene collection if it is not already in this scene.
    def _in_scene(collection, parent):
        if collection is parent:
            return True
        for child in parent.children:
            if _in_scene(collection, child):
                return True
        return False

    if not _in_scene(coll, scene.collection):
        try:
            scene.collection.children.link(coll)
        except RuntimeError:
            pass
    return coll


def _remove_existing_ref(coll, name):
    if name in bpy.data.objects:
        ob = bpy.data.objects[name]
        bpy.data.objects.remove(ob, do_unlink=True)


def _unlink_if_linked(coll, ob):
    try:
        if ob.name not in coll.objects:
            coll.objects.link(ob)
    except RuntimeError:
        pass


def _set_empty_display(ob, opacity, axis_aligned):
    if hasattr(ob, "empty_image_side"):
        ob.empty_image_side = "FRONT"
    if hasattr(ob, "empty_image_depth"):
        ob.empty_image_depth = "BACK"
    if hasattr(ob, "use_empty_image_alpha"):
        ob.use_empty_image_alpha = True
    # Object.color alpha drives the empty's transparency when use_empty_image_alpha
    # is on. Feature-detect other 4.2+ display flags.
    try:
        col = list(ob.color)
        col[3] = float(opacity)
        ob.color = col
    except Exception:
        pass
    if hasattr(ob, "show_empty_image_perspective"):
        ob.show_empty_image_perspective = False
    if hasattr(ob, "show_empty_image_orthographic"):
        ob.show_empty_image_orthographic = True
    if hasattr(ob, "show_empty_image_only_axis_aligned"):
        ob.show_empty_image_only_axis_aligned = bool(axis_aligned)


def create_ref_empty(
    context,
    name,
    image,
    view,
    char_bbox,
    crop_bbox,
    pixels_per_meter,
    depth_offset,
    opacity,
    axis_aligned,
    coll,
    target_height=2.0,
    plan_at_origin=False,
):
    """Create one Image Empty. char/crop bboxes are top-origin, half-open."""
    _remove_existing_ref(coll, name)

    crop_x0, crop_y0, crop_x1, crop_y1 = crop_bbox
    char_x0, char_y0, char_x1, char_y1 = char_bbox
    crop_w = max(1, crop_x1 - crop_x0)
    crop_h = max(1, crop_y1 - crop_y0)

    # Character center X, as a fraction of the crop, from the left.
    # Standing views pin the feet (bottom of the bbox) at z=0.
    # Top/Bottom views pin the character's bbox centre at X=0, Y=0.
    char_cx = (char_x0 + char_x1) * 0.5
    u = (char_cx - crop_x0) / float(crop_w)
    if view in PLAN_VIEWS:
        char_cy = (char_y0 + char_y1) * 0.5
        v = (crop_y1 - char_cy) / float(crop_h)
    else:
        feet_from_bottom = crop_y1 - char_y1  # padding under the feet (top-origin)
        v = feet_from_bottom / float(crop_h)

    width = crop_w / float(pixels_per_meter)
    # height is implied by the image aspect * empty_display_size (width)

    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = "IMAGE"
    ob.data = image
    ob.empty_display_size = width
    ob.empty_image_offset[0] = -float(u)
    ob.empty_image_offset[1] = -float(v)
    ob.rotation_euler = Euler(VIEW_ROTATION[view], "XYZ")
    ob.location = ref_location(
        view, depth_offset, target_height, plan_at_origin=plan_at_origin
    )
    ob.hide_select = True
    _set_empty_display(ob, opacity, axis_aligned)

    _unlink_if_linked(coll, ob)
    # In case it was auto-linked to the scene collection, leave it only in References.
    scene_coll = context.scene.collection
    if ob.name in scene_coll.objects and coll is not scene_coll:
        try:
            scene_coll.objects.unlink(ob)
        except RuntimeError:
            pass
    return ob


def build_refs(
    context,
    source_image,
    layout_id,
    threshold,
    target_height,
    depth_offset,
    opacity,
    transparent_bg,
    axis_aligned,
    pad_ratio=0.04,
    save_next_to_blend=True,
):
    layout = LAYOUTS[layout_id]
    slots = layout["slots"]
    outputs = layout["outputs"]
    rows = layout.get("rows")
    row_counts = tuple(len(r) for r in rows) if rows and len(rows) > 1 else None
    plan_at_origin = bool(layout.get("plan_at_origin"))

    rgba = _pixels_top_origin(source_image)
    detected = detect_views(
        rgba,
        view_count=len(slots),
        threshold=threshold,
        pad_ratio=pad_ratio,
        row_counts=row_counts,
    )
    views = detected["views"]
    if len(views) != len(slots):
        raise RuntimeError(
            T("Expected %d views, detected %d. Try a different threshold or layout.")
            % (len(slots), len(views))
        )

    slot_map = {}
    for slot_name, view in zip(slots, views):
        slot_map[slot_name] = view

    # Shared scale: tallest *standing* character bbox equals target_height metres.
    # Top/Bottom bboxes measure depth or width, not height, so they are ignored
    # when a standing view is available.
    standing_heights = []
    all_heights = []
    for slot_name, view in zip(slots, views):
        h_px = max(1, view["char"][3] - view["char"][1])
        all_heights.append(h_px)
        if slot_name in STANDING_SLOTS:
            standing_heights.append(h_px)
    pixels_per_meter = max(standing_heights or all_heights) / float(target_height)

    dest_dir = None
    if save_next_to_blend and bpy.data.filepath:
        dest_dir = os.path.join(os.path.dirname(bpy.path.abspath(bpy.data.filepath)), "smart_ref_images")

    coll = _ensure_collection(context)
    created = []
    bg = detected["bg"]

    for out_name, slot_name, flip in outputs:
        view = slot_map[slot_name]
        x0, y0, x1, y1 = view["crop"]
        crop = rgba[y0:y1, x0:x1, :].copy()
        char = view["char"]
        # Character bbox relative to the (possibly flipped) crop.
        rel_char = (
            char[0] - x0,
            char[1] - y0,
            char[2] - x0,
            char[3] - y0,
        )
        if flip:
            crop = np.fliplr(crop).copy()
            cw = x1 - x0
            rel_char = (cw - rel_char[2], rel_char[1], cw - rel_char[0], rel_char[3])
        if transparent_bg:
            crop = _transparent_background(crop, bg, threshold)

        img_name = "ref_%s" % out_name
        image = _make_packed_image(img_name, crop, dest_dir=dest_dir)
        # Pass bboxes in the crop's own pixel space (top-origin).
        crop_bbox = (0, 0, crop.shape[1], crop.shape[0])
        obj_name = "%02d_ref_%s" % (OUTPUT_INDEX[out_name], OUTPUT_LABEL[out_name])
        ob = create_ref_empty(
            context,
            obj_name,
            image,
            out_name,
            rel_char,
            crop_bbox,
            pixels_per_meter,
            depth_offset,
            opacity,
            axis_aligned,
            coll,
            target_height=target_height,
            plan_at_origin=plan_at_origin,
        )
        created.append(ob)

    return {
        "objects": created,
        "detected": detected,
        "pixels_per_meter": pixels_per_meter,
        "slots": slots,
        "split": detected["split"],
    }


# ---------------------------------------------------------------------------
# Shared operator properties
# ---------------------------------------------------------------------------

def _layout_items():
    items = []
    for i, (key, meta) in enumerate(LAYOUTS.items()):
        items.append((key, meta["label"], meta["description"], i))
    return items


LAYOUT_ITEMS = _layout_items()


class SMARTREF_PG_settings(bpy.types.PropertyGroup):
    layout: EnumProperty(
        name="View Order",
        description="How the views are arranged in the sheet (1-view through 6-view, or a 2-row grid), left to right",
        items=LAYOUT_ITEMS,
        default="FRONT_RIGHT_BACK_LEFT",
    )
    threshold: FloatProperty(
        name="Background Threshold",
        description="How different a pixel must be from the border color to count as the character (0 = pick up faint edges, 1 = only strong contrast)",
        default=0.09,
        min=0.0,
        max=1.0,
        step=1,
        precision=3,
    )
    target_height: FloatProperty(
        name="Target Height",
        description="Height of the tallest detected character, in metres. All views share this scale",
        default=2.0,
        min=0.01,
        soft_max=10.0,
        unit="LENGTH",
    )
    depth_offset: FloatProperty(
        name="Depth Offset",
        description="How far behind the model each reference sits, along that view's axis",
        default=1.5,
        min=0.0,
        soft_max=20.0,
        unit="LENGTH",
    )
    opacity: FloatProperty(
        name="Opacity",
        description="Reference image opacity",
        default=0.85,
        min=0.05,
        max=1.0,
    )
    transparent_bg: BoolProperty(
        name="Transparent Background",
        description="Punch the detected background out of each crop so the viewport grid shows through",
        default=True,
    )
    axis_aligned: BoolProperty(
        name="Only in Axis View",
        description="Hide a reference unless the viewport is looking straight at it (front ref in front/back views, and so on)",
        default=True,
    )
    pad_ratio: FloatProperty(
        name="Padding",
        description="Extra margin around each character, as a fraction of its size",
        default=0.04,
        min=0.0,
        max=0.25,
    )


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _copy_settings_to_op(op, settings):
    op.layout_id = settings.layout
    op.threshold = settings.threshold
    op.target_height = settings.target_height
    op.depth_offset = settings.depth_offset
    op.opacity = settings.opacity
    op.transparent_bg = settings.transparent_bg
    op.axis_aligned = settings.axis_aligned
    op.pad_ratio = settings.pad_ratio


def _operator_kwargs(op):
    return dict(
        layout_id=op.layout_id,
        threshold=op.threshold,
        target_height=op.target_height,
        depth_offset=op.depth_offset,
        opacity=op.opacity,
        transparent_bg=op.transparent_bg,
        axis_aligned=op.axis_aligned,
        pad_ratio=op.pad_ratio,
    )


class _SmartRefOpMixin:
    layout_id: EnumProperty(
        name="View Order",
        description="How the views are arranged in the sheet (1-view through 6-view, or a 2-row grid), left to right",
        items=LAYOUT_ITEMS,
        default="FRONT_RIGHT_BACK_LEFT",
    )
    threshold: FloatProperty(
        name="Background Threshold",
        default=0.09,
        min=0.0,
        max=1.0,
        step=1,
        precision=3,
    )
    target_height: FloatProperty(
        name="Target Height",
        default=2.0,
        min=0.01,
        soft_max=10.0,
        unit="LENGTH",
    )
    depth_offset: FloatProperty(
        name="Depth Offset",
        default=1.5,
        min=0.0,
        soft_max=20.0,
        unit="LENGTH",
    )
    opacity: FloatProperty(
        name="Opacity",
        default=0.85,
        min=0.05,
        max=1.0,
    )
    transparent_bg: BoolProperty(
        name="Transparent Background",
        default=True,
    )
    axis_aligned: BoolProperty(
        name="Only in Axis View",
        default=True,
    )
    pad_ratio: FloatProperty(
        name="Padding",
        default=0.04,
        min=0.0,
        max=0.25,
    )

    def _run(self, context, source_image):
        result = build_refs(
            context,
            source_image,
            save_next_to_blend=True,
            **_operator_kwargs(self),
        )
        names = ", ".join(ob.name for ob in result["objects"])
        self.report(
            {"INFO"},
            T("Smart Ref: %s  (split: %s, %d views)")
            % (names, result["split"], len(result["objects"])),
        )
        return {"FINISHED"}

    def _safe_run(self, context, source_image):
        try:
            return self._run(context, source_image)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class VIEW3D_OT_smart_ref(bpy.types.Operator, _SmartRefOpMixin):
    bl_idname = "view3d.smart_ref"
    bl_label = "Smart Ref"
    bl_description = "Create Front/Right/Back/Left/Top/Bottom reference empties from a 1- to 6-view sheet, feet on the floor, centered"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(name="Image", subtype="FILE_PATH")
    filter_glob: StringProperty(
        default="*.jpg;*.jpeg;*.png;*.tif;*.tiff;*.webp;*.bmp;*.tga",
        options={"HIDDEN"},
    )

    def invoke(self, context, event):
        settings = getattr(context.scene, "smart_ref", None)
        if settings is not None:
            _copy_settings_to_op(self, settings)
        # If a path was already passed in (script / redo), skip the browser.
        if self.filepath and os.path.isfile(bpy.path.abspath(self.filepath)):
            return self.execute(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            image = _load_source_image(filepath=self.filepath)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return self._safe_run(context, image)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "layout_id")
        layout.prop(self, "threshold")
        layout.prop(self, "target_height")
        layout.prop(self, "depth_offset")
        layout.prop(self, "opacity")
        layout.prop(self, "transparent_bg")
        layout.prop(self, "axis_aligned")
        layout.prop(self, "pad_ratio")


class VIEW3D_OT_smart_ref_from_selected(bpy.types.Operator, _SmartRefOpMixin):
    bl_idname = "view3d.smart_ref_from_selected"
    bl_label = "Smart Ref from Selected"
    bl_description = "Use the image on the selected Image Empty (or the active image datablock) as the turnaround sheet"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _image_from_context(context) is not None

    def invoke(self, context, event):
        settings = getattr(context.scene, "smart_ref", None)
        if settings is not None:
            _copy_settings_to_op(self, settings)
        return self.execute(context)

    def execute(self, context):
        image = _image_from_context(context)
        if image is None:
            self.report({"ERROR"}, T("Select an Image Empty, or an image in the Image Editor."))
            return {"CANCELLED"}
        return self._safe_run(context, image)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "layout_id")
        layout.prop(self, "threshold")
        layout.prop(self, "target_height")
        layout.prop(self, "depth_offset")
        layout.prop(self, "opacity")
        layout.prop(self, "transparent_bg")
        layout.prop(self, "axis_aligned")
        layout.prop(self, "pad_ratio")


def _image_from_context(context):
    # Selected / active Image Empty
    candidates = list(getattr(context, "selected_objects", []) or [])
    if context.active_object and context.active_object not in candidates:
        candidates.insert(0, context.active_object)
    for ob in candidates:
        if ob is None:
            continue
        if ob.type == "EMPTY" and ob.empty_display_type == "IMAGE" and ob.data is not None:
            return ob.data
        # A mesh with an image texture is not the usual case; skip.
    # Active image in an Image Editor
    space = getattr(context, "space_data", None)
    if space is not None and getattr(space, "type", "") == "IMAGE_EDITOR":
        if getattr(space, "image", None) is not None:
            return space.image
    return None


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

class VIEW3D_PT_smart_ref(bpy.types.Panel):
    bl_label = "Smart Ref"
    bl_idname = "VIEW3D_PT_smart_ref"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Smart Ref"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.smart_ref
        layout.use_property_split = True
        layout.use_property_decorate = False

        col = layout.column(align=True)
        col.prop(settings, "layout")
        col.prop(settings, "threshold")
        col.prop(settings, "target_height")
        col.prop(settings, "depth_offset")
        col.prop(settings, "opacity")
        col.prop(settings, "transparent_bg")
        col.prop(settings, "axis_aligned")
        col.prop(settings, "pad_ratio")

        layout.separator()
        col = layout.column(align=True)
        op = col.operator(VIEW3D_OT_smart_ref.bl_idname, icon="IMAGE_DATA", text=T("Create from Image File"), translate=False)
        # Pre-fill operator props from the panel so the file browser sidebar matches.
        op.layout_id = settings.layout
        op.threshold = settings.threshold
        op.target_height = settings.target_height
        op.depth_offset = settings.depth_offset
        op.opacity = settings.opacity
        op.transparent_bg = settings.transparent_bg
        op.axis_aligned = settings.axis_aligned
        op.pad_ratio = settings.pad_ratio

        row = col.row(align=True)
        row.enabled = _image_from_context(context) is not None
        op2 = row.operator(
            VIEW3D_OT_smart_ref_from_selected.bl_idname,
            icon="IMAGE_REFERENCE",
            text=T("Create from Selected Empty"),
            translate=False,
        )
        op2.layout_id = settings.layout
        op2.threshold = settings.threshold
        op2.target_height = settings.target_height
        op2.depth_offset = settings.depth_offset
        op2.opacity = settings.opacity
        op2.transparent_bg = settings.transparent_bg
        op2.axis_aligned = settings.axis_aligned
        op2.pad_ratio = settings.pad_ratio


def _menu_image_add(self, context):
    self.layout.separator()
    self.layout.operator(
        VIEW3D_OT_smart_ref.bl_idname,
        text="Smart Ref",
        icon="IMAGE_REFERENCE",
    )


def _menu_add(self, context):
    # Fallback when the Image submenu is missing (shouldn't happen on 4.2+).
    if not _image_add_menu_names():
        self.layout.operator(
            VIEW3D_OT_smart_ref.bl_idname,
            text="Smart Ref",
            icon="IMAGE_REFERENCE",
        )


def _image_add_menu_names():
    """Menu class names for Add > Image, including any 5.x aliases."""
    names = []
    if hasattr(bpy.types, "VIEW3D_MT_image_add"):
        names.append("VIEW3D_MT_image_add")
    for name in dir(bpy.types):
        low = name.lower()
        if name.startswith("VIEW3D_MT") and "image" in low and "add" in low:
            if name not in names:
                names.append(name)
    return names


_hooked_menus = []


def _hook_menus():
    """Append our draw fn to the Add > Image menu(s). Idempotent."""
    global _hooked_menus
    _unhook_menus()
    for name in _image_add_menu_names():
        getattr(bpy.types, name).append(_menu_image_add)
        _hooked_menus.append((name, _menu_image_add))
    # Always hook the top-level Add menu as a silent fallback (no-op when
    # an Image submenu exists).
    if hasattr(bpy.types, "VIEW3D_MT_add"):
        bpy.types.VIEW3D_MT_add.append(_menu_add)
        _hooked_menus.append(("VIEW3D_MT_add", _menu_add))


def _unhook_menus():
    global _hooked_menus
    for name, fn in _hooked_menus:
        menu = getattr(bpy.types, name, None)
        if menu is None:
            continue
        try:
            menu.remove(fn)
        except Exception:
            pass
    _hooked_menus = []


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

class SMARTREF_Preferences(bpy.types.AddonPreferences):
    bl_idname = _ADDON_ID

    ui_language: ui_language_prop()

    def draw(self, context):
        self.layout.prop(self, "ui_language")


classes = (
    SMARTREF_Preferences,
    SMARTREF_PG_settings,
    VIEW3D_OT_smart_ref,
    VIEW3D_OT_smart_ref_from_selected,
    VIEW3D_PT_smart_ref,
)


def register():
    i18n_register_classes(classes)
    if not hasattr(bpy.types.Scene, "smart_ref"):
        bpy.types.Scene.smart_ref = PointerProperty(type=SMARTREF_PG_settings)
    _hook_menus()


def unregister():
    _unhook_menus()
    if hasattr(bpy.types.Scene, "smart_ref"):
        del bpy.types.Scene.smart_ref
    i18n_unregister_classes(classes)


if __name__ == "__main__":
    register()
