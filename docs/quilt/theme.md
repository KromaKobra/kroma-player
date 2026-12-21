# Nocturne's theme for Quilt

How Quilt's panels and controls come to look like Nocturne, how to use that in a window, and how to check it. The [docked window](shell/README.md) uses the same theme as the preview.

Install the [native modules](native.md) before launching the GUI. The
[Nocturne module guide](../../gui/nocturne/Nocturne/README.md) lists where
to change each part of the theme.

## Try it

```sh
python scripts/fetch-quilt                          # once
python scripts/preview-quilt                        # a window to try
python scripts/preview-quilt --capture /tmp/quilt   # pictures of every theme and state, no window
python scripts/preview-quilt --showcase             # every Quilt control, laid out as an application
```

The preview shows each Nocturne control beside the Quilt control themed after it, inside real dock panels. The Appearance panel changes mode, accent, artwork, backdrop and motion live. Settings are kept in memory, so neither your vault nor your Nocturne preferences are read or written.

The showcase puts every public Quilt control in one window, the way an application would use them: a title bar with menus, two sidebars, pages of controls and fields, the palette and type sizes, Quilt's icons, a queue and a property inspector. The player bar across the bottom is Nocturne's own `PlayerBar`, as in the application, playing a stand-in track: its transport is not made of Quilt controls. The Theme menu changes the appearance live. `--showcase --capture DIR` saves each page in each appearance.

Offscreen captures use Qt's software renderer, which leaves Quilt's icons, knobs and spinners unclipped and sometimes where they were first laid out. A real window does not. For faithful pictures, capture in a virtual desktop, for example `kwin_wayland --virtual --socket NAME` and then `--platform wayland` with `WAYLAND_DISPLAY=NAME`. `sh tests/capture-reference.sh DIR` does that for the showcase and the application window together: it takes the reference pictures that [the theme migration](theme-migration.md) compares each phase against.

## The files

| File | What it holds |
|---|---|
| [Nocturne.qml](../../gui/nocturne/Nocturne/Nocturne.qml) | Quilt spec with both palettes, type, icons, fonts, sizes and timing. |
| [NocturneLook.qml](../../gui/nocturne/Nocturne/NocturneLook.qml) | Text styles and an index of the part styles in `look/`. |
| [Appearance.qml](../../gui/nocturne/App/Appearance.qml) | Creates the page, shell and sidebar specs and binds Quilt to the listener's choices. |
| [Theme.qml](../../gui/nocturne/Nocturne/Theme.qml) | Maps legacy names to the active Quilt instance for components still using them. |
| [QuiltPreview.qml](../../gui/nocturne/previews/QuiltPreview.qml) | The preview window. `main.qml` never loads it. |
| [QuiltShowcase.qml](../../gui/nocturne/previews/QuiltShowcase.qml) | Every Quilt control in one window. `tests/test_quilt_showcase.py` fails when Quilt gains a control the showcase leaves out. |

The window still draws the artwork during Phase 4. Both the page and sidebar
specs keep the dock canvas transparent so it shows through. The shell spec
provides the window canvas painter for Phase 5.

## Use it in a window

```qml
import App
import Quilt as Q
import Quilt.Style as S

Q.DockArea {
    S.ThemeScope.spec: Appearance.page
    Q.DockPanel { panelId: "main" }
    Q.DockPanel { panelId: "details"; S.ThemeScope.spec: Appearance.sidebar }
}
```

- **Import Quilt under a name.** Both sides have a `Theme`, an `Icon`, a menu and a tooltip. Here, plain `Theme` is always Nocturne's and `S.Theme` is Quilt's.
- **`page` is clear; `sidebar` is tinted.** A `page` panel draws no background, so the artwork backdrop shows through. A `sidebar` panel draws the same translucent material as Nocturne's sidebars, behind its tabs too. With Ambient off, that material is solid.
- **Edit colours in the palettes or presets.** Only `Appearance` binds `S.Theme`. The legacy names follow Quilt automatically.

## Two rules that prevent real bugs

**The theme must outlive every window that uses it.** Quilt's controls still read their theme while they are being destroyed. When the theme was declared inside the window, closing the window crashed the program. `Appearance` is a singleton (one shared object, kept until the QML engine is gone) for that reason.

**Write both palettes inline.** Declare `light: NocturneLight { … }` and
`dark: NocturneDark { … }` directly in the spec. A reference such as
`light: someId` is filled in later. Quilt can ask for the palette before
then and keep an empty one, leaving the panel's text black.

## What differs from Nocturne on purpose

| Part | Difference |
|---|---|
| Keyboard focus | Quilt's main button, icon button, segments and tick box can be reached with Tab and show it. Nocturne's `AppButton`, `IconButton`, `Pill` and `CheckRow` cannot be today. |
| Text field, focused | A full 2-pixel accent edge, where `NocturneField` has a faint 1-pixel one. Quilt's dropdowns share this part and have no text cursor to show the focus. |
| Disabled | Quilt fades its buttons to 50%, Nocturne's `AppButton` to 40%. Quilt sets this in the control, not the theme. |
| Icon button | Quilt's icon is smaller. Keep Nocturne's `IconButton` where the icon is the point. |
| Dropdown, held down | Quilt's has no pressed state. |
| Segments, switch thumb, menu rows | 36 pixels high instead of 32, 18 pixels across instead of 20, and 38 high instead of 34. |
| Edges | Quilt paints a control's translucent edge over its fill, so it is a shade darker or lighter. |
| Line beside a sidebar | Slightly dimmer in dark mode (25, 26, 30 against 29, 31, 37 in the phase 01 picture). Quilt draws it over the page, Nocturne over the sidebar. |

`SeekBar`, `VolumeControl`, artwork and track selection stay Nocturne's own. Parts that only property inspectors use (knobs, collapsible sections, number steppers) take Quilt's defaults.

Dock tabs cannot be reached from the keyboard. That is Quilt's behaviour rather than the theme's, and belongs to phase 04.

## Checks

```sh
python scripts/test-gui tests/test_theme_parity.py tests/test_quilt_theme.py
python -m pytest -q tests/test_quilt_theme.py
```

The tests run the compiled preview. They cover the theme being in place before the first frame, colours matching Nocturne's in seven appearances, live changes keeping every panel and control, panels letting the backdrop through, the focus, hover and pressed states, reduced motion, 100%, 150% and 200% scale, and a clean exit. They are skipped when Quilt is not built. `scripts/smoke-quilt` also loads the preview, as the `quilt_theme` stage, so a packaged build checks it too.

Pictures from a real graphics card (Vulkan, AMD Radeon RX 7700 XT, Qt 6.12.1), with Nocturne on the left of each pair:

- States: [dark](theme/states-dark.png), [light](theme/states-light.png)
- Following a cover: [dark](theme/artwork-dark.png), [light](theme/artwork-light.png)

They came from the preview running in an invisible desktop, with no window shown. `--platform wayland` captures on whichever desktop `WAYLAND_DISPLAY` names.

A live change was timed in the preview, software rendering, 30 changes each. The times include Nocturne's own controls in the same window and leave out drawing the next frame.

| Change | Median | Slowest |
|---|---|---|
| Light or dark | 7.6 ms | 10.0 ms |
| Accent | 1.4 ms | 2.3 ms |
| Ambient on or off | 0.03 ms | 0.1 ms |
