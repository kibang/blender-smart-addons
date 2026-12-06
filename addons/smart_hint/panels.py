# -*- coding: utf-8 -*-
"""v1.3.4: which panel (header or body) is under the mouse in Properties / sidebars.

Blender gives Python no list of the panels it has drawn. It keeps that list in plain DNA structs,
though: ARegion.panels -> Panel {panelname, ofsx, ofsy, sizex, sizey, flag, runtime_flag, children}.
The byte layout of those structs is NOT hard-coded here: every .blend file carries the writing
Blender's own struct table (SDNA). Once per Blender build, the same Blender binary is started in
the background (factory settings, separate process) to write an empty .blend; its table gives the
field offsets (works on 4.2 / 5.2 / 5.3 and later versions that keep these fields) and is cached
as a small json in Blender's config folder. In the session itself we only read memory, never
write; any doubt -> None and the caller does what v1.3.3 did.

Also here: a stand-in layout that runs a panel's draw() / draw_header() and only records which
properties it asks for (no drawing), to name the header checkbox and to list a panel's fields."""
import ctypes
import inspect
import os
import re
import struct
import tempfile
import types

import bpy

PNL_CLOSED = 1 << 2          # Panel.flag (DNA_screen_types.h)
PANEL_ACTIVE = 1 << 2        # Panel.runtime_flag: drawn in the current layout
HEADER_U = 1.3               # panel header height in UI units (26 px at 100 %)
MAX_LIST = 400

_DNA = None                  # None = not read yet, False = failed, dict = offsets


# ------------------------------------------------------------------ SDNA (struct table)
def blend_dna_block(data):
    """bytes of the DNA1 block of a .blend (old 12-byte or 5.x long header), or None."""
    if data[:7] != b"BLENDER":
        return None
    if data[7:8] in (b"-", b"_"):
        if data[7:8] != b"-" or data[8:9] != b"v":
            return None                       # 32-bit / big-endian: not supported
        i, large = 12, False
    else:
        try:
            i = int(data[7:9])
        except ValueError:
            return None
        large = True
        if b"v" not in data[9:i]:
            return None
    n = len(data)
    while i + 24 <= n:
        code = data[i:i + 4]
        if large:
            _sdna, _old, ln, _nr = struct.unpack_from("<iQqq", data, i + 4)
            bh = 32
        else:
            ln, _old, _sdna, _nr = struct.unpack_from("<iQii", data, i + 4)
            bh = 24
        if code == b"DNA1":
            return data[i + bh:i + bh + ln]
        if code == b"ENDB" or ln < 0:
            break
        i += bh + ln
    return None


def parse_sdna(blk):
    """-> (structs {name: [(type, field name)]}, type lengths {type: bytes})."""
    if blk[:8] != b"SDNANAME":
        raise ValueError("no SDNA")
    o = 8

    def strings(o):
        n = struct.unpack_from("<i", blk, o)[0]
        o += 4
        out = []
        for _ in range(n):
            e = blk.index(b"\0", o)
            out.append(blk[o:e].decode("utf-8", "replace"))
            o = e + 1
        return out, (o + 3) & ~3

    names, o = strings(o)
    if blk[o:o + 4] != b"TYPE":
        raise ValueError("no TYPE")
    typ, o = strings(o + 4)
    if blk[o:o + 4] != b"TLEN":
        raise ValueError("no TLEN")
    o += 4
    tl = struct.unpack_from("<%dh" % len(typ), blk, o)
    o = (o + 2 * len(typ) + 3) & ~3
    if blk[o:o + 4] != b"STRC":
        raise ValueError("no STRC")
    o += 4
    ns = struct.unpack_from("<i", blk, o)[0]
    o += 4
    structs = {}
    for _ in range(ns):
        t, nf = struct.unpack_from("<hh", blk, o)
        o += 4
        f = []
        for _ in range(nf):
            ft, fn = struct.unpack_from("<hh", blk, o)
            o += 4
            f.append((typ[ft], names[fn]))
        structs[typ[t]] = f
    return structs, {t: tl[k] for k, t in enumerate(typ)}


def _field_size(t, n, tlen, psize=8):
    k = 1
    for x in re.findall(r"\[(\d+)\]", n):
        k *= int(x)
    if n.startswith("*") or n.startswith("(*"):
        return psize * k
    return tlen[t] * k


def struct_offsets(structs, tlen, name):
    """{field: offset} of a DNA struct (DNA structs carry their own padding: offsets are sums)."""
    o, out = 0, {}
    for t, n in structs[name]:
        out[re.sub(r"[\*\(\)]|\[.*", "", n)] = o
        o += _field_size(t, n, tlen)
    return out


def dna_from_blend_bytes(data):
    blk = blend_dna_block(data)
    if blk is None:
        return None
    structs, tlen = parse_sdna(blk)
    ar = struct_offsets(structs, tlen, "ARegion")
    pn = struct_offsets(structs, tlen, "Panel")
    for k in ("panelname", "drawname", "ofsx", "ofsy", "sizex", "sizey", "flag", "runtime_flag", "children"):
        if k not in pn:
            return None
    if "panels" not in ar or pn.get("next") != 0:
        return None
    d = dict(panels=ar["panels"], name=pn["panelname"], drawname=pn["drawname"], ofsx=pn["ofsx"],
             ofsy=pn["ofsy"], sizex=pn["sizex"], sizey=pn["sizey"], flag=pn["flag"], rt=pn["runtime_flag"],
             children=pn["children"], cat=ar.get("panels_category_active"), cat_name=None)
    if "PanelCategoryStack" in structs:
        d["cat_name"] = struct_offsets(structs, tlen, "PanelCategoryStack").get("idname")
    return d


_JOB = {"thread": None, "err": ""}


def _cache_path():
    try:
        base = bpy.utils.user_resource("CONFIG")
    except Exception:
        base = tempfile.gettempdir()
    try:
        bh = bpy.app.build_hash.decode("ascii", "replace")
    except Exception:
        bh = "x"
    v = "_".join(str(x) for x in bpy.app.version)
    return os.path.join(base or tempfile.gettempdir(), f"smart_hint_panel_table_{v}_{bh}.json")


def _write_table_in_child(binary, out_path, timeout=90):
    """Run this Blender's own binary in the background (--factory-startup, no add-ons, own memory)
    to write an empty .blend: its SDNA table is this Blender's struct layout. Nothing in the user's
    session is touched. (v1.3.4 test: writing from inside a busy session crashed 4.2 once.)"""
    import subprocess
    code = ("import bpy; bpy.data.libraries.write(%r, set(), compress=False)" % out_path)
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000          # CREATE_NO_WINDOW: no console flashing up
    subprocess.run([binary, "-b", "--factory-startup", "--python-expr", code], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=timeout, check=False, **kw)


def _job(binary, cache):
    global _DNA
    import json
    p = os.path.join(tempfile.gettempdir(), f"smart_hint_sdna_{os.getpid()}.blend")
    try:
        _write_table_in_child(binary, p)
        with open(p, "rb") as f:
            data = f.read()
        d = dna_from_blend_bytes(data)
        if d:
            try:
                with open(cache, "w", encoding="utf-8") as f:
                    json.dump(d, f)
            except Exception:
                pass
        _DNA = d or False
    except Exception as e:
        _JOB["err"] = repr(e)
        _DNA = False
    finally:
        try:
            os.remove(p)
        except Exception:
            pass


def start(wait=False):
    """Load the panel table (cached per Blender build), or start making it in the background."""
    global _DNA
    if _DNA is not None or _JOB["thread"] is not None:
        if wait and _JOB["thread"] is not None:
            _JOB["thread"].join(120)
        return
    cache = _cache_path()
    try:
        import json
        with open(cache, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and d.get("name") and d.get("panels"):
            _DNA = d
            return
    except Exception:
        pass
    binary = getattr(bpy.app, "binary_path", "")
    if not binary or not os.path.exists(binary):
        _DNA = False
        return
    import threading
    t = threading.Thread(target=_job, args=(binary, cache), daemon=True)
    _JOB["thread"] = t
    t.start()
    if wait:
        t.join(120)


def dna():
    """Field offsets of this Blender's ARegion / Panel structs, or None (not ready / failed)."""
    if _DNA is None and _JOB["thread"] is None:
        start()
    return _DNA or None


# ------------------------------------------------------------------ panel list of a region
def _ptr(a):
    return ctypes.c_void_p.from_address(a).value or 0


def _i32(a):
    return ctypes.c_int.from_address(a).value


def _i16(a):
    return ctypes.c_short.from_address(a).value


def _cstr(a, n=64):
    b = ctypes.string_at(a, n)
    return b.split(b"\0", 1)[0].decode("utf-8", "replace")


_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def region_panels(region, d=None):
    """Panels drawn now in region: [dict(id, label, depth, parent, closed, x0, x1, top, bottom)]
    in view coords (y up, region top = 0). Header = [bottom + sizey, +header height], body below."""
    d = d or dna()
    if d is None or region is None:
        return []
    base = region.as_pointer()
    if not base:
        return []
    cat = ""
    if d.get("cat") is not None and d.get("cat_name") is not None:
        c = _ptr(base + d["cat"])
        if c:
            cat = _cstr(c + d["cat_name"])
    out = []

    def walk(first, depth, parent):
        p, n = first, 0
        while p and n < MAX_LIST:
            n += 1
            name = _cstr(p + d["name"])
            if not _IDENT.match(name or "?"):
                return False                 # not what we expect: give up on the whole region
            if _i16(p + d["rt"]) & PANEL_ACTIVE:
                cls = getattr(bpy.types, name, None)
                pcat = getattr(cls, "bl_category", "") if cls is not None else ""
                if not (depth == 0 and cat and pcat and pcat != cat):
                    dn = _ptr(p + d["drawname"])
                    closed = bool(_i16(p + d["flag"]) & PNL_CLOSED)
                    oy, sy = _i32(p + d["ofsy"]), _i32(p + d["sizey"])
                    ox, sx = _i32(p + d["ofsx"]), _i32(p + d["sizex"])
                    out.append(dict(id=name, label=_cstr(dn, 256) if dn else "", depth=depth, parent=parent,
                                    closed=closed, x0=ox, x1=ox + sx, bottom=oy, body_top=oy + sy))
                    if not closed:
                        if walk(_ptr(p + d["children"]), depth + 1, name) is False:
                            return False
            p = _ptr(p)
        return True

    try:
        if walk(_ptr(base + d["panels"]), 0, "") is False:
            return []
    except Exception as e:
        print("Smart Hint: panel list:", e)
        return []
    return out


def panel_at(region, rx, ry, ui=1.0, panels=None):
    """Panel under region coords (rx, ry): dict(id, label, part 'header'|'body', depth, rect) or None.
    rect = header (x0, y0, x1, y1) in region coords. Headers win; then the deepest open body."""
    try:
        vx, vy = region.view2d.region_to_view(rx, ry)
    except Exception:
        return None
    ps = region_panels(region) if panels is None else panels
    hh = HEADER_U * 20 * (ui or 1.0)
    best = None
    for p in ps:
        if not (p["x0"] <= vx <= p["x1"]):
            continue
        if p["body_top"] <= vy <= p["body_top"] + hh:
            best = dict(p, part="header")
            break
    if best is None:
        for p in ps:
            if p["closed"] or not (p["x0"] <= vx <= p["x1"]):
                continue
            if p["bottom"] <= vy < p["body_top"] and (best is None or p["depth"] > best["depth"]):
                best = dict(p, part="body")
    if best is None:
        return None
    try:
        x0, y0 = region.view2d.view_to_region(best["x0"], best["body_top"], clip=False)
        x1, y1 = region.view2d.view_to_region(best["x1"], best["body_top"] + hh, clip=False)
        best["rect"] = (x0, y0, x1, y1)
    except Exception:
        best["rect"] = None
    return best


# ------------------------------------------------------------------ stand-in layout
_PROP_FUNCS = {"prop", "prop_enum", "prop_menu_enum", "props_enum", "prop_tabs_enum", "prop_search",
               "prop_with_popover", "prop_with_menu", "prop_decorator"}


class _Opts:
    """What layout.operator() returns: accepts any property assignment."""
    def __setattr__(self, n, v):
        pass

    def __getattr__(self, n):
        return None


class Rec:
    """Stands in for UILayout while a panel's draw code runs; keeps (data, property id, text) of
    every prop() it is asked for, in drawing order. Draws nothing, changes nothing."""
    def __init__(self, out=None):
        object.__setattr__(self, "_out", [] if out is None else out)

    def __setattr__(self, n, v):
        pass

    def __bool__(self):
        return True

    def __getattr__(self, name):
        out = self._out
        if name in _PROP_FUNCS:
            def prop(data=None, prop="", *a, **k):
                out.append((data, prop, k.get("text")))
            return prop
        if name in ("panel", "panel_prop"):
            return lambda *a, **k: (Rec(out), Rec(out))
        if name == "operator":
            return lambda *a, **k: _Opts()
        if name in ("label", "separator", "separator_spacer", "menu", "popover", "operator_menu_enum",
                    "context_pointer_set", "progress"):
            return lambda *a, **k: None
        return lambda *a, **k: Rec(out)


class _Self:
    """Stand-in for the panel instance (self) during a replayed draw."""
    def __init__(self, cls, layout):
        object.__setattr__(self, "_cls", cls)
        object.__setattr__(self, "layout", layout)
        object.__setattr__(self, "is_popover", False)
        object.__setattr__(self, "custom_data", None)

    def __getattr__(self, n):
        cls = object.__getattribute__(self, "_cls")
        st = inspect.getattr_static(cls, n)
        if isinstance(st, (staticmethod, classmethod)):
            return getattr(cls, n)
        v = getattr(cls, n)
        if inspect.isfunction(v):
            return types.MethodType(v, self)
        return v

    def __setattr__(self, n, v):
        object.__setattr__(self, n, v)


def replay(cls, context, which="draw"):
    """[(data, prop id, text)] that cls.draw / cls.draw_header asks for. [] when it can't run."""
    fn = getattr(cls, which, None)
    if fn is None:
        return []
    rec = Rec()
    try:
        fn(_Self(cls, rec), context)
    except Exception:
        pass               # keep what was recorded before the error
    return [(d, p, t) for d, p, t in rec._out if d is not None and isinstance(p, str) and p]


def _rna_prop(data, pid):
    try:
        return data.bl_rna.properties.get(pid)
    except Exception:
        return None


def header_toggle(cls, context):
    """(data, prop id) of the checkbox a panel draws in its header (draw_header), or None."""
    if cls is None or not hasattr(cls, "draw_header"):
        return None
    for d, p, _t in replay(cls, context, "draw_header"):
        rp = _rna_prop(d, p)
        if rp is not None and rp.type == "BOOLEAN":
            return d, p
    return None


def panel_fields(cls, context, limit=12):
    """[(data, rna property, text)] a panel shows (its own draw, not its subpanels), unique."""
    if cls is None:
        return []
    seen, out = set(), []
    for d, p, t in replay(cls, context, "draw"):
        rp = _rna_prop(d, p)
        if rp is None:
            continue
        key = (type(d).__name__, p)
        if key in seen:
            continue
        seen.add(key)
        out.append((d, rp, t))
        if len(out) >= limit:
            break
    return out


def subpanels(cls, context):
    """Panel classes whose bl_parent_id is cls (that pass their poll), in bl_order."""
    if cls is None:
        return []
    pid = getattr(cls, "bl_idname", "") or cls.__name__
    out = []
    for c in bpy.types.Panel.__subclasses__() + _deep_subclasses():
        if getattr(c, "bl_parent_id", "") != pid or c in out:
            continue
        try:
            if hasattr(c, "poll") and not c.poll(context):
                continue
        except Exception:
            continue
        out.append(c)
    out.sort(key=lambda c: getattr(c, "bl_order", 0))
    return out


def _deep_subclasses():
    seen, stack, out = set(), list(bpy.types.Panel.__subclasses__()), []
    while stack:
        c = stack.pop()
        for s in c.__subclasses__():
            if s not in seen:
                seen.add(s)
                out.append(s)
                stack.append(s)
    return out
