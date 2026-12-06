# -*- coding: utf-8 -*-
"""Smart Hint card (자세히 / the shortcut, default Alt+X), drawn with blf + gpu in a POST_PIXEL draw handler and
closed by a modal operator. Two looks, user-selectable:
  G = small tooltip card: mini 전/후 pictures left, title, bold main line, '언제' line, current value.
  H = big card with numbered sections ① 뭐 하는 칸? ② 그림으로 보면 ③ 언제 ④ (값 범위 /
      단축키 / 출구 / 선택지 / 알아둘 점, whatever Blender itself can tell us).
The card scales (70%–160%, Ctrl+wheel, +/- keys, the − / + chips or dragging the corner grip).
Works on 4.2 - 5.3 (blf.size(font, size) without dpi, 'UNIFORM_COLOR' / 'IMAGE' builtin shaders)."""
import math
import re

import time
import bpy
from .i18n import t as _tk  # noqa: E402  (v1.4.0: Korean / English)
import blf
import gpu
from gpu_extras.batch import batch_for_shader

from . import core

FONT = 0
_TEX = {}   # path -> GPUTexture (created on first draw, freed in close_all)
_S = {"handle": None, "space": None, "region_ptr": 0, "blocks": [], "mx": 0, "my": 0, "rect": None,
      "model": None, "style": "G", "mode": "GH", "scale": 100, "pin": None, "hits": [], "drag": None,
      "reg_xy": (0, 0), "on_change": None, "cache": None,
      "key": ("X", False, False, True), "key_label": "Alt+X",
      # v1.3.1: move the card by dragging it (title/body); the place is remembered per editor type
      "move": None, "editor": "", "saved": None, "on_move": None, "strips": (0, 0), "custom": False}

DRAG_PX = 10         # v1.3.4: a press that moves less than this (x UI scale) is a click: closes the card.
                     # v1.3.3 used 4 px, so a normal click with a little hand shake dragged the card
# editor strips drawn over the main region (region overlap) that the card should stay off when it can
_STRIPS = ("HEADER", "TOOL_HEADER", "ASSET_SHELF", "ASSET_SHELF_HEADER", "FOOTER")

SCALE_MIN, SCALE_MAX, SCALE_STEP = 70, 160, 10

# point sizes at 100 % (Blender UI text is 11): from the G / H mockups KI picked
SIZES = {
    "G": {"title": 10, "big": 15, "body": 12, "small": 10, "badge": 9},
    "H": {"big": 16, "head": 12, "body": 13, "row": 12, "detail": 12, "note": 11, "small": 10, "badge": 9},
}
# old dark-card sizes: still used by blocks_for() line metrics (tests / plain popup fallback)
STYLE = {
    "title": (9, (0.75, 0.80, 0.90, 1.0)), "big": (12, (1.00, 0.86, 0.35, 1.0)),
    "mid": (9, (0.80, 0.92, 1.00, 1.0)), "ctx": (9, (0.72, 0.78, 0.86, 1.0)),
    "body": (9, (0.85, 0.85, 0.85, 1.0)), "head": (9, (0.60, 0.80, 1.00, 1.0)),
    "note": (9, (1.00, 0.70, 0.45, 1.0)), "small": (8, (0.62, 0.62, 0.66, 1.0)),
    "debug": (8, (0.55, 0.85, 0.55, 1.0)),
}


def _c(r, g, b, a=255):
    return (r / 255.0, g / 255.0, b / 255.0, a / 255.0)


INK, INK2, MUTED = _c(18, 20, 26), _c(52, 58, 70), _c(100, 106, 120)
TEAL, BLUE, ORANGE = _c(13, 128, 120), _c(37, 99, 235), _c(160, 80, 0)
DEBUG = _c(40, 120, 40)
BG = {"G": _c(255, 255, 255), "H": _c(252, 251, 248)}
BORDER = {"G": _c(205, 210, 220), "H": _c(222, 218, 208)}
CHIP_OFF, CHIP_TXT = _c(232, 234, 238), _c(70, 76, 90)


def _ui_scale():
    try:
        return bpy.context.preferences.system.ui_scale or bpy.context.preferences.view.ui_scale or 1.0
    except Exception:
        return 1.0


def blocks_for(h, debug=False):
    """Hint dict -> [(style, text)] in reading order."""
    b = []
    b.append(("title", core._title_ko(h) if not h.get("a") else h.get("title", "")))
    if h.get("pre"):
        b.append(("small", h["pre"]))
    if h.get("comp_a"):
        # Location X etc: the component line is the analogy, the whole property is context
        b.append(("big", h["comp_a"]))
        whole = h.get("a") or core.fallback_text(h)
        if whole:
            b.append(("ctx", _tk('전체 {0}: {1}').format((h.get('title_whole', '')), (whole))))
        w, n = core.use_text(h)
        if w:
            b.append(("mid", core.use_line(w)))
        if n:
            b.append(("note", core.note_line(n)))
    elif h.get("a"):
        b.append(("big", h["a"]))
    else:
        b.append(("big", core.fallback_text(h)))
        fn = core.fallback_note(h)
        if fn:
            b.append(("small", fn))
    if h.get("w") and not h.get("comp_a"):
        b.append(("mid", core.use_line(h["w"])))
        if h.get("n"):
            b.append(("note", core.note_line(h["n"])))
    if h.get("thumb"):
        b.append(("thumbs", h["thumb"]))
    if h.get("parts"):
        b.append(("head", h.get("parts_head", _tk("이 패널의 버튼·칸"))))
    for x in h.get("extra", []):
        b.append(("body", "• " + x))
    for v in h.get("values", []):
        b.append(("body", _tk("▶ 지금 값 ") + core.enum_text(v, debug)))
    if h.get("enum"):
        b.append(("head", _tk("선택지 전체")))
        for v in h["enum"][:30]:
            b.append(("body", "• " + core.enum_text(v, debug)))
    if debug:
        if h.get("orig"):
            b.append(("debug", _tk("[디버그] 영문 설명: ") + h["orig"]))
        b.append(("debug", _tk("[디버그] 키: ") + h.get("key", "")))
    b.append(("small", _tk("아무 데나 클릭 / Esc = 닫기")))
    return b




# ------------------------------------------------------------------ content model (G and H)
_SHORTCUT = re.compile(r"^(Ctrl|Shift|Alt|Cmd|F\d|[A-Z0-9]$|[A-Z0-9][ +→])")


def _split_main(text):
    """'big. detail' / 'big: detail' / 'big (detail)' -> (big, detail)."""
    t = " ".join((text or "").split())
    m = re.match(r"^(.{4,}?[^\d\s])\.\s+(.+)$", t)
    if m:
        return m.group(1), m.group(2).rstrip(".")
    i = t.find(": ")
    if 3 <= i <= 18 and "(" not in t[:i]:
        return t[:i], t[i + 2:]
    m = re.match(r"^(.{6,}?)\s*\(([^()]{2,40})\)$", t)
    if m and not _SHORTCUT.match(m.group(2)):
        return m.group(1), m.group(2)
    return t, ""


_S1 = {"prop": _tk("뭐 하는 칸?"), "socket": _tk("뭐 하는 칸?"), "node": _tk("뭐 하는 노드?"), "op": _tk("뭐 하는 기능?"),
       "menu": _tk("뭐 하는 메뉴?"), "space": _tk("뭐 하는 화면?"), "outliner": _tk("뭐가 들어 있는 줄?"),
       "outliner_btn": _tk("뭐 하는 아이콘?"), "panel": _tk("뭐 하는 패널?"),
       "object": _tk("뭐 하는 물체?")}


def _section4(h):
    """(head, rows) or None. rows: [key, text] or [key, text, 'cur']. Only facts Blender gives
    (keymap, RNA range, enum items, node sockets) or our dictionary; nothing invented."""
    kind = h.get("kind", "")
    pt = list(h.get("ptype") or ()) + ["", "", "", ""]
    ptype, sub = pt[0], pt[1]
    if kind == "node" or (kind == "op" and h.get("outs")):
        o = h.get("outs") or []
        if len(o) == 2 and o[1]:
            return o[0], [list(r) for r in o[1]]
        return None
    if h.get("parts"):
        return h.get("parts_head", _tk("이 패널의 버튼·칸")), [[p[0], p[1]] for p in h["parts"][:8]]
    if h.get("keys"):
        return _tk("단축키"), [list(r) for r in h["keys"]]
    if h.get("enum"):
        cur = {v[0] for v in h.get("values", [])}
        rows = []
        for v in h["enum"]:
            txt = v[2] or v[3]
            if not txt:
                kn = v[5] if len(v) > 5 else ""
                txt = kn if kn and kn != v[1] else ""
            rows.append([v[1], txt] + (["cur"] if v[0] in cur else []))
        if not any(r[1] for r in rows):
            return None
        if len(rows) > 8:
            keep = rows[:8]
            for r in rows[8:]:          # the current choice is always visible
                if len(r) > 2:
                    keep[-1] = r
            keep.append(["…", _tk('그 밖에 {0}개 더 (칸을 누르면 목록이 나옴)').format((len(rows) - 8))])
            rows = keep
        return _tk("선택지"), rows
    if h.get("range"):
        return _tk("값 범위"), [list(r) for r in h["range"]]
    rows = []
    if ptype == "BOOLEAN" or (ptype == "SOCKET" and sub == "BOOLEAN"):
        rows.append([_tk("켜고 끄기"), _tk("누를 때마다 켜짐과 꺼짐이 바뀜")])
    ko = (h.get("ko") or "").strip()
    if h.get("a") and ko and ko != h.get("a") and core._has_hangul(ko):
        rows.append([_tk("공식 번역"), ko])
    for x in h.get("extra", []):
        if x.startswith(_tk("소켓 종류: ")):
            rows.append([_tk("소켓 종류"), x[len(_tk("소켓 종류: ")):]])
    return (_tk("알아둘 점"), rows) if rows else None


def model_for(h, debug=False):
    """Hint dict -> what both card looks draw (pure data, testable headless)."""
    kind = h.get("kind", "")
    pt = list(h.get("ptype") or ()) + ["", "", "", ""]
    title_en = h.get("title", "")
    if kind == "socket" and " › " in title_en:
        title_en = title_en.split(" › ")[-1]
    # v1.3.9: Blender names (object / menu / tool / panel / editor) stay in English.
    # Do not append the official Korean translation ("Mesh · 메시").
    title = title_en
    src = ""
    if h.get("comp_a"):
        main = h["comp_a"]
        lab = h.get("comp", "")
        if lab and main.startswith(lab + ":"):
            main = main[len(lab) + 1:].strip()
    elif h.get("a"):
        main = h["a"]
    else:
        main = core.fallback_text(h)
        src = core.fallback_note(h)
    big, detail = _split_main(main)
    w, n = core.use_text(h)
    notes = []
    if n:
        notes.append(core.note_line(n))
    if h.get("comp_a"):
        whole = h.get("a") or core.fallback_text(h)
        if whole:
            notes.append(_tk('※ 전체 {0} = {1}').format((h.get('title_whole', '')), (whole)))
    if h.get("node_title") and h.get("node_a") and kind in ("socket", "prop"):
        notes.append(_tk('※ 노드: {0} = {1}').format((h['node_title']), (h['node_a'])))
    dbg = []
    if debug:
        if h.get("orig"):
            dbg.append(_tk("[디버그] 영문 설명: ") + h["orig"])
        dbg.append(_tk("[디버그] 키: ") + h.get("key", ""))
    s1 = _S1.get(kind, _tk("뭐 하는 칸?"))
    if h.get("parts") and kind == "prop":
        s1 = _tk("뭐 하는 패널?")
    now = h.get("now") or ""
    # current value: a checkbox for on/off, a small grey chip for numbers / choices (no '지금:' word)
    now_kind = ("on" if now == _tk("켜짐") else "off") if now in (_tk("켜짐"), _tk("꺼짐")) else ("value" if now else "")
    return {
        "title": title, "pre": h.get("pre", ""), "big": big, "detail": detail, "src": src,
        "when": core.use_line(w), "now": now, "now_kind": now_kind, "notes": notes,
        "thumb": h.get("thumb", ""), "s1": s1, "s4": _section4(h), "debug": dbg,
        "tip": h.get("tip", ""),
    }


# ------------------------------------------------------------------ text helpers
def _set_size(pt, s):
    blf.size(FONT, pt * s)


def _tw(text, pt, s):
    _set_size(pt, s)
    return blf.dimensions(FONT, text)[0]


def wrap_px(text, width, pt, s):
    """Pixel wrap (Korean has few spaces: long words break by characters).
    No one-word orphan: a tiny last line pulls the previous word down."""
    _set_size(pt, s)
    out, line = [], ""
    for word in (text or "").split(" "):
        cand = (line + " " + word) if line else word
        if blf.dimensions(FONT, cand)[0] <= width:
            line = cand
            continue
        if line:
            out.append(line)
        line = ""
        for ch in word:
            if blf.dimensions(FONT, line + ch)[0] > width and line:
                out.append(line)
                line = ch
            else:
                line += ch
    if line:
        out.append(line)
    if len(out) > 1 and len(out[-1]) <= 3 and " " in out[-2]:
        a, b = out[-2].rsplit(" ", 1)
        cand = b + " " + out[-1]
        if blf.dimensions(FONT, cand)[0] <= width:
            out[-2:] = [a, cand]
    return out or [""]


def _clip_lines(lines, n):
    if len(lines) <= n:
        return lines
    keep = lines[:n]
    keep[-1] = keep[-1].rstrip() + "…"
    return keep


def layout_lines(blocks, width, s, max_h=None):
    """Old line metrics for blocks_for() output -> [(style, text, height)], total height."""
    lines = []
    for style, text in blocks:
        if style == "thumbs":
            lines.append([style, text, 112 * s])
            continue
        pt = STYLE[style][0]
        for ln in wrap_px(text, width, pt, s):
            lines.append([style, ln, pt * s * 1.42])
    total = sum(l[2] for l in lines)
    return lines, total


# ------------------------------------------------------------------ layout -> draw list
# Items use card-local coords: x right, y DOWN from the card top. Kinds:
#  ("t", x, y_top, text, pt, rgba, bold)   ("img", x, y, w, h, path)   ("badge", x, y, text)
#  ("dot", cx, cy, r, rgba, text)          ("hline", x0, x1, y, rgba)   ("chip", x0, y0, x1, y1, on, text, name)
#  ("grip", x1, y1)

class _L:
    def __init__(self, s):
        self.s = s
        self.items = []

    def text(self, x, y, txt, pt, col, bold=False):
        self.items.append(("t", x, y, txt, pt, col, bold))

    def para(self, x, y, txt, pt, col, width, lh=1.45, bold=False, max_lines=None):
        lines = wrap_px(txt, width, pt, self.s)
        if max_lines:
            lines = _clip_lines(lines, max_lines)
        for ln in lines:
            self.text(x, y, ln, pt, col, bold)
            y += pt * lh * self.s
        return y

    def now_row(self, x, y, m, pt, width):
        """Current value: [✓] 켜짐 / [ ] 꺼짐 or a rounded value chip [ 128 ]. -> new y"""
        s = self.s
        kind, txt = m.get("now_kind", ""), m.get("now", "")
        if not kind:
            return y
        lh = pt * 1.6 * s
        if kind in ("on", "off"):
            box = round(pt * 1.12 * s)
            by = y + (lh - box) / 2
            self.items.append(("check", x, by, box, kind == "on"))
            self.text(x + box + 6 * s, y + lh / 2 - 0.66 * pt * s, txt, pt, INK2)
            return y + lh
        padx = 7 * s
        _set_size(pt, s)
        maxw = width - 2 * padx
        if blf.dimensions(FONT, txt)[0] > maxw:
            while txt and blf.dimensions(FONT, txt + "…")[0] > maxw:
                txt = txt[:-1]
            txt += "…"
        w = blf.dimensions(FONT, txt)[0] + 2 * padx
        self.items.append(("vchip", x, y, w, lh, txt, pt))
        return y + lh


# What KI sees: the two display modes are "A" (compact, internal G) and "B" (detailed, internal H).
MODE_LABEL = {"G": "A", "H": "B"}


def _footer_text(style, mode):
    click = _S.get("click")
    cv = _S.get("click_view")
    if _S.get("obj_card") and cv:         # v1.3.5 object card: the viewport click opens the next one
        tail = _tk(' · {0} = 다른 물체 카드 · 끌기 = 이동 · 클릭/Esc = 닫기').format((cv[4]))
    else:
        tail = (_tk(' · {0} = 그 칸 카드').format((click[4])) if click else "") + _tk(" · 끌기 = 이동 · 클릭/Esc = 닫기")
    if mode == "GH":
        return _S.get("key_label", "Alt+X") + _tk(" 한 번 더 = ") + (_tk("자세히") if style == "G" else _tk("작게")) + tail
    return tail[3:]


def is_click_combo(event):
    """Alt+click (or the combo chosen in prefs) outside the card: close it and let Smart Hint's
    click operator open the card of what was clicked. _S['click'] = (ctrl, shift, alt, emulated, label)."""
    if event.value != "PRESS":
        return False
    for c in (_S.get("click"), _S.get("click_view")):    # v1.3.5: + the viewport object click
        if not c:
            continue
        ctrl, shift, alt, emu, _label = c
        if event.type == "LEFTMOUSE":
            if bool(event.ctrl) == ctrl and bool(event.shift) == shift and bool(event.alt) == alt:
                return True
        elif event.type == "MIDDLEMOUSE" and emu and alt:      # Emulate 3 Button Mouse turns Alt+LMB into MMB
            if bool(event.ctrl) == ctrl and bool(event.shift) == shift:
                return True
    return False


def _pack_segments(text, width, pt, s):
    """Footer lines broken only between ' · ' parts (a part that is too long alone still wraps)."""
    out = []
    for seg in text.split(" · "):
        if out and _tw(out[-1] + " · " + seg, pt, s) <= width:
            out[-1] += " · " + seg
        elif _tw(seg, pt, s) <= width:
            out.append(seg)
        else:
            out.extend(wrap_px(seg, width, pt, s))
    return out


def _footer(L, W, y, style, mode, scale_pct):
    """Footer row: hint text left; [A|B] (internal G|H) [− 100% +] chips right; corner grip. -> new y"""
    s = L.s
    P = 12 * s
    ch = 18 * s
    pad = 7 * s
    _set_size(10, s)
    chips = []
    x = W - P - 10 * s           # leave room for the grip
    for name, txt in (("plus", "+"), ("pct", f"{scale_pct}%"), ("minus", "−")):
        w = max(blf.dimensions(FONT, txt)[0] + 2 * pad, ch)
        chips.append((name, txt, x - w, x))
        x -= w + (2 * s if name != "minus" else 8 * s)
    for name in ("H", "G"):
        w = ch + 4 * s
        chips.append((name, MODE_LABEL[name], x - w, x))
        x -= w + 1 * s
    if _S.get("custom"):           # card was moved / opened at a remembered place: one click = back to auto
        x -= 7 * s
        w = max(blf.dimensions(FONT, _tk("원위치"))[0] + 2 * pad, ch)
        chips.append(("reset", _tk("원위치"), x - w, x))
        x -= w
    left_w = x - P - 8 * s
    ft = _footer_text(style, mode)
    lines = _pack_segments(ft, max(left_w, 60 * s), 10, s)
    lh = 10 * 1.5 * s
    row_h = max(ch, lh * len(lines))
    ty = y + (row_h - lh * len(lines)) / 2
    for ln in lines:
        L.text(P, ty + 1 * s, ln, 10, MUTED)
        ty += lh
    cy0 = y + (row_h - ch) / 2
    for name, txt, x0, x1 in chips:
        on = (name == style)
        L.items.append(("chip", x0, cy0, x1, cy0 + ch, on, txt, name))
    return y + row_h


def _thumb_pair(L, x, y, iw, ih, gap, tid, arrow):
    paths = core.thumb_paths(tid)
    for i, (p, lab) in enumerate(zip(paths, (_tk("전"), _tk("후")))):
        xx = x + i * (iw + gap)
        L.items.append(("img", xx, y, iw, ih, p))
        L.items.append(("badge", xx + 3 * L.s, y + 3 * L.s, lab))
    if arrow:
        L.text(x + iw + gap / 2 - _tw("→", 14, L.s) / 2, y + ih / 2 - 9 * L.s, "→", 14, TEAL, True)


def layout_G(m, s, mode, scale_pct):
    Z = SIZES["G"]
    L = _L(s)
    P = 12 * s
    has_img = bool(m["thumb"])
    iw, ih, gap = 96 * s, 72 * s, 4 * s
    W = (440 if has_img else 340) * s
    tx = P + (2 * iw + gap + 14 * s if has_img else 0)
    tw = W - tx - P
    if has_img:
        _thumb_pair(L, P, P, iw, ih, gap, m["thumb"], False)
    y = 10 * s
    y = L.para(tx, y, m["title"], Z["title"], MUTED, tw, 1.55, max_lines=2)
    if m["pre"]:
        y = L.para(tx, y, m["pre"], Z["small"], MUTED, tw, 1.5, max_lines=2)
    y += 2 * s
    y = L.para(tx, y, m["big"], Z["big"], INK, tw, 1.38, bold=True, max_lines=4)
    if m["src"]:
        y = L.para(tx, y + 1 * s, m["src"], Z["small"], MUTED, tw, 1.5)
    body = m["when"] or m["detail"]
    if body:
        y = L.para(tx, y + 4 * s, body, Z["body"], INK2, tw, 1.45, max_lines=3)
    if m["now"]:
        y = L.now_row(tx, y + 5 * s, m, Z["body"], tw)
    if m.get("tip"):          # v1.3.5 object card: the one key to know (B lists it with the rest)
        y = L.para(tx, y + 4 * s, m["tip"], Z["small"], TEAL, tw, 1.45, max_lines=2)
    for d in m["debug"]:
        y = L.para(tx, y + 2 * s, d, Z["small"], DEBUG, tw, 1.45)
    y = max(y, (P + ih) if has_img else 0) + 9 * s
    L.items.append(("hline", P, W - P, y, _c(230, 232, 238)))
    y = _footer(L, W, y + 6 * s, "G", mode, scale_pct) + 8 * s
    return L.items, W, y


def layout_H(m, s, mode, scale_pct):
    Z = SIZES["H"]
    L = _L(s)
    W = 410 * s
    CX = 42 * s
    cw = W - CX - 16 * s
    n = [0]

    def head(label, y):
        n[0] += 1
        L.items.append(("dot", 24 * s, y + 10 * s, 10 * s, TEAL, str(n[0])))
        L.text(CX, y + 3 * s, label, Z["head"], TEAL, True)
        return y + 27 * s
    y = 11 * s
    y = L.para(16 * s, y, m["title"], Z["small"], MUTED, W - 32 * s, 1.5, max_lines=2)
    if m["pre"]:
        y = L.para(16 * s, y, m["pre"], Z["small"], MUTED, W - 32 * s, 1.5, max_lines=2)
    y += 6 * s
    y = head(m["s1"], y)
    y = L.para(CX, y, m["big"], Z["big"], INK, cw, 1.38, bold=True, max_lines=4)
    if m["detail"]:
        y = L.para(CX, y + 1 * s, m["detail"], Z["detail"], INK2, cw, 1.45, max_lines=3)
    if m["src"]:
        y = L.para(CX, y + 1 * s, m["src"], Z["small"], MUTED, cw, 1.5)
    y += 9 * s
    if m["thumb"]:
        y = head(_tk("그림으로 보면"), y)
        iw, ih, gap = 128 * s, 96 * s, 26 * s
        k = min(1.0, cw / (2 * iw + gap))
        _thumb_pair(L, CX, y, iw * k, ih * k, gap * k, m["thumb"], True)
        y += ih * k + 12 * s
    if m["when"]:
        y = head(_tk("언제"), y)
        y = L.para(CX, y, m["when"], Z["body"], INK, cw, 1.45, max_lines=4) + 8 * s
    if m["s4"]:
        label, rows = m["s4"]
        y = head(label, y)
        _set_size(Z["row"], s)
        kmax = max(blf.dimensions(FONT, r[0])[0] for r in rows) if rows else 0
        kw = min(kmax + 14 * s, cw * 0.42)
        for r in rows:
            cur = len(r) > 2
            kl = wrap_px(r[0], kw - 10 * s, Z["row"], s)[:2]
            vl = wrap_px(r[1], cw - kw, Z["row"], s)[:3] if r[1] else []
            yy = y
            for ln in kl:
                L.text(CX, yy, ln, Z["row"], BLUE if cur else INK, True)
                yy += Z["row"] * 1.45 * s
            yv = y
            for ln in vl:
                L.text(CX + kw, yv, ln, Z["row"], INK2)
                yv += Z["row"] * 1.45 * s
            y = max(yy, yv) + 3 * s
        y += 4 * s
    if m["now"]:
        y = L.now_row(CX, y, m, Z["row"], cw) + 3 * s
    for nt in m["notes"][:3]:
        y = L.para(CX, y + 2 * s, nt, Z["note"], ORANGE, cw, 1.45, max_lines=3)
    for d in m["debug"]:
        y = L.para(CX, y + 2 * s, d, Z["small"], DEBUG, cw, 1.45)
    y += 10 * s
    L.items.append(("hline", 16 * s, W - 16 * s, y, _c(232, 228, 218)))
    y = _footer(L, W, y + 6 * s, "H", mode, scale_pct) + 8 * s
    return L.items, W, y


def layout(m, style, s, mode="GH", scale_pct=100):
    return (layout_H if style == "H" else layout_G)(m, s, mode, scale_pct)


# ------------------------------------------------------------------ gpu primitives
def _tris(shader, pts, tris, col):
    batch = batch_for_shader(shader, "TRIS", {"pos": pts}, indices=tris)
    shader.uniform_float("color", col)
    batch.draw(shader)


def _round_pts(x0, y0, x1, y1, r, seg=6):
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _fill_poly(shader, pts, col):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    allp = [(cx, cy)] + pts
    tris = [(0, i, i + 1) for i in range(1, len(pts))] + [(0, len(pts), 1)]
    _tris(shader, allp, tris, col)


def _rrect(shader, x0, y0, x1, y1, r, col):
    _fill_poly(shader, _round_pts(x0, y0, x1, y1, r), col)


def _circle(shader, cx, cy, r, col, seg=24):
    _fill_poly(shader, [(cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg))
                        for i in range(seg)], col)


def _rect(shader, x0, y0, x1, y1, col):
    _tris(shader, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [(0, 1, 2), (0, 2, 3)], col)


def _texture(path):
    t = _TEX.get(path)
    if t is None:
        import array
        img = bpy.data.images.load(path, check_existing=False)
        try:
            w, h = img.size
            px = array.array("f", bytes(4 * w * h * 4))
            img.pixels.foreach_get(px)
            buf = gpu.types.Buffer("FLOAT", w * h * 4, px)
            t = gpu.types.GPUTexture((w, h), format="RGBA16F", data=buf)
        finally:
            bpy.data.images.remove(img)
        _TEX[path] = t
    return t


def _draw_text(x, y, txt, pt, col, bold, s):
    _set_size(pt, s)
    blf.color(FONT, *col)
    blf.position(FONT, x, y, 0)
    blf.draw(FONT, txt)
    if bold:   # faux bold: Python blf has no weight control
        blf.position(FONT, x + max(1.0, round(0.07 * pt * s)), y, 0)
        blf.draw(FONT, txt)


def _draw_items(items, X0, TOP, s):
    ui = gpu.shader.from_builtin("UNIFORM_COLOR")
    img_sh = None
    hits = []
    for it in items:
        k = it[0]
        if k != "t":
            gpu.state.blend_set("ALPHA")    # blf.draw resets the blend mode
        if k == "t":
            _, x, y, txt, pt, col, bold = it
            if not txt:
                continue
            # y is the line top: baseline ~ 0.8 em below
            _draw_text(X0 + x, TOP - y - pt * s * 1.02, txt, pt, col, bold, s)
        elif k == "img":
            _, x, y, w, h, path = it
            xa, ya = X0 + x, TOP - y - h
            _rect(ui, xa - 1, ya - 1, xa + w + 1, ya + h + 1, _c(200, 204, 212))
            try:
                tex = _texture(path)
            except Exception:
                continue
            img_sh = img_sh or gpu.shader.from_builtin("IMAGE")
            batch = batch_for_shader(img_sh, "TRIS", {"pos": [(xa, ya), (xa + w, ya), (xa + w, ya + h), (xa, ya + h)],
                                                      "texCoord": [(0, 0), (1, 0), (1, 1), (0, 1)]},
                                     indices=[(0, 1, 2), (0, 2, 3)])
            img_sh.bind()
            img_sh.uniform_sampler("image", tex)
            batch.draw(img_sh)
        elif k == "badge":
            _, x, y, txt = it
            pt = SIZES["G"]["badge"]
            w = _tw(txt, pt, s) + 8 * s
            h = 14 * s
            xa, ya = X0 + x, TOP - y - h
            ui.bind()
            _rrect(ui, xa, ya, xa + w, ya + h, 7 * s, _c(18, 20, 26, 225))
            _draw_text(xa + 4 * s, ya + 3.5 * s, txt, pt, _c(255, 255, 255), False, s)
        elif k == "dot":
            _, cx, cy, r, col, txt = it
            ui.bind()
            _circle(ui, X0 + cx, TOP - cy, r, col)
            pt = SIZES["H"]["head"]
            _draw_text(X0 + cx - _tw(txt, pt, s) / 2 - 0.3 * s, TOP - cy - pt * s * 0.36, txt, pt, _c(255, 255, 255), True, s)
        elif k == "check":
            _, x, y, sz, on = it
            xa, ya = X0 + x, TOP - y - sz
            r = max(2.0, 3 * s)
            ui.bind()
            if on:
                _rrect(ui, xa, ya, xa + sz, ya + sz, r, TEAL)
                w = max(1.6, 1.9 * s)       # check mark: two thick strokes
                p0, p1, p2 = (xa + sz * 0.22, ya + sz * 0.52), (xa + sz * 0.42, ya + sz * 0.30), (xa + sz * 0.78, ya + sz * 0.72)
                for a, b in ((p0, p1), (p1, p2)):
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    ln = math.hypot(dx, dy) or 1.0
                    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
                    _tris(ui, [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)],
                          [(0, 1, 2), (0, 2, 3)], _c(255, 255, 255))
                    _circle(ui, b[0], b[1], w / 2, _c(255, 255, 255), 10)
                _circle(ui, p0[0], p0[1], w / 2, _c(255, 255, 255), 10)
            else:
                bw = max(1.0, 1.2 * s)
                _rrect(ui, xa, ya, xa + sz, ya + sz, r, _c(150, 156, 170))
                _rrect(ui, xa + bw, ya + bw, xa + sz - bw, ya + sz - bw, max(1.0, r - bw), _c(255, 255, 255))
        elif k == "vchip":
            _, x, y, w, h, txt, pt = it
            xa, ya = X0 + x, TOP - y - h
            ui.bind()
            _rrect(ui, xa, ya, xa + w, ya + h, 4 * s, _c(234, 236, 241))
            _draw_text(xa + 7 * s, ya + h / 2 - pt * s * 0.36, txt, pt, INK2, False, s)
        elif k == "hline":
            _, x0, x1, y, col = it
            ui.bind()
            _rect(ui, X0 + x0, TOP - y - max(1, s * 0.8), X0 + x1, TOP - y, col)
        elif k == "chip":
            _, x0, y0, x1, y1, on, txt, name = it
            if name != "pct":
                ui.bind()
                _rrect(ui, X0 + x0, TOP - y1, X0 + x1, TOP - y0, 5 * s, TEAL if on else CHIP_OFF)
            pt = 10 if name != "pct" else 9.5
            tw = _tw(txt, pt, s)
            _draw_text(X0 + (x0 + x1) / 2 - tw / 2, TOP - y1 + (y1 - y0) / 2 - pt * s * 0.36, txt, pt,
                       _c(255, 255, 255) if on else CHIP_TXT, name in ("G", "H", "plus", "minus"), s)
            if name != "pct":
                hits.append((name, X0 + x0, TOP - y1, X0 + x1, TOP - y0))
    return hits


def _draw_grip(X1, Y0, s, col):
    ui = gpu.shader.from_builtin("UNIFORM_COLOR")
    ui.bind()
    for i in range(3):
        d = (4 + 4 * i) * s
        _tris(ui, [(X1 - 3 * s - d, Y0 + 3 * s), (X1 - 3 * s, Y0 + 3 * s + d), (X1 - 3 * s, Y0 + 3 * s + d - 1.4 * s),
                   (X1 - 3 * s - d + 1.4 * s, Y0 + 3 * s)], [(0, 1, 2), (0, 2, 3)], col)


# ------------------------------------------------------------------ draw handler
def eff_scale():
    return _ui_scale() * _S["scale"] / 100.0


def _layout_fit(reg):
    """Layout at the user's scale; shrink (never below 55 %) if it can't fit the region height."""
    lm, rm = _S.get("margins", (0, 0))
    avail_h = reg.height - 16 * _ui_scale()
    avail_w = reg.width - lm - rm - 16 * _ui_scale()
    key = (_S["style"], _S["scale"], reg.width, reg.height, _S["mode"], lm, rm, _S.get("key_label"), _S.get("custom"))
    c = _S.get("cache")
    if c and c[0] == key:
        return c[1]
    s = eff_scale()
    floor = _ui_scale() * 0.55
    for _ in range(12):
        items, W, H = layout(_S["model"], _S["style"], s, _S["mode"], _S["scale"])
        if (H <= avail_h and W <= avail_w) or s <= floor:
            break
        s = max(floor, s * min(0.93, max(0.5, min(avail_h / H, avail_w / W))))
    res = (items, W, H, s)
    _S["cache"] = (key, res)
    return res


def _draw():
    try:
        reg = bpy.context.region
        if reg is None or reg.as_pointer() != _S["region_ptr"] or not _S["model"]:
            return
        items, W, H, s = _layout_fit(reg)
        lm, rm = _S.get("margins", (0, 0))
        mg = 8 * _ui_scale()
        if _S["pin"] is None:      # first draw: remembered place, else next to the item (not over it)
            tm, bm = _S.get("strips", (0, 0))
            pos = rect_from_anchor(_S.get("saved"), W, H, reg.width, reg.height, _ui_scale())
            if pos is None:
                pos = auto_place(W, H, reg.width, reg.height, _S["mx"], _S["my"], lm, rm, tm, bm, mg, s, _S.get("item"))
            _S["pin"] = pos
        tm, bm = _S.get("strips", (0, 0))
        X0, TOP = clamp_pin(_S["pin"], W, H, reg.width, reg.height, mg, lm, rm, tm, bm)
        _S["reg_wh"] = (reg.width, reg.height)
        X1, Y0 = X0 + W, TOP - H
        _S["rect"] = (X0, Y0, X1, TOP)
        _S["drawn_s"] = s
        ui = gpu.shader.from_builtin("UNIFORM_COLOR")
        gpu.state.blend_set("ALPHA")
        ui.bind()
        R = (10 if _S["style"] == "G" else 12) * s
        for i, a in ((3, 0.05), (2, 0.08), (1, 0.12)):     # soft shadow
            o = 3 * i * s
            _rrect(ui, X0 - o * 0.6, Y0 - o - 2 * s, X1 + o * 0.6, TOP + o * 0.3, R + o, (0, 0, 0, a))
        _rrect(ui, X0 - 1, Y0 - 1, X1 + 1, TOP + 1, R + 1, BORDER[_S["style"]])
        _rrect(ui, X0, Y0, X1, TOP, R, BG[_S["style"]])
        # little pointer toward the button when the card sits right of the mouse
        mx, my = _S["mx"], _S["my"]
        if X0 > mx + 2 * s and Y0 + R + 8 * s < my < TOP - R - 8 * s:
            ui.bind()
            _tris(ui, [(X0 + 1, my - 8 * s), (X0 - 8 * s, my), (X0 + 1, my + 8 * s)], [(0, 1, 2)], BG[_S["style"]])
        _S["hits"] = _draw_items(items, X0, TOP, s)
        gpu.state.blend_set("ALPHA")
        _draw_grip(X1, Y0, s, _c(150, 156, 170))
        # grab handle: small bar at the top edge (drag the card to move it)
        mv = _S.get("move")
        hc = _c(120, 128, 145) if (mv and mv.get("active")) or _S.get("hover_body") else _c(196, 200, 210)
        ui.bind()
        _rrect(ui, (X0 + X1) / 2 - 16 * s, TOP - 6.5 * s, (X0 + X1) / 2 + 16 * s, TOP - 3.5 * s, 1.5 * s, hc)
        g = 16 * s
        _S["hits"].append(("grip", X1 - g, Y0, X1, Y0 + g))
        gpu.state.blend_set("NONE")
    except Exception as e:  # never spam: close on error
        import traceback
        traceback.print_exc()
        print("Smart Hint card draw error:", e)
        _S["model"] = None
        _S["blocks"] = []


def clamp_pin(pin, W, H, rw, rh, mg, lm=0, rm=0, tm=0, bm=0):
    """Keep the card (left x, top y) inside the region, and off the toolbar / sidebar (lm, rm) and
    header / asset shelf strips (tm, bm) that are drawn over it, whenever the card fits between them.
    A card bigger than the room: the top-left corner wins."""
    x_lo, x_hi = lm + mg, rw - rm - mg
    y_lo, y_hi = bm + mg, rh - tm - mg
    if y_hi - y_lo < H:
        y_lo, y_hi = mg, rh - mg
    if x_hi - x_lo < W:
        x_lo, x_hi = mg, rw - mg
    x0, top = pin
    x0 = max(min(x0, x_hi - W), x_lo)
    top = min(max(top, y_lo + H), y_hi)
    return x0, top


def auto_place(W, H, rw, rh, mx, my, lm=0, rm=0, tm=0, bm=0, mg=8, s=1.0, item=None):
    """Default place for a card W x H about the item at (mx, my) (region coords, y up; the point
    may lie outside the region, e.g. in the asset shelf under it). Order: right of the item, left
    (flip), above, below. The card never covers the item when any of those fits, and stays off
    the toolbar / sidebar (lm, rm) and header / asset shelf strips (tm, bm) when there is room.
    -> (left x, top y)"""
    x_lo, x_hi = lm + mg, rw - rm - mg
    y_lo, y_hi = bm + mg, rh - tm - mg
    if y_hi - y_lo < H:
        y_lo, y_hi = mg, rh - mg
    if x_hi - x_lo < W:
        x_lo, x_hi = mg, rw - mg
    gap = 16 * s
    pad = 4 * s

    def cx(x0):
        return max(min(x0, x_hi - W), x_lo)

    def cy(top):
        return min(max(top, y_lo + H), y_hi)

    level = my + min(H * 0.25, 60 * s)
    if item:
        # v1.3.2 Alt+click on a node row: keep the whole node (item = x0, y0, x1, y1) visible
        ix0, iy0, ix1, iy1 = item
        cands = ((ix1 + gap, level), (ix0 - gap - W, level), (mx - W * 0.35, iy1 + gap + H), (mx - W * 0.35, iy0 - gap))
        for x0, top in cands:
            x0, top = cx(x0), cy(top)
            if x0 + W + pad < ix0 or x0 - pad > ix1 or top + pad < iy0 or top - H - pad > iy1:
                return x0, top
    cands = ((mx + gap, level), (mx - gap - W, level), (mx - W * 0.35, my + gap + H), (mx - W * 0.35, my - gap))
    for x0, top in cands:
        x0, top = cx(x0), cy(top)
        if not (x0 - pad <= mx <= x0 + W + pad and top - H - pad <= my <= top + pad):
            return x0, top
    return cx(cands[0][0]), cy(cands[0][1])


def anchor_from_rect(x0, top, W, H, rw, rh, u=1.0):
    """Remembered place: distance to the nearest left/right and top/bottom edge, in UI units
    (so it survives other window sizes, UI scales and A/B card sizes). -> [hx, dx, vy, dy]"""
    u = u or 1.0
    hx, dx = ("L", x0) if x0 + W / 2 <= rw / 2 else ("R", rw - (x0 + W))
    vy, dy = ("T", rh - top) if top - H / 2 >= rh / 2 else ("B", top - H)
    return [hx, round(max(0.0, dx) / u, 1), vy, round(max(0.0, dy) / u, 1)]


def rect_from_anchor(a, W, H, rw, rh, u=1.0):
    try:
        hx, dx, vy, dy = a
        dx, dy = float(dx) * (u or 1.0), float(dy) * (u or 1.0)
    except Exception:
        return None
    x0 = dx if hx == "L" else rw - dx - W
    top = rh - dy if vy == "T" else dy + H
    return x0, top


def _commit_move():
    """Drag finished: store where the card is now for this editor type."""
    r = _S.get("rect")
    rw, rh = _S.get("reg_wh", (0, 0))
    if not r or not rw:
        return
    a = anchor_from_rect(r[0], r[3], r[2] - r[0], r[3] - r[1], rw, rh, _ui_scale())
    _S["saved"] = a
    _S["custom"] = True
    _S["cache"] = None
    cb = _S.get("on_move")
    if cb:
        try:
            cb(_S.get("editor", ""), a)
        except Exception:
            pass


def reset_position():
    """Back to the automatic place (next to the item) and forget this editor's remembered place."""
    _S["saved"] = None
    _S["custom"] = False
    _S["pin"] = None
    _S["cache"] = None
    cb = _S.get("on_move")
    if cb:
        try:
            cb(_S.get("editor", ""), None)
        except Exception:
            pass
    _tag_all()


def cursor_kind(event):
    """Mouse cursor the card wants: 'SCROLL_XY' while dragging, 'HAND' over the card body, else None."""
    mv = _S.get("move")
    if mv and mv.get("active"):
        return "SCROLL_XY"
    if _S.get("drag") is not None:
        return None
    on = bool(_S.get("rect")) and over_card(event) and _hit(event) is None
    if on != bool(_S.get("hover_body")):
        _S["hover_body"] = on
        _tag_all()
    return "HAND" if on else None


def _tag_all():
    try:
        for win in bpy.context.window_manager.windows:
            for a in win.screen.areas:
                a.tag_redraw()
    except Exception:
        pass


def _redraw():
    _S["cache"] = None
    _tag_all()


# ------------------------------------------------------------------ interaction
def set_style(style):
    if style in ("G", "H") and style != _S["style"]:
        _S["style"] = style
        _redraw()


def set_scale(pct, save=True):
    pct = int(max(SCALE_MIN, min(SCALE_MAX, round(pct))))
    if pct != _S["scale"]:
        _S["scale"] = pct
        _redraw()
    if save and _S.get("on_change"):
        try:
            _S["on_change"](pct)
        except Exception:
            pass


_WHEEL_UP = {"WHEELUPMOUSE", "WHEELINMOUSE"}
_WHEEL_DOWN = {"WHEELDOWNMOUSE", "WHEELOUTMOUSE"}
_KEY_PLUS = {"NUMPAD_PLUS", "EQUAL"}
_KEY_MINUS = {"NUMPAD_MINUS", "MINUS"}
CLOSE_CLICKS = {"LEFTMOUSE", "RIGHTMOUSE", "MIDDLEMOUSE", "BUTTON4MOUSE", "BUTTON5MOUSE",
                "BUTTON6MOUSE", "BUTTON7MOUSE", "PEN", "ERASER"}


def _hit(event):
    rx, ry = _S["reg_xy"]
    x, y = event.mouse_x - rx, event.mouse_y - ry
    for name, x0, y0, x1, y1 in _S.get("hits", []):
        if x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2:
            return name
    return None


def over_card(event):
    r = _S.get("rect")
    if not r:
        return False
    rx, ry = _S["reg_xy"]
    x, y = event.mouse_x - rx, event.mouse_y - ry
    return r[0] - 2 <= x <= r[2] + 2 and r[1] - 2 <= y <= r[3] + 2


def hint_ident(h):
    h = h or {}
    return (h.get("kind"), h.get("key"), h.get("title"), h.get("component", h.get("comp")))


def take_last(max_age=3.0):
    """(ident, style) of the card the shortcut just closed (within max_age s), then forget it."""
    last = _S.pop("last", None)
    if not last or time.monotonic() - last[2] > max_age:
        return None
    return last[0], last[1]


def handle_event(event):
    """-> 'close' | 'consume' | 'pass' | 'reopen' (close, then let the shortcut open a new card)."""
    t, v = event.type, event.value
    d = _S.get("drag")
    if d is not None:
        if t in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
            dx = event.mouse_x - d[0]
            dy = d[1] - event.mouse_y
            grow = (dx + dy * (d[3] / max(d[4], 1))) / 2.0
            set_scale(d[2] * (d[3] + grow) / max(d[3], 1), save=False)
            return "consume"
        if t == "LEFTMOUSE" and v == "RELEASE":
            _S["drag"] = None
            set_scale(round(_S["scale"] / 5.0) * 5, save=True)
            return "consume"
        if t == "ESC" and v == "PRESS":
            _S["drag"] = None
            set_scale(d[2], save=True)
            return "consume"
        return "consume"
    mv = _S.get("move")
    if mv is not None:
        if t in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
            dx, dy = event.mouse_x - mv["mx"], event.mouse_y - mv["my"]
            if not mv["active"] and (abs(dx) > DRAG_PX * _ui_scale() or abs(dy) > DRAG_PX * _ui_scale()):
                mv["active"] = True
            if mv["active"]:
                _S["pin"] = (mv["pin"][0] + dx, mv["pin"][1] + dy)
                _tag_all()
            return "consume"
        if t == "LEFTMOUSE" and v == "RELEASE":
            _S["move"] = None
            if mv["active"]:
                rw, rh = _S.get("reg_wh", (0, 0))
                r = _S.get("rect")
                if r and rw:      # settle the pin where it was drawn (clamped), so it can't drift off
                    lm, rm = _S.get("margins", (0, 0))
                    tm, bm = _S.get("strips", (0, 0))
                    _S["pin"] = clamp_pin(_S["pin"], r[2] - r[0], r[3] - r[1], rw, rh, 8 * _ui_scale(), lm, rm, tm, bm)
                    _S["rect"] = (_S["pin"][0], _S["pin"][1] - (r[3] - r[1]), _S["pin"][0] + (r[2] - r[0]), _S["pin"][1])
                _commit_move()
                _tag_all()
                return "consume"
            return "close"           # press + release without moving = a click: close, as before
        if t == "ESC" and v == "PRESS":
            _S["move"] = None
            _S["pin"] = mv["pin"]
            _tag_all()
            return "consume"
        return "consume"
    if v == "PRESS" and t == "ESC":
        return "close"
    if v == "PRESS" and t == "HOME" and over_card(event):
        reset_position()
        return "consume"
    kt, kc, ks, ka = _S.get("key") or ("X", False, False, True)
    if t == kt and v == "PRESS" and bool(event.ctrl) == kc and bool(event.shift) == ks and bool(event.alt) == ka:
        # Mouse on the card itself: G <-> H of this card. Anywhere else: close and let the shortcut
        # look at the button under the mouse NOW (same button again -> the other style, see take_last).
        # (v1.1.1 toggled the open card wherever the mouse was, so moving to another field and pressing
        # the key kept showing the first card, e.g. 'Guiding' over every Sampling field.)
        if _S["mode"] == "GH" and over_card(event):
            set_style("H" if _S["style"] == "G" else "G")
            return "consume"
        _S["last"] = (_S.get("ident"), _S["style"], time.monotonic())
        return "reopen"
    if event.ctrl and t in _WHEEL_UP | _WHEEL_DOWN:
        set_scale(_S["scale"] + (SCALE_STEP if t in _WHEEL_UP else -SCALE_STEP))
        return "consume"
    if v == "PRESS" and not event.alt and not event.oskey:
        if t in _KEY_PLUS:
            set_scale(_S["scale"] + SCALE_STEP)
            return "consume"
        if t in _KEY_MINUS:
            set_scale(_S["scale"] - SCALE_STEP)
            return "consume"
        if event.ctrl and t in ("ZERO", "NUMPAD_0"):
            set_scale(100)
            return "consume"
    if t in ("LEFTMOUSE", "MIDDLEMOUSE") and v == "PRESS" and not over_card(event) and is_click_combo(event):
        return "reopen"
    if t == "LEFTMOUSE" and v == "PRESS":
        name = _hit(event)
        if name in ("G", "H"):
            set_style(name)
            return "consume"
        if name == "plus":
            set_scale(_S["scale"] + SCALE_STEP)
            return "consume"
        if name == "minus":
            set_scale(_S["scale"] - SCALE_STEP)
            return "consume"
        if name == "grip":
            r = _S.get("rect") or (0, 0, 1, 1)
            _S["drag"] = (event.mouse_x, event.mouse_y, _S["scale"], r[2] - r[0], r[3] - r[1])
            return "consume"
        if name == "reset":
            reset_position()
            return "consume"
        if name is None and over_card(event):
            r = _S["rect"]
            _S["move"] = dict(mx=event.mouse_x, my=event.mouse_y, pin=(r[0], r[3]), active=False)
            return "consume"
    if v == "PRESS" and t in CLOSE_CLICKS:
        return "close"
    if t == "LEFTMOUSE" and v == "RELEASE" and _hit(event):
        return "consume"
    return "pass"


def close():
    if _S["handle"] is not None and _S["space"] is not None:
        try:
            _S["space"].draw_handler_remove(_S["handle"], _S["region_type"])
        except Exception:
            pass
    _S.update(handle=None, space=None, region_ptr=0, blocks=[], rect=None, model=None, pin=None,
              hits=[], drag=None, cache=None, move=None, hover_body=False)
    _tag_all()


MIN_REGION_W = 240      # UI px at 100 %: a main region narrower than this is never a card host


def _overlap_margins(area, reg):
    """(left, right) px of toolbar / sidebar drawn over a main region (region overlap)."""
    lm = rm = 0
    if reg is not None and reg.type == "WINDOW" and area is not None:
        for r in area.regions:
            if r.width > 1 and r.height > 1 and r.y < reg.y + reg.height and r.y + r.height > reg.y:
                if r.type == "TOOLS" and r.x <= reg.x + 4:
                    lm = max(lm, r.x + r.width - reg.x)
                elif r.type == "UI" and r.x + r.width >= reg.x + reg.width - 4:
                    rm = max(rm, reg.x + reg.width - r.x)
    return max(0, lm), max(0, rm)


def _fits(area, reg, W, H):
    """Region can show a W x H card at the user's scale (with the small edge margins)."""
    if reg is None or reg.width <= 1 or reg.height <= 1:
        return False
    lm, rm = _overlap_margins(area, reg)
    m = 16 * _ui_scale()
    return reg.width - lm - rm >= W + m and reg.height >= max(200, H + m)


def _pick_region(context, event, need, need_h=0):
    """-> (area, region, borrowed). v1.3.4: the card is never shrunk below the user's scale to fit
    a narrow editor (v1.3.3 squeezed it to 70 % inside a 330 px Properties editor). If the clicked
    editor can't hold the card at full size, it opens in the neighbouring editor that can (e.g. the
    3D viewport left of Properties), against the shared edge at the mouse height."""
    area, reg = context.area, context.region
    W, H = need, need_h
    if area is not None and reg is not None and reg.type in ("WINDOW", "UI", "TOOL_PROPS", "HUD") and _fits(area, reg, W, H):
        return area, reg, False
    # a thin strip (header, asset shelf, its search bar) or a sidebar: the same editor's main region
    if area is not None:
        for r in area.regions:
            if r.type == "WINDOW" and r != reg and _fits(area, r, W, H):
                return area, r, False
    win = context.window
    mx, my = getattr(event, "mouse_x", 0), getattr(event, "mouse_y", 0)
    best = None
    big = None
    for a in (win.screen.areas if win is not None else []):
        if a == area:
            continue
        for r in a.regions:
            if r.type != "WINDOW" or r.width < MIN_REGION_W * _ui_scale() or r.height < 200:
                continue
            sp = getattr(getattr(a, "spaces", None), "active", None)
            if sp is not None and not hasattr(type(sp), "draw_handler_add"):
                continue
            dx = max(r.x - mx, 0, mx - (r.x + r.width))
            dy = max(r.y - my, 0, my - (r.y + r.height))
            d = dx + 4 * dy
            if _fits(a, r, W, H) and (best is None or d < best[0]):
                best = (d, a, r)
            room = r.width * r.height
            if big is None or room > big[0]:
                big = (room, a, r)
    if best:
        return best[1], best[2], True
    # nothing can hold the card at full size: the clicked editor if it is a real one, else the biggest
    if reg is not None and reg.type in ("WINDOW", "UI", "TOOL_PROPS") and reg.width >= MIN_REGION_W * _ui_scale() \
            and reg.height >= 200:
        return area, reg, False
    if big and (reg is None or big[2].width * big[2].height > reg.width * reg.height):
        return big[1], big[2], True
    return area, reg, False


def usable_saved(saved, W, H, rw, rh, cx, cy, u=1.0, borrowed=False):
    """A remembered (dragged) place, or None when it must not be used: the card is borrowed by a
    neighbouring editor, or the place would put the card over the clicked spot (cx, cy)."""
    if saved is None or borrowed:
        return None
    try:
        pos = rect_from_anchor(saved, W, H, rw, rh, u)
    except Exception:
        return None
    if pos is None:
        return None
    x0, top = clamp_pin(pos, W, H, rw, rh, 8 * (u or 1.0))
    if x0 - 4 <= cx <= x0 + W + 4 and top - H - 4 <= cy <= top + 4:
        return None
    return saved


def card_size(h, debug=False, style="G", mode="GH", scale=100):
    """(W, H) px of the card for h at the user's scale (no shrinking)."""
    m = model_for(h, debug)
    s = _ui_scale() * int(max(SCALE_MIN, min(SCALE_MAX, scale or 100))) / 100.0
    _items, W, H = layout(m, style if style in ("G", "H") else "G", s, mode if mode in ("G", "H", "GH") else "GH",
                          int(max(SCALE_MIN, min(SCALE_MAX, scale or 100))))
    return W, H


def open_card(context, event, h, debug=False, style="G", mode="GH", scale=100, on_change=None,
              key=None, key_label=None, positions=None, on_move=None):
    """Returns True if the card is shown (caller then runs modal).
    positions: {editor type: anchor} remembered places (see anchor_from_rect); on_move(editor, anchor|None)."""
    close()
    _S["obj_card"] = h.get("kind") == "object"
    s = _ui_scale()
    try:
        W, H = card_size(h, debug, style, mode, scale)
    except Exception:
        W, H = 380 * s, 0
    area, reg, borrowed = _pick_region(context, event, max(W, 300 * s), H)
    if area is None or reg is None:
        return False
    space_cls = type(area.spaces.active)
    if not hasattr(space_cls, "draw_handler_add"):
        return False
    _S["region_type"] = reg.type
    # toolbar / sidebar drawn on top of the editor (region overlap): keep the card clear of them
    _S["margins"] = _overlap_margins(area, reg)
    tm = bm = 0
    for r in area.regions:
        if r.type in _STRIPS and r != reg and r.width >= reg.width * 0.5 and r.height > 1 \
                and r.y < reg.y + reg.height and r.y + r.height > reg.y:
            if r.y + r.height / 2 > reg.y + reg.height / 2:
                tm = max(tm, reg.y + reg.height - r.y)
            else:
                bm = max(bm, r.y + r.height - reg.y)
    _S["strips"] = (max(0, tm), max(0, bm))
    _S["editor"] = area.type
    # remembered place (dragged earlier) only where the card opens in the clicked editor itself, and
    # never one that would cover the clicked spot: a borrowed neighbour always gets the auto place
    # next to the shared edge (v1.3.4; a remembered corner put v1.3.3 cards far from the click)
    beside = h.get("kind") == "object" and h.get("_item_rect") is not None and reg == context.region
    saved = None if beside else usable_saved((positions or {}).get(area.type), W, H, reg.width, reg.height,
                                             event.mouse_x - reg.x, event.mouse_y - reg.y, s, borrowed)
    _S["saved"] = saved
    _S["custom"] = saved is not None
    _S["borrowed"] = borrowed
    _S["on_move"] = None if (borrowed or beside) else on_move
    _S["reg_wh"] = (reg.width, reg.height)
    _S["ident"] = hint_ident(h)
    _S["item"] = h.get("_item_rect") if reg == context.region else None
    _S["blocks"] = blocks_for(h, debug)
    _S["model"] = model_for(h, debug)
    _S["style"] = style if style in ("G", "H") else "G"
    _S["mode"] = mode if mode in ("G", "H", "GH") else "GH"
    _S["scale"] = int(max(SCALE_MIN, min(SCALE_MAX, scale or 100)))
    _S["on_change"] = on_change
    if key:
        _S["key"] = tuple(key)
    if key_label:
        _S["key_label"] = key_label
    _S["reg_xy"] = (reg.x, reg.y)
    _S["handle"] = space_cls.draw_handler_add(_draw, (), reg.type, "POST_PIXEL")
    _S["space"] = space_cls
    _S["region_ptr"] = reg.as_pointer()
    mx, my = event.mouse_x - reg.x, event.mouse_y - reg.y
    if borrowed or (reg != context.region and area != context.area):
        # drawn in a neighbouring editor: against the edge nearest the mouse, at the mouse height
        mx = reg.width if event.mouse_x > reg.x + reg.width / 2 else 0
        my = max(0, min(reg.height, my))
    _S["mx"], _S["my"] = mx, my
    area.tag_redraw()
    return True


def free_textures():
    _TEX.clear()


def is_open():
    return bool(_S["blocks"]) or bool(_S["model"])
