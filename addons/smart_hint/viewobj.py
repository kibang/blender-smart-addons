"""v1.3.5: the object under the mouse in the 3D viewport (Alt+X / viewport click) and its card.
Pure reading: nothing is selected, made active or changed."""
import math

import bpy
from .i18n import t as _tk  # noqa: E402  (v1.4.0: Korean / English)
from mathutils import Vector

from . import core

ORIGIN_PX = 18          # screen radius (x UI scale) around a camera / light / empty origin
EDGE_PX = 6             # slack around a projected shape

TYPE_KO = {
    "MESH": _tk("메시"), "CURVE": _tk("커브"), "SURFACE": _tk("서피스"), "META": _tk("메타볼"), "FONT": _tk("텍스트"),
    "CURVES": _tk("헤어 커브"), "POINTCLOUD": _tk("점 구름"), "VOLUME": _tk("볼륨"), "GPENCIL": _tk("그리스 펜슬"),
    "GREASEPENCIL": _tk("그리스 펜슬"), "ARMATURE": _tk("아마추어(뼈대)"), "LATTICE": _tk("래티스"), "EMPTY": _tk("엠프티"),
    "LIGHT": _tk("라이트(조명)"), "LIGHT_PROBE": _tk("라이트 프로브"), "CAMERA": _tk("카메라"), "SPEAKER": _tk("스피커"),
}
TYPE_EN = {"GPENCIL": "Grease Pencil", "GREASEPENCIL": "Grease Pencil", "LIGHT_PROBE": "Light Probe",
           "POINTCLOUD": "Point Cloud", "FONT": "Text", "META": "Metaball", "CURVES": "Hair Curves"}

# (what it is, when it is used) - noun endings
OBJ_TEXT = {
    "MESH": (_tk("점·선·면으로 만든 모양(Mesh) 물체임. 모델링의 기본 재료임"),
             _tk("모양을 만들고 고칠 때 씀 (Tab = Edit Mode에서 점·선·면 수정)")),
    "CURVE": (_tk("매끈한 곡선(Curve) 물체임. 두께(Bevel)를 주면 관·전선 같은 모양이 됨"),
              _tk("길·전선·테두리처럼 매끈한 선이 필요할 때 씀")),
    "SURFACE": (_tk("조절점으로 매끈한 곡면을 만드는 NURBS Surface 물체임"), _tk("매끈한 곡면이 필요할 때 씀")),
    "META": (_tk("서로 가까우면 녹아 붙는 덩어리(Metaball) 물체임"), _tk("액체·점토처럼 말랑한 모양을 만들 때 씀")),
    "FONT": (_tk("글자(Text) 물체임. Tab을 누르면 글자를 고칠 수 있음"), _tk("로고·제목 같은 글자를 만들 때 씀")),
    "CURVES": (_tk("머리카락·털을 가닥으로 담는 Hair Curves 물체임"), _tk("머리카락·털·풀을 만들 때 씀")),
    "POINTCLOUD": (_tk("점 여러 개로만 이루어진 Point Cloud 물체임"), _tk("입자·스캔 데이터를 다룰 때 씀")),
    "VOLUME": (_tk("연기·구름 같은 부피(Volume) 데이터를 담는 물체임 (VDB 파일 등)"), _tk("연기·구름·불을 보여줄 때 씀")),
    "GPENCIL": (_tk("3D 공간에 선을 그리는 Grease Pencil(2D 그림) 물체임"), _tk("2D 애니메이션·스케치에 씀")),
    "ARMATURE": (_tk("뼈 여러 개를 묶은 뼈대(Armature) 물체임. 캐릭터를 움직이는 데 씀"),
                 _tk("캐릭터·기계를 움직이는 애니메이션에 씀 (Ctrl+Tab = Pose Mode)")),
    "LATTICE": (_tk("다른 물체를 통째로 휘게 하는 격자 틀(Lattice) 물체임"), _tk("모양을 크게 비틀거나 부풀릴 때 씀")),
    "EMPTY": (_tk("모양 없이 위치·방향만 표시하는 물체(Empty)임. 렌더에 안 나옴"),
              _tk("여러 물체를 묶는 기준점, 회전 중심, 카메라가 볼 대상 표시에 씀")),
    "LIGHT_PROBE": (_tk("반사·간접광을 미리 계산해 두는 측정용 물체(Light Probe)임. 주로 EEVEE용임"),
                    _tk("EEVEE에서 반사·간접광을 더 정확하게 할 때 씀")),
    "CAMERA": (_tk("장면을 찍는 Camera 물체임. 렌더(F12)는 Active Camera의 시점으로 나옴"),
               _tk("렌더할 시점·구도를 정할 때 씀")),
    "SPEAKER": (_tk("소리를 내는 Speaker 물체임. 거리에 따라 소리 크기가 바뀜"), _tk("애니메이션에 소리를 넣을 때 씀")),
}
OBJ_TEXT["GREASEPENCIL"] = OBJ_TEXT["GPENCIL"]
LIGHT_TEXT = {
    "POINT": ("Point", "Point Light", _tk("한 점에서 사방으로 빛을 내는 전구 같은 조명(Point Light)임")),
    "SUN": ("Sun", "Sun Light", _tk("아주 멀리서 한 방향으로 비추는 햇빛(Sun Light)임. 위치는 상관없고 방향만 중요함")),
    "SPOT": ("Spot", "Spot Light", _tk("원뿔 모양으로 한쪽만 비추는 무대 조명(Spot Light)임")),
    "AREA": ("Area", "Area Light", _tk("사각형·원판 면 전체에서 부드러운 빛을 내는 조명(Area Light)임")),
}
TIPS = {
    "MESH": _tk("Tab = Edit Mode · Ctrl+Tab = 모드 메뉴"),
    "CAMERA": _tk("Numpad 0 = Active Camera로 보기 · Ctrl+Numpad 0 = 이 카메라를 활성으로"),
    "LIGHT": _tk("Properties의 초록 전구 탭에서 세기·색 조절"),
    "ARMATURE": _tk("Ctrl+Tab = Pose Mode (뼈 하나하나 움직임)"),
    "EMPTY": _tk("다른 물체의 부모로 두면 함께 움직임"),
    "CURVE": _tk("Tab = Edit Mode (조절점 수정)"), "SURFACE": _tk("Tab = Edit Mode (조절점 수정)"),
    "FONT": _tk("Tab = 글자 고치기"), "LATTICE": _tk("Tab = Edit Mode (격자점 수정)"), "META": "Tab = Edit Mode",
    "GPENCIL": "Ctrl+Tab = Draw Mode", "GREASEPENCIL": "Ctrl+Tab = Draw Mode",
}
_SHOW = {"MESH": "mesh", "CURVE": "curve", "SURFACE": "surf", "META": "meta", "FONT": "font",
         "CURVES": "curves", "POINTCLOUD": "pointcloud", "VOLUME": "volume", "GPENCIL": "grease_pencil",
         "GREASEPENCIL": "grease_pencil", "ARMATURE": "armature", "LATTICE": "lattice", "EMPTY": "empty",
         "LIGHT": "light", "LIGHT_PROBE": "light_probe", "CAMERA": "camera", "SPEAKER": "speaker"}
_EXTRAS = {"EMPTY", "LIGHT", "LIGHT_PROBE", "CAMERA", "SPEAKER"}


# ------------------------------------------------------------------ 2D geometry (testable)
def hull(pts):
    """Convex hull (counter-clockwise) of 2D points."""
    p = sorted(set((float(x), float(y)) for x, y in pts))
    if len(p) <= 2:
        return p

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def _seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def in_hull(h, x, y, slack=0.0):
    """Point inside the convex polygon h (ccw), or within slack px of its outline."""
    if not h:
        return False
    if len(h) == 1:
        return math.hypot(x - h[0][0], y - h[0][1]) <= slack
    if len(h) >= 3:
        inside = True
        for i in range(len(h)):
            a, b = h[i], h[(i + 1) % len(h)]
            if (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) < 0:
                inside = False
                break
        if inside:
            return True
    return min(_seg_dist(x, y, h[i], h[(i + 1) % len(h)]) for i in range(len(h))) <= slack


def area(h):
    if len(h) < 3:
        return 0.0
    return abs(sum(h[i][0] * h[(i + 1) % len(h)][1] - h[(i + 1) % len(h)][0] * h[i][1] for i in range(len(h)))) / 2


def choose(mesh_hit, cands):
    """mesh_hit: (obj, depth) | None. cands: [(obj, kind 'origin'|'shape', screen_d_or_area, depth)].
    Origin of a camera / light / empty in front of the mesh hit > the mesh hit > the smallest shape."""
    md = mesh_hit[1] if mesh_hit else math.inf
    org = [c for c in cands if c[1] == "origin" and c[3] <= md + 1e-6]
    if org:
        return min(org, key=lambda c: (c[2], c[3]))[0]
    if mesh_hit:
        return mesh_hit[0]
    shp = [c for c in cands if c[1] == "shape"]
    if shp:
        return min(shp, key=lambda c: (c[2], c[3]))[0]
    return None


# ------------------------------------------------------------------ picking
def _visible(ob, space, view_layer):
    try:
        if not ob.visible_get(view_layer=view_layer):
            return False
    except Exception:
        pass
    try:
        if getattr(space, "local_view", None) and not ob.local_view_get(space):
            return False
    except Exception:
        pass
    if not getattr(space, "show_object_viewport_" + _SHOW.get(ob.type, "x"), True):
        return False
    ov = getattr(space, "overlay", None)
    if ob.type in _EXTRAS and ov is not None and not getattr(ov, "show_extras", True):
        return False
    return True


def shape_points(ob, scene=None):
    """World points that outline what Blender draws for the object (cameras / empties / lights have
    no bound box)."""
    mw = ob.matrix_world
    o = mw.translation.copy()
    t = ob.type
    pts = [o]
    if t == "CAMERA":
        try:
            fr = ob.data.view_frame(scene=scene) if scene is not None else ob.data.view_frame()
            pts += [mw @ v for v in fr]
        except Exception:
            pass
    elif t == "EMPTY":
        s = float(getattr(ob, "empty_display_size", 1.0) or 1.0)
        if ob.empty_display_type in ("ARROWS", "SINGLE_ARROW"):
            axes = [(s, 0, 0), (0, s, 0), (0, 0, s)] if ob.empty_display_type == "ARROWS" else [(0, 0, s)]
        else:
            axes = [(s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0), (0, 0, s), (0, 0, -s)]
        pts += [mw @ Vector(a) for a in axes]
    elif t == "LIGHT":
        d = ob.data
        if d.type == "AREA":
            sx = d.size / 2
            sy = (getattr(d, "size_y", d.size) if d.shape in ("RECTANGLE", "ELLIPSE") else d.size) / 2
            pts += [mw @ Vector((x, y, 0)) for x in (-sx, sx) for y in (-sy, sy)]
    else:
        try:
            bb = [Vector(c) for c in ob.bound_box]
            if any(c.length > 1e-9 for c in bb):
                pts += [mw @ c for c in bb]
        except Exception:
            pass
    return pts


def _project(region, rv3d, pts):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    out = []
    for p in pts:
        q = location_3d_to_region_2d(region, rv3d, p)
        if q is not None:
            out.append((q.x, q.y))
    return out


def _depth(rv3d, p):
    vm = rv3d.view_matrix
    return -(vm @ p).z


def pick(context, rx, ry):
    """(object, rect) under region coords (rx, ry) of a 3D viewport, or (None, None).
    rect = (x0, y0, x1, y1) region box of the object on screen (the card goes beside it)."""
    from bpy_extras import view3d_utils as vu
    region = context.region
    rv3d = getattr(context, "region_data", None) or getattr(context.space_data, "region_3d", None)
    space = context.space_data
    if region is None or rv3d is None or getattr(space, "type", "") != "VIEW_3D":
        return None, None
    scene, vl = context.scene, context.view_layer
    ui = (context.preferences.system.ui_scale or 1.0)
    co = (rx, ry)
    origin = vu.region_2d_to_origin_3d(region, rv3d, co)
    direction = vu.region_2d_to_vector_3d(region, rv3d, co).normalized()
    mesh_hit = None
    try:
        dg = context.evaluated_depsgraph_get()
        o = origin.copy()
        for _ in range(16):
            ok, loc, _n, _i, ob, _m = scene.ray_cast(dg, o, direction)
            if not ok:
                break
            ob = getattr(ob, "original", ob)
            if ob is not None and _visible(ob, space, vl):
                mesh_hit = (ob, _depth(rv3d, loc))
                break
            o = loc + direction * 1e-4
    except Exception:
        mesh_hit = None
    cands = []
    shapes = {}
    for ob in getattr(context, "visible_objects", None) or scene.objects:
        if ob.type == "MESH" or not _visible(ob, space, vl):
            continue
        org = ob.matrix_world.translation
        p2 = _project(region, rv3d, [org])
        dep = _depth(rv3d, org)
        if dep <= 0 and getattr(rv3d, "is_perspective", True):
            continue
        if p2:
            d = math.hypot(p2[0][0] - rx, p2[0][1] - ry)
            if d <= ORIGIN_PX * ui:
                cands.append((ob, "origin", d, dep))
                continue
        h = hull(_project(region, rv3d, shape_points(ob, scene)))
        shapes[ob.name] = h
        if len(h) >= 2 and in_hull(h, rx, ry, EDGE_PX * ui):
            cands.append((ob, "shape", area(h), dep))
    ob = choose(mesh_hit, cands)
    if ob is None:
        return None, None
    h = shapes.get(ob.name) or hull(_project(region, rv3d, shape_points(ob, scene)))
    return ob, screen_rect(h, region.width, region.height, ORIGIN_PX * ui)


def screen_rect(h, rw, rh, r=18):
    if not h:
        return None
    xs = [p[0] for p in h]
    ys = [p[1] for p in h]
    x0, x1, y0, y1 = min(xs) - r * 0.6, max(xs) + r * 0.6, min(ys) - r * 0.6, max(ys) + r * 0.6
    x0, y0 = max(0.0, x0), max(0.0, y0)
    x1, y1 = min(float(rw), x1), min(float(rh), y1)
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


# ------------------------------------------------------------------ card
def _n(v):
    return f"{v:,.0f}" if abs(v) >= 100 else (f"{v:.1f}" if abs(v) >= 1 else f"{v:.2f}")


def object_hint(context, ob, rect=None):
    t = ob.type
    en = TYPE_EN.get(t, t.title().replace("_", " "))
    ko = TYPE_KO.get(t, en)
    a, w = OBJ_TEXT.get(t, (_tk('{0} 물체임').format((ko)), ""))
    if t == "LIGHT":
        lt = LIGHT_TEXT.get(ob.data.type)
        if lt:
            en, ko, a = f"{lt[0]} Light", lt[1], lt[2]
            w = _tk("장면을 밝히거나 분위기를 낼 때 씀")
    h = core.new_hint("object", f"object:{t}:{getattr(getattr(ob, 'data', None), 'type', '') if t == 'LIGHT' else ''}", en)
    h["ko_name"] = ko
    h.update(a=a, w=w, found=True)
    h["pre"] = _tk('Viewport 물체 · {0}').format((ob.name))
    parts = []
    try:
        act = context.view_layer.objects.active
    except Exception:
        act = None
    st = "Active · Selected" if ob == act and ob.select_get() else ("Active" if ob == act else ("Selected" if ob.select_get() else "Not selected"))
    parts.append(["Name", f"{ob.name} ({st})"])
    d = getattr(ob, "data", None)
    try:
        if t == "MESH" and d is not None:
            parts.append(["Mesh", _tk('점 {0:,}개 · 면 {1:,}개').format((len(d.vertices)), (len(d.polygons)))])
        elif t == "LIGHT" and d is not None:
            c = tuple(round(x, 2) for x in d.color)
            unit = "" if d.type == "SUN" else " W"
            parts.append(["Light", _tk('세기 {0}{1} · 색 {2}, {3}, {4}').format((_n(d.energy)), (unit), (c[0]), (c[1]), (c[2]))])
        elif t == "CAMERA" and d is not None:
            if d.type == "ORTHO":
                parts.append(["Lens", _tk('Orthographic · 크기 {0}').format((_n(d.ortho_scale)))])
            elif d.type == "PANO":
                parts.append(["Lens", "Panoramic"])
            else:
                parts.append(["Lens", _tk('초점 거리 {0:.0f} mm').format((d.lens))])
            parts.append(["Active Camera", _tk("이 카메라임 (렌더 시점)") if context.scene.camera == ob else _tk("아님 (Ctrl+Numpad 0으로 바꿈)")])
        elif t == "EMPTY":
            it = ob.bl_rna.properties["empty_display_type"].enum_items.get(ob.empty_display_type)
            # enum item name in English (no official Korean translation on the card)
            parts.append(["Display", it.name if it else ob.empty_display_type])
        elif t == "ARMATURE" and d is not None:
            parts.append(["Bones", _tk('{0}개').format((len(d.bones)))])
    except Exception:
        pass
    if t in ("MESH", "CURVE", "SURFACE", "FONT", "CURVES", "POINTCLOUD", "VOLUME", "GPENCIL", "GREASEPENCIL",
             "LATTICE", "META"):
        mods = [m.name for m in getattr(ob, "modifiers", [])]
        if mods:
            more = _tk(' 외 {0}개').format((len(mods) - 3)) if len(mods) > 3 else ""
            parts.append(["Modifier", _tk('{0}개: {1}{2}').format((len(mods)), (', '.join(mods[:3])), (more))])
        else:
            parts.append(["Modifier", _tk("없음")])
    if t in ("MESH", "CURVE", "SURFACE", "FONT", "META", "CURVES", "POINTCLOUD", "VOLUME"):
        mats = [s.material.name for s in getattr(ob, "material_slots", []) if s.material is not None]
        if mats:
            parts.append(["Material", mats[0] + (_tk(' 외 {0}개').format((len(mats) - 1)) if len(mats) > 1 else "")])
        else:
            parts.append(["Material", _tk("없음 (회색으로 렌더됨)")])
    if ob.parent is not None:
        parts.append(["Parent", ob.parent.name])
    tip = TIPS.get(t)
    if tip:
        parts.append(["Tip", tip])
    h["parts"] = parts
    h["parts_head"] = _tk("이 물체")
    # A card: name + the short facts in the grey line, the mode tip in teal (B shows every row)
    rows = dict((k, v) for k, v in parts)
    short = []
    if "Modifier" in rows:
        short.append("Modifier " + (rows["Modifier"].split(":")[0] if rows["Modifier"] != _tk("없음") else _tk("없음")))
    if "Material" in rows:
        short.append("Material " + rows["Material"].split(" (")[0])
    for k in ("Light", "Lens", "Display", "Bones"):
        if k in rows:
            short.append(rows[k].split(_tk(" · 색"))[0])
    if t == "CAMERA" and context.scene.camera == ob:
        short.append("Active Camera")
    h["pre"] = " · ".join([_tk("Viewport 물체"), ob.name] + short)
    if tip:
        h["tip"] = _tk("팁: ") + tip
    h["parts_max"] = 8
    for k, v in parts:
        h["extra"].append(f"{k}: {v}")
    if rect:
        h["_item_rect"] = rect
    return h


def hint_at(context, rx, ry):
    """Card for the object under region coords, or None (empty space)."""
    ob, rect = pick(context, rx, ry)
    if ob is None:
        return None
    return object_hint(context, ob, rect)
