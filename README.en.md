# Blender Smart Add-ons

Four Blender add-ons made for day-to-day work, with a Korean/English interface.

[한국어 README](README.md)

**Author:** KI ([Instagram](https://www.instagram.com/kibang.cube/) / [Threads](https://www.threads.com/@kibang.cube) `kibang.cube`)
**License:** [MIT](LICENSE)
**Tested on:** Blender 4.2 and 5.2

## Download

Get the install files from [Releases](https://github.com/kibang/blender-smart-addons/releases/latest).

- All at once: `Smart_Addons_KO_EN_bundle.zip` (**unzip it first**, then install the files inside. Do not install the bundle zip itself in Blender.)
- Or separately: `smart_ref.py`, `smart_nudge.py`, `smart_home_view.py`, `smart_hint.zip`

The [`addons/`](addons/) folder in this repository is the source, if you want to inspect it. Installing from the Release files is simpler.

## Add-ons

### Smart Ref 1.2.1

Place 1-view through 6-view reference sheets (single image, row, or 2-row grid) as Front/Right/Back/Left/Top/Bottom image empties, aligned at the floor and centered, one empty per view.

Location: 3D Viewport > Sidebar (N) > Smart Ref; Add > Image > Smart Ref

![Smart Ref Korean panel](docs/b52_ko_ref_panel.png)

### Smart Nudge 1.1.6

Move the selection with the arrow keys in the 3D Viewport, along the nearest world axis of the current view. Shift = large step, Ctrl = fine. PageUp/PageDown move straight toward/away from the current view along the true view depth (not snapped to a world axis; not a scene camera). When nothing is selected (or the mouse is in another editor), arrows still step frames. Does not use Alt (so it will not clash with Smart Home View).

Location: 3D Viewport > Sidebar (N) > Smart Nudge; Arrow keys in the 3D View

![Smart Nudge English panel](docs/b52_en_nudge_panel.png)

### Smart Home View 2.2.6

One key: nothing selected → Blender startup view; selection → startup angle framed on the selection (all selected objects together). Outliner: move the active object one row up/down (or to top/bottom) in the displayed collection order (Blender 4.2+; turns off alphabetical sort so the order is visible; stops at the ends, no wrap).

Location: 3D Viewport > View menu / Alt + `` ` `` (grave); Outliner object menu / Alt+Up/Down, Ctrl+Alt+Up/Down

### Smart Hint 1.4.0

Button explanation cards + one-line next-step tips (Korean / English)

Location: Right-click menu / Alt+X / Alt+click / status bar tip

![Smart Hint Korean explanation card](docs/b52_ko_hint_card.png)

![Smart Hint English explanation card](docs/b52_en_hint_card.png)

## Language

The UI switches Korean/English automatically with Blender's interface language. You can also override this in each add-on's preferences with **Auto / English / 한국어**. The change applies immediately, without restarting Blender.

![Language setting in Smart Hint preferences](docs/b52_en_hint_prefs.png)

The English translation has not been reviewed by a native speaker yet, so some wording may be awkward.

## Install

1. Download the files from [Releases](https://github.com/kibang/blender-smart-addons/releases/latest).
2. **Do not install `Smart_Addons_KO_EN_bundle.zip` itself.** Unzip it first, then use the files inside.
3. If an older version is already installed, remove it first from the Add-ons list.
4. In Blender, open **Edit > Preferences > Add-ons > Install from Disk**.
5. Install the files one at a time:
   - Install `smart_ref.py`, `smart_nudge.py`, and `smart_home_view.py` as **.py files**, directly.
   - Install `smart_hint.zip` **as a zip, without unzipping it**.
6. Enable each add-on.

## Updates

These add-ons will be checked and updated regularly.

## Feedback

- **Ideas and casual comments:** leave a comment or DM on [Threads](https://www.threads.com/@kibang.cube) (`kibang.cube`).
- **Bugs:** open a [GitHub Issue](https://github.com/kibang/blender-smart-addons/issues) and include your **Blender version**.
