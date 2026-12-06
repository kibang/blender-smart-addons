# -*- coding: utf-8 -*-
bl_info = {
    "name": "Smart Hint",
    "author": "KI & Grok Bot",
    "version": (1, 4, 0),
    "blender": (4, 2, 0),
    "location": "Right-click menu / Alt+X / Alt+click / status bar tip  ·  버튼 우클릭 메뉴 / Alt+X / Alt+클릭 / 왼쪽 아래 상태 줄 팁",
    "description": "Button explanation cards + one-line next-step tips (Korean / English)  ·  버튼 설명 카드 + 다음에 할 일 한 줄 팁 (한국어 / 영어)",
    "category": "Interface",
}

import json
import time

import bpy
import bpy.utils.previews as _bpy_previews
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

import importlib
import sys
import os


def _fresh_submodules():
    """Re-installing the zip over an older Smart Hint (without restarting Blender) reloads only
    this __init__; Python would keep the OLD core/card modules in memory and the card falls back
    to Blender's plain popup. Always reload our submodules so every file is the new version."""
    for name in ("i18n", "ko_clean", "facts", "panels", "core", "card", "nextstep_rules", "nextstep", "outliner", "viewobj"):
        full = f"{__package__}.{name}"
        if full in sys.modules:
            try:
                importlib.reload(sys.modules[full])
            except Exception as e:
                print(f"[Smart Hint] reload {name}: {e!r}")


_fresh_submodules()
from . import i18n   # noqa: E402
from .i18n import t as _tk   # noqa: E402
from . import core   # noqa: E402
from . import card   # noqa: E402
from . import nextstep   # noqa: E402
from . import outliner   # noqa: E402
from . import panels   # noqa: E402
from . import viewobj   # noqa: E402

SMART_HINT_VERSION = bl_info["version"]
_previews = None
_icons = {}
_addon_keymaps = []
_warned = set()

# The ONE card shortcut. Default Alt+X: left thumb + ring finger, and free in Blender 4.2 / 5.2 / 5.3
# default keymaps (every editor, modal maps too; dumped from the real default keyconfig).
HOTKEYS = {
    "ALT_X": (dict(type="X", alt=True), "Alt+X"),
    "ALT_GRAVE": (dict(type="ACCENT_GRAVE", alt=True), "Alt+`"),
    "CTRL_ALT_GRAVE": (dict(type="ACCENT_GRAVE", ctrl=True, alt=True), "Ctrl+Alt+`"),
    "ALT_F1": (dict(type="F1", alt=True), "Alt+F1"),
    "CTRL_F1": (dict(type="F1", ctrl=True), "Ctrl+F1"),
}
DEFAULT_HOTKEY = "ALT_X"
HOVER_KEYMAPS = (("User Interface", {}), ("Node Editor", {"space_type": "NODE_EDITOR"}), ("Window", {}))

# Alt+click (v1.3.2). Checked against the 4.2 / 5.2 / 5.3 default keymaps + Industry Compatible
# (work/v132/keymap_conflicts.txt): Alt+LMB is used on canvases (mesh/UV loop select, node select,
# node Alt-drag = detach links, sculpt, graph/dopesheet/sequencer select) but by NO keymap of
# labels/panels (User Interface, Property Editor, Outliner, Window, Screen). So:
#  * the item lives in the "User Interface" keymap, which Blender asks first for every region, after
#    its own button handler (that one keeps value fields, checkboxes, colours, menus, operator buttons
#    and panel headers, so those never reach us: Blender's 'Alt = all selected' etc. stay as is);
#  * the PRESS is always passed on (Blender still selects / starts its Alt-drag), the card opens only
#    on release without moving, and only over labels / node header / node socket rows;
#  * canvases (3D view, node canvas, UV, graph, ...) are left alone completely.
CLICK_COMBOS = {
    "ALT": (dict(alt=True), "Alt+클릭"),
    "CTRL_ALT": (dict(ctrl=True, alt=True), "Ctrl+Alt+클릭"),
    "SHIFT_ALT": (dict(shift=True, alt=True), "Shift+Alt+클릭"),
}
DEFAULT_CLICK = "ALT"
# v1.3.5: left click on an object in the 3D viewport. Every Alt+LMB combo is Blender's there
# (Alt / Shift+Alt / Ctrl+Alt / Ctrl+Shift+Alt = view3d.select enumerate variants in object mode;
# loop / edge-ring / shortest-path select in edit mode), so the card takes one only in OBJECT mode
# and only when the click lands on an object. Ctrl+Alt = 'select centre + menu', the rarest one.
VIEW_COMBOS = {
    "CTRL_ALT": (dict(ctrl=True, alt=True), "Ctrl+Alt+클릭"),
    "CTRL_SHIFT_ALT": (dict(ctrl=True, shift=True, alt=True), "Ctrl+Shift+Alt+클릭"),
    "OFF": (None, "끔"),
}
DEFAULT_VIEW_CLICK = "CTRL_ALT"
CLICK_CANVAS_SPACES = {"VIEW_3D", "IMAGE_EDITOR", "GRAPH_EDITOR", "DOPESHEET_EDITOR", "NLA_EDITOR",
                       "SEQUENCE_EDITOR", "CLIP_EDITOR", "TEXT_EDITOR", "CONSOLE", "INFO", "FILE_BROWSER",
                       "SPREADSHEET"}
CLICK_UI_SPACES = {"PROPERTIES", "PREFERENCES", "OUTLINER"}
CLICK_UI_REGIONS = {"UI", "TOOLS", "TOOL_PROPS", "HUD", "HEADER", "TOOL_HEADER", "FOOTER",
                    "NAVIGATION_BAR", "EXECUTE", "ASSET_SHELF_HEADER"}


def hotkey_id(context=None):
    try:
        p = _prefs(context)
    except Exception:
        p = None
    k = getattr(p, "hotkey", DEFAULT_HOTKEY) if p else DEFAULT_HOTKEY
    return k if k in HOTKEYS else DEFAULT_HOTKEY


def hotkey_label(context=None):
    return HOTKEYS[hotkey_id(context)][1]


def hotkey_spec(context=None):
    """(event type, ctrl, shift, alt): pressing it again while the card is open = G<->H."""
    d = HOTKEYS[hotkey_id(context)][0]
    return (d["type"], bool(d.get("ctrl")), bool(d.get("shift")), bool(d.get("alt")))


def click_id(context=None):
    try:
        p = _prefs(context)
    except Exception:
        p = None
    k = getattr(p, "click_combo", DEFAULT_CLICK) if p else DEFAULT_CLICK
    return k if k in CLICK_COMBOS else DEFAULT_CLICK


# v1.3.8: Alt+click on labels / node names / socket names / panel headers (incl. the Alt watcher) is on
# again (KI t445). Ctrl+Alt+click on viewport objects stays on hold for a later update (code kept,
# nothing registered, no preference shown); objects get their card with Alt+X.
CLICK_FEATURES = True       # label / node / panel-header Alt+click
VIEW_CLICK = False          # Ctrl+Alt+click on viewport objects (next update)
# keymap items of older Smart Hint versions that must not survive a reinstall without a restart
_OLD_ITEM_IDS = ("smart_hint.alt_click", "smart_hint.alt_watch", "smart_hint.search", "smart_hint.open_recipe")


def click_enabled(context=None):
    if not CLICK_FEATURES:
        return False
    try:
        p = _prefs(context)
    except Exception:
        p = None
    return bool(getattr(p, "alt_click", True)) if p else True


def view_click_id(context=None):
    try:
        p = _prefs(context)
    except Exception:
        p = None
    k = getattr(p, "view_click", DEFAULT_VIEW_CLICK) if p else DEFAULT_VIEW_CLICK
    return k if k in VIEW_COMBOS else DEFAULT_VIEW_CLICK


def view_click_mods(context=None):
    """Modifier dict of the viewport object click, or None (off / Alt+click off)."""
    if not VIEW_CLICK or not click_enabled(context):
        return None
    return VIEW_COMBOS[view_click_id(context)][0]


def view_click_spec(context=None):
    d = view_click_mods(context)
    if not d:
        return None
    return (bool(d.get("ctrl")), bool(d.get("shift")), True, mouse_emulation(context), _tk(VIEW_COMBOS[view_click_id(context)][1]))


def click_label(context=None):
    return _tk(CLICK_COMBOS[click_id(context)][1])


def mouse_emulation(context=None):
    """True when 'Emulate 3 Button Mouse' turns Alt+LMB into a middle click (then the click combo
    arrives as MIDDLEMOUSE without Alt)."""
    try:
        inp = (context or bpy.context).preferences.inputs
        if not inp.use_mouse_emulate_3_button:
            return False
        return getattr(inp, "mouse_emulate_3_button_modifier", "ALT") == "ALT"
    except Exception:
        return False


def click_spec(context=None):
    """(ctrl, shift, alt, emulated, label) for card.handle_event, or None when Alt+click is off."""
    if not click_enabled(context):
        return None
    d = CLICK_COMBOS[click_id(context)][0]
    return (bool(d.get("ctrl")), bool(d.get("shift")), bool(d.get("alt")), mouse_emulation(context), click_label(context))


def details_label(context=None):
    return _tk('자세히 (Smart Hint)  ·  {0}').format((hotkey_label(context)))


HOVER_LABEL = HOTKEYS[DEFAULT_HOTKEY][1]
DETAILS_LABEL = f"자세히 (Smart Hint)  ·  {HOVER_LABEL}"


def other_copies():
    """Other installed / loaded Smart Hint copies (e.g. an old version under another folder
    name). Two copies fight over the same operator names, so the card can be the wrong one."""
    out = []
    try:
        import addon_utils
        enabled = set(bpy.context.preferences.addons.keys())
        for mod in addon_utils.modules(refresh=False):
            info = getattr(mod, "bl_info", {}) or {}
            if mod.__name__ != __package__ and (info.get("name") == "Smart Hint" or hasattr(mod, "SMART_HINT_VERSION")):
                ver = ".".join(str(x) for x in info.get("version", ()))
                out.append((mod.__name__, ver, mod.__name__ in enabled, getattr(mod, "__file__", "")))
    except Exception as e:
        _warn_once("copies", e)
    for name, mod in list(sys.modules.items()):
        if name != __package__ and "." not in name and hasattr(mod, "SMART_HINT_VERSION") and not any(o[0] == name for o in out):
            out.append((name, ".".join(str(x) for x in mod.SMART_HINT_VERSION), True, getattr(mod, "__file__", "")))
    return out


def _ui_scale_of(context):
    try:
        return context.preferences.system.ui_scale or context.preferences.view.ui_scale or 1.0
    except Exception:
        return 1.0


def _prefs(context=None):
    context = context or bpy.context
    a = context.preferences.addons.get(__package__)
    return a.preferences if a else None


def _warn_once(tag, err):
    if tag not in _warned:
        _warned.add(tag)
        print(f"[Smart Hint] {tag}: {err!r}")


# ------------------------------------------------------------------ icons
def _make_circle(rgba, size):
    r2 = (size / 2.0 - 1.0) ** 2
    inner = (size / 2.0 - 2.6) ** 2
    c = (size - 1) / 2.0
    px = []
    for y in range(size):
        for x in range(size):
            d = (x - c) ** 2 + (y - c) ** 2
            if d <= inner:
                px.extend((rgba[0], rgba[1], rgba[2], 1.0))
            elif d <= r2:
                px.extend((0.08, 0.08, 0.08, 1.0))   # dark outline like the node editor
            else:
                px.extend((0.0, 0.0, 0.0, 0.0))
    return px


def _build_icons():
    global _previews
    _previews = _bpy_previews.new()
    for c in core.data()["socket_colors"]:
        try:
            p = _previews.new("sock_" + c["type"])
            p.icon_size = (32, 32)
            p.icon_pixels_float = _make_circle(c["rgba"], 32)
            p.image_size = (32, 32)
            p.image_pixels_float = _make_circle(c["rgba"], 32)
            _icons[c["type"]] = p.icon_id
        except Exception as e:
            _warn_once("icon", e)


def thumb_icons(tid):
    """[icon_id 전, icon_id 후] for the fallback popup (bpy.utils.previews)."""
    if _previews is None or not tid:
        return []
    out = []
    for i, path in enumerate(core.thumb_paths(tid)):
        name = f"thumb_{tid}_{i}"
        try:
            p = _previews.get(name) or _previews.load(name, path, "IMAGE")
            p.icon_size[:]  # make sure the preview is generated
            out.append(p.icon_id)
        except Exception as e:
            _warn_once("thumb", e)
            return []
    return out


def socket_icon(stype):
    return _icons.get(stype, 0)


# ------------------------------------------------------------------ drawing
def _debug(context=None):
    prefs = _prefs(context)
    return bool(getattr(prefs, "show_debug", False)) if prefs else False


def draw_hint_compact(layout, h, context):
    lines = core.compact_lines(h, _debug(context))
    if not lines:
        return False
    col = layout.column(align=True)
    # Blender menus (e.g. NODE_MT_context_menu ends with EXEC_REGION_WIN) leak their operator
    # context into appended items; "자세히" must INVOKE or the card never opens.
    col.operator_context = "INVOKE_DEFAULT"
    for icon, text in lines:
        col.label(text=text, icon=icon, translate=False)
    op = col.operator(SMARTHINT_OT_details.bl_idname, text=details_label(context), icon="QUESTION", translate=False)
    op.payload = json.dumps(h, ensure_ascii=False)
    return True


def draw_legend(layout, compact=False):
    d = core.data()
    col = layout.column(align=True)
    for c in d["socket_colors"]:
        if compact and not c.get("shader", True):
            continue
        row = col.row(align=True)
        ic = socket_icon(c["type"])
        txt = f"{c['label']} — {c['color_ko']}"
        if ic:
            row.label(text=txt, icon_value=ic, translate=False)
        else:
            row.label(text=txt, icon="LAYER_ACTIVE", translate=False)
        for ln in core.wrap(c["meaning"], 44, 3):
            sub = col.row()
            sub.label(text=ln, icon="BLANK1", translate=False)
    col.separator()
    for ln in d.get("legend_notes", []):
        for i, w in enumerate(core.wrap(ln, 46, 4)):
            col.label(text=w, icon="DOT" if i == 0 else "BLANK1", translate=False)


def draw_details(layout, h, debug=False):
    col = layout.column(align=True)
    col.label(text=core._title_ko(h) if not h.get("a") else h.get("title", ""), icon="LIGHT", translate=False)
    if h.get("pre"):
        for ln in core.wrap(h["pre"], 56, 2):
            col.label(text=ln, icon="INFO", translate=False)
    col.separator()
    if h.get("comp_a"):
        box = col.box()
        box.scale_y = 1.35
        for ln in core.wrap(h["comp_a"], 44):
            box.label(text=ln, icon="LIGHT", translate=False)
        whole = h.get("a") or core.fallback_text(h)
        if whole:
            for ln in core.wrap(_tk('전체 {0}: {1}').format((h.get('title_whole', '')), (whole)), 52):
                col.label(text=ln, icon="BLANK1", translate=False)
    elif h.get("a"):
        box = col.box()
        box.scale_y = 1.35
        for ln in core.wrap(h["a"], 44):
            box.label(text=ln, icon="LIGHT", translate=False)
    else:
        for ln in core.wrap(_tk("설명: ") + core.fallback_text(h), 52):
            col.label(text=ln, translate=False)
        fn = core.fallback_note(h)
        if fn:
            col.label(text=fn, icon="BLANK1", translate=False)
    w, n = core.use_text(h)
    if w:
        sub = col.column(align=True)
        sub.scale_y = 1.15
        for ln in core.wrap(core.use_line(w), 50):
            sub.label(text=ln, icon="CHECKMARK", translate=False)
    if n:
        for ln in core.wrap(core.note_line(n), 52, 2):
            col.label(text=ln, icon="BLANK1", translate=False)
    icons = thumb_icons(h.get("thumb", ""))
    if len(icons) == 2:
        row = col.row(align=False)
        for label, ic in zip((_tk("전"), _tk("후")), icons):
            c = row.column(align=True)
            c.label(text=label, translate=False)
            c.template_icon(icon_value=ic, scale=5.0)
    for x in h.get("extra", []):
        for ln in core.wrap(x, 56):
            col.label(text=ln, icon="DOT", translate=False)
    vals = [v for v in h.get("values", [])]
    if vals:
        col.separator()
        for v in vals:
            t = _tk("지금 값 ") + core.enum_text(v, debug)
            for ln in core.wrap(t, 56, 2):
                col.label(text=ln, icon="RIGHTARROW_THIN", translate=False)
    if h.get("enum"):
        col.separator()
        col.label(text=_tk("선택지 전체:"), translate=False)
        for v in h["enum"][:30]:
            t = core.enum_text(v, debug)
            col.label(text=core.wrap(t, 60, 1)[0], icon="DOT", translate=False)
    if debug:
        col.separator()
        col.label(text=_tk("[디버그]"), icon="CONSOLE", translate=False)
        if h.get("orig"):
            for ln in core.wrap(_tk("영문 설명: ") + h["orig"], 56):
                col.label(text=ln, icon="BLANK1", translate=False)
        col.label(text=_tk('키: {0}').format((h.get('key', ''))), icon="BLANK1", translate=False)


# ------------------------------------------------------------------ operators
_CARD_CLOSE = {"LEFTMOUSE", "RIGHTMOUSE", "MIDDLEMOUSE", "BUTTON4MOUSE", "BUTTON5MOUSE",
               "BUTTON6MOUSE", "BUTTON7MOUSE", "PEN", "ERASER"}
_CARD_PASS = {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "TIMER", "TIMER_REPORT", "TIMERREGION", "NONE",
              "WINDOW_DEACTIVATE", "TRACKPADPAN", "TRACKPADZOOM"}


def card_settings(context=None, details=False):
    """(first style, mode, scale %) from the add-on preferences.
    mode GH: the shortcut (default Alt+X) opens G, pressing it again = H; the 자세히 menu item opens H right away
    (the right-click menu already showed the short version)."""
    prefs = _prefs(context)
    mode = getattr(prefs, "card_style", "GH") if prefs else "GH"
    scale = getattr(prefs, "card_scale", 100) if prefs else 100
    first = {"G": "G", "H": "H"}.get(mode, "H" if details else "G")
    return first, mode, scale


def card_positions(context=None):
    """{editor type: anchor} remembered card places (prefs.card_pos, JSON)."""
    prefs = _prefs(context)
    try:
        d = json.loads(getattr(prefs, "card_pos", "") or "{}") if prefs else {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_pos(editor, anchor):
    """Card dragged (anchor) or reset (None) in this editor type -> prefs (saved with Blender's preferences)."""
    prefs = _prefs()
    if prefs is None or not editor:
        return
    d = card_positions()
    if anchor is None:
        d.pop(editor, None)
    else:
        d[editor] = anchor
    prefs.card_pos = json.dumps(d, ensure_ascii=False)


def _save_scale(pct):
    prefs = _prefs()
    if prefs is not None and getattr(prefs, "card_scale", None) != pct:
        prefs.card_scale = pct      # stored with Blender's preferences (auto-save on quit)


def _op_cursor(op, context, kind):
    """Card cursor: hand over the card body, 4-way arrows while dragging it (window modal cursor)."""
    if op is None or context is None or kind == getattr(op, "_cur", None):
        return
    try:
        win = context.window
        if kind:
            win.cursor_modal_set(kind)
        else:
            win.cursor_modal_restore()
    except Exception:
        pass
    op._cur = kind


# ------------------------------------------------------------------ panel rows (v1.3.3 / v1.3.4)
# Panel headers (v1.3.4): panels.panel_at reads which panel header is under the mouse straight from
# Blender's own panel list, and the header checkbox from the panel's draw_header (no mouse moves).
# Labels ('Noise Threshold') are not buttons and Blender keeps no Python-readable row list, so for a
# label the probe still looks along the same row: after the click is fully released, with the cursor
# hidden, it moves the pointer to the right for a few hundredths of a second, lets Blender's own
# hover logic find the field there, reads context.property, and puts the pointer back. Any real input
# during that time (a press, a key, the user moving the mouse) stops it at once (v1.3.4, see
# _probe_modal): v1.3.3 kept moving the pointer while the user already pressed again = 'auto drag'.
PANEL_AREAS = {"PROPERTIES", "PREFERENCES"}
PANEL_REGIONS = {"UI", "TOOL_PROPS", "HUD"}
PROBE_TICK = 0.02


def is_panel_region(area, region):
    if area is None or region is None:
        return False
    return (region.type == "WINDOW" and area.type in PANEL_AREAS) or region.type in PANEL_REGIONS


def region_at(window, x, y):
    """(area, region) under window coords; an overlapping sidebar/toolbar wins over the main region."""
    hit = None
    for a in window.screen.areas:
        if not (a.x <= x < a.x + a.width and a.y <= y < a.y + a.height):
            continue
        for r in a.regions:
            if r.width <= 1 or r.height <= 1:
                continue
            if r.x <= x < r.x + r.width and r.y <= y < r.y + r.height:
                if hit is None or hit[1].type == "WINDOW":
                    hit = (a, r)
    return hit


def button_under(context, window, area, region):
    """(property tuple, has operator button) of the button Blender has under the mouse in region."""
    try:
        with context.temp_override(window=window, area=area, region=region):
            c = bpy.context
            prop = getattr(c, "property", None)
            bop = getattr(c, "button_operator", None) is not None
            bptr = getattr(c, "button_pointer", None) is not None
        return prop, (bop or bptr)
    except Exception as e:
        _warn_once("button under", e)
        return None, False


def probe_xs(region, mx, u, sides="LR"):
    """Probe x positions (window coords) on the clicked row: left side, then right side."""
    lo, hi = region.x + 0.3 * u, region.x + region.width - 0.5 * u
    left = [("L", mx - u * k) for k in (0.9, 1.6, 2.4, 3.2) if mx - u * k > lo] if "L" in sides else []
    right = [("R", mx + u * (0.8 + 1.25 * k)) for k in range(12) if mx + u * (0.8 + 1.25 * k) < hi]
    return left + (right if "R" in sides else [])


def _is_bool(prop):
    try:
        ptr, path = prop[0], prop[1]
        pid = path.rsplit(".", 1)[-1].split("[", 1)[0]
        if "." in path:
            ptr = ptr.path_resolve(path.rsplit(".", 1)[0])
        rp = ptr.bl_rna.properties.get(pid)
        return rp is not None and rp.type == "BOOLEAN"
    except Exception:
        return False


def probe_pick(found):
    """found: [(side, prop)] in probe order -> the property the clicked label / header names.
    A checkbox just left of the click = header checkbox (Path Guiding, Denoise, Motion Blur).
    Right of the click: the first value field; a checkbox only when the row has nothing else."""
    left = [p for side, p in found if side == "L" and p and _is_bool(p)]
    if left:
        return left[0]
    right = [p for side, p in found if side == "R" and p]
    for p in right:
        if not _is_bool(p):
            return p
    return right[0] if right else None


class _ProbeEvent:
    def __init__(self, ev_type, x, y, region):
        self.type, self.value = ev_type, "RELEASE"
        self.mouse_x, self.mouse_y = x, y
        self.mouse_region_x, self.mouse_region_y = x - region.x, y - region.y
        self.ctrl = self.shift = self.alt = self.oskey = False


class _CardMixin:
    """Big-font card (card.py); falls back to the normal popup when it can't draw."""
    _details = False
    _pr = None

    def _probe_begin(self, context, window, area, region, x, y, fallback, ev_type="LEFTMOUSE", add_handler=True,
                     sides="LR", passed=False):
        """passed=True: the caller passes the click's release on to Blender (v1.3.4 always does for
        Alt+click, so Blender never keeps a half click) -> keep running with PASS_THROUGH."""
        u = 20 * (_ui_scale_of(context) or 1.0)
        self._pr = dict(win=window, area=area, region=region, orig=(x, y), q=probe_xs(region, x, u, sides)[:10],
                        found=[], cur=None, tick=0, fb=fallback, ev=ev_type, right_bool=0, seen=[(int(x), int(y))],
                        delta=(0, 0))
        self._pr["timer"] = context.window_manager.event_timer_add(PROBE_TICK, window=window)
        if add_handler:
            context.window_manager.modal_handler_add(self)
        try:
            window.cursor_modal_set("NONE")       # the pointer is hidden while it is borrowed
            self._pr["hidden"] = True
        except Exception:
            self._pr["hidden"] = False
        if not self._probe_next():
            r = self._probe_finish(context)
            return {"PASS_THROUGH"} if passed and "RUNNING_MODAL" in r else (
                {"FINISHED", "PASS_THROUGH"} if passed else r)
        return {"PASS_THROUGH"} if passed else {"RUNNING_MODAL"}

    def _probe_next(self):
        pr = self._pr
        if not pr["q"]:
            return False
        side, x = pr["q"].pop(0)
        pr["cur"], pr["tick"] = side, 0
        pr["seen"].append((int(x), int(pr["orig"][1])))
        pr["win"].cursor_warp(int(x), int(pr["orig"][1]))
        return True

    def _probe_modal(self, context, event):
        pr = self._pr
        t, v = event.type, event.value
        if t == "ESC" and v == "PRESS":
            pr["q"] = []
            pr["found"] = []
            self._probe_finish(context, cancel=True)
            return {"CANCELLED"}
        if t in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
            ex, ey = event.mouse_x, event.mouse_y
            if any(abs(ex - sx) <= 2 and abs(ey - sy) <= 2 for sx, sy in pr["seen"]):
                return {"PASS_THROUGH"}     # our own pointer move: it must reach Blender's buttons
            # the user moves the mouse: stop now and leave the pointer where the hand put it
            cx, cy = pr["seen"][-1]
            pr["delta"] = (ex - cx, ey - cy)
            pr["q"] = []
            r = self._probe_finish(context)
            return r
        if v == "PRESS" and t not in ("TIMER", "TIMER_REPORT", "NONE") and not t.startswith("TIMER") \
                and t not in ("LEFT_ALT", "RIGHT_ALT", "LEFT_CTRL", "RIGHT_CTRL", "LEFT_SHIFT", "RIGHT_SHIFT", "OSKEY"):
            # a new press while the pointer is borrowed would land on the wrong spot (v1.3.3's
            # 'drags by itself'): swallow it, put the pointer back, show the card
            pr["q"] = []
            r = self._probe_finish(context)
            return {"RUNNING_MODAL"} if "RUNNING_MODAL" in r else {"FINISHED"}
        if t != "TIMER":
            return {"PASS_THROUGH"}
        pr["tick"] += 1
        if pr["tick"] < 2:
            return {"PASS_THROUGH"}
        prop, _b = button_under(context, pr["win"], pr["area"], pr["region"])
        if prop:
            pr["found"].append((pr["cur"], prop))
            if pr["cur"] == "L" and _is_bool(prop):
                pr["q"] = []                               # header checkbox: done
            elif pr["cur"] == "R":
                if not _is_bool(prop):
                    pr["q"] = []                           # the value field of the row: done
                else:
                    pr["right_bool"] += 1
                    pr["q"] = [q for q in pr["q"] if q[0] == "R"][:4]   # a few more for a value field
        if not self._probe_next():
            return self._probe_finish(context)
        return {"PASS_THROUGH"}

    def _probe_finish(self, context, cancel=False):
        pr, self._pr = self._pr, None
        try:
            context.window_manager.event_timer_remove(pr["timer"])
        except Exception:
            pass
        x, y = pr["orig"]
        dx, dy = pr.get("delta", (0, 0))
        try:
            pr["win"].cursor_warp(int(x + dx), int(y + dy))
        except Exception:
            pass
        if pr.get("hidden"):
            try:
                pr["win"].cursor_modal_restore()
            except Exception:
                pass
            self._cur = None
        if cancel:
            return {"CANCELLED"}
        h = None
        prop = probe_pick(pr["found"])
        if prop:
            try:
                h = core.hint_from_property_tuple(prop)
            except Exception as e:
                _warn_once("probe hint", e)
        h = h or pr["fb"]
        if not h:
            return {"FINISHED"}
        ev = _ProbeEvent(pr["ev"], x, y, pr["region"])
        try:
            with context.temp_override(window=pr["win"], area=pr["area"], region=pr["region"]):
                r = self._start(bpy.context, ev, h, add_handler=False)
        except Exception as e:
            _warn_once("probe card", e)
            return {"FINISHED"}
        return {"RUNNING_MODAL"} if ("RUNNING_MODAL" in r and card.is_open()) else {"FINISHED"}

    def _start(self, context, event, h, add_handler=True):
        self._h = h
        self._fail = ""
        if not bpy.app.background:
            for attempt in (0, 1):
                try:
                    style, mode, scale = card_settings(context, self._details)
                    last = card.take_last() if attempt == 0 else None
                    if mode == "GH" and last and last[0] == card.hint_ident(h):
                        style = "H" if last[1] == "G" else "G"     # same button again: other style
                    card._S["click"] = click_spec(context)
                    card._S["click_view"] = view_click_spec(context)
                    if card.open_card(context, event, h, _debug(context), style, mode, scale, _save_scale,
                                      key=hotkey_spec(context), key_label=hotkey_label(context),
                                      positions=card_positions(context), on_move=_save_pos):
                        if add_handler:
                            context.window_manager.modal_handler_add(self)
                        self._cur = None
                        return {"RUNNING_MODAL"}
                    self._fail = _tk("카드를 그릴 화면 칸을 못 찾음")
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    self._fail = f"{type(e).__name__}: {e}"
                    card.close()
                    if attempt == 0:      # stale module in memory: reload and try once more
                        _fresh_submodules()
                        continue
                break
        # Last resort only (never the normal path): plain popup that says why.
        return context.window_manager.invoke_popup(self, width=480)
    def modal(self, context, event):
        if getattr(self, "_pr", None) is not None:
            return self._probe_modal(context, event)
        # The card stays until a mouse click (any button) or Esc. Moving the mouse, scrolling
        # and other keys never close it. The shortcut again / Ctrl+wheel / +,- / the card's chips
        # and corner grip change the look or the size (card.handle_event).
        if not card.is_open():
            _op_cursor(self, context, None)
            return {"FINISHED"}
        try:
            r = card.handle_event(event)
        except Exception as e:
            _warn_once("card event", e)
            r = "close" if event.value == "PRESS" and (event.type == "ESC" or event.type in _CARD_CLOSE) else "pass"
        if r in ("close", "reopen"):
            _op_cursor(self, context, None)
            card.close()
            return {"FINISHED"} if r == "close" else {"FINISHED", "PASS_THROUGH"}
        if event.type in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "LEFTMOUSE"):
            try:
                _op_cursor(self, context, card.cursor_kind(event))
            except Exception:
                pass
        if r == "consume":
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def cancel(self, context):
        _op_cursor(self, context, None)
        card.close()

    def draw(self, context):
        fail = getattr(self, "_fail", "")
        if fail:
            box = self.layout.box()
            box.label(text=_tk("Smart Hint 카드를 못 띄워서 임시 창으로 보여줌"), icon="ERROR", translate=False)
            box.label(text=_tk("→ 블렌더를 껐다 켜고, Add-ons에서 Smart Hint가 하나만 켜져 있는지 확인 필요"), icon="BLANK1", translate=False)
            box.label(text=fail[:90], icon="BLANK1", translate=False)
        draw_details(self.layout, getattr(self, "_h", {}) or {}, _debug(context))

    def execute(self, context):
        return {"FINISHED"}


class SMARTHINT_OT_details(_CardMixin, bpy.types.Operator):
    bl_idname = "smart_hint.details"
    bl_label = "자세히"
    bl_description = "쉬운 설명 + 어디서 쓰는지 + 선택지 전체를 크게 보기"
    bl_options = {"INTERNAL"}
    _details = True

    payload: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        try:
            h = json.loads(self.payload or "{}")
        except Exception:
            h = {}
        return self._start(context, event, h)


class SMARTHINT_OT_reset_card_pos(bpy.types.Operator):
    bl_idname = "smart_hint.reset_card_pos"
    bl_label = "카드 위치 초기화"
    bl_description = "끌어서 옮긴 카드 자리를 모두 지우고, 다시 버튼 옆 자동 위치로 열리게 함"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        prefs = _prefs(context)
        if prefs is not None:
            prefs.card_pos = ""
        if card.is_open():
            card._S["on_move"] = None
            card.reset_position()
        self.report({"INFO"}, _tk("카드 위치를 처음 상태로 되돌림"))
        return {"FINISHED"}


class SMARTHINT_OT_socket_legend(bpy.types.Operator):
    bl_idname = "smart_hint.socket_legend"
    bl_label = "소켓 색 범례"
    bl_description = "노드 소켓 동그라미 색이 무슨 뜻인지 보기"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=440)

    def draw(self, context):
        self.layout.label(text=_tk("소켓 색 범례 (Blender 5.2 실제 색)"), icon="NODE", translate=False)
        draw_legend(self.layout, compact=True)

    def execute(self, context):
        return {"FINISHED"}


class SMARTHINT_OT_hover(_CardMixin, bpy.types.Operator):
    """The ONE card shortcut (default Alt+X, see HOTKEYS) for every editor, header, menu and the window itself."""
    bl_idname = "smart_hint.hover"
    bl_label = "Smart Hint: 마우스 아래 설명 카드"
    bl_description = "마우스 아래 버튼·칸·노드(없으면 지금 화면 칸)의 설명 카드를 띄움"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return True

    def invoke(self, context, event):
        try:
            h = hover_hint(context, event)
        except Exception as e:
            _warn_once("hover", e)
            h = None
        # v1.3.3: a label / panel header in Properties or a sidebar: find the button of that row
        if (not h or h.get("kind") == "space") and not bpy.app.background and context.window is not None \
                and is_panel_region(context.area, context.region):
            prop, btn = button_under(context, context.window, context.area, context.region)
            if not prop and not btn:
                ph, probe = panel_click_hint(context, context.window, context.area, context.region,
                                             event.mouse_x, event.mouse_y)
                if probe:
                    return self._probe_begin(context, context.window, context.area, context.region,
                                             event.mouse_x, event.mouse_y, ph or h, ev_type=event.type,
                                             sides="R" if ph is not None and ph.get("kind") == "panel" else "LR")
                h = ph or h
        if not h:
            return {"PASS_THROUGH"}
        return self._start(context, event, h)


_WATCH = {"t": 0.0, "win": 0}


class SMARTHINT_OT_alt_watch(_CardMixin, bpy.types.Operator):
    """Runs only while Alt is held (started by the Alt key itself). Blender's panel code takes a
    click on a panel header before any keymap (and would fold the panel), so the Alt+click on a
    header / label in Properties and sidebars is caught here first. Everything else passes on."""
    bl_idname = "smart_hint.alt_watch"
    bl_label = "Smart Hint: Alt+클릭 (패널 글자)"
    bl_options = {"INTERNAL"}

    _mode = None
    _press = None

    @classmethod
    def poll(cls, context):
        return context.window is not None

    def invoke(self, context, event):
        if bpy.app.background or not click_enabled(context) or not CLICK_COMBOS[click_id(context)][0].get("alt"):
            return {"PASS_THROUGH"}
        if event.type == "MOUSEMOVE" and not event.alt:
            return {"PASS_THROUGH"}
        try:
            win = context.window.as_pointer()
        except Exception:
            win = 0
        if win == _WATCH["win"] and time.monotonic() - _WATCH["t"] < 20.0:
            return {"PASS_THROUGH"}                     # one watcher per window (key repeat / mouse moves)
        _WATCH["t"] = time.monotonic()
        _WATCH["win"] = win
        self._mode = "watch"
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL", "PASS_THROUGH"}

    def _combo(self, context, event):
        d = CLICK_COMBOS[click_id(context)][0]
        if bool(event.ctrl) != bool(d.get("ctrl")) or bool(event.shift) != bool(d.get("shift")):
            return False
        if event.type == "LEFTMOUSE":
            return bool(event.alt)
        return event.type == "MIDDLEMOUSE" and mouse_emulation(context)

    def _view_combo(self, context, event):
        d = view_click_mods(context)
        if not d or bool(event.ctrl) != bool(d.get("ctrl")) or bool(event.shift) != bool(d.get("shift")):
            return False
        if event.type == "LEFTMOUSE":
            return bool(event.alt)
        return event.type == "MIDDLEMOUSE" and mouse_emulation(context)

    def modal(self, context, event):
        _WATCH["t"] = time.monotonic()                  # alive (also while its card is open)
        if self._mode in ("watch", "press"):
            r = self._watch(context, event)
        else:
            probing = self._pr is not None
            r = _CardMixin.modal(self, context, event)
            if not probing and self._pr is None and not card.is_open() and ("FINISHED" in r or "CANCELLED" in r) \
                    and (event.alt or event.type == "MIDDLEMOUSE"):
                # card closed while Alt is still held: keep watching (Alt+click the next header/label)
                self._mode = "watch"
                if "PASS_THROUGH" in r:                 # 'reopen': this very click is the next Alt+click
                    r = self._watch(context, event)
                else:
                    r = {"RUNNING_MODAL"}
        if "FINISHED" in r or "CANCELLED" in r:
            _WATCH["t"] = 0.0
        return r

    def cancel(self, context):
        _WATCH["t"] = 0.0
        if self._pr is not None:
            try:
                context.window_manager.event_timer_remove(self._pr["timer"])
            except Exception:
                pass
            self._pr = None
        _CardMixin.cancel(self, context)

    def _watch(self, context, event):
        t, v = event.type, event.value
        _WATCH["t"] = time.monotonic()
        if t == "WINDOW_DEACTIVATE":
            return {"FINISHED", "PASS_THROUGH"}
        # Never consume arrow / navigation keys. Other addons (Smart Home View
        # Alt+Up/Down in the Outliner) must still receive them while this
        # window-level Alt watcher is modal.
        if t in ("UP_ARROW", "DOWN_ARROW", "LEFT_ARROW", "RIGHT_ARROW",
                 "PAGE_UP", "PAGE_DOWN", "HOME", "END"):
            return {"PASS_THROUGH"}
        if self._mode == "press":
            p = self._press
            if t in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
                if abs(event.mouse_x - p[0]) > 6 or abs(event.mouse_y - p[1]) > 6:
                    self._mode = "watch"                # a drag: nothing (the press was already ours)
                return {"PASS_THROUGH"}
            if t == p[4] and v == "RELEASE" and len(p) > 5:
                # v1.3.5 viewport object: card beside the object (the press was ours: no select)
                self._mode = None
                ev = _ProbeEvent(t, p[0], p[1], p[3])
                with context.temp_override(window=context.window, area=p[2], region=p[3]):
                    r = self._start(bpy.context, ev, p[5], add_handler=False)
                return {"PASS_THROUGH"} if ("RUNNING_MODAL" in r and card.is_open()) else {"FINISHED", "PASS_THROUGH"}
            if t == p[4] and v == "RELEASE":
                # v1.3.4: the release always goes on to Blender too (no half click left behind)
                self._mode = None
                h, probe = panel_click_hint(context, context.window, p[2], p[3], p[0], p[1])
                if probe:
                    return self._probe_begin(context, context.window, p[2], p[3], p[0], p[1], h, ev_type=t,
                                             add_handler=False, passed=True,
                                             sides="R" if h is not None and h.get("kind") == "panel" else "LR")
                if not h:
                    return {"FINISHED", "PASS_THROUGH"}
                ev = _ProbeEvent(t, p[0], p[1], p[3])
                with context.temp_override(window=context.window, area=p[2], region=p[3]):
                    r = self._start(bpy.context, ev, h, add_handler=False)
                return {"PASS_THROUGH"} if ("RUNNING_MODAL" in r and card.is_open()) else {"FINISHED", "PASS_THROUGH"}
            if v == "PRESS":
                self._mode = "watch"
            return {"PASS_THROUGH"}
        if t in ("LEFT_ALT", "RIGHT_ALT") and v == "RELEASE":
            return {"FINISHED", "PASS_THROUGH"}
        if t in ("LEFTMOUSE", "MIDDLEMOUSE") and v == "PRESS" and self._view_combo(context, event):
            hit = region_at(context.window, event.mouse_x, event.mouse_y)
            if hit and hit[0].type == "VIEW_3D" and hit[1].type == "WINDOW":
                h = view_click_hint(context, context.window, hit[0], hit[1], event.mouse_x, event.mouse_y)
                if h:
                    # an object under the click: ours (Blender would select it); empty space stays Blender's
                    self._press = (event.mouse_x, event.mouse_y, hit[0], hit[1], t, h)
                    self._mode = "press"
                    return {"RUNNING_MODAL"}
                return {"PASS_THROUGH"}
        if t in ("LEFTMOUSE", "MIDDLEMOUSE") and v == "PRESS" and self._combo(context, event):
            hit = region_at(context.window, event.mouse_x, event.mouse_y)
            if hit and is_panel_region(*hit):
                prop, btn = button_under(context, context.window, hit[0], hit[1])
                if not prop and not btn:
                    # a label / panel header: ours (Blender would fold the panel on this press)
                    self._press = (event.mouse_x, event.mouse_y, hit[0], hit[1], t)
                    self._mode = "press"
                    return {"RUNNING_MODAL"}
            return {"PASS_THROUGH"}
        if t not in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "TIMER", "TIMER_REPORT", "NONE") and not event.alt \
                and t not in ("LEFT_ALT", "RIGHT_ALT"):
            return {"FINISHED", "PASS_THROUGH"}         # Alt is no longer held
        return {"PASS_THROUGH"}


def _label_fallback(context, area, region, x, y):
    """Card when the probe finds no button on the row: the editor's card (as Alt+X does)."""
    try:
        with context.temp_override(window=context.window, area=area, region=region):
            return hover_hint(bpy.context, _ProbeEvent("LEFTMOUSE", x, y, region))
    except Exception as e:
        _warn_once("label fallback", e)
        return None


def panel_click_hint(context, window, area, region, x, y):
    """v1.3.4: (hint, probe) for a click on a label / header in a panel region (window coords).
    Header -> its checkbox's card (draw_header) or the panel's card, probe=False (no pointer moves).
    Body (a label) -> probe=True with the panel's card as the fallback.
    Panel list unreadable -> (editor card, True) = v1.3.3 behaviour."""
    p = None
    try:
        p = panels.panel_at(region, x - region.x, y - region.y, _ui_scale_of(context) or 1.0)
    except Exception as e:
        _warn_once("panel at", e)
    if p is None:
        return _label_fallback(context, area, region, x, y), True
    h = None
    try:
        with context.temp_override(window=window, area=area, region=region):
            c = bpy.context
            cls = getattr(bpy.types, p["id"], None)
            if p["part"] == "header":
                tog = panels.header_toggle(cls, c)
                if tog is not None:
                    rp = tog[0].bl_rna.properties.get(tog[1])
                    h = core.lookup_prop(tog[0], rp) if rp is not None else None
                    if h:
                        lab = core.ko_text(p["label"]) or p["label"]
                        h["pre"] = _tk("'{0}' 패널 머리의 체크박스 = 이 패널 기능을 통째로 켜고 끔").format((lab))
            if h is None and cls is None:
                h = core.panel_hint(c)          # modifier / constraint panels (instanced, no class)
            if h is None:
                h = core.panel_type_hint(c, p["id"], p["label"])
            if h is not None and p.get("rect") and p["part"] == "header":
                h["_item_rect"] = p["rect"]     # card beside the header, never over it
    except Exception as e:
        _warn_once("panel card", e)
        h = None
    if h is None:
        h = _label_fallback(context, area, region, x, y)
    return h, p["part"] != "header"


def hover_hint(context, event=None):
    """What the shortcut explains: hovered property > hovered operator button > node under the
    mouse (node editors) > the editor (area) the mouse is in."""
    h = None
    prop = getattr(context, "property", None)
    if os.environ.get("SMART_HINT_TRACE"):
        try:
            with open(os.environ["SMART_HINT_TRACE"], "a") as f:
                f.write(repr(dict(prop=(prop and (repr(prop[0])[:60], prop[1], prop[2])),
                                  bprop=getattr(getattr(context, "button_prop", None), "identifier", None),
                                  bop=getattr(context, "button_operator", None) is not None,
                                  area=getattr(context.area, "type", None), region=getattr(context.region, "type", None),
                                  mx=getattr(event, "mouse_x", None), my=getattr(event, "mouse_y", None))) + "\n")
        except Exception as e:
            print("trace", e)
    space = getattr(context, "space_data", None)
    if prop and getattr(space, "type", "") == "OUTLINER":
        try:
            h = outliner.prop_hint(context, prop)    # outliner icons: one card style for all
        except Exception as e:
            _warn_once("outliner icon", e)
    if prop and not h:
        h = core.hint_from_property_tuple(prop)
    if not h:
        h = core.hint_from_context(context)
    if not h and event is not None and getattr(space, "type", "") == "NODE_EDITOR":
        n = core.node_at(context, event.mouse_region_x, event.mouse_region_y)
        if n is not None:
            h = core.node_hint(n)
    if not h and event is not None and getattr(space, "type", "") == "OUTLINER":
        try:
            h = outliner.hint(context, event)      # the row (or its icon) under the mouse
        except Exception as e:
            _warn_once("outliner", e)
            h = None
    if not h and event is not None and getattr(space, "type", "") == "VIEW_3D" \
            and getattr(getattr(context, "region", None), "type", "") == "WINDOW":
        try:
            h = viewobj.hint_at(context, event.mouse_region_x, event.mouse_region_y)    # v1.3.5
        except Exception as e:
            _warn_once("viewport object", e)
            h = None
    if not h:
        h = core.space_hint(context)
    return h


def view_click_hint(context, window, area, region, x, y):
    """v1.3.5: object card for the viewport click at window coords, or None (leave it to Blender)."""
    if area is None or region is None or area.type != "VIEW_3D" or region.type != "WINDOW":
        return None
    try:
        with context.temp_override(window=window, area=area, region=region):
            c = bpy.context
            if c.mode != "OBJECT":
                return None                     # edit / paint / sculpt: Ctrl+Alt+click is Blender's tool
            return viewobj.hint_at(c, x - region.x, y - region.y)
    except Exception as e:
        _warn_once("viewport click", e)
        return None


def alt_click_hint(context, event):
    """Card for an Alt+click, or None = leave the click to Blender. Value fields, checkboxes,
    colours, menus and operator buttons never get here (Blender's button handler keeps them)."""
    area, region = getattr(context, "area", None), getattr(context, "region", None)
    if area is None or region is None:
        return None
    if region.type == "WINDOW":
        if area.type == "NODE_EDITOR":
            part = core.node_part_at(context, event.mouse_region_x, event.mouse_region_y)
            if part is None:
                return None                     # empty node canvas, frames, reroutes, socket dots
            kind, node, sock = part
            if sock is not None:
                h = core.lookup_socket(sock, sock.bl_rna.properties.get("default_value"))
            else:
                h = core.node_hint(node)
            if h and core._NODE_RECT[0]:
                h["_item_rect"] = core._NODE_RECT[0]      # card goes beside the node, not over it
            return h
        if area.type not in CLICK_UI_SPACES:
            return None                         # 3D view, UV, graph, ... canvas: Blender's Alt+click
    elif region.type not in CLICK_UI_REGIONS:
        return None
    return hover_hint(context, event)


class SMARTHINT_OT_alt_click(_CardMixin, bpy.types.Operator):
    """Alt+click (combo from prefs) on a label / node header / socket name = its card. The press is
    always passed on to Blender; the card opens on release without moving (a drag stays Blender's)."""
    bl_idname = "smart_hint.alt_click"
    bl_label = "Smart Hint: Alt+클릭 설명 카드"
    bl_description = "글자(이름표)·노드 머리·소켓 이름을 Alt+클릭하면 설명 카드를 띄움"
    bl_options = {"INTERNAL"}

    _arm = None
    HOLD_S = 1.5

    @classmethod
    def poll(cls, context):
        return True

    def invoke(self, context, event):
        if not click_enabled(context):
            return {"PASS_THROUGH"}
        if event.type == "MIDDLEMOUSE" and not (mouse_emulation(context) and CLICK_COMBOS[click_id(context)][0].get("alt")):
            return {"PASS_THROUGH"}             # a real middle click, not an emulated Alt+click
        try:
            h = alt_click_hint(context, event)
        except Exception as e:
            _warn_once("alt click", e)
            h = None
        if not h:
            return {"PASS_THROUGH"}
        self._h = h
        self._arm = (event.mouse_x, event.mouse_y, time.monotonic(), event.type)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL", "PASS_THROUGH"}

    def _moved(self, context, event):
        try:
            thr = max(4, int(context.preferences.inputs.drag_threshold_mouse))
        except Exception:
            thr = 4
        return abs(event.mouse_x - self._arm[0]) > thr or abs(event.mouse_y - self._arm[1]) > thr

    def modal(self, context, event):
        if self._arm is None:
            return _CardMixin.modal(self, context, event)
        t, v = event.type, event.value
        if time.monotonic() - self._arm[2] > self.HOLD_S:
            self._arm = None
            return {"CANCELLED", "PASS_THROUGH"}
        if t in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
            if self._moved(context, event):
                self._arm = None                # a drag (Alt-drag detach, pan, ...) stays Blender's
                return {"CANCELLED", "PASS_THROUGH"}
            return {"PASS_THROUGH"}
        if t == self._arm[3] and v == "RELEASE":
            moved = self._moved(context, event)
            self._arm = None
            if moved:
                return {"CANCELLED", "PASS_THROUGH"}
            if self._h.get("kind") == "space" and is_panel_region(context.area, context.region) and context.window:
                ph, probe = panel_click_hint(context, context.window, context.area, context.region,
                                             event.mouse_x, event.mouse_y)
                if probe:
                    return self._probe_begin(context, context.window, context.area, context.region,
                                             event.mouse_x, event.mouse_y, ph or self._h, ev_type=event.type,
                                             add_handler=False, passed=True,
                                             sides="R" if ph is not None and ph.get("kind") == "panel" else "LR")
                self._h = ph or self._h
            r = self._start(context, event, self._h, add_handler=False)
            if "RUNNING_MODAL" in r and card.is_open():
                return {"PASS_THROUGH"}
            return {"FINISHED", "PASS_THROUGH"}
        if v == "PRESS" or t in ("ESC", "WINDOW_DEACTIVATE"):
            self._arm = None
            return {"CANCELLED", "PASS_THROUGH"}
        return {"PASS_THROUGH"}


class SMARTHINT_OT_node_pick(bpy.types.Operator):
    """Remembers which node is under the mouse when the node right-click menu opens
    (node headers/bodies are not buttons, so Blender gives the menu no node)."""
    bl_idname = "smart_hint.node_pick"
    bl_label = "Smart Hint: 노드 위치 기억"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return getattr(context.space_data, "type", "") == "NODE_EDITOR"

    def invoke(self, context, event):
        try:
            core.remember_pick(context, core.node_at(context, event.mouse_region_x, event.mouse_region_y))
        except Exception as e:
            _warn_once("node pick", e)
        return {"PASS_THROUGH"}


# ------------------------------------------------------------------ menus
def draw_button_context_menu(self, context):
    prefs = _prefs(context)
    if prefs is not None and not prefs.enabled:
        return
    try:
        h = core.hint_from_context(context)
    except Exception as e:
        _warn_once("lookup", e)
        return
    if not h and getattr(context, "button_pointer", None) is None and getattr(context, "button_operator", None) is None:
        try:
            h = core.panel_hint(context)
        except Exception as e:
            _warn_once("panel", e)
            h = None
    layout = self.layout
    shown = False
    if h:
        layout.separator()
        shown = draw_hint_compact(layout, h, context)
    space = getattr(context, "space_data", None)
    if space is not None and space.type == "NODE_EDITOR" and getattr(space, "tree_type", "") == "ShaderNodeTree":
        if not shown:
            layout.separator()
        layout.operator(SMARTHINT_OT_socket_legend.bl_idname, text=_tk("소켓 색 범례"), icon="NODE", translate=False)


def draw_area_menu(self, context):
    """INFO_MT_area: used by Blender's own 'Context Menu > Area' (right-click on an empty region)
    and by the View/Window menus of every editor."""
    prefs = _prefs(context)
    if prefs is not None and not prefs.enabled:
        return
    try:
        h = core.menu_hint("INFO_MT_area", context)
    except Exception as e:
        _warn_once("area menu", e)
        return
    if h:
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.separator()
        draw_hint_compact(layout, h, context)


def draw_node_context_menu(self, context):
    prefs = _prefs(context)
    if prefs is not None and not prefs.enabled:
        return
    try:
        node = core.picked_node(context)
    except Exception as e:
        _warn_once("node pick", e)
        node = None
    layout = self.layout
    layout.operator_context = "INVOKE_DEFAULT"
    layout.separator()
    if node is not None:
        try:
            draw_hint_compact(layout, core.node_hint(node), context)
        except Exception as e:
            _warn_once("node menu", e)
    if getattr(context.space_data, "tree_type", "") == "ShaderNodeTree":
        layout.operator(SMARTHINT_OT_socket_legend.bl_idname, text=_tk("소켓 색 범례"), icon="NODE", translate=False)


class SMARTHINT_PT_legend(bpy.types.Panel):
    bl_space_type = "NODE_EDITOR"
    bl_region_type = "UI"
    bl_category = "Smart Hint"
    bl_label = "소켓 색 범례"

    @classmethod
    def poll(cls, context):
        return getattr(context.space_data, "tree_type", "") == "ShaderNodeTree"

    def draw(self, context):
        draw_legend(self.layout, compact=False)


class SMARTHINT_PT_active_node(bpy.types.Panel):
    bl_space_type = "NODE_EDITOR"
    bl_region_type = "UI"
    bl_category = "Smart Hint"
    bl_label = "선택한 노드"

    @classmethod
    def poll(cls, context):
        return getattr(context.space_data, "tree_type", "") == "ShaderNodeTree"

    def draw(self, context):
        node = getattr(context, "active_node", None)
        col = self.layout.column(align=True)
        if node is None:
            col.label(text=_tk("노드를 하나 클릭하면 나옴"), icon="INFO", translate=False)
            return
        h = core.lookup_node(node)
        col.label(text=h["title"], icon="LIGHT", translate=False)
        for ln in core.wrap(h["a"] or core.fallback_text(h) or "-", 36):
            col.label(text=ln, translate=False)
        if h["w"]:
            for ln in core.wrap(core.use_line(h["w"]), 36):
                col.label(text=ln, icon="BLANK1", translate=False)
        if h.get("n"):
            col.label(text=core.wrap(core.note_line(h["n"]), 36, 1)[0], icon="BLANK1", translate=False)
        col.separator()
        for s in [s for s in node.inputs if s.enabled and not s.hide][:40]:
            sh = core.lookup_socket(s)
            ic = socket_icon(s.type)
            text = f"{s.name}: {sh['a'] or '-'}"
            if ic:
                col.label(text=core.wrap(text, 38, 1)[0], icon_value=ic, translate=False)
            else:
                col.label(text=core.wrap(text, 38, 1)[0], icon="DOT", translate=False)


def _update_ui_language(self, context):
    # Card / menu text follows on the next redraw; names, tooltips and the dictionary follow
    # from a timer (never re-register inside a property update).
    try:
        if not bpy.app.timers.is_registered(_i18n_kick):
            bpy.app.timers.register(_i18n_kick, first_interval=0.05)
    except Exception:
        pass


class SmartHintPrefs(bpy.types.AddonPreferences):
    bl_idname = __package__

    ui_language: EnumProperty(
        name="Language / 언어",
        description="Language of Smart Hint (cards, tips, menus) / Smart Hint 화면 언어 (카드·팁·메뉴)",
        items=(("AUTO", "Auto (Blender language) / 자동", "Follow Blender's interface language / 블렌더 인터페이스 언어를 따라감"),
               ("EN", "English", "Always English / 항상 영어"),
               ("KO", "한국어 (Korean)", "Always Korean / 항상 한국어")),
        default="AUTO",
        update=_update_ui_language)

    enabled: BoolProperty(name="우클릭 메뉴에 한 줄 설명 보이기", default=True)
    show_debug: BoolProperty(
        name="디버그 정보 보이기 (영문 설명 + 사전 키)",
        description="사전을 고칠 때만 켬. 평소엔 꺼 두면 한글만 보임",
        default=False)
    hotkey: EnumProperty(
        name="단축키",
        items=tuple((k, v[1] + (" (기본, 왼손 엄지+약지)" if k == DEFAULT_HOTKEY else ""), f"마우스 올리고 {v[1]} = 설명 카드") for k, v in HOTKEYS.items()),
        default=DEFAULT_HOTKEY,
        update=lambda self, ctx: _register_hotkeys())
    if CLICK_FEATURES:
        alt_click: BoolProperty(
            name="Alt+클릭으로 열기",
            description="글자(이름표)·노드 머리·소켓 이름을 Alt+클릭하면 카드가 뜸. 값 칸·체크·색·버튼과 3D/노드 빈 화면은 블렌더 기능 그대로임",
            default=True,
            update=lambda self, ctx: _register_hotkeys())
        click_combo: EnumProperty(
            name="클릭 조합",
            items=(("ALT", "Alt+클릭 (기본)", "글자·노드 머리·소켓 이름 위에서는 블렌더의 Alt+클릭 기능이 없어 겹치지 않음"),
                   ("CTRL_ALT", "Ctrl+Alt+클릭", "Alt+클릭을 다른 애드온이 쓰는 경우의 대안"),
                   ("SHIFT_ALT", "Shift+Alt+클릭", "주의: 노드 머리에서는 블렌더의 '출력에 연결'(Shift+Alt+클릭)도 함께 실행됨")),
            default=DEFAULT_CLICK,
            update=lambda self, ctx: _register_hotkeys())
    if VIEW_CLICK:          # v1.3.7+: hidden (next update)
        view_click: EnumProperty(
            name="뷰포트 물체 클릭",
            items=(("CTRL_ALT", "Ctrl+Alt+클릭 (기본)", "3D Viewport Object Mode에서 물체 위 Ctrl+Alt+클릭 = 그 물체 카드. 블렌더의 '가운데 우선 + 목록 선택'(거의 안 쓰는 선택 방식) 대신 쓰임. Edit Mode·빈 곳은 블렌더 그대로임"),
                   ("CTRL_SHIFT_ALT", "Ctrl+Shift+Alt+클릭", "블렌더의 '추가 선택 + 가운데 우선 + 목록' 대신 쓰임. Ctrl+Alt+클릭을 그대로 두고 싶을 때"),
                   ("OFF", "끔 (Alt+X만)", "뷰포트 물체는 마우스 올리고 Alt+X로만 카드를 띄움")),
            default=DEFAULT_VIEW_CLICK)
    card_style: EnumProperty(
        name="카드 모드",
        items=(("GH", "A 먼저, 단축키 한 번 더 = B", "단축키(기본 Alt+X)는 간단한 A 모드로 열고, 같은 칸에서 한 번 더 누르면 자세한 B 모드로 바뀜 (우클릭 '자세히'는 바로 B)"),
               ("G", "A만 (간단한 카드)", "항상 A 모드: 그림 2장 + 핵심 한 줄 + 언제 + 지금 값"),
               ("H", "B만 (번호 붙은 자세한 카드)", "항상 B 모드: ① 뭐 하는 칸 ② 그림 ③ 언제 ④ 범위·단축키·출구")),
        default="GH")
    card_scale: IntProperty(
        name="카드 크기", subtype="PERCENTAGE", min=70, max=160, default=100,
        description="카드 글씨·그림 크기. 카드가 떠 있을 때 Ctrl+휠, +/- 키, 카드의 −/+ 버튼, 오른쪽 아래 모서리 끌기로도 바뀌고 여기 저장됨")
    card_pos: StringProperty(
        name="카드 위치", default="", options={"HIDDEN"},
        description="카드를 끌어서 옮긴 자리 (화면 종류마다 따로 저장됨)")
    tip_enabled: BoolProperty(
        name="왼쪽 아래에 다음 할 일 한 줄 팁",
        description="뼈를 뽑거나 면을 뽑으면 상태 줄 맨 왼쪽에 '다음에 뭐 하면 되는지' 한 줄 보여줌",
        default=True)
    tip_mode: EnumProperty(
        name="팁 사라지는 방식",
        items=(("FADE", "몇 초 뒤 사라짐", "정한 초가 지나면 흐려졌다 사라짐"),
               ("STAY", "다음 작업까지 그대로", "다른 작업을 하면 그때 바뀌거나 사라짐")),
        default="FADE")
    tip_seconds: IntProperty(name="팁 보이는 시간(초)", min=3, max=120, default=15)

    def draw(self, context):
        col = self.layout.column()
        dup = other_copies()
        if dup:
            box = col.box()
            box.alert = True
            box.label(text=_tk("Smart Hint가 2개 깔려 있음! 예전 것을 지워야 새 카드가 제대로 뜸"), icon="ERROR", translate=False)
            for name, ver, on, path in dup:
                box.label(text=_tk("· 폴더 '{0}' (버전 {1}){2}").format((name), (ver or '?'), (_tk(' — 켜져 있음') if on else '')), icon="BLANK1", translate=False)
            box.label(text=_tk("→ Add-ons 목록에서 그쪽을 펼쳐 Uninstall(제거) 누르고 블렌더를 껐다 켜"), icon="BLANK1", translate=False)
        col.label(text=f"Smart Hint {'.'.join(map(str, SMART_HINT_VERSION))}", icon="INFO", translate=False)
        col.prop(self, "ui_language")
        col.prop(self, "enabled")
        col.prop(self, "hotkey")
        if CLICK_FEATURES:
            row = col.row()
            row.prop(self, "alt_click")
            sub = row.row()
            sub.active = self.alt_click
            sub.prop(self, "click_combo", text="")
        if CLICK_FEATURES and self.alt_click:
            col.label(text=_tk('{0} = 글자(이름표)·노드 머리·소켓 이름·패널 제목의 카드 · 값 칸·체크·색·버튼·3D/노드 빈 화면은 블렌더 기능 그대로임').format((click_label(context))),
                      icon="MOUSE_LMB", translate=False)
            if VIEW_CLICK:
                row = col.row()
                row.label(text=_tk("뷰포트 물체 클릭"), icon="OBJECT_DATA", translate=False)
                row.prop(self, "view_click", text="")
            col.label(text=_tk("3D Viewport 물체 카드 = 물체 위에 마우스 올리고 Alt+X (3D View의 Alt+클릭은 블렌더의 목록 선택·루프 선택 그대로임)"),
                      icon="BLANK1", translate=False)
            if mouse_emulation(context) and CLICK_COMBOS[click_id(context)][0].get("alt"):
                col.label(text=_tk("'3버튼 마우스 흉내'가 켜져 있음: Alt+클릭이 가운데 버튼으로 바뀌지만 글자 위에서는 그대로 카드가 뜸"),
                          icon="INFO", translate=False)
        col.prop(self, "card_style")
        col.prop(self, "card_scale", slider=True)
        row = col.row()
        _np = len(card_positions(context))
        row.label(text=(_tk('카드 위치: 끌어서 옮긴 자리 {0}곳 기억 중').format((_np)) if _np else _tk("카드 위치: 자동 (버튼 옆)")), icon="ORIENTATION_VIEW", translate=False)
        row.operator("smart_hint.reset_card_pos", text=_tk("위치 초기화"), icon="LOOP_BACK")
        col.separator()
        col.prop(self, "tip_enabled")
        sub = col.column()
        sub.active = self.tip_enabled
        sub.prop(self, "tip_mode")
        if self.tip_mode == "FADE":
            sub.prop(self, "tip_seconds")
        col.label(text=_tk('한 줄 팁 규칙 {0}개').format((len(nextstep.RULES))), icon="LIGHT", translate=False)
        col.separator()
        col.prop(self, "show_debug")
        c = core.counts()
        col.label(text=_tk('사전: 노드 {0} · 소켓 {1} · 속성 {2} (+선택지 {3}) · 기능 {4} · 툴 {5}').format((c['nodes']), (c['sockets']), (c['props']), (c['enum_values']), (c['ops']), (c['tools'])), translate=False)
        k = hotkey_label(context)
        col.label(text=_tk('버튼 위에 마우스 올리고 {0} = 바로 설명 카드').format((k)), icon="INFO", translate=False)
        col.label(text=_tk('카드 위에서 {0} = A↔B · 다른 칸 위에서 {1} = 그 칸 카드 · Ctrl+휠 또는 +/- = 크기 · 모서리 끌기 = 크기 · 카드 끌기 = 이동 · 클릭/Esc = 닫기').format((k), (k)), icon="BLANK1", translate=False)
        conf = hotkey_conflicts(context)
        if conf:
            col.label(text=_tk('주의: {0}가 다른 기능에도 쓰임 — ').format((k)) + ", ".join(conf[:3]), icon="ERROR", translate=False)


def hotkey_conflicts(context=None):
    """Non-Smart-Hint keymap items (user keyconfig, i.e. Blender default + KI's own changes) that
    use the chosen shortcut in a non-modal keymap."""
    t, c, sh, a = hotkey_spec(context)
    out = []
    try:
        kc = bpy.context.window_manager.keyconfigs.user
        for km in kc.keymaps:
            if km.is_modal:
                continue
            for kmi in km.keymap_items:
                if kmi.type == t and kmi.active and not kmi.idname.startswith("smart_hint") and kmi.key_modifier in ("NONE", "") \
                        and (kmi.any or (bool(kmi.ctrl == 1) == c and bool(kmi.shift == 1) == sh and bool(kmi.alt == 1) == a and kmi.oskey != 1)):
                    out.append(f"{km.name}: {kmi.name or kmi.idname}")
    except Exception:
        pass
    return out


classes = (
    SmartHintPrefs,
    SMARTHINT_OT_details,
    SMARTHINT_OT_reset_card_pos,
    SMARTHINT_OT_socket_legend,
    SMARTHINT_OT_hover,
    SMARTHINT_OT_node_pick,
    SMARTHINT_PT_legend,
    SMARTHINT_PT_active_node,
) + ((SMARTHINT_OT_alt_click, SMARTHINT_OT_alt_watch) if CLICK_FEATURES else ())


def _sweep_items(ids=None, prefix=None):
    """Remove Smart Hint keymap items left in the add-on keyconfig (e.g. by an older version whose
    lists were lost when the zip was reinstalled without restarting Blender). -> count removed"""
    n = 0
    try:
        kc = bpy.context.window_manager.keyconfigs.addon
    except Exception:
        kc = None
    if kc is None:
        return 0
    for km in kc.keymaps:
        for kmi in list(km.keymap_items):
            idn = kmi.idname
            if (ids and idn in ids) or (prefix and idn.startswith(prefix)):
                try:
                    km.keymap_items.remove(kmi)
                    n += 1
                except Exception:
                    pass
    return n


_hotkey_items = []


def _register_hotkeys():
    """(Re)register the one card shortcut in User Interface + Node Editor + Window keymaps."""
    kc = bpy.context.window_manager.keyconfigs.addon
    for km, kmi in _hotkey_items:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _hotkey_items.clear()
    if kc is None:
        return
    # also any hover / click / search item an older Smart Hint left behind
    _sweep_items(ids=_OLD_ITEM_IDS + (SMARTHINT_OT_hover.bl_idname,))
    spec = HOTKEYS[hotkey_id()][0]
    for name, kw in HOVER_KEYMAPS:
        km = kc.keymaps.new(name=name, **kw)
        kmi = km.keymap_items.new(SMARTHINT_OT_hover.bl_idname, value="PRESS", **spec)
        _hotkey_items.append((km, kmi))
    if click_enabled():
        # One item in "User Interface" (asked first in every region, after Blender's own buttons).
        # The MIDDLEMOUSE twin is the same click when 'Emulate 3 Button Mouse' (Alt) is on; invoke
        # ignores real middle clicks.
        mods = CLICK_COMBOS[click_id()][0]
        km = kc.keymaps.new(name="User Interface")
        kmi = km.keymap_items.new(SMARTHINT_OT_alt_click.bl_idname, "LEFTMOUSE", "PRESS", **mods)
        _hotkey_items.append((km, kmi))
        emu = {k: v for k, v in mods.items() if k != "alt"}
        kmi = km.keymap_items.new(SMARTHINT_OT_alt_click.bl_idname, "MIDDLEMOUSE", "PRESS", **emu)
        _hotkey_items.append((km, kmi))
        # v1.3.3: the Alt key itself starts a short watcher (ends when Alt is released) that sees
        # the click before Blender's panel code: panel header titles and labels in Properties/sidebars
        kmw = kc.keymaps.new(name="Window")
        for key in ("LEFT_ALT", "RIGHT_ALT"):
            kmi = kmw.keymap_items.new(SMARTHINT_OT_alt_watch.bl_idname, key, "PRESS", any=True)
            _hotkey_items.append((kmw, kmi))
        # v1.3.8 (Windows): the Alt press can miss Blender (Alt pressed while another window had the
        # focus, Alt+Tab back, the press eaten by a menu / text field / another modal tool). Moving
        # the mouse with Alt held starts the same watcher, so the next Alt+click still works.
        kmi = None
        try:
            kmi = kmw.keymap_items.new(SMARTHINT_OT_alt_watch.bl_idname, "MOUSEMOVE", "ANY",
                                       alt=True, shift=-1, ctrl=-1, oskey=-1)
        except Exception:
            try:
                kmi = kmw.keymap_items.new(SMARTHINT_OT_alt_watch.bl_idname, "MOUSEMOVE", "ANY", any=True)
            except Exception:
                kmi = None
        if kmi is not None:
            _hotkey_items.append((kmw, kmi))


# ---------------------------------------------------------------- language (v1.4.0)
_I18N = {"lang": None, "relabeling": False}
_I18N_CTX = "SmartHint"


def _tr_prop(deferred, lang_):
    fn = getattr(deferred, "function", None)
    kw = getattr(deferred, "keywords", None)
    if fn is None or kw is None:
        return deferred
    kw = dict(kw)
    for key in ("name", "description"):
        if isinstance(kw.get(key), str):
            kw[key] = i18n.tr(kw[key], lang_)
    items = kw.get("items")
    if isinstance(items, (list, tuple)):
        kw["items"] = tuple((it[0], i18n.tr(it[1], lang_), i18n.tr(it[2], lang_)) + tuple(it[3:])
                            if isinstance(it, tuple) and len(it) >= 3 else it for it in items)
    kw.setdefault("translation_context", _I18N_CTX)
    try:
        return fn(**kw)
    except TypeError:
        kw.pop("translation_context", None)
        return fn(**kw)


def _i18n_apply(cls, lang_):
    """bl_label / bl_description / property names, tooltips, enum items -> lang_ (unregistered cls)."""
    for klass in cls.__mro__:
        mod = getattr(klass, "__module__", "") or ""
        if klass is object or mod.startswith(("bpy", "_bpy", "builtins")):
            continue
        d = klass.__dict__
        orig = d.get("_i18n_orig")
        if orig is None:
            orig = {a: d[a] for a in ("bl_label", "bl_description") if a in d}
            orig["__ann__"] = dict(d.get("__annotations__", {}) or {})
            klass._i18n_orig = orig
        for a in ("bl_label", "bl_description"):
            if a in orig:
                setattr(klass, a, i18n.tr(orig[a], lang_))
        if orig["__ann__"]:
            ann = klass.__dict__["__annotations__"]
            for k, v in orig["__ann__"].items():
                ann[k] = _tr_prop(v, lang_)
    if issubclass(cls, (bpy.types.Operator, bpy.types.Panel, bpy.types.Menu)) and "bl_translation_context" not in cls.__dict__:
        cls.bl_translation_context = _I18N_CTX


def _i18n_watch():
    try:
        if not _I18N["relabeling"] and i18n.lang(fresh=True) != _I18N["lang"]:
            i18n_relabel()
    except Exception as e:
        _warn_once("language watch", e)
    return 1.0


def _i18n_kick():
    _i18n_watch()
    return None


def i18n_relabel():
    """Re-register with the current language: names / tooltips, the dictionary, the tips and the
    module-level tables (submodules are reloaded by register())."""
    _I18N["relabeling"] = True
    try:
        unregister()
        register()
    finally:
        _I18N["relabeling"] = False
    try:
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                area.tag_redraw()
    except Exception:
        pass


def register():
    # Preferences first: they hold the language choice the rest depends on.
    guess = i18n.LANG_FORCE if i18n.LANG_FORCE in ("en", "ko") else (_I18N["lang"] or i18n.blender_lang())
    _i18n_apply(SmartHintPrefs, guess)
    try:
        bpy.utils.register_class(SmartHintPrefs)
    except ValueError:
        pass
    lang_ = i18n.lang(fresh=True)
    if lang_ != guess:
        bpy.utils.unregister_class(SmartHintPrefs)      # values survive a re-register
        _i18n_apply(SmartHintPrefs, lang_)
        bpy.utils.register_class(SmartHintPrefs)
    _I18N["lang"] = lang_
    _fresh_submodules()         # module-level tables are built in the current language
    core.data(reload=True)
    for c in classes:
        if c is SmartHintPrefs:
            continue
        _i18n_apply(c, lang_)
        bpy.utils.register_class(c)
    for name, ver, on, path in other_copies():
        print(f"[Smart Hint] WARNING: another copy is installed: '{name}' {ver} {'(enabled)' if on else ''} {path}"
              " -> uninstall it and restart Blender")
    try:
        _build_icons()
    except Exception as e:
        _warn_once("icons", e)
    bpy.types.UI_MT_button_context_menu.prepend(draw_button_context_menu)
    bpy.types.NODE_MT_context_menu.append(draw_node_context_menu)
    if hasattr(bpy.types, "INFO_MT_area"):
        bpy.types.INFO_MT_area.append(draw_area_menu)
    kc = bpy.context.window_manager.keyconfigs.addon
    _sweep_items(prefix="smart_hint.")      # v1.3.7: nothing of an older install survives
    if kc is not None:
        # One card shortcut everywhere: buttons/menus ("User Interface"), node editors (node
        # under the mouse) and the window itself (every other editor, headers, Preferences).
        _register_hotkeys()
        # Not a card shortcut: only remembers the node under the mouse for the node right-click menu.
        km = kc.keymaps.new(name="Node Editor", space_type="NODE_EDITOR")
        for key in (dict(type="RIGHTMOUSE", value="PRESS"), dict(type="W", value="PRESS"), dict(type="APP", value="PRESS")):
            kmi = km.keymap_items.new(SMARTHINT_OT_node_pick.bl_idname, **key)
            _addon_keymaps.append((km, kmi))
    try:
        nextstep.register()
    except Exception as e:
        _warn_once("nextstep register", e)
    if not _I18N["relabeling"] and not bpy.app.timers.is_registered(_i18n_watch):
        bpy.app.timers.register(_i18n_watch, first_interval=1.0, persistent=True)
    if not bpy.app.background:
        try:
            panels.start()      # v1.3.4: panel table (cached per Blender build; else made in a child Blender)
        except Exception as e:
            _warn_once("panel table", e)


def unregister():
    global _previews
    if not _I18N["relabeling"] and bpy.app.timers.is_registered(_i18n_watch):
        bpy.app.timers.unregister(_i18n_watch)
    try:
        nextstep.unregister()
    except Exception as e:
        _warn_once("nextstep unregister", e)
    try:
        card.close()
        card.free_textures()
    except Exception:
        pass
    for km, kmi in _addon_keymaps + _hotkey_items:
        try:
            km.keymap_items.remove(kmi)
        except Exception as e:
            _warn_once("keymap remove", e)
    _addon_keymaps.clear()
    _hotkey_items.clear()
    _sweep_items(prefix="smart_hint.")
    for menu, fn in ((bpy.types.NODE_MT_context_menu, draw_node_context_menu),
                     (bpy.types.UI_MT_button_context_menu, draw_button_context_menu),
                     (getattr(bpy.types, "INFO_MT_area", None), draw_area_menu)):
        if menu is None:
            continue
        try:
            menu.remove(fn)
        except Exception as e:
            _warn_once("menu remove", e)
    if _previews is not None:
        try:
            _bpy_previews.remove(_previews)
        except Exception as e:
            _warn_once("previews remove", e)
        _previews = None
    _icons.clear()
    for c in reversed(classes):
        try:
            bpy.utils.unregister_class(c)
        except Exception as e:
            _warn_once("unregister " + c.__name__, e)
