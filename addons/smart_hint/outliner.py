"""Outliner rows for the card shortcut (v1.2.2).

Blender gives Python no tree element for the row under the mouse, so the row is found with
the outliner's own box select on a 1-pixel box at the mouse (selection sync switched off for
that moment, no undo step, selection put back right away):
  * the outliner's 'selected_ids' list gains (or loses) exactly one ID -> that ID is the row;
  * anything else (empty space, a row without an ID such as a modifier, a mouse right on the
    line between two rows) -> None, and the caller keeps the plain Outliner card.
The icon column under the mouse (eye, arrow, checkbox, ...) comes from the same formula
Blender's outliner_draw.cc uses (columns from the right edge, UI_UNIT_X wide); a mouse right
on the edge between two columns counts as unknown, never as a guess."""
import math

import bpy
from .i18n import t as _tk  # noqa: E402  (v1.4.0: Korean / English)
from collections import Counter

from . import core

OL_Y_OFFSET = 2           # outliner_intern.hh
EDGE = 2.0                # px kept away from a row / column edge


def widget_unit(prefs=None):
    """U.widget_unit = round(18 * scale_factor) + 2 * pixelsize (UI_UNIT_X == UI_UNIT_Y)."""
    p = prefs or bpy.context.preferences
    s = p.system
    scale = s.ui_scale if s.ui_scale > 0 else getattr(getattr(p, "view", None), "ui_scale", 1.0)  # 0 without a window
    return int(math.floor(18.0 * scale + 0.5)) + int(2 * max(s.pixel_size, 1.0))   # C roundf


def scroll_width(wu, prefs=None):
    """V2D_SCROLL_WIDTH = 0.45 * widget_unit + 2 * pixelsize."""
    s = (prefs or bpy.context.preferences).system
    return 0.45 * wu + 2.0 * s.pixel_size


def column_offsets(flags, mode, wu, sw):
    """{column: offset from the view's right edge} in Blender's drawing order (right to left).
    flags: set of shown columns ('enable','select','hide','viewport','render','holdout',
    'indirect_only','users')."""
    off, n = {}, 0
    if mode in ("VIEW_LAYER", "SCENES") and "users" in flags:
        n += 1
        off["users"] = n * wu + sw
    order = (["indirect_only", "holdout"] if mode == "VIEW_LAYER" else []) + \
        ["render", "viewport", "hide", "select"] + (["enable"] if mode == "VIEW_LAYER" else [])
    for c in order:
        if c in flags:
            n += 1
            off[c] = n * wu + sw
    return off


def column_at(vx, cur_xmax, offsets, wu, edge=EDGE):
    """'name' when vx is clearly inside that column, '?' when it is on an edge between
    columns, None when it is left of every column (the name part of the row)."""
    if not offsets:
        return None
    left = None
    for name, off in offsets.items():
        x0 = (int(cur_xmax) - off) if name == "enable" else int(cur_xmax - off)
        left = x0 if left is None else min(left, x0)
        if x0 + edge <= vx <= x0 + wu - edge:
            return name
        if x0 - edge < vx < x0 + wu + edge:
            return "?"
    if vx < left - edge:
        return None
    return "?"


def row_inside(vy, wu, edge=EDGE):
    """True when vy (view y) is inside a row and not near the line between two rows.
    Rows: ys = -(k + 1) * UI_UNIT_Y - OL_Y_OFFSET, each UI_UNIT_Y high (outliner_draw.cc)."""
    t = -vy - OL_Y_OFFSET
    if t < 0:
        return False
    d = t % wu
    return edge <= d <= wu - edge


def space_flags(space):
    m = {"enable": "show_restrict_column_enable", "select": "show_restrict_column_select",
         "hide": "show_restrict_column_hide", "viewport": "show_restrict_column_viewport",
         "render": "show_restrict_column_render", "holdout": "show_restrict_column_holdout",
         "indirect_only": "show_restrict_column_indirect_only", "users": "show_users_column"}
    return {k for k, a in m.items() if getattr(space, a, False)}


# ------------------------------------------------------------------ finding the row
def _sel_ids(context):
    try:
        return list(context.selected_ids)
    except Exception:
        return None


def _can_box():
    return bpy.ops.outliner.select_box.poll()


def _box(mode, mx, my):
    return bpy.ops.outliner.select_box("EXEC_DEFAULT", False, xmin=mx, xmax=mx, ymin=my, ymax=my,
                                       mode=mode, wait_for_input=False)


def _delta(a, b):
    ca = Counter(i.as_pointer() for i in a)
    cb = Counter(i.as_pointer() for i in b)
    d = ca - cb
    if sum(d.values()) != 1:
        return None, sum(d.values())
    p = next(iter(d))
    for i in a:
        if i.as_pointer() == p:
            return i, 1
    return None, 0


def row_id(context, mx, my):
    """ID shown on the outliner row under region pixel (mx, my), or None when not certain."""
    space = context.space_data
    region = context.region
    if getattr(space, "type", "") != "OUTLINER" or getattr(region, "type", "") != "WINDOW":
        return None
    wu = widget_unit(context.preferences)
    vx, vy = region.view2d.region_to_view(mx, my)
    if wu < 10 or not row_inside(vy, wu):
        return None
    if not _can_box():
        return None
    before = _sel_ids(context)
    if before is None:
        return None
    sync = space.use_sync_select
    found = None
    try:
        space.use_sync_select = False          # the box must not touch the scene selection
        _box("ADD", mx, my)
        after = _sel_ids(context) or []
        got, n = _delta(after, before)
        if n:                                   # one (or more) unselected rows got selected
            _box("SUB", mx, my)                # put them back to unselected
            found = got
        else:                                   # already selected row, no-ID row, or no row
            _box("SUB", mx, my)
            after2 = _sel_ids(context) or []
            got, n = _delta(before, after2)
            if n:
                _box("ADD", mx, my)            # it was selected before: select it again
            found = got
    finally:
        space.use_sync_select = sync
    return found


def hover_column(context, mx, my):
    """Icon column under the mouse: name, '?' (unsure) or None (name part / no columns)."""
    space = context.space_data
    if space.display_mode not in ("VIEW_LAYER", "SCENES"):
        return None
    wu = widget_unit(context.preferences)
    sw = scroll_width(wu, context.preferences)
    region = context.region
    vx, _vy = region.view2d.region_to_view(mx, 0)
    cur_xmax = region.view2d.region_to_view(region.width, 0)[0]
    offs = column_offsets(space_flags(space), space.display_mode, wu, sw)
    col = column_at(vx, cur_xmax, offs, wu)
    if col and col != "?" and space.display_mode == "SCENES" and col == "hide":
        return "?"                              # Scenes view draws its eye differently
    return col


# ------------------------------------------------------------------ texts
TYPE_W = {
    "MESH": _tk("예: 모양이 있는 Mesh 물체를 고르거나 숨길 때"),
    "CAMERA": _tk("예: 렌더할 시점을 고르거나, 카메라 여러 대 중 하나를 고를 때"),
    "LIGHT": _tk("예: 조명 하나만 골라 세기나 색을 바꿀 때"),
    "EMPTY": _tk("예: 여러 물체를 한꺼번에 움직일 부모 기준점으로 쓸 때"),
    "ARMATURE": _tk("예: 캐릭터 뼈대를 골라 Pose Mode로 들어갈 때"),
    "CURVE": _tk("예: 파이프나 경로 선을 골라 모양을 다듬을 때"),
    "FONT": _tk("예: 3D 글자를 골라 내용을 고칠 때"),
    "GREASEPENCIL": _tk("예: 2D 선 그림 물체를 골라 Draw Mode로 들어갈 때"),
    "LIGHT_PROBE": _tk("예: EEVEE 반사·간접광 측정기를 골라 범위를 바꿀 때"),
}
DATA_KO = {
    # ID type: (Korean name, what it is, when)
    "Mesh": (_tk("메시 데이터"), _tk("물체 안에 든 모양 정보 (점·선·면)"), _tk("예: 같은 모양을 여러 물체가 같이 쓰는지 볼 때")),
    "Camera": (_tk("카메라 데이터"), _tk("카메라 렌즈·화각 같은 설정 묶음"), _tk("예: 렌즈 길이(초점 거리)를 바꾸러 갈 때")),
    "Light": (_tk("라이트 데이터"), _tk("빛 종류·세기·색 같은 설정 묶음"), _tk("예: 조명 세기나 색을 바꾸러 갈 때")),
    "Material": (_tk("재질"), _tk("표면 색·광택·투명도 설정 묶음"), _tk("예: 이 물체에 어떤 재질이 붙어 있는지 볼 때")),
    "Armature": (_tk("아마추어 데이터"), _tk("뼈대 안의 뼈 목록과 설정"), _tk("예: 뼈 이름을 찾거나 고를 때")),
    "Curve": (_tk("커브 데이터"), _tk("커브 물체 안에 든 선 모양 정보"), _tk("예: 커브 굵기·해상도를 바꾸러 갈 때")),
    "Collection": (_tk("컬렉션"), _tk("물체를 묶어 두는 폴더"), _tk("예: 소품·조명·배경을 폴더처럼 나눠 정리할 때")),
    "World": (_tk("월드"), _tk("배경 하늘색·환경광 설정"), _tk("예: 배경색이나 HDRI를 바꾸러 갈 때")),
    "Image": (_tk("이미지"), _tk("불러온 그림 파일"), _tk("예: 텍스처 이미지가 제대로 들어왔는지 볼 때")),
    "Scene": (_tk("장면"), _tk("물체·설정 전체를 담은 장면"), _tk("예: 장면을 여러 개 만들어 바꿔 볼 때")),
    "Action": (_tk("액션"), _tk("키프레임 애니메이션 한 묶음"), _tk("예: 어떤 움직임이 붙어 있는지 볼 때")),
    "GreasePencil": (_tk("그리스 펜슬 데이터"), _tk("2D 선 그림 데이터"), _tk("예: 레이어·획 설정을 보러 갈 때")),
    "Lattice": (_tk("래티스 데이터"), _tk("철망 상자의 점 정보"), _tk("예: 래티스 칸 수를 바꾸러 갈 때")),
    "MetaBall": (_tk("메타볼 데이터"), _tk("녹아 붙는 방울 모양 정보"), _tk("예: 방울 해상도를 바꾸러 갈 때")),
    "Speaker": (_tk("스피커 데이터"), _tk("소리 파일·음량 설정"), _tk("예: 소리 파일을 바꾸러 갈 때")),
    "LightProbe": (_tk("라이트 프로브 데이터"), _tk("반사·간접광 측정 설정"), _tk("예: 측정 범위를 바꾸러 갈 때")),
    "Volume": (_tk("볼륨 데이터"), _tk("연기·구름 부피 정보"), _tk("예: 볼륨 파일을 바꾸러 갈 때")),
    "PointCloud": (_tk("포인트 클라우드 데이터"), _tk("점 모음 정보"), _tk("예: 점 개수를 확인할 때")),
    "Curves": (_tk("헤어 커브 데이터"), _tk("머리카락·털 가닥 정보"), _tk("예: 털 가닥 설정을 보러 갈 때")),
    "NodeTree": (_tk("노드 그룹"), _tk("노드를 묶어 둔 그룹"), _tk("예: 재사용할 노드 묶음을 찾을 때")),
    "Text": (_tk("텍스트"), _tk("텍스트 에디터의 글·스크립트"), _tk("예: 스크립트 파일을 찾을 때")),
    "VectorFont": (_tk("글꼴"), _tk("3D 글자에 쓰는 폰트"), _tk("예: 글자 물체 폰트를 확인할 때")),
    "Library": (_tk("링크한 파일"), _tk("다른 .blend에서 가져온 파일"), _tk("예: 어디서 링크해 왔는지 볼 때")),
}

_MOUSE = {("LEFTMOUSE", "CLICK"): _tk("클릭"), ("LEFTMOUSE", "PRESS"): _tk("클릭"),
          ("LEFTMOUSE", "DOUBLE_CLICK"): _tk("더블클릭"), ("LEFTMOUSE", "CLICK_DRAG"): _tk("끌기"),
          ("RIGHTMOUSE", "PRESS"): _tk("오른쪽 클릭"), ("RIGHTMOUSE", "CLICK"): _tk("오른쪽 클릭")}


def kmi_text(kmi):
    """Key text for a keymap item, mouse buttons too (keyboard via facts.key_text)."""
    from . import facts
    if kmi.map_type == "MOUSE":
        k = _MOUSE.get((kmi.type, kmi.value))
        if not k:
            return ""
        mods = [name for attr, name in facts._MOD if getattr(kmi, attr, False) in (True, 1)]
        return "+".join(mods + [k])
    if kmi.map_type != "KEYBOARD" or kmi.value not in ("PRESS", "CLICK"):
        return ""
    if kmi.key_modifier not in ("NONE", ""):
        return ""
    return facts.key_text(kmi)


def keymap_items(context=None):
    """[(idname, key text, {props})] of the user's Outliner keymap (KI's own changes count)."""
    out = []
    try:
        km = (context or bpy.context).window_manager.keyconfigs.user.keymaps.get("Outliner")
    except Exception:
        km = None
    if km is None:
        return out
    from . import facts
    for kmi in km.keymap_items:
        try:
            if not kmi.active:
                continue
            t = kmi_text(kmi)
            if t:
                out.append((kmi.idname, t, facts._kmi_props(kmi)))
        except Exception:
            continue
    return out


# (idname, props that must match, text). One row per line; the keys are read from the keymap.
ACTIONS_OBJECT = [
    ("outliner.item_rename", {"use_active": None}, _tk("이름 바꾸기")),
    ("outliner.item_rename", {"use_active": True}, _tk("고른 줄 이름 바꾸기")),
    ("outliner.item_activate", {"extend": True, "extend_range": None, "recurse": None}, _tk("여러 개 같이 고르기")),
    ("outliner.item_drag_drop", {}, _tk("다른 물체 위에 놓으면 부모로 묶음 · 컬렉션 위에 놓으면 옮김"), 1),
    ("outliner.hide", {"unselected": None}, _tk("고른 것 숨기기")),
    ("outliner.unhide_all", {}, _tk("숨긴 것 모두 다시 보이기")),
    ("wm.call_menu", {"name": "OBJECT_MT_move_to_collection"}, _tk("다른 컬렉션으로 옮기기")),
]
ACTIONS_COLLECTION = [
    ("outliner.item_rename", {"use_active": None}, _tk("이름 바꾸기")),
    ("outliner.item_rename", {"use_active": True}, _tk("고른 줄 이름 바꾸기")),
    ("outliner.item_drag_drop", {}, _tk("물체 줄을 이 컬렉션 위에 끌어 놓으면 옮겨짐"), 1),
    ("outliner.collection_new", {"nested": None}, _tk("새 컬렉션 만들기")),
    ("outliner.collection_exclude_set", {}, _tk("고른 컬렉션을 뷰 레이어에서 빼기")),
    ("outliner.collection_exclude_clear", {}, _tk("뺀 컬렉션 다시 넣기")),
    ("outliner.hide", {"unselected": None}, _tk("고른 것 숨기기")),
]
ACTIONS_DATA = [
    ("outliner.item_rename", {"use_active": None}, _tk("이름 바꾸기")),
    ("outliner.item_activate", {"extend": None, "extend_range": None, "recurse": None}, _tk("고르기 (속성 창이 이 데이터 탭으로 바뀔 수 있음)"), 1),
    ("outliner.operation", {}, _tk("이 줄 메뉴 열기")),
]
_COMMON_TAIL = [("outliner.operation", {}, _tk("이 줄 메뉴 열기"))]


def action_rows(actions, items):
    """[[keys, text]]: every keymap key that runs the action with matching props.
    props value None = must be off/absent; other values must be equal."""
    rows = []
    for act in actions:
        idname, need, text = act[:3]
        most = act[3] if len(act) > 3 else 2
        keys = []
        for iid, t, kp in items:
            if iid != idname:
                continue
            ok = True
            for k, v in need.items():
                if v is None:
                    if kp.get(k):
                        ok = False
                elif kp.get(k) != v:
                    ok = False
            if ok and t not in keys:
                keys.append(t)
        if keys:
            keys.sort(key=lambda s: ((_tk("클릭") not in s and _tk("끌기") not in s), s.count("+")))
            rows.append([" · ".join(keys[:most]), text])
    return rows


def _layer_collection(view_layer, coll):
    stack = [view_layer.layer_collection]
    while stack:
        lc = stack.pop()
        if lc.collection == coll:
            return lc
        stack.extend(lc.children)
    return None


def _obj_type_line(obj):
    s = (core._entry("props", f"Object.type:{obj.type}") or {}).get("a", "")
    if ": " in s:
        name, _, what = s.partition(": ")
        return name, what
    return obj.type.title(), s


def id_kind(idb):
    return "Object" if isinstance(idb, bpy.types.Object) else \
        "Collection" if isinstance(idb, bpy.types.Collection) else \
        "NodeTree" if isinstance(idb, bpy.types.NodeTree) else idb.bl_rna.identifier


def row_hint(idb, context=None, items=None):
    """Card for an outliner row that shows this ID."""
    items = keymap_items(context) if items is None else items
    kind = id_kind(idb)
    if kind == "Object":
        tname, what = _obj_type_line(idb)
        h = core.new_hint("outliner", f"outliner:row:Object:{idb.name}", idb.name)
        h["ko_name"] = _tk('{0} 물체').format((tname))
        h.update(a=what or _tk("장면 속 물체"), w=TYPE_W.get(idb.type, _tk("예: 이 물체를 골라 옮기거나 숨길 때")), found=True)
        parts = action_rows(ACTIONS_OBJECT, items)
    elif kind == "Collection":
        h = core.new_hint("outliner", f"outliner:row:Collection:{idb.name}", idb.name)
        k, what, w = DATA_KO["Collection"]
        h["ko_name"] = k
        h.update(a=_tk('{0} (안에 물체 {1}개, 컬렉션 {2}개)').format((what), (len(idb.objects)), (len(idb.children))), w=w, found=True)
        parts = action_rows(ACTIONS_COLLECTION, items)
    else:
        k, what, w = DATA_KO.get(kind, (kind, "", ""))
        h = core.new_hint("outliner", f"outliner:row:{kind}:{idb.name}", idb.name)
        h["ko_name"] = k
        h.update(a=what or _tk('{0} 데이터').format((k)), w=w, found=bool(what))
        parts = action_rows(ACTIONS_DATA, items)
        if getattr(idb, "users", 0) > 1:
            h["n"] = _tk('이 데이터를 {0}곳에서 같이 씀 (하나를 고치면 같이 바뀜)').format((idb.users))
    if kind in ("Object", "Collection"):
        parts += [r for r in action_rows(_COMMON_TAIL, items) if r not in parts]
        h["n"] = _tk("오른쪽 아이콘(눈·카메라 등)에 대고 같은 단축키를 누르면 그 아이콘 설명이 나옴")
    h["pre"] = _tk("Outliner에서 마우스 아래 줄")
    h["parts"] = parts[:8]
    h["parts_head"] = _tk("이 줄에서 할 수 있는 것")
    h["parts_max"] = 8
    for label, a in h["parts"]:
        h["extra"].append(f"{label}: {a}")
    return h


TOGGLE = {
    # column: (title, Korean name, object text, collection text, when, note)
    "enable": (_tk("체크 칸"), _tk("뷰 레이어에 넣기"), None,
               _tk("끄면 이 컬렉션을 지금 뷰 레이어에서 통째로 뺌 (화면·렌더·계산 모두)"),
               _tk("예: 안 쓰는 소품 컬렉션을 잠깐 통째로 빼서 가볍게 할 때"),
               _tk("눈 아이콘보다 강함. 빼 두면 계산도 안 함")),
    "hide": (_tk("눈 아이콘"), _tk("화면에서 잠깐 숨기기"), _tk("이 물체를 화면에서 잠깐 숨기기"),
             _tk("이 컬렉션 물체들을 화면에서 잠깐 숨기기"),
             _tk("예: 앞을 가리는 벽을 잠깐 숨기고 안쪽을 만질 때"),
             _tk("렌더에는 그대로 나옴. 렌더에서 빼려면 카메라 아이콘")),
    "select": (_tk("화살표 아이콘"), _tk("고를 수 있게"), None, None, "", ""),
    "viewport": (_tk("모니터 아이콘"), _tk("뷰포트에서 끄기"), None, None, "", ""),
    "render": (_tk("카메라 아이콘"), _tk("렌더에 넣기"), None, None, "", ""),
    "holdout": (_tk("홀드아웃 아이콘"), _tk("자리 뚫기"), None,
                _tk("켜면 이 컬렉션 물체 자리를 투명하게 뚫어서 렌더"),
                _tk("예: 실사 영상 위에 합성할 때 앞을 가리는 자리만 비울 때"), _tk("Cycles·EEVEE 렌더용")),
    "indirect_only": (_tk("간접광만 아이콘"), _tk("반사·그림자로만"), None,
                      _tk("켜면 직접은 안 보이고 다른 물체에 비치는 빛·그림자로만 나옴"),
                      _tk("예: 화면 밖 물체의 반사와 그림자만 남길 때"), _tk("Cycles 전용")),
    "users": (_tk("사용자 수"), _tk("쓰는 곳 수"), _tk("이 데이터를 쓰는 곳의 개수"), _tk("이 데이터를 쓰는 곳의 개수"),
              _tk("예: 지워도 되는 데이터인지 볼 때"), _tk("0이면 저장할 때 사라질 수 있음")),
}
_DICT_PROP = {"select": "hide_select", "viewport": "hide_viewport", "render": "hide_render"}


def toggle_hint(col, idb, context):
    """Card for the icon column 'col' on the row of ID idb; None when that row has no such button."""
    kind = id_kind(idb)
    if col != "users" and kind not in ("Object", "Collection"):
        return None
    if col == "enable" and kind != "Collection":
        return None
    if kind == "Object" and col in ("holdout", "indirect_only"):
        return None
    t = TOGGLE[col]
    vl = context.view_layer
    lc = _layer_collection(vl, idb) if kind == "Collection" else None
    if kind == "Collection" and lc is None and col in ("enable", "hide", "holdout", "indirect_only"):
        return None
    a, w, n = (t[2] if kind == "Object" else t[3]) or "", t[4], t[5]
    if col in _DICT_PROP:
        e = core._entry("props", f"{'Object' if kind == 'Object' else 'Collection'}.{_DICT_PROP[col]}") or {}
        a, w, n = e.get("a", ""), e.get("w", ""), e.get("n", "")
    if col == "users":
        now = _tk('{0}곳').format((idb.users))
    elif col == "enable":
        now = _tk("넣음") if not lc.exclude else _tk("뺌")
    elif col == "hide":
        hidden = idb.hide_get(view_layer=vl) if kind == "Object" else lc.hide_viewport
        now = _tk("숨김") if hidden else _tk("보임")
    elif col == "select":
        now = _tk("잠김") if idb.hide_select else _tk("고를 수 있음")
    elif col == "viewport":
        now = _tk("꺼짐") if idb.hide_viewport else _tk("켜짐")
    elif col == "render":
        now = _tk("렌더에서 빠짐") if idb.hide_render else _tk("렌더에 나옴")
    else:
        now = _tk("켜짐") if getattr(lc, col) else _tk("꺼짐")
    if not a:
        return None
    if col == "hide" and kind == "Object":
        try:
            from . import facts
            k = facts.shortcuts("object.hide_view_set", limit=1)
        except Exception:
            k = []
        if k:
            a += _tk(' (3D 뷰의 {0}와 같은 기능)').format((k[0][0]))
    h = core.new_hint("outliner_btn", f"outliner:{col}:{kind}", t[0])
    h["ko_name"] = t[1]
    h.update(a=a, w=w, n=n, found=True, now=now)
    h["pre"] = _tk("Outliner '{0}' 줄의 {1}").format((idb.name), (t[0]))
    if col != "users":
        # Blender's own click rules for these icons (outliner_draw.cc, not in the keymap)
        parts = [[_tk("클릭"), _tk("누를 때마다 켜짐과 꺼짐이 바뀜")]]
        if kind == "Collection":
            parts.append([_tk("Ctrl+클릭"), _tk("이 컬렉션만 켜 두고 다른 컬렉션은 끔 (따로 보기)")])
            parts.append([_tk("Shift+클릭"), _tk("안에 든 컬렉션·물체까지 같이 바뀜")])
        else:
            parts.append([_tk("Shift+클릭"), _tk("자식 물체까지 같이 바뀜")])
        h["parts"] = parts
        h["parts_head"] = _tk("누르는 법")
    return h


def hint(context, event):
    """Card for the outliner row (or its icon) under the mouse; None when not certain."""
    if event is None:
        return None
    mx, my = event.mouse_region_x, event.mouse_region_y
    col = hover_column(context, mx, my)
    if col == "?":
        return None
    idb = row_id(context, mx, my)
    if idb is None:
        return None
    if col:
        th = toggle_hint(col, idb, context)
        if th is not None:
            return th
    return row_hint(idb, context)


_PROP_COL = {"hide_render": "render", "hide_select": "select", "hide_viewport": "viewport"}


def prop_hint(context, prop):
    """Outliner icon that Blender reports itself (context.property), e.g. the camera icon:
    same card style as the other icons. None for anything else."""
    try:
        ptr, path = prop[0], prop[1]
    except Exception:
        return None
    col = _PROP_COL.get(path)
    if col is None or not isinstance(ptr, (bpy.types.Object, bpy.types.Collection)):
        return None
    return toggle_hint(col, ptr, context)
