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

## Features

### Smart Ref 1.2.1

Puts 1- to 6-view reference sheets (a single image, one row, or a 2-row grid) in as Front/Right/Back/Left/Top/Bottom image empties, one empty per view, aligned to the floor and centered.

**Where:** 3D Viewport sidebar (N) > Smart Ref, and Add > Image > Smart Ref. You can create from an image file, or from a selected Image Empty (or the active image datablock).

**Key options (N panel):**

- **View Order** — How the views are arranged in the sheet (1-view through 6-view, or a 2-row grid), left to right
- **Background Threshold** — How different a pixel must be from the border color to count as the character (0 = pick up faint edges, 1 = only strong contrast)
- **Target Height** — Height of the tallest detected character, in metres. All views share this scale
- **Depth Offset** — How far behind the model each reference sits, along that view's axis

![Smart Ref Korean panel](docs/b52_ko_ref_panel.png)

### Smart Nudge 1.1.6

The arrow keys move the selection along the world axis closest to the current view. Shift is a big step, Ctrl is a fine step. PageUp/PageDown move toward or away from the view along the true view depth (not snapped to a world axis; not a scene camera). With nothing selected, or with the mouse in another editor, the arrows still step frames. It doesn't use Alt, so it won't clash with Smart Home View.

**Where:** 3D Viewport sidebar (N) > Smart Nudge. Step distances are set in the N panel (and in the add-on preferences).

- **Step** — Distance for a plain arrow key (default 0.1 m)
- **Shift (Large)** — Distance for Shift + arrow (default 1.0 m)
- **Ctrl (Fine)** — Distance for Ctrl + arrow (default 0.01 m)
- **Enable** — Off: arrows revert to Blender defaults (frame / keyframe stepping)

![Smart Nudge English panel](docs/b52_en_nudge_panel.png)

### Smart Home View 2.2.6

**Alt+`` ` ``** (grave). With nothing selected it goes back to Blender's startup view. With a selection it uses the startup angle and frames all selected objects together.

In the Outliner, **Alt+Up/Down** moves the active object one row in the displayed collection order, and **Ctrl+Alt+Up/Down** moves it to the top or bottom. This needs Blender 4.2+. It turns off alphabetical sort so the order is visible, and it stops at the ends (no wrap).

**Where:** 3D Viewport > View menu / Alt+`` ` ``. Outliner object menu / Alt+Up/Down, Ctrl+Alt+Up/Down

### Smart Hint 1.4.0

An explanation card for the button (or field, node, or label) under the mouse, plus a one-line next-step tip in the bottom-left status bar.

**How to open the card:**

- Right-click menu (a one-line explanation can appear there; **Details** opens the detailed card right away)
- **Alt+X** (the default shortcut; in preferences you can switch to Alt+`` ` ``, Ctrl+Alt+`` ` ``, or Alt+F1)
- **Alt+click** — opens the card on labels, node headers, and socket names. Value fields, checkboxes, colors, buttons, and empty 3D/node space keep Blender's own behavior

**What's on the card:**

- Simple A mode: two pictures (before/after) + a short key line + when to use it + the current value
- Detailed B mode: ① what the field does ② pictures ③ when to use it ④ range, shortcuts, and how to leave it
- Default: Alt+X opens A; press the same shortcut again to switch to B
- Drag to move the card, click or Esc to close, Ctrl+wheel or +/- to resize

The bottom-left status bar shows a one-line next-step tip. You can turn it off, or choose how it disappears, in the add-on preferences.

![Smart Hint Korean explanation card](docs/b52_ko_hint_card.png)

![Smart Hint English explanation card](docs/b52_en_hint_card.png)

### Language

The UI switches Korean/English automatically with Blender's interface language. In each add-on's preferences, **Language / 언어** can also be set to **Auto / English / 한국어**. The change applies immediately, without restarting Blender.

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
