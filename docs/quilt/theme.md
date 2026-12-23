# The Nocturne theme

Kroma's GUI is a Quilt application, and Nocturne is the Quilt theme it wears. This guide covers how the theme is put together, how a component uses it, and how to check it. To change a colour, a size or the look of one kind of part, go straight to the [Nocturne module guide](../../gui/Nocturne/README.md): it says which file to open for each, and how to add a kind, a text style, a colour or an icon.

Install the [native modules](native.md) before launching the GUI. [The theme migration](theme-migration.md) records how the GUI got here.

## Try it

```sh
python scripts/fetch-quilt                          # once
python scripts/preview-quilt                        # Quilt's controls, with the appearance settings beside them
python scripts/preview-quilt --capture /tmp/quilt   # pictures of each appearance and state, no window
python scripts/preview-quilt --showcase             # every control, kind, text style and icon
```

The preview shows Quilt's standard controls in Nocturne's theme inside real dock panels, with Nocturne's seek bar, volume and meter. Its Appearance panel changes mode, accent, artwork, backdrop and motion live. Settings are kept in memory, so neither your vault nor your preferences are read or written.

The showcase lays out every public Quilt control the way an application would use them: a title bar with menus, two sidebars, pages of controls and fields, the palette, the text styles and corners, every named kind in four states, every icon, a queue and a property inspector. The player bar across the bottom is Kroma's own `PlayerBar`, playing a stand-in track. The Theme menu changes the appearance live. `--showcase --capture DIR` saves each page in each appearance.

Offscreen captures use Qt's software renderer, which leaves Quilt's icons, knobs and spinners unclipped and sometimes where they were first laid out. A real window does not. For faithful pictures, capture in a virtual desktop, for example `kwin_wayland --virtual --socket NAME` and then `--platform wayland` with `WAYLAND_DISPLAY=NAME`. `sh tests/capture-reference.sh DIR` does that for the showcase and the application window together.

## How it is put together

The theme lives in `gui/Nocturne/`, laid out like the themes Quilt ships (`quilt/themes/Soft`).

| File | What it holds |
|---|---|
| [Nocturne.qml](../../gui/Nocturne/Nocturne.qml) | The `ThemeSpec`: both palettes, type, sizes, timings, fonts, glyphs, and which Look draws the parts. |
| [NocturneDark.qml](../../gui/Nocturne/NocturneDark.qml), [NocturneLight.qml](../../gui/Nocturne/NocturneLight.qml) | Every colour in each mode. |
| [NocturneCover.qml](../../gui/Nocturne/NocturneCover.qml), [NocturneCoverLight.qml](../../gui/Nocturne/NocturneCoverLight.qml) | Every colour of the player while it follows the cover, in each mode. |
| [NocturneColors.qml](../../gui/Nocturne/NocturneColors.qml) | What both palettes share: the colours worked out from others, and the ones only Nocturne's Look uses (`look.tokens`). |
| [Accents.qml](../../gui/Nocturne/Accents.qml) | The six accent presets, each as a pair for dark mode, and for light mode a pair for fills and one for words and icons. A custom accent has the same shape and comes from `accent_palette()` in `app/artwork/palette.py`. |
| [NocturneLook.qml](../../gui/Nocturne/NocturneLook.qml) | The index: which style file draws each of Quilt's kinds and each of Nocturne's named kinds, and the text styles. |
| [look/](../../gui/Nocturne/look/) | One `S.PartStyle` per kind, and the painters for the ambient backdrop and the sidebars' material. |
| [Icons.js](../../gui/Nocturne/Icons.js) | Every glyph, as SVG markup on a 24-unit grid. |
| [Appearance.qml](../../gui/App/Appearance.qml) | Not part of the theme: the listener's choices. It makes the specs and binds Quilt to them. |
| [QuiltPreview.qml](../../gui/previews/QuiltPreview.qml), [QuiltShowcase.qml](../../gui/previews/QuiltShowcase.qml) | The two development windows above. `main.qml` loads neither. |

`Appearance` makes three specs from `Nocturne.qml` and keeps them for the life of the engine:

- **`page`** is installed as `S.Theme.spec`, the theme everything reads unless told otherwise. It draws no canvas, so the artwork backdrop shows through the dock.
- **`shell`** is the window's own: `main.qml` sets it with `S.ThemeScope.spec`. Its canvas paints the ambient backdrop, and it draws the lines between the window's regions.
- **`sidebar`** is for panels at the window's sides. It draws the translucent sidebar material, behind their tabs too. With Ambient off, the material is solid.

Values travel one way: from the settings through `Appearance` into the specs, and from the specs into every component and control. Only the settings page writes to `Appearance`.

A new accent, from the settings or from a cover, is faded to. `Appearance` moves the specs one step closer once a frame, however often the accent changes, because each step goes through the whole window. With reduced motion it changes at once.

## Use it in a component

```qml
import QtQuick
import Quilt.Controls as C
import Quilt.Style as S

// A pinned item in a list.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property string title
    property string detail

    implicitHeight: theme.metrics.controlHeight + theme.metrics.spacingSmall

    S.Part {
        id: face
        anchors.fill: parent
        name: "listRow"            // Nocturne draws it with look/ListRowStyle.qml;
        kind: S.Part.Item          // another theme, as a list item
        theme: root.theme
        hovered: area.containsMouse
    }
    Row {
        anchors.verticalCenter: parent.verticalCenter
        x: theme.metrics.spacing
        spacing: theme.metrics.spacingSmall
        S.Icon { theme: root.theme; name: "pin"; color: face.ink }
        C.Label { text: root.title; textStyle: "body"; color: face.ink }
        C.Label { text: root.detail; textStyle: "meta" }
    }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true }
}
```

- **Import Quilt under a name.** Quilt has a `Theme`, an `Icon`, a `Menu` and a `ToolTip`, and so does Qt.
- **Read Quilt's roles, never Nocturne's.** `theme.palette`, `theme.type`, `theme.metrics` and `theme.motion`. A colour only Nocturne has is drawn inside the theme, by a named kind or text style.
- **A word or an icon in the accent takes `Ink.accent(theme)`**, from the `App` module. `theme.palette.accent` is for fills, lines and edges: in light mode it is too bright to read.
- **A surface with states is an `S.Part`** with a `name` and a `kind`. Hover and pressed colours belong in its style, not in the component. The content takes `ink` and `squish` from the part.
- **Text is a `C.Label` with a `textStyle`.** Never set the family or size by hand.
- **Durations come from `theme.motion`**, which is 0 under reduced motion. Movement that is not a duration reads `S.Theme.reduceMotion`.
- **A true one-off colour** may stay as `theme.alpha(theme.palette.<role>, …)`, with a comment saying what it is.
- **Inside the window, the theme is in place before anything draws.** A test that loads a component on its own builds its engine with `gui_engine` in `tests/conftest.py`, which installs it the same way.

## Under another theme

Every named kind and text style falls back to Quilt's own when the theme does not declare it: a `listRow` is drawn as the theme's list item, a `hint` as its body text. So the GUI loads and works under Quilt's Soft and Bauhaus themes, and looks like a Soft or Bauhaus application. If it does not, a component depends on Nocturne, and the component is what needs fixing. `tests/test_theme_guards.py` loads the whole window under both, with every page and every settings tab shown, and fails on any warning.

## Two rules that prevent real bugs

**The theme must outlive every window that uses it.** Quilt's controls still read their theme while they are being destroyed. When the theme was declared inside the window, closing the window crashed the program. `Appearance` is a singleton (one shared object, kept until the QML engine is gone) for that reason.

**Write both palettes inline.** Declare `light: NocturneLight { … }` and
`dark: NocturneDark { … }` directly in the spec. A reference such as
`light: someId` is filled in later. Quilt can ask for the palette before
then and keep an empty one, leaving the panel's text black.

## What differs from Nocturne on purpose

The GUI used to draw its own buttons, fields, menus and switches. Where Quilt's controls differ from those, the difference was kept on purpose, and it shows up against pictures taken before the change.

| Part | Difference |
|---|---|
| Keyboard focus | Buttons, icon buttons, segments, tick boxes and swatches can be reached with Tab and show a focus ring. The old controls could not. |
| Text field, focused | A full 2-pixel accent edge, where the old field had a faint 1-pixel one. Quilt's dropdowns share this part. |
| Disabled | Quilt fades its controls to 50%, where the old buttons faded to 40%. Quilt sets this in the control, not the theme. |
| Dropdown, held down | No pressed state. |
| Segments, switch thumb, menu rows | 36 pixels high instead of 32, 18 pixels across instead of 20, and 38 high instead of 34. |
| Edges | Quilt paints a control's translucent edge over its fill, so it is a shade darker or lighter. |
| Hover | A part changes state at once. Rows and chips that used to fade in over 120 ms no longer do. |
| Line beside a sidebar | Slightly dimmer in dark mode. Quilt draws it over the page, where it used to be drawn over the sidebar. |

## Checks

```sh
python scripts/test-gui tests/test_theme_guards.py tests/test_quilt_theme.py tests/test_quilt_showcase.py
```

- `test_theme_guards.py` holds the rules: colour literals only in the four colour files, no component importing `Nocturne` or reading `tokens`, no plain `Text` or hand-set font size, every kind, text style and icon name used in the GUI declared, the timings and fonts, and the whole GUI loading under Soft and Bauhaus.
- `test_quilt_theme.py` runs the compiled preview. It covers the theme being in place before the first frame, following seven appearances, live changes keeping every panel and control, panels letting the backdrop through, the focus, hover and pressed states, reduced motion, 100%, 150% and 200% scale, and a clean exit.
- `test_quilt_showcase.py` fails when Quilt gains a control, or Nocturne a kind, text style or icon, that the showcase leaves out.

They need the native modules, and the preview tests are skipped without them. `scripts/smoke-quilt` also loads the preview, as the `quilt_theme` stage, so a packaged build checks it too.

Pictures from a real graphics card (Vulkan, AMD Radeon RX 7700 XT, Qt 6.12.1), taken in phase 3 of the migration, with Nocturne's old controls on the left of each pair:

- States: [dark](theme/states-dark.png), [light](theme/states-light.png)
- Following a cover: [dark](theme/artwork-dark.png), [light](theme/artwork-light.png)

A live change was timed in the preview at the same point, with software rendering, 30 changes each. The times include the old controls in the same window and leave out drawing the next frame.

| Change | Median | Slowest |
|---|---|---|
| Light or dark | 7.6 ms | 10.0 ms |
| Accent | 1.4 ms | 2.3 ms |
| Ambient on or off | 0.03 ms | 0.1 ms |
