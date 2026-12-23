# Pick any accent colour

> **Status: built (2026-12-23).** Still to do by hand: a try on the desktop.

Read this if you are changing the accent colours or how a custom one is made readable.

**Prerequisites:** [The theme](../quilt/theme.md)

## Why

The accent is one of six presets. A listener who wants another colour cannot have it. The same setting is the fallback colour while *Follow the artwork* is on, and the accent all the time while it is off.

## What happens

```
Fallback colour
(●)(●)(●)(●)(●)(●)(◉)
[■ F97316           ]     only while the seventh is chosen
```

- **The six presets stay as they are.** A seventh swatch, *Custom*, comes after them.
- **Clicking *Custom* chooses it and opens Quilt's colour picker.** Clicking it again opens the picker again. The field under the swatches takes a typed or pasted colour.
- **The first time, it starts from the colour of the current preset**, so nothing jumps. After that it starts from the last custom colour, which is kept while a preset is chosen.
- **The app follows while the colour is dragged**, in a fade that takes one step a frame. Esc puts back the colour the picker opened with. While a cover supplies the accent, only the swatch and the field change.
- **The field shows the colour that was picked. The swatch shows the pair that is really used**, like the other six.
- **A plus lies over the custom swatch**, so it is not taken for a preset. It is hidden while the picker is open.
- **No opacity.** An accent is solid.

## Exact unless unreadable

A picked colour is used as it is when its luminance (how bright it looks, 0 to 1) is within the limits for its use. Outside them it keeps its hue and moves only to the nearest limit. A colour that is almost white or almost black becomes a grey, not the vivid colour its numbers hide.

| Use | Limits | Why |
| --- | --- | --- |
| Dark mode: fills, words and icons | At least .22 | As dark as Aurora, the darkest preset |
| Light mode: fills | .21 to .47 | Dark text on it is readable, and it is not lost on white |
| Light mode: words and icons | At most .14 | Readable on the page and in a field |

| Picked | Dark mode | Light mode, fills | Light mode, words |
| --- | --- | --- | --- |
| Orange `#F97316` | Exact | Exact | `#A94E0F` |
| Yellow `#FFE600` | Exact | `#CCB800` | `#756A00` |
| Navy `#1B2A6B` | Lighter blue | Lighter blue | Exact |
| Black | Mid grey | Mid grey | Exact |

The second colour of the gradient is the first one lighter: 1.5 times the luminance, within the same limits and at most .8, so it does not end in white. For the palest colours the two are the same.

The setting's info text says that a colour may be made lighter or darker to keep text readable.

## Approaches

1. **Quilt's `ColorField`, which opens its picker (chosen).** It has everything needed, brightness included, and is in the bundled runtime.
2. **A picker of our own.** It made sense when brightness was not a choice, and Quilt's square would have been half dead. Now it would be a copy.
3. **The desktop's colour dialog.** It looks foreign, differs between systems, and opens a second window over a frameless one.

## Where it goes

- `app/artwork/palette.py`: a function from one colour to `{ a, b, la, lb, ia, ib }`, the shape of a preset and of a cover's palette. It is next to the cover's maths and uses the same solver.
- `ArtworkPaletteViewModel`: a slot for it. `main.qml` bridges the result into `Appearance`, as it does for covers.
- `Appearance.qml`: `accent` may be `"custom"`, and `customAccent` holds the colour as picked. Both are kept in `settings.json`. A stored colour that cannot be read counts as none, and Aurora is used.
- `AppearanceTab.qml`: the swatch, the field and the info text.

**Tests:** the limits in both modes over many colours; colours inside them unchanged; choosing, saving and restoring; a bad stored value; Esc; the presets unchanged. All run offscreen.

**Not goals:** choosing the second colour of the gradient, separate colours for light and dark mode, several saved colours, changing how covers are read.

---

# Implementation phases

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to do this phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. **Never commit.** Leave the changes in the working tree.

**Goal:** Any colour can be the accent, used exactly unless text would be unreadable.

**Architecture:** Python works out the six colours of a pair, next to those of covers. The window bridges them into `Appearance`, which treats `custom` as one more preset. The page uses Quilt's `ColorField`.

**Tech stack:** Python, PySide6, QML, Quilt, pytest with offscreen windows.

## Global constraints

- Tests run offscreen. GUI files run side by side with `.venv/bin/python scripts/test-gui FILES`.
- The six presets, and `Appearance.accentKeys`, stay as they are.
- A stored value that cannot be read stays in the file.

## Review focus

1. Almost white and almost black: grey, not vivid.
2. A bad or missing `customAccent` while `accent` is `custom`: Aurora, and no warning.
3. Esc after a drag: the colour from before the picker opened.
4. A cover supplies the accent while a colour is picked: the window keeps the cover's.
5. Back to a preset and to *Custom* again: the same custom colour.

## Phase 1: The colours

**Files:** `app/artwork/palette.py`, `app/viewmodels/artwork_palette_view_model.py`, `docs/VIEWMODELS.md`, `tests/test_artwork_palette.py`.

**Produces**

- `accent_palette(colour: str) -> dict[str, str]`: `{a, b, la, lb, ia, ib}` for `#rrggbb`, or `{}` for anything else.
- `artworkPaletteVM.accentPalette(colour) -> map`, the same for QML.

- [x] Tests: a colour inside the limits is unchanged; every colour of a grid over all hues is readable in both modes; review focus 1; text that is not a colour gives `{}`.
- [x] See them fail, implement, see them pass.

## Phase 2: The choice

**Files:** `gui/App/Appearance.qml`, `gui/main.qml`, `tests/test_app_module.py`.

**Produces**

- `Appearance.customAccent: string`, `""` until one is picked, and `Appearance.customPalette: var`, which the window fills.
- `Appearance.setAccent("custom")` starts from the current preset's colour if there is no custom one yet. `accentOf`, `accentAltOf` and `accentLabel` know `"custom"`.

- [x] Tests: the key, its default and that it is kept; the theme draws with the custom pair in both modes; review focus 2, 4 and 5.
- [x] See them fail, implement, see them pass.

## Phase 3: The page

**Files:** `gui/views/settings/tabs/AppearanceTab.qml`, `docs/quilt/theme.md`, `README.md`, `tests/test_accent_picker.py`.

- [x] Tests, in the real window: the field is there only with *Custom*; a click on the swatch opens the picker; an edit recolours the theme; review focus 3.
- [x] See them fail, implement, see them pass.
- [x] Look at it in both modes, then run every test.
