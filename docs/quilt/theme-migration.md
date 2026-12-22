# Rebuilding Kroma's GUI on Quilt, with Nocturne as its theme

Read this if you are rebuilding Kroma Player's interface on the Quilt framework: Quilt's window, dock, controls and icons throughout, Kroma's own components built the way Quilt's are, and Nocturne reduced to a Quilt theme.

> **Where this stands (2026-12).** Phases 0 to 7 are done. Phase 8 asked for two things at once, and they have been separated. **The folder is done:** gui/nocturne/ is now `gui/`, and the package around it (its `gui.json`, its name and its compiled bundle) is gone, as [ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md) records. **A new product name is not done and not planned.** "Nocturne" still names both the interface and its theme, and settings stay under `gui.nocturne`. Renaming those is a separate decision, with its own migration of people's settings. Paths below are as they were when the plan was written.

**Prerequisites:** [Nocturne's theme for Quilt](theme.md) · [How Quilt and Nocturne fit together](01-how-the-two-fit.md) · `quilt/docs/theming.md` and `quilt/docs/reference/style.md`

**Reviewed against:** kroma-player `c8b4467` (`unstable`) and Quilt `v1.1.0-dev.1` (`a5d9deb`). As elsewhere in this folder, a path starting `quilt/` is in the Quilt repository. Paths starting `Nocturne/`, `App/` or `components/` are relative to the GUI package, gui/nocturne/ until phase 8 renames it. Files this plan creates do not exist yet.

Today gui/nocturne is a hand-built QML interface: its own window and title bar, its own buttons, menus and icons, and a token singleton, `Nocturne/Theme.qml`. Quilt only draws the dock. After this plan, the GUI is a Quilt application and Nocturne is one Quilt theme, shaped like the themes Quilt ships. That reverses several decisions in the [folder README](README.md) and [01](01-how-the-two-fit.md): Nocturne's `Theme` is no longer the source of truth, Nocturne's views import Quilt, and Quilt is no longer optional.

---

## Where it ends up

### The rules

1. **Kroma's GUI is a Quilt application.** The window is a `C.ApplicationWindow` with a `C.TitleBar`, the panels are a `Q.DockArea`, and every standard control and icon is Quilt's. Quilt is required: there is no way to run the GUI without it.
2. **Nocturne is a theme and nothing else.** The `Nocturne` module holds one `ThemeSpec`, its Look, its fonts and its icons, laid out like Quilt's own themes (`quilt/themes/Soft`). No component lives in it.
3. **Kroma's own components are built the way Quilt's are.** Each one takes `readonly property S.ThemeInstance theme: S.ThemeScope.instance` and reads only Quilt's roles: `theme.palette`, `theme.type`, `theme.metrics` and `theme.motion`. A colour that only Nocturne has never appears in a component: a named part or text style draws it, inside the theme.
4. **Looks have names.** A surface that changes with its state (hovered, pressed, checked, selected) is an `S.Part` with a named kind, such as `playButton`. Text is a `C.Label` with a named text style, such as `caption`. Change the style and every place that uses the name changes with it, the way a paragraph style works in a word processor.
5. **The listener's choices are not the theme.** Mode, accent, following the artwork, ambient and reduced motion live in `App/Appearance.qml`. Sort orders and tile sizes live in `ViewPrefs`, and where the listener was lives in `Session`. None of them holds a colour.

Rule 3 has a test: the GUI must load and work under Quilt's other themes. Under Soft or Bauhaus, Nocturne's named kinds and text styles fall back to Quilt's, and the app looks like a Soft or Bauhaus app. If it doesn't, a component depends on Nocturne, and the component is wrong.

### Where to change what

| To change | Open |
|---|---|
| A colour in dark mode | `Nocturne/NocturneDark.qml` |
| A colour in light mode | `Nocturne/NocturneLight.qml` |
| An accent preset, or add one | `Nocturne/Accents.qml` |
| A colour only Nocturne uses, and what it is for | `Nocturne/NocturneColors.qml` |
| The typeface, base font sizes, spacing, radii, control sizes, timings | `Nocturne/Nocturne.qml` |
| A text style: heading, caption, title… | `Nocturne/NocturneLook.qml`, under "Text styles" |
| How one kind of part looks in each state: every button, every field, the play button | `Nocturne/look/<Name>Style.qml` |
| The backdrop that follows the artwork, or the sidebars' material | `Nocturne/look/AmbientCanvas.qml`, `Nocturne/look/SidebarSurface.qml` |
| An icon, or add one | `Nocturne/Icons.js` |
| Add a kind of part or a text style | One line in `Nocturne/NocturneLook.qml`, plus a style file for a part |
| What the listener can choose, and how it is saved | `App/Appearance.qml` |

Phase 7 moves this table into `Nocturne/README.md`, where it stays current.

### The files

```
gui/nocturne/                      renamed in phase 8
├── gui.json
├── main.qml                       C.ApplicationWindow: title bar, dock area, player bar
├── Nocturne/                      import Nocturne. The theme, laid out like quilt/themes/Soft
│   ├── qmldir
│   ├── README.md                  "Where to change what", kept current
│   ├── Nocturne.qml               the ThemeSpec: type, sizes, timings, and which palettes, look, fonts and icons
│   ├── NocturneLook.qml           the index: which file draws each kind; the text styles
│   ├── NocturneColors.qml         the colours only Nocturne's Look uses, and the ones worked out from others
│   ├── NocturneDark.qml           every dark-mode colour
│   ├── NocturneLight.qml          every light-mode colour
│   ├── Accents.qml                the six accent presets, in both modes
│   ├── Icons.js                   every glyph, as SVG markup on a 24-unit grid
│   ├── look/                      one file per part style, and the painters
│   └── fonts/                     Barlow, and its licence
├── App/                           import App. The app's own singletons and helpers
│   ├── Appearance.qml             the listener's look choices; owns the specs and hands them to Quilt
│   ├── ViewPrefs.qml              sort orders, tile sizes, grid or list
│   ├── Session.qml                last page, settings tab, library face
│   └── Clipboard, Fmt, TrackSelection, ScrollGesture, WheelSteps, …
├── components/                    Kroma's own components, built like Quilt's
│   ├── docking/                   the dock shell, panel chrome, workspaces
│   └── playback/, tracks/, library/, …
└── views/
```

### What a component looks like

The play button:

```qml
import QtQuick
import Quilt.Style as S

// The round play button in the player bar.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool playing: false
    signal clicked()

    implicitWidth: 42                 // only this button uses it, so it stays here
    implicitHeight: 42

    S.Part {
        id: face
        anchors.fill: parent
        name: "playButton"            // Nocturne draws it with look/PlayButtonStyle.qml;
        kind: S.Part.PrimaryButton    // another theme, as its primary button
        hovered: area.containsMouse
        pressed: area.pressed
    }
    S.Icon {
        anchors.centerIn: parent
        theme: root.theme
        name: root.playing ? "pause" : "play"
        size: 18
        color: face.ink               // the style decides the glyph's colour
        scale: face.squish            // and it grows and shrinks with the face
    }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: root.clicked() }
}
```

How Nocturne draws it, in its own file:

```qml
// Nocturne/look/PlayButtonStyle.qml
import QtQuick
import Quilt.Style as S

// The round play button in the player bar: the accent pair as a left-to-right
// gradient, a little larger under the pointer, a little smaller pressed.
S.PartStyle {
    required property S.Look look

    radius: 999
    rest {
        material: S.Material { gradientAngle: 90 }
        fill: look.palette.accent
        fill2: look.palette.accent2
        ink: look.palette.accentInk
    }
    hovered.scale: 1.06
    pressed.scale: 0.93
}
```

And the index that names it:

```qml
// Nocturne/NocturneLook.qml (excerpt)
S.Look {
    id: look
    property bool ambient: true
    property url artwork

    // ---- Quilt's kinds
    canvas: CanvasStyle { look: look }            // its painter is the ambient backdrop
    button: ButtonStyle { look: look }
    primaryButton: PrimaryButtonStyle { look: look }

    // ---- Nocturne's kinds: S.Part { name: "…" }
    PlayButtonStyle { name: "playButton"; look: look }
    CardStyle { name: "card"; look: look }

    // ---- Text styles: C.Label { textStyle: "…" }
    S.TextStyle { name: "body";    size: 13; color: look.palette.text }
    S.TextStyle { name: "caption"; size: 12; color: look.palette.textSecondary }
    S.TextStyle { name: "heading"; size: 19; color: look.palette.text; weight: Font.DemiBold }
}
```

Text in a view is then one line: `C.Label { text: album.title; textStyle: "heading" }`.

### How the pieces connect

```mermaid
flowchart LR
  subgraph host["Kroma host"]
    store[("settings.json<br/><i>Kroma.Settings</i>")]
    art["artworkPaletteVM, playerVM<br/><i>the cover and its accent pair</i>"]
  end
  subgraph gui["GUI package"]
    appearance["App/Appearance<br/><i>singleton · the listener's choices</i>"]
    subgraph theme["Nocturne · a Quilt theme"]
      spec["Nocturne.qml<br/><i>palettes, type, metrics, motion, icons</i>"]
      look["NocturneLook<br/><i>part styles, text styles, painters</i>"]
    end
    comps["components and views<br/><i>theme: S.ThemeScope.instance</i>"]
  end
  subgraph quilt["Quilt"]
    qtheme["S.Theme<br/><i>spec · dark · reduceMotion</i>"]
    inst["ThemeInstance<br/><i>palette · type · metrics · motion · look</i>"]
    ctrls["Quilt controls<br/><i>window, dock, buttons, menus, icons</i>"]
  end
  store --> appearance
  art -.-> appearance
  appearance -- "accent, artwork, ambient" --> spec
  appearance -- "spec, dark, reduceMotion" --> qtheme
  spec --> look
  qtheme --> inst
  spec -. builds .-> inst
  inst --> comps
  inst --> ctrls
```

Values travel one way: from settings through `Appearance` into the spec, and from the spec into every component and control. Only the settings page writes to `Appearance`.

---

## Where it starts

| | Today |
|---|---|
| `Nocturne/Theme.qml` | 494 lines doing four jobs: colours for both modes; sizes, type and motion; 25 preferences and 3 session values, most of which have nothing to do with looks; and the mode and accent logic |
| Reads of `Theme.` | About 2,770, in 125 of the 160 QML files |
| The Quilt theme | The original docking files `NocturneSpec.qml` and `NocturneLook.qml` copied Theme’s values into Quilt’s roles. Only the dock and Quilt's controls draw with it |
| The window | A plain `Window` with its own title bar (`components/shell/TitleBar.qml`), resize grips and backdrop. When Quilt fails to import, gui/nocturne/main.qml falls back to a second, hand-built shell, `components/shell/FixedShell.qml` |
| Icons | 68 glyphs in `Nocturne/Icons.qml`, SVG on a 24-unit grid with paths, circles, ellipses, rectangles and fills, drawn as images. Quilt's `Icon` draws one stroked path on a 12-unit grid |
| Colour arithmetic in components | 137 `Theme.alpha` calls with about 40 different opacities, most of them hover and pressed colours worked out where they are used |
| Text | 304 `Text` elements set family, size, colour and weight by hand, in 48 combinations. Ten combinations account for 174 of them; most of the rest take their colour from a state |
| Nocturne's own controls | `AppButton` (117 uses), `MenuRow` (83), `IconButton` (35), `ToggleSwitch` (17), `NocturneTooltip` (16), `NocturneMenu` (15), `NocturneField` (13), drawn beside Quilt's equivalents |
| Hover surfaces | 37 files build one from a `Rectangle` and a `MouseArea` |
| Reduced motion | 38 places check `Theme.prefs.reducedMotion` by hand |
| Colour literals outside Theme.qml | 3, in the mode previews of gui/nocturne/views/settings/tabs/AppearanceTab.qml |

### Names that mean different things on each side

| Name | In Nocturne's `Theme` | In Quilt |
|---|---|---|
| `danger` | The red of an error or a failed import | The destructive-action red: the close button under the pointer |
| `raised` | The hover tone | Menus and popups |
| `gap` | The usual space between things (14) | The space between docked panels (Nocturne sets 0) |
| `rowHeight` | A track row (58) | A property row: a control plus air |
| `fzTitle` and `fontSizeTitle` | A page title (27) | Tab, section and window titles |

Every name below follows Quilt: where both sides mean the same thing, Quilt's name wins, and a Quilt name is never given a Nocturne meaning.

---

## Decisions

### Settled by the project owner

| Decision | What follows from it |
|---|---|
| Kroma Player is built on Quilt, and Quilt is required to run it | The fallback to the fixed shell goes. The window, title bar, dock and standard controls are Quilt's |
| The GUI's structure is redone | The package is reorganised into a theme, an app module, components and views (above), and named for the app rather than the theme (phase 8) |
| Nocturne is only a Quilt theme | No component, helper or preference lives in the `Nocturne` module |
| New colour names are fine, in line with Quilt | The name map below |
| Icons matter, and Quilt draws them | Quilt gains what Nocturne's glyphs need (phase 0d); Nocturne's glyphs become the theme's icons, and Quilt's controls show them |

### Made by this plan

| Decision | Why |
|---|---|
| Components read only Quilt's roles. A colour only Nocturne has stays in its palettes and is used only by its Look | This is Quilt's own convention: `look.tokens` is where a theme keeps roles of its own. It keeps Nocturne a theme the app can be run without |
| What every app needs becomes a Quilt role: a `success` colour, a modal `scrim`, a spacing scale and a slow duration | Then every Quilt theme has them, Quilt's reduced motion covers the slow duration, and a component can read them under any theme |
| The theme is laid out like Quilt's bundled themes: `Nocturne.qml` and `NocturneLook.qml`, with `fonts/` beside them | Anyone who knows one Quilt theme can find their way around this one |
| The palettes, and each part style, are files of their own | Nocturne has far more colours and kinds than Soft or Bauhaus. Small files stay readable, and the Look becomes the list of every kind a component can name |
| The spec has a dark and a light palette, and `S.Theme.dark` picks one | Today's spec has one palette that follows `Theme.isLight`. With both in the spec, Quilt picks, and one item can be shown in the other mode: the mode previews on the Appearance tab use exactly that |
| The accent reaches the palettes through spec properties, not `S.Theme.overrides` | Each new set of overrides builds and keeps a new theme instance, Look included. Following the artwork changes the accent on every track |
| Text styles instead of font sizes | About fifteen styles replace most of 304 hand-set texts, and a change to the type is one edit |
| Durations come from `theme.motion` | Quilt returns 0 for them under reduced motion, so most of the 38 hand-written checks go away. Movement that is not a duration, such as a slide distance or a looping animation, still reads `S.Theme.reduceMotion` |
| A size only one component uses stays in that component | The track row, the rail and the player bar have sizes nothing else shares. The theme keeps values worth editing in one place |
| Preferences move to three singletons in `App` and keep their keys | No settings migration, and nothing in the theme touches storage |
| The specs live in the `Appearance` singleton | The lifetime rule in [theme.md](theme.md#two-rules-that-prevent-real-bugs): a spec owned by a window can be freed before the controls that read it, and closing the window crashes |
| `--fixed-shell` becomes `--reset-layout` | The fixed shell is a second, hand-built GUI. Recovering from a broken layout only needs the default workspace, inside Quilt's |

---

## Name map

Every row of `Theme.qml`, and where it goes. The parity test in phase 3 checks each row.

### Colours components may read: `theme.palette.<role>`

All of these are Quilt's roles, so every Quilt theme has them.

| `Theme.` today | `theme.palette.` | Note |
|---|---|---|
| `bg` | `canvas` | |
| `surface` | `surface` | |
| `raised` | `controlHover` | Not Quilt's `raised` |
| `menuBg` | `raised` | Menus and popups |
| `sunken` | `well` | Also `control`, a field's fill at rest |
| `text`, `dim`, `faint` | `text`, `textSecondary`, `textTertiary` | |
| `danger` | `error` | Not Quilt's `danger` |
| `positive` | `success` | New in Quilt, phase 0a |
| `warning` | `warning` | |
| `line` | `border` | Also `controlBorder` |
| `groove` | `controlFill` | |
| `accent`, `accentAlt` | `accent`, `accent2` | Set from the chosen preset or the cover. `driven` follows `accent2` |
| `accentInk` | `accentInk` | |
| `accentSoft` | `selection` | |
| `closeHover`, `closeHoverInk` | `danger`, `dangerInk` | |
| `scrim` | `scrim` | New in Quilt, phase 0a. Quilt's window dims the page behind a modal popup with it |
| `alpha(c, a)` | `theme.alpha(c, a)` | For the few one-offs left after phase 6 |

### Colours only Nocturne's Look uses: `look.tokens.<role>`

Declared in `Nocturne/NocturneColors.qml`. A component reaches them through the named kind in the last column, and under another theme gets that kind's fallback.

| `Theme.` today | `look.tokens.` | Drawn by |
|---|---|---|
| `card` | `card` | The `card` kind |
| `lineSoft`, `lineHard` | `borderSoft`, `borderStrong` | Quilt's `rule` and `panelDivider`, and the kinds that need a fainter or firmer line |
| `panelLine` | — | The `panelDivider` style picks `border` or `borderSoft` from the Look's `ambient` |
| `barBg` | `playerBar` | The `playerBar` kind |
| `panelBg` | `panelFill` | Quilt's `titleBar`, and the `sidebar` and `detailsPanel` kinds |
| `dialogBg`, `toastBg` | `dialog`, `toast` | The `dialog` and `toast` kinds |
| `tooltipBg` | `toolTip` | Quilt's `toolTip` |
| `warningInk` | `warningInk` | The `warningBadge` kind |
| `dangerBed`, `dangerBedInk` | `removeBed`, `removeBedInk` | The `removeBed` kind. Renamed so it is not read as Quilt's `danger` |
| `imageScrim`, `imageInk` | `imageScrim`, `imageInk` | The `imageScrim` kind, whose ink colours the glyph over a cover. The same in both modes, so set once in `NocturneColors.qml` |
| `accentGlow` | `accentGlow` | State fills and `dropIndicator` |
| `ambientBrightness`, `ambientSaturation` | Same names | The `canvas` painter, `look/AmbientCanvas.qml`. Numbers, kept with the colours because they differ by mode |

### Type: `theme.type.<name>`

| `Theme.` today | Goes to |
|---|---|
| `fontFamily` | `fontFamily` |
| `displayFamily` | `fontFamilyTitle` |
| `fzBody` (13), `fzSmall` (12) | `fontSize`, `fontSizeSmall` |
| `fzMicro` (10), `fzTiny` (11), `fzMed` (15), `fzLarge` (19), `fzTitle` (27), `fzHero` (40) | The text styles that use them. Components name a style instead of a size |
| The Barlow `FontLoader`s | The spec's `fonts` list, with the files in `Nocturne/fonts/` |

Quilt's `fontSizeTitle`, `titleLetterSpacing` and `fontWeightStrong` take the values of Nocturne's section labels (11, 1.4, DemiBold): in Quilt, a title is a section or tab title, which is what those labels are.

### Sizes: `theme.metrics.<name>`

| `Theme.` today | Goes to |
|---|---|
| `radiusSm` (6) | `controlRadius`, `innerRadius` |
| `radius` (10) | `radius` |
| `radiusLg` (16), `radiusXl` (22) | The part styles that use them: dialogs, cards, settings groups, artwork |
| `gapXs` (4), `gapSm` (8), `gap` (14), `gapLg` (22), `gapXl` (34) | `spacingTiny`, `spacingSmall`, `spacing`, `spacingLarge`, `spacingHuge`, new in Quilt (phase 0a). Not Quilt's `gap` |
| `titleBarHeight` (64) | `titleBarHeight`, which `C.TitleBar` follows |
| `controlHeight`, `focusWidth`, `switchWidth`, `switchHeight`, `checkSize`, `thumbSize` | Same names |
| `grooveHeight` (4) | `trackThickness` |
| `rowHeight` (58), `navWidth` (74), `playerHeight` (86) | The track list, the rail and the player bar, the only components that use them |

### Timing: `theme.motion.<name>`

| `Theme.` today | Goes to |
|---|---|
| `fast` (120), `normal` (190) | `durationFast`, `duration` |
| `slow` (340) | `durationSlow`, new in Quilt (phase 0a) |
| `easing` | `easing` |
| `prefs.reducedMotion ? 0 : fast` | `durationFast`, already 0 under reduced motion |
| `tooltipDelay` (480) | `S.Theme.toolTipDelay`, set by `Appearance` |

### Icons: `S.Icon { name: "…" }`

| Today | Goes to |
|---|---|
| The 24 glyphs that mean what a Quilt glyph means | Quilt's name, so Quilt's controls show Nocturne's drawing: `play`, `pause`, `search`, `settings`, `check`, `link`, `plus`, `minus`, `trash`, `more`, `grip`, `folder`, `file`, `info`, `warning`, `filter`, `copy`, `chevron-left`, `chevron-right`, `chevron-down`, and `winClose`, `winMin`, `winMax`, `winRestore` as `close`, `minimize`, `maximize`, `restore` |
| The other 44 | The same name in Quilt's style, lower case with hyphens: `navHome` becomes `nav-home`, `volumeHigh` becomes `volume-high`, `tilesLarge` becomes `tiles-large` |
| The `filled` list | `fill="currentColor" stroke="none"` on those glyphs' shapes |
| `Icon { size; color; strokeWidth }` | `S.Icon { size; color; strokeWidth; theme }`. Stroke widths are in 12-grid units, so they halve: 1.7 becomes 0.85 |

Quilt glyphs Nocturne has never drawn (`popout`, `menu`, `chevron-up`, the arrows, `undo`, `redo`, `eye`, `lock`, `calendar` and others) fall back to Quilt's. The showcase's icon page shows every name, so draw them in Nocturne's style as they come into use.

### Choices and logic

| `Theme.` today | Goes to |
|---|---|
| `prefs.themeMode`, `prefs.accent`, `prefs.followArtwork`, `prefs.ambient`, `prefs.reducedMotion` | `Appearance.` with the same names |
| `isLight`, `mode`, `modeKeys`, `modeLabels`, `setMode`, `setAccent`, `accentOf`, `accentAltOf`, `artworkPalette`, the `schemeOverride` binding | `Appearance` |
| `accentTable`, `accentKeys` | `Accents.presets`, `Accents.keys` in the theme |
| The sort, tile size, grid and compact preferences, `prefs.albumArtwork` | `ViewPrefs.` with the same names |
| `prefs.navIndex`, `prefs.settingsTab`, `prefs.libraryMode` | `Session.` with the same names |

---

## The phases

Each phase leaves the app working and the suite green, so the work can stop between any two. Phases 1 to 4 change nothing on screen. Do the Quilt work on Quilt's `unstable` and the Kroma work on Kroma's `unstable`, as for `v1.1.0-dev.1`.

| Phase | Where | What changes | Size |
|---|---|---|---|
| 0 | Quilt | Four features Kroma needs: new roles, text styles, named styles on stock controls, theme icon sets | About 30 files, with tests and docs |
| 1 | Kroma tests | Reference pictures, one test engine helper | 47 test files |
| 2 | GUI | The `App` module; preferences and helpers leave `Nocturne` | About 70 QML files |
| 3 | GUI | The Nocturne theme is built beside the old one | New files, one test |
| 4 | GUI | The theme becomes the source; `Theme.qml` reads from it | A dozen files |
| 5 | GUI | The window, title bar and shell become Quilt's | `main.qml` and the shell |
| 6 | GUI | Components read the theme directly, area by area | 125 QML files |
| 7 | GUI | `Theme.qml` and Nocturne's old QML are deleted; guards keep them gone | Tests and docs |
| 8 | Host and GUI | The GUI package gets a name of its own | Host, packaging, 72 test files |

### Phase 0: four features in Quilt

0b, 0c and 0d follow the pattern of `v1.1.0-dev.1`'s named kinds: something a theme declares by name, and a fallback when the theme doesn't, so a component works under every theme.

**0a. Roles every app needs.** Kroma needs a success colour, a modal scrim, a spacing scale and a slow duration, and so does almost any application. They belong in Quilt rather than in one theme.

1. `Colors` gains `success`, beside `error` and `warning`, and `scrim`, the colour the window is dimmed with behind a modal popup. `scrim` is worked out from `canvas` until a theme sets it, like `selection`. Today `ApplicationWindow` and `Menu` dim with fixed values (60% and 50% of `canvas`) that no theme can change; both use `scrim` instead.
2. `Metrics` gains `spacingTiny`, `spacingSmall`, `spacing`, `spacingLarge` and `spacingHuge`: the space between things inside a panel. `gap` stays the space between panels.
3. `Motion` gains `durationSlow`, which returns 0 under reduced motion like the other durations.
4. Give the three bundled themes values for all of them, and add `success` to the contrast checks.
5. Tests, and the roles in `quilt/docs/reference/style.md`.

**0b. Named text styles.** The paragraph styles.

1. Add `S.TextStyle` with `name`, `family`, `size`, `weight`, `italic`, `letterSpacing`, `capitalization` and `color`. It is declared inside a Look, next to named part styles. The Look finds one by name (the first match wins), and editing one emits the Look's `changed`.
2. Give `C.Label` a `textStyle` property. When the name is found, the label's font and colour come from it, and a disabled label still uses `textTertiary`. When it isn't, the label looks as it does today.
3. Quilt defines four standard styles from each theme's `Typography`: `body`, `secondary`, `caption` and `title`. Text that uses them looks right under any theme. A theme can redefine them and add its own.
4. Tests: a style applied; an unknown name falling back; the standard styles under each bundled theme; a live edit; a theme switch.

**0c. A stock control can wear a named style.** `AppButton` has filled, soft, ghost and danger variants. Filled is Quilt's `primary`, soft is the default and ghost can be `flat`, but danger has no equivalent, and a project should not have to wrap a stock control to give it a look of its own.

1. Give `Button`, `IconButton`, `TextField`, `TextArea`, `ComboBox`, `MenuItem` and `ToolTip` a `styleName`, passed to their face part's `name`. The part falls back to the control's own kind when the Look has no such style.
2. Leave out controls built from several parts (`Slider`, `Switch`, `CheckBox`, `SegmentedButton`, `ScrollBar`). Where Kroma needs its own version of one, it builds it from parts.
3. Tests: a named style used; the fallback.

**0d. Theme icon sets.** Quilt already lets a theme redraw its glyphs (`Typography.icons`), but only as one stroked path each on a 12-unit grid. Nocturne's glyphs are drawn on 24 units, and mix strokes with fills, circles, ellipses and rounded rectangles.

1. A glyph in `Typography.icons` may be SVG markup as well as path data. Markup may hold `path`, `circle`, `ellipse`, `rect` (with `rx` and `ry`), `line`, `polyline` and `polygon`. Each shape is stroked unless it says `stroke="none"`, and filled when it says `fill="currentColor"`. Quilt turns a glyph into one stroke path and one fill path the first time it is drawn, and keeps them. Anything else (a transform, a gradient, a colour of its own) is refused with a warning naming the glyph, so every glyph takes its icon's colour.
2. `Typography.iconGrid`, 12 by default: the grid a theme's own glyphs are drawn on. Quilt's glyphs stay on 12, so a theme that redraws only some of them still gets the others at the right size.
3. `Icon` draws the stroke path and the fill path, scaled from the glyph's grid to `size`. `strokeWidth` stays in 12-grid units for every glyph, so one stroke setting suits Quilt's glyphs and the theme's.
4. `Icon.names` includes the theme's own glyphs.
5. Tests: markup drawn with strokes and fills; a 24-unit glyph at several sizes; a theme redrawing a built-in name, seen in `TitleBar`'s close button; refused markup warning; a glyph converted once however many icons draw it.
6. Document it in `quilt/docs/reference/style.md` as "Your own icons".

Then run Quilt's `./run-tests.sh`, tag `v1.1.0-dev.2`, publish it as a prerelease, and in Kroma run `scripts/fetch-quilt --update v1.1.0-dev.2` and commit `packaging/quilt/quilt.lock.json`.

**Done when** Quilt's suite passes, Kroma's `test_quilt_*` suites pass on the new pin, and `scripts/smoke-quilt` reports ok.

### Phase 1: a safety net

1. **Reference pictures.** Capture today's app with `tests/capture-nocturne.sh` and `scripts/preview-quilt --showcase`, in dark, light, following a cover in each mode, and with Ambient off. Capture in a virtual desktop, not offscreen: [theme.md](theme.md#try-it) explains why. `sh tests/capture-reference.sh DIR` takes both sets that way. Keep them outside the repository; every later phase compares against them.
2. **One way to build a test engine.** 47 test files call `addImportPath` themselves. Add one helper in `tests/conftest.py` that adds the GUI package and calls `add_import_path()` from `app/gui/quilt.py`, and move the 47 files onto it. From phase 4, every GUI file imports `Quilt.Style`, and an engine without Quilt's path cannot load them.
3. **A themed engine.** Today, any component that reads `Theme` creates the singleton as a side effect. Afterwards, a component on its own reads `S.ThemeScope` and nothing has set `S.Theme.spec`, so it draws unstyled and nothing fails. The helper sets the theme before it loads anything. Add a test that loads one component on its own and checks it gets Nocturne's text colour.
4. **Quilt everywhere QML runs.** Check that every CI job running QML tests uses `.github/actions/quilt`, and change `docs/building.md` to say Quilt is required and `scripts/fetch-quilt` is part of setup.

**Done when** the suite is green on the helper and the pictures are saved.

### Phase 2: the App module

A refactor with nothing new on screen. After it, `Theme.qml` holds only looks.

1. Create `App/` with a `qmldir` for `module App`.
2. `App/ViewPrefs.qml`: the sort orders, tile sizes, grid and compact choices, and `albumArtwork`.
3. `App/Session.qml`: `navIndex`, `settingsTab` and `libraryMode`, through `SettingsStore.sessionValue`.
4. `App/Appearance.qml`: `themeMode`, `accent`, `followArtwork`, `ambient` and `reducedMotion`, with `isLight`, `mode`, `setMode`, `setAccent`, the `schemeOverride` binding and `artworkPalette`. `Theme.qml` reads `Appearance.isLight` to pick its tones until phase 4.
5. Keep every key, default and the `_ready` guard exactly as they are, so `settings.json` and `session.json` need no migration. The three import `Kroma.Settings` as `Theme.qml` does, so the same rule applies: `register_settings_singleton()` and `_register_qml_types()` before the first engine, and the `qml_settings` fixture in `tests/conftest.py` for tests.
6. Move the helpers that have nothing to do with looks from gui/nocturne/Nocturne/ to `App/`: `BrowsePanels`, `Clipboard`, `Fmt`, `LiveResize`, `ScrollBarPriority`, `ScrollGesture`, `SizeWhileVisible`, `TrackSelection` and `WheelSteps`.
7. Replace the reads in the 27 files that use `Theme.prefs`, the mode or the accent functions, and the imports of the moved helpers. Point the `artworkPalette` binding in gui/nocturne/main.qml and the `reducedMotion` binding in `QuiltBridge.qml` at `Appearance`. Update `tests/nocturne_capture.py`, which reads `Theme.prefs`.

**Done when** no `Theme.prefs` is left, a launch over existing settings files leaves them unchanged, and the suite is green.

### Phase 3: build the Nocturne theme

Built inside the `Nocturne` module, beside `Theme.qml`. Nothing reads it yet except a parity test.

1. `Nocturne/NocturneColors.qml`, an `S.Colors` subclass. It declares each Nocturne-only role with a one-line comment saying what it is for. It also works out the derived roles once, for both modes: `selection`, `textSelection`, `rowHover`, `accentGlow`, `controlFill`, and `driven` from `accent2`. It sets `imageScrim` and `imageInk`, which do not change with the mode.
2. `Nocturne/NocturneDark.qml` and `Nocturne/NocturneLight.qml`: every value from `_darkTones` and `_lightTones`, under the new names. These files, `NocturneColors.qml` and `Accents.qml` are the only places a colour literal may appear.
3. `Nocturne/Accents.qml`, a singleton: the six presets in today's shape, `{ label, a, b, la, lb }`. That is the shape `artworkPaletteVM` already produces, so a cover's pair and a preset are interchangeable.
4. `Nocturne/Icons.js`: the glyphs from `Nocturne/Icons.qml`, renamed as in the name map, with the `filled` list written onto the shapes. The SVG markup itself moves unchanged.
5. `Nocturne/fonts/`: move the Barlow files and their licence from the old assets directory. Update the font loaders in `Theme.qml` until Phase 4, the vault setup window in `app/vault/vault_setup.py` and its packaging paths in `kroma-player.spec`.
6. `Nocturne/NocturneLook.qml` and `Nocturne/look/`: build the index from the original docking module’s `NocturneLook.qml`, giving each part style its own file. Build the painter of a `sidebar` kind from `components/shell/SidebarSurface.qml`, and the painter of the `canvas` kind, `AmbientCanvas.qml`, from `components/artwork/AmbientBackdrop.qml`, reading the Look's `artwork` and `ambient`. These are copies: the old files keep drawing until phases 4 and 5 delete them. Replace every `Theme.` read in them with `look.palette`, `look.tokens`, `look.type` or `look.metrics`. Add the first text styles:

   | Style | Size | Colour | Weight | Replaces |
   |---|---|---|---|---|
   | `body` (standard) | 13 | `text` | Regular | 10 |
   | `bodyStrong` | 13 | `text` | DemiBold | 10 |
   | `secondary` (standard) | 13 | `textSecondary` | Regular | 10 |
   | `tertiary` | 13 | `textTertiary` | Regular | 10 |
   | `small` | 12 | `text` | Regular | 11 |
   | `caption` (standard) | 12 | `textSecondary` | Regular | 39 |
   | `meta` | 12 | `textTertiary` | Regular | 33 |
   | `fine` | 11 | `textTertiary` | Regular | 25 |
   | `title` (standard) | 11 | `textTertiary` | DemiBold, letter spacing 1.4 | 4: today's `SectionLabel` |
   | `subheading` | 15 | `text` | DemiBold | 6 |
   | `heading` | 19 | `text` | DemiBold | 17 |
   | `pageTitle` | 27 | `text` | DemiBold or Bold: today's page titles mix the two, so pick one | 3 |
   | `hero` | 40 | `text` | Bold | 1 |
   | `successNote`, `warningNote`, `errorNote` | 12 | `success`, `warning`, `error` | Regular | 13 and more |

7. `Nocturne/Nocturne.qml`, laid out like `quilt/themes/Soft/Soft.qml`:

   ```qml
   S.ThemeSpec {
       id: spec

       // Set by Appearance. The theme draws them; it never stores them.
       property var accent: Accents.presets.aurora
       property url artwork
       property bool ambient: true
       property bool sidebar: false
       property bool windowDividers: false

       name: sidebar ? "Nocturne sidebar" : "Nocturne"
       fonts: [/* the 18 Barlow files in fonts/ */]

       // Declared inline, never as `dark: someId`: see "Write the palette inline" in theme.md.
       dark: NocturneDark { accent: spec.accent.a; accent2: spec.accent.b }
       light: NocturneLight { accent: spec.accent.la; accent2: spec.accent.lb }

       type { fontFamily: "Barlow"; fontSize: 13; fontSizeSmall: 12; fontSizeTitle: 11
              icons: Icons.glyphs; iconGrid: 24; iconStrokeWidth: 0.85 }
       metrics { controlHeight: 36; spacing: 14; spacingLarge: 22; radius: 10 /* … */ }
       motion { durationFast: 120; duration: 190; durationSlow: 340; easing: Easing.OutCubic }

       look: Component {
           NocturneLook { artwork: spec.artwork; ambient: spec.ambient
                          sidebar: spec.sidebar; windowDividers: spec.windowDividers }
       }
   }
   ```

8. Add a parity test, `test_theme_parity.py`. It loads `Theme.qml` and the new spec in one engine. For dark and light, each of the six presets, a cover's pair, and Ambient on and off, it compares every row of the name map. Values must match exactly.

**Done when** the parity test is green.

### Phase 4: make the theme the source

After this phase there is one source of values. Everything later is about the GUI reading it directly.

1. `Appearance` creates the `page`, `shell` and `sidebar` specs from `Nocturne`, passing the accent pair (the cover's when `followArtwork` is on and there is one, otherwise the chosen preset's), the cover's URL and `ambient`. It binds `S.Theme.spec`, `S.Theme.dark`, `S.Theme.reduceMotion` and `S.Theme.toolTipDelay`. Everything `QuiltBridge.qml` did now lives here.
2. Remove `QuiltBridge.qml`, `NocturneSpec.qml` and `NocturneLook.qml` from gui/nocturne/components/docking/ along with the now empty `qmldir`. Point `DockShell.qml` and the previews at `Appearance.page` and use `Appearance.sidebar` for tinted panels. `BrowsePanel.qml` inherits the dock’s page theme.
3. Turn `Theme.qml` into a read-only facade over `S.Theme.instance`. It holds no values, only the name map read backwards: `readonly property color dim: _t.palette.textSecondary`, `readonly property color card: _t.tokens.card`, and so on. The 2,770 reads keep working unchanged.
4. Move the allowed place for colour literals in `test_the_theme_holds_no_colours_of_its_own` (in `tests/test_quilt_theme.py`) to the four colour files, and forbid them everywhere else in the GUI, with `AppearanceTab.qml` exempt until phase 6.

**Done when** the parity test passes in its new direction, `tests/test_quilt_theme.py` passes in all seven appearances, the pictures match phase 1's, and `scripts/smoke-quilt` reports ok.

### Phase 5: the window and shell become Quilt's

**Implementation note.** `components/shell/PlayerMenuBar.qml` extends Quilt’s title bar to keep keyboard activation and scrollbar priority. The rail lives outside the dock, so it shares `components/controls/ElasticResizeHandle.qml` with the dock preview. Quilt handles the window edges and all splits inside the dock. The phase 1 app pictures used the fixed shell. Expect the workspace button, panel header and Quilt window controls in the new captures.

1. Make the root of gui/nocturne/main.qml a `C.ApplicationWindow` with `frameless: true`. Its `menuBar` is a `C.TitleBar`; Kroma's own title bar items, such as the logo and the back and forward buttons, go in its `leading` and `trailing` slots. The player bar goes in the window's `footer`.
2. The window's background is now the theme's `canvas` part, so the ambient backdrop comes from Nocturne's painter, and under another theme the canvas is plain.
3. Delete what Quilt and the theme now do: `TitleBar.qml`, `ResizeGrips.qml`, `SidebarResizeHandle.qml` and `SidebarSurface.qml` from gui/nocturne/components/shell/, and `components/artwork/AmbientBackdrop.qml`, now the theme's painters.
4. Delete `FixedShell.qml`, the pieces only it uses, the fallback in gui/nocturne/main.qml and the `quiltShell` property. Replace `--fixed-shell` with `--reset-layout`, which opens the default workspace and leaves the saved one alone until the listener changes something. Update `docs/building.md`, `tests/nocturne_shell.py` and `tests/test_quilt_shell.py`.
5. Check the frameless window still behaves natively. `app/gui/native_window.py` keeps snapping, maximising and minimising working for any GUI that asks for a frameless window, and relies on the title bar moving and resizing through the system. Run `tests/test_native_window.py` and `tests/test_title_bar.py`. Their on-screen runs open windows on the desktop, so ask before running them.

**Done when** the window tests pass, `scripts/smoke-quilt --shell` reports ok, and the pictures match phase 1's.

### Phase 6: components read the theme directly

One area per commit, each converted with [the recipe below](#converting-one-file). The areas go from shared pieces to pages, so each one uses pieces already converted. Keep a list in a test of the files that still read `Theme.`, and let it only shrink.

**6.1 Shared controls** (gui/nocturne/Nocturne/, `components/controls/`, `components/settings/`). First make each old control a thin wrapper over its Quilt equivalent, so every call site changes at once. Replace the call sites as each later area is converted, and delete the wrappers in phase 7.

| Today | Uses | Becomes |
|---|---|---|
| `AppButton` filled, soft, ghost, danger | 117 (28, 17, 66; 18 danger) | `C.Button` with `primary`, the default, `flat` (styled as an outline in the Look), and `styleName: "dangerButton"` |
| `IconButton` | 35 | `C.IconButton` with Nocturne's glyphs. Its icon size is the theme's `glyphSize`; the larger transport buttons are kinds of their own (6.2) |
| `Icon` | | `S.Icon`, passing the component's `theme` |
| `Pill` | 4 | `C.SegmentedButton` |
| `NocturneField` | 13 | `C.TextField`, with `search: true` where it has the leading glyph and clear button |
| `NocturneMenu`, `MenuRow` | 15, 83 | `S.Menu`, `S.MenuItem`; danger rows with `styleName: "dangerMenuItem"` |
| `NocturneTooltip` | 16 | `S.ToolTip` |
| `EdgeScrollBar` | | `C.ScrollBar` |
| `ToggleSwitch`, `ChoiceSetting`, `SliderSetting`, `NumberSetting`, `TextSetting` | 17, 5, 1, … | `SettingRow` holding `C.Switch`, `C.ComboBox` or `C.SegmentedButton`, `C.Slider`, `C.NumberField`, `C.TextField` |
| `CheckRow` | 3 | `C.CheckBox` in a row |
| `SectionLabel`, `ViewHeader` | | `C.Label` with `title`, `heading` and `pageTitle` |
| `Toast` | | A `toast` kind |

[theme.md](theme.md#what-differs-from-nocturne-on-purpose) lists where Quilt's controls differ from Nocturne's (the focus ring, 50% when disabled, a few heights). Decide each one once, in the Look, while converting this area: keep Quilt's behaviour or style it to match.

**6.2 Playback** (`components/playback/`). `PlayerBar` gets the `playButton` kind and a `transportButton` kind for previous, next and the backing track. `SeekBar` and `VolumeControl` are built from parts named `seekTrack`, `seekFill` and `seekThumb`, falling back to Quilt's slider kinds and keeping their own behaviour, such as the groove growing under the pointer. `EqualizerBars`, `LyricsPane` and `ArtworkPane` read Quilt's roles and text styles.

**6.3 Shell and dock** (`components/shell/`, `components/docking/`). `NavRail` draws `S.Part { name: "sidebar" }`. Then `PanelChrome` and `DockShell`.

**6.4 Track lists** (`components/tracks/`). Measure before converting: time delegate creation and scrolling with the `speed` tests (`tests/speed.py`) before and after converting one row type, icons included. If a part in every row costs too much, draw hover and selection with one part per list, as the list's highlight. `TrackTable.qml` is 3,017 lines; convert it over several commits, header and cells separately.

**6.5 Library, home, search, chips, artwork, editing and importing.** Mostly cards, tiles and chips: each card or chip surface becomes a kind (`card`, `tile`, `chip`), and its text a text style. Artwork corners come from an `artwork` kind's radius.

**6.6 Dialogs** (`components/dialogs/`). A `dialog` kind for the frame, and the `scrim` role for the shade behind, which Quilt's window now draws for any modal popup. Their buttons and fields are already converted.

**6.7 Views** (`views/`). By now mostly text and spacing. On the Appearance tab, draw each mode preview inside an item with `S.ThemeScope.dark` set to that mode, and read its palette: the previews then show each mode's real colours, and the three literals go.

**Done when** the list of files still reading `Theme.` is empty, the pictures match phase 1's apart from the differences decided in 6.1, and the speed tests pass.

### Phase 7: retire the old QML

1. Delete `Nocturne/Theme.qml`, `Icon.qml`, `Icons.qml`, `IconButton.qml`, `Pill.qml`, `NocturneTooltip.qml` and `EdgeScrollBar.qml`, and the wrappers from 6.1 once nothing calls them. `Nocturne/` now holds only the theme.
2. Delete the parity test; with one source there is nothing left to compare.
3. Add the guards (below), including loading the GUI under `Quilt.Themes.Soft` and `Quilt.Themes.Bauhaus`, which Kroma's Quilt runtime already includes.
4. Move "Where to change what" into `Nocturne/README.md`, with a short note on adding a kind, a text style, a colour and an icon.
5. Update the docs: rewrite `docs/quilt/theme.md` as the guide to the Nocturne theme; change the decision rows in `docs/quilt/README.md` and the ownership table in `docs/quilt/01-how-the-two-fit.md`; update gui/nocturne/README.md and gui/nocturne/components/README.md; extend the showcase, gui/nocturne/previews/QuiltShowcase.qml, with every kind, text style and icon; and run `scripts/check-docs`.

**Done when** the guards pass and nothing in the GUI mentions `Theme.` except `S.Theme` in `Appearance`.

### Phase 8: name the GUI package

> **Overtaken.** There is no package left to name. The steps are kept as a list of what a product rename would still have to look after, above all step 3.

Nocturne now names only the theme, so the package needs a name of its own. Choose it before starting; this phase is independent of the others and can wait.

1. Rename the gui/nocturne/ folder and the `name`, `title` and `description` in its `gui.json`.
2. Change OFFICIAL_GUI_NAME in app/gui/gui_paths.py, the checks of the package's name and of `nocturneDock` in `app/smoke.py`, scripts/build-gui, `scripts/preview-quilt`, `.github/workflows/release.yml`, the 72 test files that mention the name, and the docs.
3. Look after existing installs. Settings and session values are stored under the GUI package's name (`app/viewmodels/settings_view_model.py`), so without help the accent, sort orders, window size and saved workspaces would all be lost. The host copies the old name's settings and session values to the new name once, the resolver treats a stored choice of `nocturne` as the new name, and the new bundle replaces `nocturne.kpi` in the vault.

**Done when** an install that last ran the old package opens the new one with every setting and workspace intact.

---

## Converting one file

1. Add `import Quilt.Style as S` (and `import Quilt.Controls as C` if it uses Quilt's controls) and, on the root, `readonly property S.ThemeInstance theme: S.ThemeScope.instance`. Always import Quilt under a name: it has a `Theme`, an `Icon`, a `Menu` and a `ToolTip` of its own.
2. Swap the old controls for Quilt's, as in the table in 6.1.
3. Turn each `Text` into a `C.Label` with a `textStyle`. Use the nearest style; if none is close and the combination appears in two or more files, add one. Never set the family or size by hand. Where the colour follows a state, such as a selected row, set `color` from the part's `ink`.
4. Turn a surface with states into an `S.Part` with a `name`, and a `kind` for other themes to fall back to. Add a style file if the kind is new. The content takes `ink` and `squish` from the part. A fill without states reads `theme.palette`.
5. Deal with each `Theme.alpha`. A hover or pressed colour belongs in the part style's state. A colour that repeats becomes a role in `NocturneColors.qml`, drawn by a kind. A true one-off can stay as `theme.alpha` on a Quilt role, with a comment saying what it is.
6. Read durations from `theme.motion`, and drop the `reducedMotion ? 0 :` around them.
7. Translate any other `Theme.` read with the name map. If it leads to `look.tokens`, the component needs a named kind or text style instead.
8. Drop `import Nocturne`: no component imports the theme.
9. Check: no `Theme.` left in the file, its tests pass, and its pictures match.

While an area is half converted, a file can read both `Theme.` (the facade) and `theme.` (its own property). They differ only in the capital letter, so finish an area before starting the next.

---

## Guards

Tests that keep the rules true once they are, added in the phase shown.

| Guard | From phase |
|---|---|
| A component loaded on its own gets Nocturne's colours, so the theme is in place before anything draws | 1 |
| `Theme.prefs` appears nowhere | 2 |
| Every `S.Part` `name` and every `textStyle` used in the GUI is declared in `NocturneLook.qml`, and every icon name exists. A misspelt name otherwise falls back without a warning | 3 |
| The spec's values equal the old Theme's | 3, deleted in 7 |
| Colour literals and `Qt.rgba` appear only in the theme's four colour files | 4 |
| The list of files still reading `Theme.` only shrinks | 6 |
| No component imports `Nocturne` or reads `tokens`; no `Theme.` read, numeric `font.pixelSize` or plain `Text` in the GUI | 7 |
| The GUI loads without warnings under Soft and Bauhaus | 7 |
| The showcase shows every kind, text style and icon | 7 |

---

## Risks

| Risk | What handles it |
|---|---|
| A change of look slips in across 125 files | The parity test, the reference pictures at every phase, and one area per commit |
| A name means one thing in Nocturne and another in Quilt | The name map; a Quilt name is never reused with a Nocturne meaning |
| A misspelt kind, text style or icon falls back quietly | The declared-names guard |
| A test loads a component with no theme set, and it draws unstyled without failing | The themed test engine from phase 1, and its test |
| Without Quilt there is no GUI at all | Intended. The release ships Quilt, CI installs it, and `scripts/smoke-quilt` checks the package. `app/main.py` already tells the user how to install it when the import fails |
| Shapes cost more than Nocturne's cached icon images, and a part in every row adds up | Measured with the speed tests before 6.4. A list can draw hover and selection with one part; if icons are the cost, Quilt's `Icon` can cache its drawing, which is a Quilt fix |
| The frameless window loses native snapping or maximising | `app/gui/native_window.py` and the window tests in phase 5 |
| Quilt's controls behave a little differently from Nocturne's | Each difference decided once, in the Look, during 6.1 |
| New Quilt roles leave a bundled theme without a value | 0a gives every bundled theme values, and Quilt's contrast checks cover `success` |
| The theme is freed before the controls reading it, and closing crashes | The specs live in the `Appearance` singleton |
| A palette filled in late leaves text black | `dark: NocturneDark { }` and `light: NocturneLight { }` declared inline in `Nocturne.qml` |
| The new singletons are registered too late | The rule `Theme.qml` already follows: `register_settings_singleton()` and `_register_qml_types()` before the first engine |
| Renaming the package loses listeners' settings | The one-time copy in phase 8 |
| A prerelease Quilt ships | The release guard below |

---

## Before Kroma's release

1. Merge Quilt's `unstable` into its `main` and release `v1.1.0`, with no suffix.
2. In Kroma, run `scripts/fetch-quilt --update v1.1.0` and commit the lock.
3. Add a step to `.github/workflows/release.yml` that fails when the tag in `packaging/quilt/quilt.lock.json` contains a hyphen, so a development pin cannot reach a release.
