"""Clean-up rules for Blender's official Korean translation (pure Python, no bpy).

Blender's ko catalog mixes formal endings (~합니다/~습니다) with the short noun style
(~함/~음) and has some broken endings ("사용되지 없음"). Smart Hint shows every
official string in one short noun style, the same tone as the hand-written lines."""
import re

_BASE, _JUNG, _JONG = 0xAC00, 28, 28
_J_B, _J_M = 17, 16          # final ㅂ, final ㅁ


def _syll_final(ch):
    o = ord(ch) - _BASE
    return o % 28 if 0 <= o < 11172 else -1


def _set_final(ch, j):
    o = ord(ch) - _BASE
    return chr(_BASE + (o // 28) * 28 + j)


def _add_m(ch):
    """'하' -> '함', '되' -> '됨' (only when the syllable has no final consonant)."""
    return _set_final(ch, _J_M) if _syll_final(ch) == 0 else ch + "음"


_FIX = [
    (re.compile(r"(?<!가)지 (없음|없습니다|없다)"), "지 않음"),        # 사용되지 없음 -> 사용되지 않음
    (re.compile(r"을를|를을"), "를"),
    (re.compile(r"\s+([,.)])"), r"\1"),
    (re.compile(r"\(\s+"), "("),
    (re.compile(r"\s{2,}"), " "),
    (re.compile(r"일부의 축"), "어떤 축"),
    (re.compile(r"키잉는"), "키잉"),
]


def _ending(m):
    w = m.group(1)
    last = w[-1]
    if _syll_final(last) == _J_B:                 # 합니다 -> 함, 됩니다 -> 됨, 입니다 -> 임
        return w[:-1] + _set_final(last, _J_M)
    return w + "음"                               # 있습니다 -> 있음


_RE_ENDING = re.compile(r"([가-힣]+?)(?:습)?니다(?=[\s.,()!?:;]|$)")
_RE_SEUP = re.compile(r"([가-힣]+)습니다(?=[\s.,()!?:;]|$)")
_RE_BNIDA = re.compile(r"([가-힣]*[가-힣])니다(?=[\s.,()!?:;]|$)")


def clean(s):
    if not s:
        return s
    t = " ".join(str(s).split())
    t = t.replace("니니다", "니다").replace("있니다", "있습니다")          # typos in the 4.2 catalog
    t = re.sub(r"([가-힣])니다(?=[\s.,()!?:;]|$)",                      # 굽힘니다 -> 굽힘
               lambda m: m.group(1) if _syll_final(m.group(1)) == _J_M else m.group(0), t)
    t = _RE_SEUP.sub(lambda m: m.group(1) + "음", t)
    t = _RE_BNIDA.sub(lambda m: (m.group(1)[:-1] + _set_final(m.group(1)[-1], _J_M))
                      if _syll_final(m.group(1)[-1]) == _J_B else m.group(0), t)
    t = re.sub(r"(하|되)십시오(?=[\s.,)]|$)", lambda m: _add_m(m.group(1)), t)
    t = re.sub(r"([가-힣])세요(?=[\s.,)]|$)", lambda m: _add_m(m.group(1)) if _syll_final(m.group(1)) == 0 else m.group(0), t)
    for rx, rep in _FIX:
        t = rx.sub(rep, t)
    t = t.strip()
    while t.endswith((".", "。")) and not t.endswith(".."):
        t = t[:-1].rstrip()
    return t


BROKEN = [r"지 없음", r"니다(\s|$|[.,)])", r"습니다", r"을를", r"키잉는", r"일부의 축", r"\s{2,}", r"(?<!\.)\.$"]
_BROKEN_RX = [re.compile(p) for p in BROKEN]


def is_broken(s):
    return any(rx.search(s or "") for rx in _BROKEN_RX)
