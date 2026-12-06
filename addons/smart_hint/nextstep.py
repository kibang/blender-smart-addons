# -*- coding: utf-8 -*-
"""Smart Hint v1.2: one-line '다음에 할 일' tip in the status bar (bottom-left).

- A 0.4 s timer looks at the last finished operator (window_manager.operators[-1]), the mode and
  the active object type. When a rule in nextstep_rules matches, the tip is drawn at the very
  left of the status bar (STATUSBAR_HT_header.prepend). Nothing is drawn while no tip is active.
- The status bar is redrawn through WorkSpace.status_text_set(None), but never while a modal
  operator runs in that window (that would wipe e.g. the G/R/S key hints): the redraw waits.
- v1.3.7: the Korean search popup (Shift+Alt+X) and its status bar icon were removed.
"""
import re
import time

import bpy
from .i18n import t as _tk  # noqa: E402  (v1.4.0: Korean / English)

from . import facts
from .nextstep_rules import RULES_SRC
from . import i18n
try:
    from .nextstep_rules import RULES_SRC_EN
except ImportError:        # pragma: no cover
    RULES_SRC_EN = RULES_SRC

# ------------------------------------------------------------------ rule table
_JOSA_LETTER_RIEUL = set("LR")          # 엘, 알 -> 로
_JOSA_LETTER_CONS = set("MN")           # 엠, 엔 -> 으로
_DIGIT_CONS = set("036")                # 영, 삼, 육 -> 으로 (일·칠·팔 end in ㄹ -> 로)
_WORD_CONS = {"TAB", "탭", "HOME", "홈", "SPACEBAR"}


def josa_ro(key):
    """'F2' -> '로', 'Tab' -> '으로', 'M' -> '으로', '숫자패드 0' -> '으로'."""
    k = (key or "").strip()
    if not k:
        return "로"
    last_tok = re.split(r"[+\s/]", k)[-1] or k
    if last_tok.upper() in _WORD_CONS:
        return "으로"
    ch = last_tok[-1]
    if "\uac00" <= ch <= "\ud7a3":
        f = (ord(ch) - 0xAC00) % 28
        return "로" if f in (0, 8) else "으로"          # no final consonant or ㄹ
    if ch.isdigit():
        return "으로" if ch in _DIGIT_CONS else "로"
    if ch.upper() in _JOSA_LETTER_CONS:
        return "으로"
    return "로"


def _parse_props(txt):
    out = {}
    for kv in filter(None, (x.strip() for x in (txt or "").split(","))):
        k, _, v = kv.partition(":")
        v = v.strip()
        if v.lower() in ("true", "false"):
            v = v.lower() == "true"
        else:
            try:
                v = int(v)
            except ValueError:
                pass
        out[k.strip()] = v
    return out


_PART_RX = re.compile(r"^\s*(?P<key>[^=:]*?)\s*(?:=\s*(?P<id>[a-z0-9_]+\.[a-z0-9_]+)\s*(?:\{(?P<props>[^}]*)\})?)?\s*:\s*(?P<text>.*)$")


def parse_rules(src=RULES_SRC):
    rules = []
    for ln in src.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        cols = [c.strip() for c in ln.split("|")]
        if len(cols) < 3:
            continue
        trig, title, parts_src = cols[0].split(), cols[1], cols[2]
        kw = cols[3] if len(cols) > 3 else ""
        parts = []
        for ps in parts_src.split(";;"):
            m = _PART_RX.match(ps)
            if not m or not m.group("text").strip():
                continue
            parts.append(dict(key=m.group("key").strip(), idname=m.group("id") or "",
                              props=_parse_props(m.group("props")), text=m.group("text").strip()))
        if trig and title and parts:
            rules.append(dict(id=len(rules), on=trig, title=title, parts=parts, kw=kw))
    return rules


RULES = parse_rules(RULES_SRC_EN if i18n.lang() == "en" else RULES_SRC)
_EXACT, _PREFIX = {}, []
for _r in RULES:
    for _t in _r["on"]:
        if _t.endswith("*"):
            _PREFIX.append((_t[:-1], _r))
        else:
            _EXACT.setdefault(_t, _r)


def rule_for(kind, name, value=None):
    """kind 'op' / 'mode' / 'sel'. For op, value = enum-ish property value (exact rule first)."""
    if value:
        r = _EXACT.get(f"{kind}:{name}:{value}")
        if r:
            return r
    r = _EXACT.get(f"{kind}:{name}")
    if r:
        return r
    if kind == "op":
        for pre, r in _PREFIX:
            if f"op:{name}".startswith(pre):
                return r
    return None


def live_key(part):
    """The user's keymap shortcut for the part's operator (KI's own keys win), else the default."""
    idn = part.get("idname")
    if idn:
        props = part.get("props") or {}
        try:
            found = facts.shortcuts(idn, lambda k: props.get(k), limit=4)
        except Exception:
            found = []
        if found:
            dk = part.get("key", "")
            for k, _km in found:          # prefer the documented default when it is still bound
                if k == dk:
                    return k
            return found[0][0]
    return part.get("key", "")


def part_text(part, key=None):
    key = live_key(part) if key is None else key
    t = part["text"]
    if not key:
        return t
    if t.startswith("= "):
        return f"{key} {t}"
    if i18n.lang() == "en":
        return f"{key}: {t}"
    return f"{key}{josa_ro(key)} {t}"


def rule_text(rule):
    return f"{rule['title']}: " + " · ".join(part_text(p) for p in rule["parts"])


# ------------------------------------------------------------------ watcher
TIP = {"rule": None, "text": "", "t": 0.0, "dirty": False}
_W = {"sig": None, "mode": None, "active": None, "timer": False}
IGNORE_PREFIX = ("view3d.select", "view3d.view", "view3d.zoom", "view3d.rotate", "view3d.move", "view3d.navigate",
                 "transform.", "ed.undo", "ed.redo", "screen.", "wm.", "object.select", "mesh.select", "armature.select",
                 "pose.select", "curve.select", "uv.select", "node.select", "graph.select", "action.select",
                 "outliner.", "buttons.", "image.view", "node.view", "graph.view", "action.view", "ui.", "smart_hint.",
                 "view2d.", "file.", "info.", "console.", "text.", "sequencer.select", "clip.select", "marker.select")
IGNORE_EXCEPT = ("screen.screen_full_area", "wm.save_mainfile", "wm.save_as_mainfile")


def _prefs():
    try:
        return bpy.context.preferences.addons[__package__].preferences
    except Exception:
        return None


def to_idname(bl_idname):
    if "_OT_" in bl_idname:
        a, b = bl_idname.split("_OT_", 1)
        return a.lower() + "." + b
    return bl_idname


def _op_value(op):
    """Enum-ish value of a finished operator (parent_set type, modifier_add type, node type ...)."""
    try:
        p = op.properties
    except Exception:
        return None
    for name in ("type", "mode", "action", "direction"):
        try:
            v = getattr(p, name)
        except Exception:
            continue
        if isinstance(v, str) and v:
            return v
    return None


def set_tip(rule, now=None):
    TIP.update(rule=rule, text=rule_text(rule) if rule else "", t=now or time.monotonic(), dirty=True, dim=False)


def clear_tip():
    if TIP["rule"] is not None:
        TIP.update(rule=None, text="", dirty=True)


def observe(op_name, op_value, mode, active_type, now=None, mode_changed=False, op_changed=False, active_changed=False):
    """Pure decision step (tested without a GUI). Returns the rule shown (or None = unchanged/cleared)."""
    rule = None
    if mode_changed:
        rule = rule_for("mode", mode)
    if rule is None and op_changed and op_name:
        ignored = op_name.startswith(IGNORE_PREFIX) and op_name not in IGNORE_EXCEPT
        rule = rule_for("op", op_name, op_value)
        if rule is None and not ignored:
            p = _prefs()
            if p is not None and getattr(p, "tip_mode", "FADE") == "STAY":
                clear_tip()          # 'until the next action'
    if rule is None and active_changed and mode == "OBJECT" and active_type:
        rule = rule_for("sel", active_type)
    if rule is not None:
        set_tip(rule, now)
    return rule


def _tick():
    try:
        p = _prefs()
        if p is None or not getattr(p, "tip_enabled", True):
            if TIP["rule"] is not None:
                clear_tip()
                _redraw_status()
            return 0.6
        wm = bpy.context.window_manager
        ops = wm.operators
        n = len(ops)
        last = ops[-1] if n else None
        sig = (n, last.as_pointer() if last is not None else 0)
        try:
            mode = bpy.context.mode
        except Exception:
            mode = None
        try:
            ob = bpy.context.view_layer.objects.active
        except Exception:
            ob = None
        active = (ob.name, ob.type) if ob is not None else None
        if _W["sig"] is None:                       # first look: remember, never tip old actions
            _W.update(sig=sig, mode=mode, active=active)
            return 0.4
        # a NEW operator finished: the list grew, or (full list) its last item is one we never saw.
        # Undo/redo shrinks or rewrites the list -> never re-tip an old action.
        op_changed = last is not None and (n > _W["sig"][0] or (n == _W["sig"][0] and sig[1] != _W["sig"][1]))
        mode_changed = mode != _W["mode"] and _W["mode"] is not None
        active_changed = active != _W["active"] and active is not None
        if op_changed or mode_changed or active_changed:
            observe(to_idname(last.bl_idname) if op_changed else "", _op_value(last) if op_changed else None,
                    mode, active[1] if active else None, mode_changed=mode_changed,
                    op_changed=op_changed, active_changed=active_changed)
        _W.update(sig=sig, mode=mode, active=active)
        if TIP["rule"] is not None and getattr(p, "tip_mode", "FADE") == "FADE":
            age = time.monotonic() - TIP["t"]
            secs = max(3, int(getattr(p, "tip_seconds", 15)))
            if age > secs:
                clear_tip()
            elif age > secs - 3 and not TIP.get("dim"):
                TIP["dim"] = True
                TIP["dirty"] = True
        if TIP["dirty"]:
            _redraw_status()
    except Exception as e:      # never let the timer die
        print("[Smart Hint] tip timer:", e)
    return 0.4


def _redraw_status():
    """Redraw every window's status bar; skipped (retried next tick) while a modal operator runs."""
    pending = False
    try:
        for win in bpy.context.window_manager.windows:
            try:
                if len(win.modal_operators):
                    pending = True
                    continue
                with bpy.context.temp_override(window=win, screen=win.screen):
                    win.workspace.status_text_set(None)
            except Exception:
                pending = True
    except Exception:
        pending = True
    TIP["dirty"] = pending


def draw_status(self, context):
    """STATUSBAR_HT_header.prepend: 💡 tip text [x] at the very left (v1.3.7: search icon removed)."""
    p = _prefs()
    if p is None or not getattr(p, "tip_enabled", True):
        return
    layout = self.layout
    row = layout.row(align=True)
    if TIP["rule"] is None:
        return
    if getattr(p, "tip_mode", "FADE") == "FADE":
        age = time.monotonic() - TIP["t"]
        if age > max(3, int(getattr(p, "tip_seconds", 15))) - 3:
            row.active = False          # fade: greyed for the last 3 seconds
    txt = TIP["text"]
    if len(txt) > 120:
        txt = txt[:118] + "…"
    row.label(text=txt, icon="LIGHT", translate=False)
    row.operator("smart_hint.tip_dismiss", text="", icon="X", emboss=False)
    layout.separator(factor=2.0)


class SMARTHINT_OT_tip_dismiss(bpy.types.Operator):
    bl_idname = "smart_hint.tip_dismiss"
    bl_label = _tk("팁 닫기")
    bl_description = _tk("왼쪽 아래 한 줄 팁 지우기")
    bl_options = {"INTERNAL"}

    def execute(self, context):
        clear_tip()
        _redraw_status()
        return {"FINISHED"}


classes = (SMARTHINT_OT_tip_dismiss,)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.STATUSBAR_HT_header.prepend(draw_status)
    _W.update(sig=None, mode=None, active=None)
    TIP.update(rule=None, text="", t=0.0, dirty=False)
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=1.0, persistent=True)


def unregister():
    try:
        if bpy.app.timers.is_registered(_tick):
            bpy.app.timers.unregister(_tick)
    except Exception:
        pass
    try:
        bpy.types.STATUSBAR_HT_header.remove(draw_status)
    except Exception:
        pass
    for c in reversed(classes):
        try:
            bpy.utils.unregister_class(c)
        except Exception:
            pass
