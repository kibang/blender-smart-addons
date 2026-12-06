# -*- coding: utf-8 -*-
"""Facts for the card's 4th section and the '지금:' line, read from Blender itself:
current value, RNA range/default, keymap shortcuts, node outputs. Everything here is
JSON-serializable (the 자세히 menu item passes the hint as JSON)."""
import math

import bpy
from .i18n import t as _tk  # noqa: E402  (v1.4.0: Korean / English)
from .i18n import iface as _iface  # noqa: E402

_INF = 1e30


def _num(v, digits=3):
    if isinstance(v, bool):
        return _tk("켜짐") if v else _tk("꺼짐")
    if isinstance(v, int):
        return str(v)
    try:
        v = float(v)
    except Exception:
        return str(v)
    if abs(v) >= 1e6:
        return f"{v:.3g}"
    s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _scene():
    try:
        return bpy.context.scene
    except Exception:
        return None


def fmt_value(prop, v):
    """Value as the user sees it (units, degrees, %)."""
    if isinstance(v, bool):
        return _tk("켜짐") if v else _tk("꺼짐")
    unit = getattr(prop, "unit", "NONE") or "NONE"
    sub = getattr(prop, "subtype", "NONE") or "NONE"
    sc = _scene()
    us = getattr(sc, "unit_settings", None)
    if unit == "ROTATION":
        if us is None or getattr(us, "system_rotation", "DEGREES") == "DEGREES":
            return _num(math.degrees(v), 2) + "°"
        return _num(v)
    if sub == "PERCENTAGE":
        return _num(v, 1) + "%"
    if unit in _UNITS and us is not None and isinstance(v, float) and (us.system != "NONE" or unit == "CAMERA"):
        try:
            k = {"LENGTH": 1, "AREA": 2, "VOLUME": 3}.get(unit, 0)
            scale = us.scale_length ** k if k else 1.0
            return bpy.utils.units.to_string("METRIC" if us.system == "NONE" else us.system, unit, v * scale, precision=3)
        except Exception:
            pass
    return _num(v)


_UNITS = {"LENGTH", "AREA", "VOLUME", "MASS", "VELOCITY", "ACCELERATION", "CAMERA", "POWER",
          "TEMPERATURE", "WAVELENGTH", "COLOR_TEMPERATURE", "FREQUENCY"}


def now_text(ptr, prop, index=-1):
    """'0 m' / '켜짐' / 'XYZ Euler' / '' (unknown or not worth showing)."""
    try:
        t = prop.type
        if t in ("FLOAT", "INT", "BOOLEAN"):
            n = int(getattr(prop, "array_length", 0) or 0)
            sub = getattr(prop, "subtype", "")
            v = getattr(ptr, prop.identifier)
            if n:
                if index is None or index < 0 or index >= n or sub in ("COLOR", "COLOR_GAMMA") \
                        or len([d for d in prop.array_dimensions if d]) > 1:
                    return ""
                v = v[index]
            return fmt_value(prop, v)
        if t == "ENUM":
            if prop.is_enum_flag:
                return ""
            cur = getattr(ptr, prop.identifier)
            for it in prop.enum_items:
                if it.identifier == cur:
                    return _iface(it.name) or cur
            try:     # dynamic enum (e.g. Cycles Denoiser): ask Blender for the button text
                nm = bpy.types.UILayout.enum_item_name(ptr, prop.identifier, cur) if cur else ""
            except Exception:
                nm = ""
            if nm:
                return _iface(nm) or nm
            return str(cur) if cur else ""
        if t == "POINTER":
            v = getattr(ptr, prop.identifier)
            if v is None:
                return _tk("비어 있음")
            return getattr(v, "name", "") or ""
        if t == "STRING":
            v = getattr(ptr, prop.identifier) or ""
            return v if 0 < len(v) <= 28 and getattr(prop, "subtype", "") != "PASSWORD" else ""
    except Exception:
        return ""
    return ""


def range_rows(ptr, prop, index=-1):
    """[[key, text]] for 값 범위, only from data Blender itself gives (RNA min/max/default)."""
    try:
        if prop.type not in ("FLOAT", "INT") or getattr(prop, "subtype", "") in ("COLOR", "COLOR_GAMMA"):
            return []
        is_sock = isinstance(ptr, bpy.types.NodeSocket)
        if is_sock and not ptr.bl_idname.endswith(("Factor", "Percentage")):
            return []   # generic float/int sockets: real per-socket range isn't exposed to Python
        n = int(getattr(prop, "array_length", 0) or 0)
        if n and (index is None or index < 0):
            return []
        hlo, hhi, slo, shi = prop.hard_min, prop.hard_max, prop.soft_min, prop.soft_max
    except Exception:
        return []
    inf_lo, inf_hi = hlo <= -_INF or (prop.type == "INT" and hlo <= -2 ** 31 + 1), \
        hhi >= _INF or (prop.type == "INT" and hhi >= 2 ** 31 - 1)
    f = lambda v: fmt_value(prop, v)
    rows = []

    def span(lo, hi, ilo, ihi):
        if ilo and ihi:
            return _tk("제한 없음")
        if ihi:
            return _tk('{0} 이상').format((f(lo)))
        if ilo:
            return _tk('{0} 이하').format((f(hi)))
        return f"{f(lo)} ~ {f(hi)}"
    soft_same = (slo == hlo or (inf_lo and slo <= -1e4)) and (shi == hhi or (inf_hi and shi >= 1e4))
    if soft_same:
        rows.append([_tk("범위"), span(hlo, hhi, inf_lo, inf_hi)])
    else:
        s_ilo, s_ihi = slo <= -1e4 and inf_lo, shi >= 1e4 and inf_hi
        rows.append([_tk("드래그로"), span(slo, shi, s_ilo, s_ihi)])
        rows.append([_tk("숫자로 입력"), span(hlo, hhi, inf_lo, inf_hi) + (_tk("까지") if not inf_hi else "")])
    if not is_sock:
        try:
            d = prop.default_array[index] if n else prop.default
            rows.append([_tk("기본값"), f(d)])
        except Exception:
            pass
    return rows


# ---------------------------------------------------------------- shortcuts
# v1.3.9: Blender keymap / editor / mode names stay in English. "어디서나" is a
# location gloss (Window / Screen / Frames), not a translated official name.
_KM_KO = {
    "Window": _tk("어디서나"), "Screen": _tk("어디서나"), "Frames": _tk("어디서나"),
    "Object Mode": "Object Mode", "Mesh": "Edit Mode",
    "3D View": "3D Viewport", "3D View Generic": "3D Viewport",
    "Node Editor": "Node Editor", "Node Generic": "Node Editor",
    "Pose": "Pose Mode", "Armature": "Armature Edit Mode", "Curve": "Curve Edit Mode",
    "Outliner": "Outliner", "Graph Editor": "Graph Editor", "Dopesheet": "Dope Sheet",
    "Image": "Image Editor", "UV Editor": "UV Editor", "Sequencer": "Video Sequencer",
    "Object Non-modal": "Object Mode", "Sculpt": "Sculpt Mode", "Weight Paint": "Weight Paint",
    "Vertex Paint": "Vertex Paint", "Text": "Text Editor", "Property Editor": "Properties",
    "Grease Pencil": "Grease Pencil", "Animation": "Animation", "Markers": "Timeline",
}
_MOD = (("ctrl", "Ctrl"), ("shift", "Shift"), ("alt", "Alt"), ("oskey", "Cmd"))
_KEY_NAME = {"ZERO": "0", "ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "FIVE": "5", "SIX": "6",
             "SEVEN": "7", "EIGHT": "8", "NINE": "9", "DEL": "Delete", "RET": "Enter", "ESC": "Esc",
             "SPACE": "Space", "TAB": "Tab", "BACK_SPACE": "Backspace", "MINUS": "-", "EQUAL": "=",
             "PERIOD": ".", "COMMA": ",", "SLASH": "/", "ACCENT_GRAVE": "`", "HOME": "Home", "END": "End",
             "PAGE_UP": "PageUp", "PAGE_DOWN": "PageDown", "LEFT_ARROW": "←", "RIGHT_ARROW": "→",
             "UP_ARROW": "↑", "DOWN_ARROW": "↓", "NUMPAD_PLUS": _tk("숫자패드 +"), "NUMPAD_MINUS": _tk("숫자패드 -"),
             "NUMPAD_PERIOD": _tk("숫자패드 ."), "NUMPAD_SLASH": _tk("숫자패드 /"), "NUMPAD_ASTERIX": _tk("숫자패드 *"),
             "NUMPAD_ENTER": _tk("숫자패드 Enter"), "LEFT_BRACKET": "[", "RIGHT_BRACKET": "]", "SEMI_COLON": ";",
             "QUOTE": "'", "BACK_SLASH": "\\"}


def key_text(kmi):
    t = kmi.type
    if t.startswith("NUMPAD_") and t[7:].isdigit():
        k = _tk("숫자패드 ") + t[7:]
    else:
        k = _KEY_NAME.get(t, t.title() if len(t) > 1 else t)
    mods = [name for attr, name in _MOD if getattr(kmi, attr, False) in (True, 1)]
    return "+".join(mods + [k])


def _kmi_props(kmi):
    out = {}
    try:
        p = kmi.properties
        if p is None:
            return out
        for k in p.keys():
            try:
                out[k] = getattr(p, k)
            except Exception:
                pass
    except Exception:
        pass
    return out


_KM_INDEX = {"t": 0.0, "kc": 0, "idx": {}}


def _km_index():
    """{idname: [(key text, keymap name, {prop: value}), ...]} from the user keyconfig, rebuilt
    every 3 s at most (right-click menus redraw often; the keymap has thousands of items)."""
    import time
    try:
        kc = bpy.context.window_manager.keyconfigs.user
    except Exception:
        return {}
    if kc is None:
        return {}
    now = time.time()
    if _KM_INDEX["kc"] == kc.as_pointer() and now - _KM_INDEX["t"] < 3.0:
        return _KM_INDEX["idx"]
    idx = {}
    for km in kc.keymaps:
        for kmi in km.keymap_items:
            try:
                if not kmi.active or kmi.map_type != "KEYBOARD" or kmi.value not in ("PRESS", "CLICK"):
                    continue
                if kmi.type in ("NONE", "TEXTINPUT") or kmi.key_modifier not in ("NONE", ""):
                    continue
                idx.setdefault(kmi.idname, []).append((key_text(kmi), km.name, _kmi_props(kmi)))
            except Exception:
                continue
    _KM_INDEX.update(t=now, kc=kc.as_pointer(), idx=idx)
    return idx


def shortcuts(idname, props=None, limit=2):
    """[[key text, keymap name]] from the user's keymap (respects KI's own changes).
    props: callable name -> current operator value (None = unknown). Keymap items that set a
    different value, or a non-flag value we can't check, are skipped (no wrong shortcut)."""
    found, seen = [], set()
    for t, km_name, kp in _km_index().get(idname, []):
        bad = False
        for k, v in kp.items():
            pv = props(k) if props is not None else None
            if pv is None:
                bad = not isinstance(v, bool)   # unknown value: only harmless flags allowed
            else:
                bad = pv != v
            if bad:
                break
        if bad or t in seen:
            continue
        seen.add(t)
        found.append([t, km_name])
    # keyboard-only shortcuts first, fewest modifiers first
    found.sort(key=lambda r: r[0].count("+"))
    return found[:limit]


def where_ko(km_name):
    return _KM_KO.get(km_name, "")


def op_key_rows(idname, props=None):
    rows = []
    for key, km in shortcuts(idname, props):
        w = where_ko(km)
        rows.append([key, _tk('{0}에서 누르면 바로 실행').format((w)) if w else _tk("누르면 바로 실행")])
    return rows


_TRANSFORM = {
    # pid: (move op, clear op (Object), clear op (PoseBone), whole text, axis text, clear text)
    "location": ("transform.translate", "object.location_clear", "pose.loc_clear",
                 _tk("마우스로 옮기기"), _tk("{a} 방향으로만 옮기기"), _tk("위치를 0으로 되돌리기 (X·Y·Z 모두)")),
    "rotation_euler": ("transform.rotate", "object.rotation_clear", "pose.rot_clear",
                       _tk("마우스로 돌리기"), _tk("{a}축으로만 돌리기"), _tk("회전을 0으로 되돌리기 (X·Y·Z 모두)")),
    "scale": ("transform.resize", "object.scale_clear", "pose.scale_clear",
              _tk("마우스로 크기 바꾸기"), _tk("{a} 방향으로만 늘이기·줄이기"), _tk("크기를 1로 되돌리기 (X·Y·Z 모두)")),
}


def transform_rows(ptr, pid, index=-1, comp=""):
    e = _TRANSFORM.get(pid)
    if e is None or not isinstance(ptr, (bpy.types.Object, bpy.types.PoseBone)):
        return []
    move = shortcuts(e[0], None, 1)
    if not move:
        return []
    rows = []
    k = move[0][0]
    if comp and index is not None and index >= 0:
        rows.append([f"{k} → {comp}", e[4].format(a=comp)])
    else:
        rows.append([k, e[3]])
    clear = shortcuts(e[1] if isinstance(ptr, bpy.types.Object) else e[2], None, 1)
    if clear:
        rows.append([clear[0][0], e[5]])
    return rows
