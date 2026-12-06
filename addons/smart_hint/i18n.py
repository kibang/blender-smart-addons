# -*- coding: utf-8 -*-
"""Smart Hint language switch (v1.4.0).

The source text of Smart Hint is Korean. In English mode every Korean UI string goes through
t() and comes back from data/ui_en.json; the hint dictionary itself is data/hints_en.json.
Auto (default) = Korean when Blender's interface language is Korean ("Translate Interface" on),
English otherwise. Preferences > Smart Hint > Language can force English / 한국어.
"""
import json
import os
import time

import bpy

UI_EN_PATH = os.path.join(os.path.dirname(__file__), "data", "ui_en.json")

# Tests / scripts: "en" or "ko" forces a language.
LANG_FORCE = globals().get("LANG_FORCE")      # survives the submodule reload in register()

_EN = None
_cache = {"t": -1.0, "lang": "ko"}


def blender_lang():
    try:
        view = bpy.context.preferences.view
        if not getattr(view, "use_translate_interface", True):
            return "en"
        loc = bpy.app.translations.locale or ""
    except Exception:
        return "en"
    return "ko" if loc.lower().startswith("ko") else "en"


def pref():
    try:
        return bpy.context.preferences.addons[__package__].preferences.ui_language or "AUTO"
    except Exception:
        return "AUTO"


def _compute():
    p = pref()
    if p == "EN":
        return "en"
    if p == "KO":
        return "ko"
    return blender_lang()


def lang(fresh=False):
    """'ko' or 'en'."""
    if LANG_FORCE in ("en", "ko"):
        return LANG_FORCE
    now = time.monotonic()
    if fresh or now - _cache["t"] > 0.25:
        _cache["lang"] = _compute()
        _cache["t"] = now
    return _cache["lang"]


def en_map():
    global _EN
    if _EN is None:
        try:
            with open(UI_EN_PATH, encoding="utf-8") as f:
                _EN = json.load(f)
        except Exception as e:
            print("Smart Hint: ui_en.json not loaded:", e)
            _EN = {}
    return _EN


def tr(s, lang_):
    if lang_ == "en" and isinstance(s, str):
        return en_map().get(s, s)
    return s


def iface(s):
    """Blender's own translation of a UI name, but never into Korean while Smart Hint is English."""
    if not s or lang() == "en":
        return s
    try:
        return bpy.app.translations.pgettext_iface(s)
    except Exception:
        return s


def tip(s):
    if not s or lang() == "en":
        return s
    try:
        return bpy.app.translations.pgettext_tip(s)
    except Exception:
        return s


def t(s):
    """Korean source string -> current language."""
    if isinstance(s, str) and lang() == "en":
        return en_map().get(s, s)
    return s
