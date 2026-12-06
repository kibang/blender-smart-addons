# -*- coding: utf-8 -*-
"""Smart Hint core: data loading + lookup. No UI here (testable headless)."""
import json
import os

import bpy
from .i18n import t as _tk  # noqa: E402  (v1.4.0: Korean / English)
from . import ko_clean
from . import facts

from . import i18n
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
DATA_PATH = os.path.join(DATA_DIR, "hints_ko.json")
DATA_PATH_EN = os.path.join(DATA_DIR, "hints_en.json")
_DATA_LANG = None
THUMB_DIR = os.path.join(os.path.dirname(__file__), "data", "thumbs")
_DATA = None
_THUMBS = None


def thumbs_index():
    """{dictionary key: thumb id}; images are THUMB_DIR/<id>_0.jpg (전) and _1.jpg (후)."""
    global _THUMBS
    if _THUMBS is None:
        _THUMBS = {}
        # index.json (round 1 renders) wins; then index_render2.json (round 6 renders),
        # then index_shaderdict.json (v1.3: real renders from KI's shader dictionary),
        # then index_diagram.json (drawn diagrams for settings a render can't show)
        for name in ("index_diagram.json", "index_shaderdict.json", "index_render2.json", "index.json"):
            try:
                with open(os.path.join(THUMB_DIR, name), encoding="utf-8") as f:
                    _THUMBS.update(json.load(f).get("keys", {}))
            except Exception:
                pass
    return _THUMBS


def thumb_paths(tid):
    return [os.path.join(THUMB_DIR, f"{tid}_{i}.jpg") for i in (0, 1)]


def thumb_for(keys):
    """real 전/후 renders win over drawn diagrams (d_*) anywhere in the key chain"""
    idx = thumbs_index()
    for diagrams in (False, True):
        for k in keys:
            tid = idx.get(k)
            if tid and tid.startswith("d_") == diagrams and all(os.path.isfile(p) for p in thumb_paths(tid)):
                return tid
    return ""


def attach_thumb(h, first=(), after=()):
    h["thumb"] = thumb_for([*first, h.get("key", ""), *after])
    return h

WRAP = 40       # characters per line
MAX_LINES = 3   # lines in the right-click menu

SOCKET_TYPE_KO = {
    "VALUE": _tk("숫자(Float)"), "INT": _tk("정수(Integer)"), "BOOLEAN": _tk("켜고 끄기(Boolean)"),
    "VECTOR": _tk("벡터(Vector)"), "RGBA": _tk("색(Color)"), "SHADER": _tk("셰이더(Shader)"),
    "STRING": _tk("글자(String)"), "ROTATION": _tk("회전(Rotation)"), "MENU": _tk("메뉴(Menu)"),
    "MATRIX": _tk("행렬(Matrix)"), "BUNDLE": _tk("꾸러미(Bundle)"), "CLOSURE": _tk("클로저(Closure)"),
    "GEOMETRY": _tk("지오메트리"), "OBJECT": _tk("오브젝트"), "IMAGE": _tk("이미지"),
    "COLLECTION": _tk("컬렉션"), "MATERIAL": _tk("머티리얼"), "TEXTURE": _tk("텍스처"),
}


def data(reload=False):
    """The hint dictionary in the current language (hints_ko.json / hints_en.json)."""
    global _DATA, _DATA_LANG
    lang = i18n.lang()
    if _DATA is None or reload or lang != _DATA_LANG:
        path = DATA_PATH_EN if lang == "en" and os.path.isfile(DATA_PATH_EN) else DATA_PATH
        with open(path, encoding="utf-8") as f:
            _DATA = json.load(f)
        _DATA_LANG = lang
    return _DATA


def counts():
    d = data()
    props = [k for k in d["props"] if ":" not in k]
    enums = [k for k in d["props"] if ":" in k]
    return {
        "nodes": len(d["nodes"]), "sockets": len(d["sockets"]),
        "props": len(props), "enum_values": len(enums),
        "ops": len(d["ops"]), "tools": len(d["tools"]),
        "socket_colors": len(d["socket_colors"]),
    }


# ---------------------------------------------------------------- text utils
def _tr_iface(s):
    return i18n.iface(s)


def _tr_tip(s):
    return i18n.tip(s)


# ---------------------------------------------------------------- Korean catalog
# Blender ships its official Korean translation (datafiles/locale/ko/.../blender.mo).
# We read it directly so the fallback is Korean even when KI's UI is English.
_KO = None
_KO_PATH = ""


def _ko_mo_path():
    cands = []
    try:
        cands.append(bpy.utils.system_resource('DATAFILES', path="locale"))
    except Exception:
        pass
    try:
        cands.append(os.path.join(bpy.utils.resource_path('LOCAL'), "datafiles", "locale"))
    except Exception:
        pass
    for c in cands:
        if not c:
            continue
        p = os.path.join(c, "ko", "LC_MESSAGES", "blender.mo")
        if os.path.isfile(p):
            return p
    return ""


def ko_catalog():
    """msgid -> Korean (plain msgids win over context-prefixed ones)."""
    global _KO, _KO_PATH
    if _KO is None:
        _KO = {}
        try:
            import gettext
            _KO_PATH = _ko_mo_path()
            if _KO_PATH:
                with open(_KO_PATH, "rb") as f:
                    cat = gettext.GNUTranslations(f)._catalog
                ctx = {}
                for k, v in cat.items():
                    if not isinstance(k, str) or not k or not v or not isinstance(v, str):
                        continue
                    if "\x04" in k:
                        ctx.setdefault(k.split("\x04", 1)[1], v)
                    else:
                        _KO[k] = v
                for k, v in ctx.items():
                    _KO.setdefault(k, v)
        except Exception as e:  # never break the menu over a missing catalog
            print("Smart Hint: Korean catalog not loaded:", e)
    return _KO


def _has_hangul(s):
    return any("\uac00" <= ch <= "\ud7a3" for ch in s or "")


def ko_text(s):
    """Official Korean for a Blender UI/tooltip string, or "" if none (always "" in English mode:
    English cards never get Blender's Korean translation appended)."""
    if not s or i18n.lang() == "en":
        return ""
    if _has_hangul(s):
        return s
    fix = data().get("ko_fix", {})
    for k in (s, s.strip(), s.rstrip(".")):
        if k in fix:
            return fix[k]
    cat = ko_catalog()
    for k in (s, s.strip(), s.rstrip(".")):
        v = cat.get(k)
        if v:
            return ko_clean.clean(v)
    fs = first_sentence(s, 10 ** 6)
    if fs != s:
        if fs in fix or fs.rstrip(".") in fix:
            return fix.get(fs) or fix.get(fs.rstrip("."))
        v = cat.get(fs) or cat.get(fs.rstrip("."))
        if v:
            return ko_clean.clean(v)
    return ""


def ko_desc(s, limit=90):
    return first_sentence(ko_text(s), limit)


def first_sentence(text, limit=90):
    """Shorten Blender's own description: first sentence, capped."""
    if not text:
        return ""
    t = " ".join(text.split())
    for sep in (". ", "。", "\n"):
        i = t.find(sep)
        if 0 < i < len(t) - 1:
            t = t[: i + (1 if sep == ". " else 0)]
            break
    if len(t) > limit:
        t = t[: limit - 1].rstrip() + "…"
    return t


def wrap(text, width=WRAP, max_lines=None):
    """Wrap by characters, preferring spaces. Works for Korean + English."""
    text = " ".join((text or "").split())
    lines = []
    while text:
        if len(text) <= width:
            lines.append(text)
            break
        cut = text.rfind(" ", int(width * 0.55), width + 1)
        if cut <= 0:
            cut = width
        lines.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        lines[-1] = (last[: width - 1] if len(last) >= width else last) + "…"
    return lines


def _entry(table, key):
    e = data()[table].get(key)
    if e is None:
        return None
    if isinstance(e, str):
        return {"a": e}
    return e


# ---------------------------------------------------------------- identifiers
def op_idname(op_ptr_or_ident):
    ident = op_ptr_or_ident if isinstance(op_ptr_or_ident, str) else op_ptr_or_ident.bl_rna.identifier
    if "_OT_" in ident:
        a, b = ident.split("_OT_", 1)
        return a.lower() + "." + b
    return ident


def struct_chain(rna):
    out = []
    s = rna
    while s is not None and s.identifier not in ("bpy_struct", "Struct"):
        out.append(s.identifier)
        s = s.base
    # PropertyGroups registered by add-ons (CyclesRenderSettings etc) end here
    return out


def _socket_node(sock):
    node = getattr(sock, "node", None)
    if node is not None:
        return node
    tree = getattr(sock, "id_data", None)
    for n in getattr(tree, "nodes", []):
        if sock in n.inputs[:] or sock in n.outputs[:]:
            return n
    return None


import re as _re
_AXIS = _re.compile(r"^(POS_|NEG_|TRACK_NEGATIVE_|TRACK_|UP_|FORWARD_)?([XYZ])$")


def _axis_ko(ident):
    m = _AXIS.match(ident or "")
    if not m:
        return ""
    neg = m.group(1) in ("NEG_", "TRACK_NEGATIVE_")
    return _tk('{0}{1}축 방향').format(('-' if neg else '+'), (m.group(2))) + (_tk(" (반대쪽)") if neg else "")


def _enum_hint(struct_ids, pid, ident, desc=""):
    """Hand-written choice line; auto-filled (official translation) ones prefer a curated fix."""
    for s in struct_ids:
        e = _entry("props", f"{s}.{pid}:{ident}")
        if e:
            if e.get("src") == "ko" and desc:
                fix = data().get("ko_fix", {})
                for k in (desc, desc.rstrip(".")):
                    if k in fix:
                        return fix[k]
            return e["a"]
    return None


def _enum_item(it, hint):
    """[identifier, button text (as KI sees it), dictionary hint, Korean desc, English desc, Korean name]"""
    kd = ko_desc(it.description, 70) or _axis_ko(it.identifier)
    return [it.identifier, _tr_iface(it.name) or it.identifier, hint or "", kd,
            first_sentence(it.description, 70), ko_text(it.name)]


def enum_text(v, debug=False):
    """One Korean line for an enum choice; English only in debug."""
    name = v[1]
    ko = v[2] or v[3]
    if ko:
        return f"{name}: {ko}"
    kn = v[5] if len(v) > 5 else ""
    if kn and kn != name:
        return f"{name} ({kn})"
    if debug and len(v) > 4 and v[4]:
        return _tk('{0}: [영문] {1}').format((name), (v[4]))
    return name


class _EnumIt:
    __slots__ = ("identifier", "name", "description")

    def __init__(self, identifier, name, description):
        self.identifier, self.name, self.description = identifier, name, description


def enum_items(ptr, prop, struct_ids=()):
    """prop.enum_items, or for dynamic enums (Python 'items' callbacks such as Cycles' Denoiser,
    whose enum_items list is empty) the choices Blender confirms for this data: the dictionary's
    choice keys + the current value, checked with UILayout.enum_item_name."""
    try:
        its = list(prop.enum_items)
    except Exception:
        its = []
    if its or ptr is None:
        return its
    pid = prop.identifier
    cand = []
    try:
        cur = getattr(ptr, pid)
        cand += sorted(cur) if prop.is_enum_flag else [cur]
    except Exception:
        pass
    for sid in struct_ids:
        pre = f"{sid}.{pid}:"
        cand += [k[len(pre):] for k in data().get("props", {}) if k.startswith(pre)]
    out, seen = [], set()
    for ident in cand:
        if not ident or ident in seen:
            continue
        seen.add(ident)
        try:
            nm = bpy.types.UILayout.enum_item_name(ptr, pid, ident)
            ds = bpy.types.UILayout.enum_item_description(ptr, pid, ident)
        except Exception:
            nm = ds = ""
        if nm:
            out.append(_EnumIt(ident, nm, ds or ""))
    return out


def _enum_list(struct_ids, prop, limit=60, items=None):
    items_out = []
    try:
        for it in list(items if items is not None else prop.enum_items)[:limit]:
            items_out.append(_enum_item(it, _enum_hint(struct_ids, prop.identifier, it.identifier, it.description)))
    except Exception:
        pass
    return items_out


def _ko_name(name):
    """'Vertex (Triangle)' -> 'Vertex (Triangle) (버텍스 (삼각형))' style label."""
    n = _tr_iface(name)
    k = ko_text(name)
    if k and k != n and not _has_hangul(n):
        return f"{n} ({k})"
    return n


def new_hint(kind, key, title):
    return {
        "kind": kind, "key": key, "title": title, "a": "", "w": "", "n": "", "orig": "",
        "ko": "", "ko_name": "", "thumb": "",
        "found": False, "values": [], "enum": [], "extra": [],
    }


def _set_ko(h, name, desc):
    h["ko_name"] = ko_text(name) if name else ""
    h["ko"] = ko_desc(desc)



# ---------------------------------------------------------------- lookups
def lookup_node(node_or_idname):
    idname = node_or_idname if isinstance(node_or_idname, str) else node_or_idname.bl_idname
    label = idname
    desc = ""
    t = getattr(bpy.types, idname, None)
    if t is not None:
        try:
            label = t.bl_rna.name or getattr(t, "bl_label", idname) or idname
        except Exception:
            label = getattr(t, "bl_label", idname) or idname
        try:
            desc = t.bl_rna.description
        except Exception:
            pass
    if not isinstance(node_or_idname, str):
        label = node_or_idname.name or label
    h = new_hint("node", idname, _tr_iface(label))
    e = _entry("nodes", idname)
    if e:
        h.update(a=e["a"], w=e.get("w", ""), n=e.get("n", ""), found=True)
    h["orig"] = first_sentence(_tr_tip(desc))
    _set_ko(h, label, desc)
    h["ptype"] = ("NODE", "", idname, label)
    return attach_thumb(h)


def node_socket_lines(node, limit=8):
    """'출구 Image: …' lines for the visible sockets of a real node (used in the card)."""
    out = []
    for kind, socks in ((_tk("입구"), node.inputs), (_tk("출구"), node.outputs)):
        n = 0
        for sk in socks:
            if not getattr(sk, "enabled", True) or getattr(sk, "hide", False):
                continue
            try:
                sh = lookup_socket(sk, with_node=False)
            except Exception:
                continue
            txt = sh["a"] or sh.get("ko", "")
            if not txt:
                continue
            out.append(f"{kind} {_tr_iface(sk.name)}: {txt}")
            n += 1
            if n >= limit:
                break
    return out


def node_hint(node):
    """Full hint for a node instance: node analogy + one line per visible socket."""
    h = lookup_node(node)
    try:
        h["extra"].extend(node_socket_lines(node))
    except Exception:
        pass
    try:
        h["outs"] = node_outputs(node)
    except Exception:
        h["outs"] = []
    return h


def node_outputs(node, limit=8):
    """[[socket name, text]] for the visible outputs (inputs when the node has none), plus
    the side ('출구' / '입구'). Text: dictionary line > official Korean > socket type."""
    for side, socks in ((_tk("출구"), node.outputs), (_tk("입구"), node.inputs)):
        rows = []
        vis = [sk for sk in socks if getattr(sk, "enabled", True) and not getattr(sk, "hide", False)]
        for sk in vis[:limit]:
            try:
                sh = lookup_socket(sk, with_node=False)
                txt = sh["a"] or sh.get("ko", "")
            except Exception:
                txt = ""
            if not txt:
                tk = SOCKET_TYPE_KO.get(getattr(sk, "type", ""), "")
                txt = _tk('{0} 값').format((tk)) if tk else ""
            if txt:
                rows.append([_tr_iface(sk.name), txt])
        if rows:
            if len(vis) > limit:
                rows.append(["…", _tk('그 밖에 {0}개 더').format((len(vis) - limit))])
            return [side, rows]
    return []


# ---- which node is under the mouse (node header/body have no button context)
_PICK = {"tree": 0, "node": "", "t": 0.0}


def _node_abs_loc(node):
    loc = getattr(node, "location_absolute", None)
    if loc is not None:
        return float(loc[0]), float(loc[1])
    x, y = float(node.location[0]), float(node.location[1])
    p = node.parent
    while p is not None:          # 4.2: children of frames store a relative location
        x += p.location[0]
        y += p.location[1]
        p = p.parent
    return x, y


def node_at(context, mx, my):
    """Node under region coords (mx, my) in a node editor, or None."""
    space = getattr(context, "space_data", None)
    region = getattr(context, "region", None)
    if space is None or space.type != "NODE_EDITOR" or region is None or region.type != "WINDOW":
        return None
    tree = getattr(space, "edit_tree", None)
    if tree is None:
        return None
    vx, vy = region.view2d.region_to_view(mx, my)
    try:
        f = context.preferences.system.ui_scale
    except Exception:
        f = 1.0
    hits = []
    for n in tree.nodes:
        if n.bl_idname == "NodeFrame":
            continue
        x, y = _node_abs_loc(n)
        x0, y1 = x * f, y * f
        w, hgt = n.dimensions[0], n.dimensions[1]
        if n.bl_idname == "NodeReroute":
            if abs(vx - x0) < 12 * f and abs(vy - y1) < 12 * f:
                hits.append(n)
            continue
        if x0 - 4 <= vx <= x0 + w + 4 and y1 - hgt - 4 <= vy <= y1 + 22 * f:
            hits.append(n)
    if not hits:
        for n in tree.nodes:      # frames last: only when nothing else is under the mouse
            if n.bl_idname == "NodeFrame":
                x, y = _node_abs_loc(n)
                if x * f <= vx <= x * f + n.dimensions[0] and y * f - n.dimensions[1] <= vy <= y * f:
                    hits.append(n)
    if not hits:
        return None
    hits.sort(key=lambda n: (n == tree.nodes.active, n.select), reverse=True)
    return hits[0]


# Node row geometry (Blender 4.2 / 5.2 / 5.3, measured on screen; UI units = 20 px * ui_scale):
# header 22.6 high, output rows from the top (first centre 33.6 down), input rows from the bottom
# (last centre 14.4 up), every row 22 high. Sockets have no position in the Python API, so rows are
# estimated; draw_buttons (e.g. Material Output 'All') sit between outputs and inputs, which is why
# inputs are counted from the bottom. When the node is shorter than its sockets need (sockets folded
# away in a closed panel), rows are not guessed and the whole node answers.
NODE_HEADER_U = 22.6
NODE_ROW_U = 22.0
NODE_OUT0_U = 33.6
NODE_IN0_U = 14.4
NODE_PAD_U = 3.6


def _vis_sockets(socks):
    out = []
    for s in socks:
        if not getattr(s, "enabled", True) or getattr(s, "hide", False) or getattr(s, "is_unavailable", False):
            continue
        out.append(s)
    return out


def _socket_rows(s):
    """Rows one input takes: an unlinked vector with its value shown is a label + 3 fields."""
    if s.type == "VECTOR" and not s.is_linked and not getattr(s, "hide_value", False) \
            and s.bl_rna.properties.get("default_value") is not None and getattr(s, "is_output", False) is False:
        node = getattr(s, "node", None)
        if node is not None and node.bl_idname in VECTOR_EXPANDED_NODES:
            return 4
    return 1


# Shader nodes whose unlinked vector inputs are drawn as a column (label + X/Y/Z).
VECTOR_EXPANDED_NODES = {"ShaderNodeMapping", "ShaderNodeVectorMath", "ShaderNodeVectorRotate",
                         "ShaderNodeCombineXYZ", "ShaderNodeVectorTransform"}


_NODE_RECT = [None]       # region rect of the node node_part_at last found (card stays beside it)


def node_part_at(context, mx, my):
    """(kind, node, socket) under region coords in a node editor: kind 'header' | 'socket' | 'body',
    socket only for 'socket'. None outside nodes, on the socket dots at the node edge, on frames and
    reroutes (those are canvas: Smart Hint leaves the click to Blender)."""
    space = getattr(context, "space_data", None)
    region = getattr(context, "region", None)
    if space is None or space.type != "NODE_EDITOR" or region is None or region.type != "WINDOW":
        return None
    tree = getattr(space, "edit_tree", None)
    if tree is None:
        return None
    vx, vy = region.view2d.region_to_view(mx, my)
    try:
        f = context.preferences.system.ui_scale or 1.0
    except Exception:
        f = 1.0
    best = None
    for n in tree.nodes:
        if n.bl_idname in ("NodeFrame", "NodeReroute"):
            continue
        x, y = _node_abs_loc(n)
        x0, top = x * f, y * f
        w, hgt = n.dimensions[0], n.dimensions[1]
        dot = 8 * f                       # socket dots sit on the edges: those stay Blender's (link drag)
        if not (x0 + dot <= vx <= x0 + w - dot and top - hgt <= vy <= top):
            continue
        rank = (n == tree.nodes.active, n.select)
        if best is not None and best[0] >= rank:
            continue
        best = (rank, n, x0, top, w, hgt)
    if best is None:
        return None
    _rank, n, x0, top, w, hgt = best
    try:
        a = region.view2d.view_to_region(x0, top - hgt, clip=False)
        b = region.view2d.view_to_region(x0 + w, top, clip=False)
        _NODE_RECT[0] = (a[0], a[1], b[0], b[1])
    except Exception:
        _NODE_RECT[0] = None
    if getattr(n, "hide", False) or vy >= top - NODE_HEADER_U * f:
        return ("header", n, None)
    outs = _vis_sockets(n.outputs)
    ins = _vis_sockets(n.inputs)
    rows_in = [(_socket_rows(s), s) for s in ins]
    need = NODE_HEADER_U + NODE_ROW_U * (len(outs) + sum(r for r, _s in rows_in)) + NODE_PAD_U
    if hgt / f < need - 6:
        return ("body", n, None)
    half = NODE_ROW_U * f / 2
    for k, s in enumerate(outs):
        c = top - (NODE_OUT0_U + NODE_ROW_U * k) * f
        if abs(vy - c) <= half:
            return ("socket", n, s)
    bottom = top - hgt
    acc = 0
    for rows, s in reversed(rows_in):
        lo = bottom + (NODE_IN0_U - NODE_ROW_U / 2 + NODE_ROW_U * acc) * f
        hi = lo + NODE_ROW_U * rows * f
        if lo <= vy <= hi:
            return ("socket", n, s)
        acc += rows
    return ("body", n, None)


def remember_pick(context, node):
    import time
    tree = getattr(context.space_data, "edit_tree", None)
    _PICK.update(tree=tree.as_pointer() if tree else 0, node=node.name if node else "", t=time.time())


def _all_trees():
    for ng in bpy.data.node_groups:
        yield ng
    for coll in (bpy.data.materials, bpy.data.worlds, bpy.data.scenes, bpy.data.lights, bpy.data.textures,
                 getattr(bpy.data, "linestyles", [])):
        for idb in coll:
            t = getattr(idb, "node_tree", None)
            if t is not None:
                yield t


def picked_node(context, max_age=900.0):
    """Node that was under the mouse at the last node right-click, else the active selected node.
    Menus redraw on every mouse move, sometimes with a context that has no node editor, so the
    tree is found again by pointer (the pick is refreshed on every right-click / W / menu key)."""
    import time
    if _PICK["node"] and time.time() - _PICK["t"] < max_age:
        space = getattr(context, "space_data", None)
        tree = getattr(space, "edit_tree", None) if space is not None else None
        if tree is None or tree.as_pointer() != _PICK["tree"]:
            tree = next((t for t in _all_trees() if t.as_pointer() == _PICK["tree"]), None)
        if tree is not None:
            n = tree.nodes.get(_PICK["node"])
            if n is not None:
                return n
    n = getattr(context, "active_node", None)
    if n is not None and n.select:
        return n
    return None


def lookup_socket(sock, prop=None, with_node=True):
    node = _socket_node(sock)
    nid = node.bl_idname if node else "?"
    sid = getattr(sock, "identifier", "")
    sname = getattr(sock, "name", sid)
    title = f"{node.name if node else ''} › {_tr_iface(sname)}".strip(" ›")
    h = new_hint("socket", f"{nid}.{sid}", title)
    for k in (f"{nid}.{sid}", f"{nid}.{sname}", f"*.{sid}", f"*.{sname}"):
        e = _entry("sockets", k)
        if e:
            h.update(a=e["a"], w=e.get("w", ""), n=e.get("n", ""), found=True, key=k)
            break
    desc = getattr(sock, "description", "") or (prop.description if prop is not None else "")
    h["orig"] = first_sentence(_tr_tip(desc))
    _set_ko(h, sname, desc)
    stype = getattr(sock, "type", "")
    sk = SOCKET_TYPE_KO.get(stype)
    if sk:
        col = next((c for c in data()["socket_colors"] if c["type"] == stype), None)
        h["extra"].append(_tk('소켓 종류: {0}').format((sk)) + (f" — {col['color_ko']}" if col else ""))
    h["ptype"] = ("SOCKET", stype, sid, sname)
    if prop is not None:
        h["now"] = facts.now_text(sock, prop)
        h["range"] = facts.range_rows(sock, prop)
    if node is not None:
        nh = lookup_node(node)
        h["node_title"] = nh["title"]
        h["node_a"] = nh["a"] or nh.get("ko", "")
        if nh["found"] and with_node:
            h["extra"].append(_tk('노드: {0} = {1}').format((nh['title']), (nh['a'])))
    return attach_thumb(h, after=(f"{nid}.{sname}", f"*.{sname}", f"*.{sid}"))


def lookup_prop(ptr, prop):
    """ptr: the struct owning the button (context.button_pointer).
    prop: bpy.types.Property (context.button_prop)."""
    pid = prop.identifier
    if isinstance(ptr, bpy.types.NodeSocket) and pid in ("default_value", "value"):
        return lookup_socket(ptr, prop)
    chain = struct_chain(ptr.bl_rna)
    if pid not in ptr.bl_rna.properties:
        try:
            is_custom = pid in ptr.keys()
        except Exception:
            is_custom = False
        if is_custom:
            return custom_prop_hint(pid)
    h = new_hint("prop", f"{chain[0] if chain else '?'}.{pid}", _tr_iface(prop.name) or pid)
    for s in chain:
        e = _entry("props", f"{s}.{pid}")
        if e:
            h.update(a=e["a"], w=e.get("w", ""), n=e.get("n", ""), found=True, key=f"{s}.{pid}")
            break
    h["orig"] = first_sentence(_tr_tip(prop.description))
    _set_ko(h, prop.name, prop.description)
    if prop.type == "ENUM":
        try:
            cur = getattr(ptr, pid)
            vals = sorted(cur) if prop.is_enum_flag else [cur]
        except Exception:
            vals = []
        eitems = enum_items(ptr, prop, chain)
        items = {it.identifier: it for it in eitems}
        for v in vals[:4]:
            it = items.get(v)
            hint = _enum_hint(chain, pid, v, it.description if it is not None else "")
            if it is not None:
                h["values"].append(_enum_item(it, hint))
            else:
                h["values"].append([str(v), str(v), hint or "", "", "", ""])
        h["enum"] = _enum_list(chain, prop, items=eitems)
    h["ptype"] = (prop.type, getattr(prop, "subtype", ""), pid, prop.name)
    h["now"] = facts.now_text(ptr, prop)
    h["range"] = facts.range_rows(ptr, prop)
    h["keys"] = facts.transform_rows(ptr, pid)
    node = ptr if isinstance(ptr, bpy.types.Node) else None
    if node is None:
        try:   # buttons of a node's sub-data (Color Ramp, curves...) -> owning node
            p_id = getattr(ptr, "id_data", None)
            if isinstance(p_id, bpy.types.NodeTree):
                path = ptr.path_from_id()
                if path.startswith('nodes["'):
                    node = p_id.nodes.get(path[7:].split('"]', 1)[0])
        except Exception:
            node = None
    if node is not None:
        nh = lookup_node(node)
        h["node_title"] = nh["title"]
        h["node_a"] = nh["a"] or nh.get("ko", "")
        if nh["found"]:
            h["extra"].append(_tk('노드: {0} = {1}').format((nh['title']), (nh['a'])))
    first = [f"{c}.{pid}:{v[0]}" for v in h["values"] for c in chain]
    after = [f"{c}.{pid}" for c in chain]
    if isinstance(ptr, bpy.types.Modifier):
        after.append(f"Modifier.type:{ptr.type}")
    return attach_thumb(h, first, after)


def _op_rna(idname):
    try:
        mod, fn = idname.split(".", 1)
        return getattr(getattr(bpy.ops, mod), fn).get_rna_type()
    except Exception:
        return None


def lookup_op(op_ptr_or_idname, props=None):
    """op_ptr: context.button_operator (OperatorProperties) or an idname string.
    props: optional dict of operator property values (used with an idname)."""
    if isinstance(op_ptr_or_idname, str):
        idname = op_ptr_or_idname
        rna = _op_rna(idname)
        getp = (lambda k: (props or {}).get(k))
    else:
        idname = op_idname(op_ptr_or_idname)
        rna = op_ptr_or_idname.bl_rna
        def getp(k, _p=op_ptr_or_idname):
            try:
                return getattr(_p, k)
            except Exception:
                return None
    name = rna.name if rna is not None else idname
    h = new_hint("op", idname, _tr_iface(name) or idname)
    d = data()
    e = None
    key = idname
    if idname == "wm.tool_set_by_id":
        tool = getp("name")
        if tool:
            key = f"tool:{tool}"
            e = _entry("tools", tool)
            h["title"] = tool.split(".", 1)[-1].replace("_", " ").title()
    alias = d["op_enum_alias"].get(idname)
    if e is None and alias:
        pname, target = alias
        val = getp(pname)
        if val:
            if target == "@nodes":
                nh = lookup_node(str(val))
                if nh["found"]:
                    nh["kind"] = "op"
                    return nh
            else:
                e = _entry("props", f"{target}:{val}")
                key = f"{target}:{val}"
                if e:
                    h["title"] = f"{h['title']} › {val}"
    if e is None and idname == "screen.screen_full_area" and getp("use_hide_panels"):
        e = _entry("ops", "screen.screen_full_area:FOCUS")
        if e:
            key = "screen.screen_full_area:FOCUS"
    if e is None:
        for pname in ("type", "target", "mode", "action", "direction", "method"):
            val = getp(pname)
            if isinstance(val, str) and val:
                e = _entry("ops", f"{idname}:{val}")
                if e:
                    key = f"{idname}:{val}"
                    break
    if e is None:
        e = _entry("ops", idname)
        key = idname
    if e:
        h.update(a=e["a"], w=e.get("w", ""), n=e.get("n", ""), found=True, key=key)
    if idname == "wm.tool_set_by_id":
        # "Set the tool by name" is useless; show the tool id instead when unknown
        tool = getp("name") or ""
        h["orig"] = "" if e else (_tk('툴 이름: {0}').format((tool)) if tool else "")
    elif rna is not None:
        h["orig"] = first_sentence(_tr_tip(rna.description))
        _set_ko(h, name, rna.description)
    h["ptype"] = ("OPERATOR", "", idname, name)
    try:
        h["keys"] = facts.op_key_rows(idname, getp)
    except Exception:
        h["keys"] = []
    return attach_thumb(h, after=(key, idname))



# ---------------------------------------------------------------- vector components
_LETTERS = {"QUATERNION": "WXYZ", "AXISANGLE": "WXYZ", "COLOR": "RGBA", "COLOR_GAMMA": "RGBA"}


def component_entry(ptr, prop, index):
    """Location X etc. -> {"label", "a", "w"} or None (not an array / whole-array button)."""
    try:
        n = int(prop.array_length)
    except Exception:
        return None
    if not n or index is None or index < 0 or index >= n:
        return None
    try:
        dims = [d for d in prop.array_dimensions if d]
    except Exception:
        dims = [n]
    sub = getattr(prop, "subtype", "NONE") or "NONE"
    pid = prop.identifier
    if len(dims) > 1:   # matrices: row / column
        cols = dims[-1]
        return {"label": f"[{index // cols + 1},{index % cols + 1}]",
                "a": _tk('{0}행 {1}열 칸: 행렬(위치·회전·크기를 한 표에 담은 것)의 숫자 하나').format((index // cols + 1), (index % cols + 1)),
                "w": ""}
    letters = _LETTERS.get(sub, "XYZW")
    label = letters[index] if index < len(letters) else _tk('{0}번째').format((index + 1))
    comps = data().get("components", {})
    e, prefix = None, ""
    for s in struct_chain(ptr.bl_rna):
        e = comps.get(f"{s}.{pid}[{index}]")
        if e:
            break
    if not e:
        base = pid
        if base.startswith("delta_"):
            base, prefix = base[6:], _tk("델타 ")
        e = comps.get(f"@fam:{base}[{index}]")
    if not e and sub not in ("NONE", "LAYER", "LAYER_MEMBER"):
        e = comps.get(f"@{sub}[{index}]")
    if not e:
        a = _tk('{0}: 이 값 묶음의 {1}번째 칸 (전체 {2}칸 중)').format((label), (index + 1), (n))
        return {"label": label, "a": a, "w": ""}
    if isinstance(e, str):
        e = {"a": e, "w": ""}
    return {"label": label, "a": prefix + e["a"], "w": e.get("w", ""), "n": e.get("n", "")}


def apply_component(h, ptr, prop, index):
    """Turn a whole-property hint into a per-component one (component line = analogy)."""
    if not h or h.get("kind") not in ("prop", "socket") or h.get("comp_a"):
        return h
    try:
        c = component_entry(ptr, prop, index)
    except Exception:
        c = None
    if not c:
        return h
    h["title_whole"] = h.get("title", "")
    h["title"] = f"{h['title_whole']} {c['label']}".strip()
    h["comp"] = c["label"]
    h["comp_a"] = c["a"]
    h["comp_w"] = c["w"]
    h["comp_n"] = c.get("n", "")
    h["index"] = index
    try:
        h["now"] = facts.now_text(ptr, prop, index)
        h["range"] = facts.range_rows(ptr, prop, index)
        h["keys"] = facts.transform_rows(ptr, prop.identifier, index, c["label"])
    except Exception:
        pass
    try:   # per-axis picture (Location X = move along X) beats the whole-property one
        pid = prop.identifier
        base = pid[6:] if pid.startswith("delta_") else pid
        keys = [f"{s}.{pid}[{index}]" for s in struct_chain(ptr.bl_rna)] + [f"@fam:{base}[{index}]"]
        tid = thumb_for(keys)
        if tid:
            h["thumb"] = tid
    except Exception:
        pass
    return h


def property_index(context, prop=None):
    """Array index of the button under the mouse / right-clicked (-1 = whole or unknown).
    context.property = (struct, path, index) works on 4.2, 5.2 and 5.3 in both the
    button context menu and in hover operators (verified in the GUI)."""
    try:
        p = context.property
    except Exception:
        return -1
    if not p or len(p) < 3:
        return -1
    if prop is not None:
        pid = p[1].rsplit(".", 1)[-1].split("[", 1)[0]
        if pid != prop.identifier:
            return -1
    try:
        return int(p[2])
    except Exception:
        return -1


def custom_prop_hint(name):
    h = new_hint("prop", f"custom:{name}", name)
    h.update(a=_tk("내가(또는 애드온이) 직접 추가한 사용자 속성(Custom Property) 칸. "
               "블렌더 기능은 아니고 드라이버·리깅 컨트롤·메모용 숫자 칸"),
             w=_tk("Custom Properties 패널, 드라이버로 다른 값 움직이기"), found=True)
    return h


def hint_from_context(context):
    """Build a hint from the right-click context members."""
    ptr = getattr(context, "button_pointer", None)
    prop = getattr(context, "button_prop", None)
    op = getattr(context, "button_operator", None)
    if ptr is not None and prop is not None:
        try:
            h = lookup_prop(ptr, prop)
            if h["found"] or op is None:
                return apply_component(h, ptr, prop, property_index(context, prop))
        except Exception:
            if op is None:
                raise
    if op is not None:
        return lookup_op(op)
    return None


# Buttons that give Python no context at all (e.g. the cache-file "Open" button of an ID
# template). For those the right-click menu explains the panel the mouse is in instead.
_CACHE_PARTS = [(_tk("Open 버튼"), "ops", "cachefile.open"), ("Time", "props", "CacheFile.override_frame"),
                ("Velocity", "props", "CacheFile.velocity_name"), ("Override Layers", "props", "CacheFile.layers")]
PANEL_PARTS = {"Constraint.type:TRANSFORM_CACHE": _CACHE_PARTS, "Modifier.type:MESH_SEQUENCE_CACHE": _CACHE_PARTS}


def panel_hint(context):
    """Hint for the active constraint / modifier panel when the button itself is unknown."""
    space = getattr(context, "space_data", None)
    if space is None or space.type != "PROPERTIES":
        return None
    tab = getattr(space, "context", "")
    item, fam = None, ""
    try:
        if tab == "CONSTRAINT":
            item, fam = context.object.constraints.active, "Constraint"
        elif tab == "BONE_CONSTRAINT":
            item, fam = context.pose_bone.constraints.active, "Constraint"
        elif tab == "MODIFIER":
            item, fam = context.object.modifiers.active, "Modifier"
    except Exception:
        item = None
    if item is None:
        return None
    key = f"{fam}.type:{item.type}"
    e = _entry("props", key)
    if not e:
        return None
    h = new_hint("prop", key, _tk('{0} 패널').format((item.name)))
    h.update(a=e["a"], w=e.get("w", ""), n=e.get("n", ""), found=True)
    h["pre"] = _tk("이 버튼은 블렌더가 정보를 안 줘서 대신 이 패널 설명을 보여줌")
    parts = []
    for label, table, k in PANEL_PARTS.get(key, []):
        pe = _entry(table, k)
        if pe:
            parts.append([label, pe["a"], pe.get("w", "")])
    h["parts"] = parts
    for label, a, w in parts:
        h["extra"].append(f"{label}: {a}" + (f" — {use_line(w)}" if w else ""))
    return h


# Menus Blender builds itself (e.g. right-click on an empty region -> Context Menu > Area).
# No button is hovered there, so the menu gets a summary + one line per item.
MENU_PARTS = {
    "INFO_MT_area": [("Toggle Quad View", "screen.region_quadview", "VIEW_3D"),
                     ("Horizontal Split", "screen.area_split:HORIZONTAL", ""),
                     ("Vertical Split", "screen.area_split:VERTICAL", ""),
                     ("Maximize Area", "screen.screen_full_area", ""),
                     ("Focus Mode", "screen.screen_full_area:FOCUS", ""),
                     ("Duplicate Area into New Window", "screen.area_dupli", ""),
                     ("Close Area", "screen.area_close", "")],
}


def menu_hint(menu_id, context=None):
    e = _entry("ops", f"menu.{menu_id}")
    if not e:
        return None
    a = e["a"]
    title, _, a = a.partition(": ") if ": " in a else ("", "", a)
    h = new_hint("menu", f"menu.{menu_id}", title or menu_id)
    h.update(a=a, w=e.get("w", ""), n=e.get("n", ""), found=True)
    stype = ""
    try:
        stype = context.space_data.type if context is not None and context.space_data else ""
    except Exception:
        pass
    parts = []
    for label, key, only in MENU_PARTS.get(menu_id, []):
        if only and stype and stype != only:
            continue
        pe = _entry("ops", key)
        if pe:
            parts.append([label, pe["a"], pe.get("w", "")])
    h["parts"] = parts
    h["parts_max"] = 8
    h["parts_head"] = _tk("메뉴 항목")
    for label, pa, pw in parts:
        h["extra"].append(f"{label}: {pa}" + (f" — {use_line(pw)}" if pw else ""))
    return h


# The card shortcut over a spot with no button: explain the editor (area) the mouse is in.
# Titles use Blender's own English editor names (v1.3.9).
SPACE_HINT = {
    "VIEW_3D": ("3D Viewport", _tk("물체를 보고 만들고 움직이는 메인 작업 화면"),
                _tk("예: Object 같은 물체를 G로 옮기고 Tab으로 Edit Mode에 들어가 모양을 다듬을 때")),
    "PROPERTIES": ("Properties", _tk("선택한 물체·재질·렌더 설정을 탭별로 고치는 곳"), _tk("예: 렌더 해상도나 Modifier 값을 바꿀 때")),
    "OUTLINER": ("Outliner", _tk("장면 안 물체·컬렉션 목록 (숨기기·이름 바꾸기·정리)"), _tk("예: 물체가 많아져서 이름으로 찾아 고를 때")),
    "NODE_EDITOR": ("Node Editor", _tk("노드를 선으로 이어 재질·지오메트리·합성을 만드는 곳"), _tk("예: 재질에 이미지 텍스처를 연결할 때")),
    "IMAGE_EDITOR": ("Image Editor", _tk("이미지·렌더 결과를 보거나 UV를 펴서 맞추는 곳"), _tk("예: 펼친 UV를 텍스처 위에 맞출 때")),
    "SEQUENCE_EDITOR": ("Video Sequencer", _tk("영상·소리 조각을 이어 붙여 편집하는 곳"), _tk("예: 렌더한 장면 여러 개를 하나의 영상으로 이을 때")),
    "CLIP_EDITOR": ("Movie Clip Editor", _tk("촬영 영상의 움직임을 추적(트래킹)하는 곳"), _tk("예: 실사 영상에 3D 물체를 합성할 때")),
    "DOPESHEET_EDITOR": ("Dope Sheet", _tk("키프레임을 점으로 보고 시간을 옮기는 곳"), _tk("예: 키프레임 몇 개를 골라 뒤로 밀어 타이밍을 늦출 때")),
    "GRAPH_EDITOR": ("Graph Editor", _tk("움직임 곡선을 보고 속도 변화를 다듬는 곳"), _tk("예: 공이 튀는 움직임을 더 자연스럽게 다듬을 때")),
    "NLA_EDITOR": ("Nonlinear Animation", _tk("애니메이션 덩어리(액션)를 쌓고 섞는 곳"), _tk("예: 걷기 동작을 여러 번 이어 붙일 때")),
    "TEXT_EDITOR": ("Text Editor", _tk("파이썬 스크립트나 메모를 쓰는 곳"), _tk("예: 간단한 스크립트를 붙여 넣고 실행할 때")),
    "CONSOLE": ("Python Console", _tk("파이썬 명령을 한 줄씩 바로 실행하는 곳"), _tk("예: 선택한 물체 이름을 명령으로 확인할 때")),
    "INFO": ("Info", _tk("방금 한 동작과 경고 메시지 기록"), _tk("예: 오류 메시지를 다시 읽어볼 때")),
    "PREFERENCES": ("Preferences", _tk("블렌더 자체 설정 (애드온·단축키·테마 등)"), _tk("예: 애드온을 켜거나 UI 크기를 키울 때")),
    "FILE_BROWSER": ("File Browser", _tk("파일을 열고 저장할 위치를 고르는 곳"), _tk("예: 텍스처 이미지 파일을 찾아 열 때")),
    "SPREADSHEET": ("Spreadsheet", _tk("점·면의 숫자 데이터를 표로 보는 곳"), _tk("예: Geometry Nodes 결과 값이 맞는지 확인할 때")),
    "TOPBAR": ("Topbar", _tk("File·Edit·Render 메뉴와 작업 공간 탭"), _tk("예: 파일을 저장하거나 Shading 탭으로 바꿀 때")),
    "STATUSBAR": ("Status Bar", _tk("단축키 안내와 블렌더 상태 표시"), _tk("예: 지금 누를 수 있는 마우스 버튼 기능을 볼 때")),
}


def _active_object_name(context):
    try:
        ob = getattr(context, "active_object", None)
        if ob is None:
            vl = getattr(context, "view_layer", None)
            ob = getattr(getattr(vl, "objects", None), "active", None)
        name = getattr(ob, "name", "") or ""
        return name
    except Exception:
        return ""


def space_hint(context):
    space = getattr(context, "space_data", None)
    st = getattr(space, "type", "") or ""
    e = SPACE_HINT.get(st)
    if not e:
        area = getattr(context, "area", None)
        st = st or (getattr(area, "type", "") or "")
        e = SPACE_HINT.get(st)
    if not e:
        return None
    title, a, w = e
    # 3D Viewport empty-space card: use the active object's English name, or Object.
    # Never hardcode "Cube" / "큐브" (wrong when the scene has a Circle, Sphere, …).
    if st == "VIEW_3D":
        name = _active_object_name(context) or "Object"
        w = _tk('예: {0} 같은 물체를 G로 옮기고 Tab으로 Edit Mode에 들어가 모양을 다듬을 때').format((name))
    h = new_hint("space", f"space:{st}", title)
    h.update(a=a, w=w, found=True)
    h["pre"] = _tk("마우스 아래에 버튼이 없어서 지금 화면 칸 설명을 보여줌")
    return h


def hint_from_property_tuple(p):
    """context.property -> (struct, 'path', index)."""
    if not p:
        return None
    ptr, path = p[0], p[1]
    if path.startswith("[") or path.rsplit(".", 1)[-1].startswith("["):
        return custom_prop_hint(path.rsplit(".", 1)[-1].strip('[]"\''))
    pid = path.rsplit(".", 1)[-1]
    if "[" in pid:
        pid = pid.split("[", 1)[0]
    if "." in path:
        try:
            ptr = ptr.path_resolve(path.rsplit(".", 1)[0])
        except Exception:
            pass
    prop = ptr.bl_rna.properties.get(pid)
    if prop is None:
        return None
    h = lookup_prop(ptr, prop)
    idx = p[2] if len(p) > 2 else -1
    if "[" in path.rsplit(".", 1)[-1]:      # 'location[0]' style path
        try:
            idx = int(path.rsplit("[", 1)[1].rstrip("]"))
        except Exception:
            pass
    return apply_component(h, ptr, prop, idx)


def _title_ko(h):
    """Card title: Blender's own English name only (v1.3.9: no Korean translation appended)."""
    return h.get("title", "") or h.get("ko_name", "")


_SEARCH_WORDS = ("search", "keyword", "filter", "query", "find")
FALLBACK_NOTE = {
    "ko": _tk("(블렌더 공식 한글 번역 설명)"),
    "node": _tk("(이 칸만의 설명은 없어서 노드 설명으로 대신)"),
    "en": _tk("(블렌더/애드온이 준 영어 설명 그대로)"),
}


def _generic_text(h):
    pt = h.get("ptype") or ()
    if not pt:
        return ""
    ptype, sub, pid, name = (list(pt) + ["", "", "", ""])[:4]
    low = f"{pid} {name}".lower()
    if ptype in ("STRING", "SOCKET") and sub in ("", "STRING", "NONE") and any(w in low for w in _SEARCH_WORDS):
        return _tk("검색창: 단어를 넣으면 맞는 에셋/항목만 걸러 보여줌")
    if ptype == "NODE":
        return _tk("'{0}' 노드 (블렌더가 설명을 따로 안 줘서 아래 입구/출구 설명 참고)").format((h.get('title') or name))
    if ptype == "OPERATOR":
        return _tk("누르면 '{0}' 동작을 실행하는 버튼").format((h.get('title') or name))
    if ptype == "SOCKET":
        return {"VALUE": _tk("숫자를 넣거나 다른 노드 선을 꽂는 입구"), "INT": _tk("정수를 넣거나 선을 꽂는 입구"),
                "BOOLEAN": _tk("켜고 끄기 값을 넣거나 선을 꽂는 입구"), "VECTOR": _tk("X·Y·Z 세 숫자를 넣거나 선을 꽂는 입구"),
                "RGBA": _tk("색을 고르거나 선을 꽂는 입구"), "SHADER": _tk("셰이더(재질) 선을 꽂는 입구"),
                "STRING": _tk("글자를 넣거나 선을 꽂는 입구"), "GEOMETRY": _tk("모양(메시·커브·점) 선을 꽂는 입구"),
                }.get(sub, _tk("값을 넣거나 다른 노드 선을 꽂는 소켓"))
    if ptype == "STRING":
        if sub in ("FILE_PATH", "DIR_PATH", "FILE_NAME"):
            return _tk("파일·폴더 경로를 넣는 칸 (옆 폴더 아이콘으로 골라도 됨)")
        return _tk("글자를 써넣는 칸 (이름·경로·검색어 등)")
    if ptype == "BOOLEAN":
        return _tk("켜고 끄는 체크 칸")
    if ptype in ("INT", "FLOAT"):
        if sub in ("COLOR", "COLOR_GAMMA"):
            return _tk("색을 고르는 칸 (누르면 색 고르개가 열림)")
        return _tk("숫자 칸 (좌우로 드래그하거나 더블클릭해서 입력)")
    if ptype == "ENUM":
        return _tk("여러 선택지 중 하나를 고르는 칸")
    if ptype == "POINTER":
        return _tk("다른 데이터(물체·재질·이미지 등)를 골라 연결하는 칸")
    if ptype == "COLLECTION":
        return _tk("여러 항목이 들어 있는 목록")
    return ""


def fallback_info(h):
    """(text, source) for a button without a hand-written line.
    Order: official Korean → node hint → search rule → English description → type-based text → neutral."""
    if h.get("ko"):
        return h["ko"], "ko"
    if h.get("node_a"):
        return h["node_a"], "node"
    g = _generic_text(h)
    if g.startswith(_tk("검색창")):
        return g, "generic"
    if h.get("orig") and not h["orig"].startswith(_tk("툴 이름")):
        return h["orig"], "en"
    if g:
        return g, "generic"
    t = h.get("title") or ""
    return (_tk("'{0}' 칸 (블렌더가 따로 설명을 주지 않는 버튼)").format((t)) if t else _tk("블렌더가 따로 설명을 주지 않는 버튼")), "none"


def fallback_text(h):
    """Best available text for buttons without a dictionary entry (never empty)."""
    return fallback_info(h)[0]


def fallback_note(h):
    return FALLBACK_NOTE.get(fallback_info(h)[1], "")


def use_text(h):
    """(scenario, note) to show: component scenario wins when present."""
    if h.get("comp_a") and h.get("comp_w"):
        return h["comp_w"], h.get("comp_n", "")
    return h.get("w", ""), h.get("n", "")


def use_line(w):
    """Scenario sentence shown as-is: '예: … 할 때' -> '… 할 때' (no label, no '예')."""
    w = (w or "").strip()
    for p in (_tk("예:"), _tk("예)")):
        if w.startswith(p):
            return w[len(p):].strip()
    return w


def note_line(n):
    n = (n or "").strip()
    if not n:
        return ""
    return n if n.startswith("※") else "※ " + n


def compact_lines(h, debug=False):
    """Lines for the right-click menu: [(icon, text), ...].
    debug=False (default): Korean only. debug=True adds English + dictionary key."""
    out = []
    if h.get("pre"):
        for ln in wrap(h["pre"], WRAP, 2):
            out.append(("INFO", ln))
    if h.get("comp_a"):
        for i, ln in enumerate(wrap(f"{h.get('title_whole', '')} › {h['comp_a']}", WRAP, MAX_LINES)):
            out.append(("LIGHT" if i == 0 else "BLANK1", ln))
        whole = h["a"] or fallback_text(h)
        if whole:
            for i, ln in enumerate(wrap(_tk('전체: {0}').format((whole)), WRAP, 2)):
                out.append(("BLANK1", ln))
    elif h["a"]:
        lines = wrap(f"{h['title']}: {h['a']}", WRAP, MAX_LINES)
        for i, ln in enumerate(lines):
            out.append(("LIGHT" if i == 0 else "BLANK1", ln))
    else:
        fb = fallback_text(h)
        if fb:
            for i, ln in enumerate(wrap(f"{_title_ko(h)}: {fb}", WRAP, MAX_LINES)):
                out.append(("INFO" if i == 0 else "BLANK1", ln))
        elif h.get("ko_name") and h["ko_name"] != h["title"]:
            out.append(("INFO", f"{_title_ko(h)}"))
    w, n = use_text(h)
    if w:
        for i, ln in enumerate(wrap(use_line(w), WRAP, 2)):
            out.append(("QUESTION" if i == 0 else "BLANK1", ln))
    if n:
        out.append(("BLANK1", wrap(note_line(n), WRAP, 1)[0]))
    for label, a, _w in h.get("parts", [])[:h.get("parts_max", 6)]:
        out.append(("DOT", wrap(f"{label}: {a}", WRAP, 1)[0]))
    for v in h["values"][:2]:
        if v[2] or v[3]:
            out.append(("RIGHTARROW_THIN", wrap(_tk("지금 값 ") + enum_text(v), WRAP, 2)[0]))
    if debug:
        if h["orig"]:
            for i, ln in enumerate(wrap(_tk("[디버그] 영문 설명: ") + h["orig"], WRAP + 6, 2)):
                out.append(("CONSOLE" if i == 0 else "BLANK1", ln))
        out.append(("CONSOLE", _tk('[디버그] 키: {0}').format((h.get('key', '')))))
    return out


# ---------------------------------------------------------------- panel cards (v1.3.4)
# Alt+click / Alt+X on a panel header (or a label nobody could name) -> card for that panel.
# Hand-written text for the panels people open most; any other panel gets a summary built from
# what the panel itself shows (its fields, read by replaying its draw code, see panels.py).
PANEL_TEXT = {
    "CYCLES_RENDER_PT_sampling": (_tk("한 픽셀을 몇 번 계산할지(샘플 수) 정하는 곳임. 많을수록 노이즈가 줄고 렌더가 느려짐"),
                                  _tk("화면이 자글자글할 때, 렌더가 너무 오래 걸릴 때")),
    "CYCLES_RENDER_PT_sampling_viewport": (_tk("작업 화면(뷰포트) 미리보기용 샘플 설정임. F12 최종 렌더에는 영향 없음"),
                                           _tk("뷰포트 렌더 미리보기가 느리거나 지저분할 때")),
    "CYCLES_RENDER_PT_sampling_render": (_tk("F12 최종 렌더용 샘플 설정임"), _tk("최종 결과의 노이즈와 렌더 시간을 맞출 때")),
    "CYCLES_RENDER_PT_sampling_viewport_denoise": (_tk("뷰포트 미리보기의 노이즈를 지워 주는 설정임"), _tk("미리보기를 깨끗하게 보고 싶을 때")),
    "CYCLES_RENDER_PT_sampling_render_denoise": (_tk("최종 렌더의 노이즈를 지워 주는 설정임"), _tk("샘플을 적게 쓰고도 깨끗한 결과가 필요할 때")),
    "CYCLES_RENDER_PT_sampling_path_guiding": (_tk("빛이 잘 안 닿는 곳을 골라 더 계산하는 기능(패스 가이딩)임. CPU 렌더에서만 작동함"),
                                               _tk("실내처럼 빛이 좁은 틈으로 들어오는 장면")),
    "CYCLES_RENDER_PT_sampling_lights": (_tk("조명이 많을 때 어떤 조명을 먼저 계산할지 정하는 곳임 (Light Tree 등)"),
                                         _tk("조명이 많은 장면의 노이즈를 줄일 때")),
    "CYCLES_RENDER_PT_sampling_advanced": (_tk("노이즈 무늬(시드)·샘플 패턴 같은 고급 샘플링 옵션 모음임"),
                                           _tk("애니메이션에서 노이즈 무늬를 프레임마다 바꿀 때")),
    "CYCLES_RENDER_PT_light_paths": (_tk("빛이 몇 번 튕기는지(반사·투과 횟수), 밝은 점 억제, 커스틱 등을 정하는 곳임"),
                                     _tk("유리·물이 까맣게 나올 때, 렌더를 빠르게 하고 싶을 때")),
    "CYCLES_RENDER_PT_light_paths_max_bounces": (_tk("빛 종류별 최대 튕김 횟수임. 적으면 빠르지만 어두워짐"), _tk("유리·물이 까맣게 나올 때")),
    "CYCLES_RENDER_PT_light_paths_clamping": (_tk("너무 밝은 점(반딧불 노이즈)을 잘라 내는 상한값임"), _tk("흰 점이 톡톡 튈 때")),
    "CYCLES_RENDER_PT_light_paths_caustics": (_tk("유리·물을 지난 빛이 바닥에 모이는 무늬(커스틱) 계산 여부임"), _tk("노이즈를 줄이고 싶을 때 끔")),
    "CYCLES_RENDER_PT_light_paths_fast_gi": (_tk("간접광을 대충 계산해서 렌더를 빠르게 하는 근사 기능임"), _tk("렌더 시간을 줄일 때")),
    "CYCLES_RENDER_PT_volumes": (_tk("연기·안개 같은 볼륨을 계산하는 간격(스텝)과 정밀도 설정임"), _tk("볼륨이 너무 느리거나 거칠 때")),
    "CYCLES_RENDER_PT_subdivision": (_tk("렌더할 때 자동으로 잘게 쪼개는 세분화(Adaptive Subdivision)의 품질 설정임"),
                                     _tk("디스플레이스먼트를 세밀하게 할 때")),
    "CYCLES_RENDER_PT_curves": (_tk("머리카락·털(커브)을 렌더할 때 어떤 모양으로 그릴지 정하는 곳임 (리본 / 3D 커브)"),
                                _tk("머리카락·털이 납작하거나 각져 보일 때")),
    "CYCLES_RENDER_PT_curves_viewport_display": (_tk("머리카락·털이 작업 화면에서 보이는 모양 설정임"), _tk("뷰포트가 무거울 때")),
    "CYCLES_RENDER_PT_simplify": (_tk("장면 전체를 한 번에 가볍게 만드는 곳임. 세분화 단계·파티클 수·텍스처 크기를 줄임"),
                                  _tk("장면이 무거워서 화면이 버벅일 때")),
    "CYCLES_RENDER_PT_motion_blur": (_tk("움직이는 물체를 흐리게 찍는 모션 블러 설정임"), _tk("빠른 움직임을 자연스럽게 보이게 할 때")),
    "CYCLES_RENDER_PT_film": (_tk("노출, 픽셀 필터, 배경 투명 같은 결과 그림 자체의 설정임"), _tk("배경을 투명하게 뽑을 때")),
    "CYCLES_RENDER_PT_performance": (_tk("스레드·메모리·타일 등 렌더 속도와 메모리 사용 설정임"), _tk("렌더가 느리거나 메모리가 모자랄 때")),
    "CYCLES_RENDER_PT_bake": (_tk("조명·그림자·색 등을 텍스처 이미지로 굽는(베이크) 곳임"), _tk("게임용 모델에 조명을 미리 입힐 때")),
    "RENDER_PT_color_management": (_tk("화면에 보이는 색을 어떻게 바꿀지(뷰 변환·룩·노출·감마) 정하는 곳임"),
                                   _tk("렌더 색이 물 빠진 듯하거나 너무 진할 때")),
    "RENDER_PT_freestyle": (_tk("물체 외곽선을 선으로 그려 주는 Freestyle 기능 설정임"), _tk("만화·도면 같은 선이 필요할 때")),
    "RENDER_PT_format": (_tk("결과 그림의 크기(해상도)·비율·프레임 속도 설정임"), _tk("렌더 크기를 바꿀 때")),
    "RENDER_PT_frame_range": (_tk("애니메이션의 시작·끝 프레임과 간격 설정임"), _tk("렌더할 구간을 정할 때")),
    "RENDER_PT_output": (_tk("렌더 결과를 저장할 폴더와 파일 형식 설정임"), _tk("애니메이션을 파일로 뽑을 때")),
    "OBJECT_PT_transform": (_tk("물체의 위치·회전·크기를 숫자로 고치는 곳임"), _tk("정확한 값으로 옮기거나 돌릴 때")),
    "OBJECT_PT_relations": (_tk("부모 물체·컬렉션 안 위치 등 물체 사이의 관계 설정임"), _tk("물체를 다른 물체에 붙일 때")),
    "OBJECT_PT_visibility": (_tk("뷰포트·렌더·광선별로 물체를 보이거나 숨기는 설정임"), _tk("렌더에서만 숨기고 싶을 때")),
    "OBJECT_PT_display": (_tk("작업 화면에서 물체가 보이는 방식(와이어·바운드 등) 설정임"), _tk("무거운 물체를 가볍게 보이게 할 때")),
    "WORLD_PT_viewport_display": (_tk("작업 화면에서 배경(월드) 색이 보이는 방식 설정임"), ""),
}


def panel_type_hint(context, pid, label=""):
    """Card for a whole panel (header without a checkbox, or a label nobody could name)."""
    from . import panels
    cls = getattr(bpy.types, pid, None) if pid else None
    en = (getattr(cls, "bl_label", "") if cls is not None else "") or label or pid
    h = new_hint("panel", f"panel:{pid}", _tr_iface(en) or en)
    h["ko_name"] = ko_text(en)
    e = PANEL_TEXT.get(pid)
    d = data().get("panels", {}).get(pid) if isinstance(data().get("panels"), dict) else None
    if d:
        e = (d.get("a", ""), d.get("w", "")) if isinstance(d, dict) else (d, "")
    name = h["ko_name"] or h["title"]
    if e:
        h.update(a=e[0], w=e[1], found=True)
    else:
        h["a"] = _tk("'{0}' 관련 설정을 한데 모아 둔 패널임").format((name))
        h["w"] = _tk("펼치면 아래 칸들이 나옴")
    h["pre"] = _tk("패널 설명 · 칸 하나하나는 그 칸 위에서 Alt+X·Alt+클릭")
    parts = []
    fields = []
    try:
        fields = panels.panel_fields(cls, context) if cls is not None else []
    except Exception:
        fields = []
    for dptr, rp, text in fields:
        try:
            ph = lookup_prop(dptr, rp)
        except Exception:
            continue
        nm = ph.get("ko_name") or ph.get("title") or rp.identifier
        if text and not _has_hangul(nm) and text not in (nm,):
            nm = _tr_iface(text) or nm
        desc = ph.get("a") or ph.get("ko") or ph.get("orig") or ""
        parts.append([nm, first_sentence(desc, 60).rstrip(".")])
    try:
        subs = panels.subpanels(cls, context) if cls is not None else []
    except Exception:
        subs = []
    for c in subs:
        sl = getattr(c, "bl_label", "") or c.__name__
        sid = getattr(c, "bl_idname", "") or c.__name__
        st = PANEL_TEXT.get(sid)
        parts.append([f"▸ {ko_text(sl) or _tr_iface(sl)}", first_sentence(st[0], 60).rstrip(".") if st else _tk("안쪽 묶음 패널")])
    h["parts"] = parts
    h["parts_head"] = _tk("이 패널 안의 칸")
    h["parts_max"] = 8
    for label_, a in parts:
        h["extra"].append(f"{label_}: {a}" if a else label_)
    return h
