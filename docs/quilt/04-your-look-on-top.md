# Your look on top

> **Historical.** The theme that was built is described in [theme.md](theme.md). The code below uses an older Quilt API and will not load.

Read this to make Quilt's chrome — tab strips, split lines, drop previews, the
tab menu — look like Nocturne, and to keep it looking like Nocturne when the
user changes accent, mode or motion settings.

**Prerequisites:** [Building the dock shell](03-building-the-dock-shell.md).
Quilt's side of this is documented in `quilt/docs/try-themes-and-layouts.md`
(theme specs and painters) and `quilt/docs/visual-design.md` (what each token
is for).

---

## Three levers, from coarse to fine

Quilt gives three ways to change how docking looks. Nocturne uses all three,
each for what it is good at.

| Lever | Scope | Use it for | Lives in |
|---|---|---|---|
| **A theme spec** (`QS.ThemeSpec`) assigned to `QS.Theme.spec` | Everything Quilt draws, app-wide | Colours, fonts, radii, timings: the bridge from Nocturne's tokens | `components/shell/QuiltTheme.qml` |
| **The area's `DockStyle`** (`dock.style.*`) | Docking only, this dock | Docking-specific choices: transparent surfaces, the 1 px gap, tab-strip height | `main.qml`, on `Q.DockArea` |
| **Painters** (`spec.skins.<slot>`) | One kind of part | Drawing a part a different *shape*, not just a different colour: Nocturne's tab marker | `components/shell/QuiltTheme.qml` |

And one thing Quilt does not provide, which Nocturne adds itself: hairlines
between panels (`components/shell/PanelDividers.qml`).

---

## One source of truth

There are two `Theme` singletons in the package: Nocturne's
(`gui/nocturne/Nocturne/Theme.qml`, the truth for every colour, size and
duration), and Quilt's (`QS.Theme`, which docking reads). The rule:

> **Nocturne's `Theme` is never written from Quilt's side. Quilt's `Theme` is
> only ever bound to Nocturne's.**

So every change that already works — picking an accent, following the
artwork's colours, switching to light, turning on reduced motion — flows into
the docking chrome with no extra code, because each Quilt token is a binding
on the corresponding Nocturne token.

### The bridge: `components/shell/QuiltTheme.qml`

A non-visual file, instantiated once in `main.qml` (`QuiltTheme { }`, before
the `Q.DockArea`). It defines a theme spec whose every value is a Nocturne
token, makes it Quilt's current theme, and forwards the two switches that are
not colours.

```qml
import QtQuick
import Nocturne
import Quilt.Style as QS

// Quilt's chrome in Nocturne's tokens. One way only: Nocturne's Theme is the
// truth, and nothing here writes to it. Every value is a binding, so an accent
// change, the artwork palette, light/dark and reduced motion reach the tab
// strips and split lines the moment they reach the rest of the interface.
QtObject {
    id: bridge

    readonly property QS.ThemeSpec spec: QS.ThemeSpec {
        name: "Nocturne"
        modes: QS.ThemeSpec.Both

        // Surfaces. Docked panels are transparent (see DockStyle below), so
        // these reach Quilt's popups — the tab menu and tooltips — more than
        // the panels themselves.
        canvas: "transparent"
        surface: Theme.panelBg
        raised: Theme.menuBg
        control: Theme.card
        controlHover: Theme.alpha(Theme.text, 0.06)
        controlFill: Theme.raised
        border: Theme.line
        shadow: Theme.scrim

        // Text
        text: Theme.text
        textSecondary: Theme.dim
        textTertiary: Theme.faint

        // Meaning
        accent: Theme.accent
        accentInk: Theme.accentInk
        error: Theme.danger
        warning: Theme.warning
        danger: Theme.closeHover
        dangerInk: Theme.closeHoverInk

        // Type: tabs use the title family and size.
        fontFamily: Theme.fontFamily
        fontFamilyTitle: Theme.fontFamily
        fontSize: Theme.fzSmall
        fontSizeSmall: Theme.fzTiny
        fontWeightStrong: Font.DemiBold
        textRenderType: Text.QtRendering

        // Shape and motion
        radius: Theme.radius
        controlRadius: Theme.radiusSm
        durationFast: Theme.fast
        duration: Theme.normal
        durationLayout: Theme.normal
        easing: Theme.easing

        // skins.tab: see "Painters" below
    }

    property Binding _spec: Binding { target: QS.Theme; property: "spec"; value: bridge.spec }
    property Binding _dark: Binding { target: QS.Theme; property: "dark"; value: !Theme.isLight }
    property Binding _motion: Binding {
        target: QS.Theme; property: "reduceMotion"; value: Theme.prefs.reducedMotion
    }
}
```

Notes on the choices:

- **Colours ignore `dark`.** A Quilt spec usually writes `dark ? a : b`.
  Nocturne's tokens are already resolved for the current mode (`Theme.isLight`
  picks the tone table), so the spec binds to the resolved value and the
  `dark` Quilt passes down is unused. `QS.Theme.dark` is still forwarded,
  because Quilt derives a few tokens from it (`rowHover`, `selection`).
- **`modes: Both`**, so Quilt never forces a mode back onto the app.
- **`textRenderType: Text.QtRendering`** matches Nocturne, which leaves every
  `Text` at Qt's default (`QtRendering`); Quilt defaults to native rendering,
  and the two side by side read as two slightly different typefaces.
- **`Binding` rather than assignment** for `spec`, `dark` and
  `reduceMotion`: an assignment would replace Quilt's own binding for good
  (Quilt's architecture document explains this), and a `Binding` hands it
  back if the bridge is ever destroyed — for example in a test that loads
  only part of the shell.

### Token map

| Quilt token | Nocturne token | What it paints in docking |
|---|---|---|
| `accent` | `Theme.accent` | The active panel's tab underline, the drop preview, a hovered split line |
| `text` | `Theme.text` | The current tab's title |
| `textSecondary` | `Theme.dim` | Other tabs' titles, panel button glyphs |
| `textTertiary` | `Theme.faint` | The current-tab underline of a panel that is not active |
| `border` | `Theme.line` | The hairline under a tab strip |
| `raised`, `border`, `shadow` | `Theme.menuBg`, `Theme.line`, `Theme.scrim` | The tab context menu, tooltips |
| `controlHover` | text at 6 % | Behind a hovered tab-strip button |
| `danger`, `dangerInk` | `Theme.closeHover`, `Theme.closeHoverInk` | The ✕ on a hovered tab — the same red as the window's close button |
| `durationLayout` | `Theme.normal` | Panels animating to new places after a drop |
| `fontFamilyTitle`, `fontSize` | `Theme.fontFamily`, `Theme.fzSmall` | Tab titles |

Quilt's `tst_chrome.qml` checks contrast for *Quilt's* palettes. Nothing
checks this mapping; the pairs above reuse pairs Nocturne already draws
(title text on panels, menu text on menus), so they meet whatever Nocturne
meets.

---

## The dock's own style

`DockStyle` defaults to the theme's tokens, so after the bridge most of it is
already right. What remains are the docking-only choices, set on the area in
`main.qml`:

```qml
Q.DockArea {
    style.background: "transparent"   // the ambient backdrop shows through the gaps
    style.panel: "transparent"        // and through every panel by default
    style.tabBar: "transparent"       // the strip is part of the panel's material
    style.gap: 1                      // a 1 px seam, drawn by PanelDividers
    style.radius: 0                   // panels meet edge to edge, as the sidebars do today
    style.border: Theme.lineSoft      // a quieter rule under tab strips
    style.buttonsOnHover: true        // pop-out / maximize / close only when wanted
    // …
}
```

### Why everything is transparent

Nocturne's identity is the blurred artwork behind the whole window
(`AmbientBackdrop`), seen through translucent sidebars
(`gui/nocturne/components/shell/SidebarSurface.qml`) and directly behind the
page. If any layer Quilt draws were opaque, the backdrop would vanish behind
it. So:

- the area's background is transparent;
- each panel's `background` is transparent (set per panel in step 3–5 of
  [the shell](03-building-the-dock-shell.md), and as the style default);
- the panels that should look like sidebars draw their own `SidebarSurface`
  as their first child, exactly the material they use today.

A side effect worth knowing: Quilt draws small "corner caps" in the area
background colour to round panels against an opaque background. It skips them
when the background is not fully opaque (`style.background.a === 1` in
`DockStack.qml`), so with a transparent background and `radius: 0` there is
nothing to fight.

### A sidebar material that follows the panel, not the slot

Today the left sidebar and the right sidebar are material, and the page is
not. With a dock, a panel can move: the details panel might be dragged under
the page or tabbed with it. The material is drawn *by the content* (the
`SidebarSurface` inside the `details` panel), so it travels with the panel and
is always right, wherever the panel goes. That is why it is not done with a
`skins.panel` painter, which would paint every panel the same.

---

## Hairlines between panels

Today the boundary between a sidebar and the page is a 1 px rule in
`Theme.line` (or `Theme.lineSoft` with the backdrop off), drawn by each
`SidebarSurface` in `main.qml`. With a dock the boundaries are wherever the
user puts them, so they have to be drawn from the layout.

Quilt computes every gap between panels as a *handle* rectangle, in
`dock.geometry.handles`, keyed `"splitId:index"`, each
`{ x, y, width, height, horizontal }`. With `style.gap: 1` each handle is
exactly the 1 px seam. `components/shell/PanelDividers.qml` paints them:

```qml
import QtQuick
import Nocturne

// The 1 px rules between docked panels, where SidebarSurface used to draw
// them. Reads Quilt's computed handle rectangles, so it follows every drop,
// resize and close without being told. Sits *behind* the dock: the dock is
// transparent and its panels never cover a seam, so the rules show only
// there — under Quilt's split-line highlight and drop preview, not over them.
Item {
    id: root
    required property Item dock

    Repeater {
        model: root.dock ? Object.keys(root.dock.geometry.handles) : []
        delegate: Rectangle {
            required property string modelData
            readonly property var h: root.dock.geometry.handles[modelData]
            x: h ? h.x : 0
            y: h ? h.y : 0
            width: h ? Math.max(1, h.width) : 0
            height: h ? Math.max(1, h.height) : 0
            color: Theme.prefs.ambient ? Theme.line : Theme.lineSoft
        }
    }
}
```

Declare it in `main.qml` as a sibling of the dock, immediately **before** it,
and give it the dock's rectangle:

```qml
PanelDividers { dock: dock; anchors.fill: dock }
Q.DockArea { id: dock /* … */ }
```

It cannot go *inside* the `Q.DockArea`: the area's default property is
`list<DockPanel>`, so any other child is a type error at load. Because it
fills the same rectangle, the handle coordinates need no mapping.

`geometry` is a public property of `DockArea` but not in Quilt's API
reference; promote it (or add a `style.divider` colour that Quilt draws
itself) upstream — see
[the list](06-rollout-and-testing.md#changes-worth-making-upstream-in-quilt).
The split lines' own hover highlight (in `accent`) still draws on top, so
hovering a seam shows the whole line that will move, in Nocturne's accent.

---

## Painters: a tab marker that is Nocturne's

Tokens change colours. Quilt's tab marker is a 2 px underline; Nocturne
marks a chosen option with a soft accent fill (`Theme.accentSoft`, as on the
theme-mode cards in Appearance settings). A painter in the `tab` slot draws
that instead. It lives in
the spec, so add to `QuiltTheme.qml`:

```qml
readonly property QS.ThemeSpec spec: QS.ThemeSpec {
    // … tokens as above …
    skins.tab: Component {
        Rectangle {
            // The painter is created as the TabFace's direct child.
            readonly property QS.TabFace host: parent as QS.TabFace
            anchors.fill: parent
            anchors.margins: 4
            radius: height / 2
            visible: !!host && host.current
            color: host && host.active ? Theme.accentSoft : Theme.alpha(Theme.text, 0.05)
            Behavior on color { ColorAnimation { duration: QS.Theme.duration } }
        }
    }
}
```

The painter rules from `quilt/docs/try-themes-and-layouts.md` apply: read the
host, never write it; don't resize it or take input (Quilt creates painters
with `enabled: false`); animate only with the theme's durations, which
`reduceMotion` sets to 0. Here the host offers `current`, `active`,
`hovered`, `inset` and `ink`.

Other slots Nocturne may want later, in order of payoff:

| Slot | Part | Nocturne idea |
|---|---|---|
| `popup` | The tab context menu, Quilt's tooltips | Nocturne's menu card: `Theme.menuBg`, `Theme.radius`, its shadow |
| `toolTip` | Tooltips on panel buttons | `NocturneTooltip`'s look |
| `rule` | The line under a tab strip | Nothing, if `style.border` is enough |

Quilt's panel-button glyphs (close, pop out, maximize, restore) are stroked
on a 12-unit grid; Nocturne's icons are filled paths. If they look foreign,
the spec's `icons` map replaces a glyph by name with your own path, and
`iconStrokeWidth` thickens Quilt's strokes to sit next to Nocturne's.

---

## The tab-strip question

This is the one place where "the GUI stays the same" and "Quilt as it is
today" disagree. **Every tab group in Quilt has a 32 px strip on top**: tabs
for a group, a title bar for a `tabbable: false` panel. It is how the user
grabs a panel. Nocturne has no such strips: the rail, the page and the details
panel start directly under the title bar.

Three answers, in the order to adopt them:

1. **Live with quiet strips (phase 2).** With the bridge and the painter above,
   a strip is transparent, uses Nocturne's type, and shows its buttons only on
   hover: the page gains a small heading that says where you are (the `main`
   panel's `title` is `viewLabels[viewIndex]`). The rail's strip is the least
   welcome, since the rail can't be moved anyway.

2. **Do not shrink the strip from Nocturne.** `style.tabHeight: 0` looks like
   the obvious switch, and it is untested in Quilt: only the tab row's
   `Flickable` clips, while a solo panel's title text, icon and the panel
   buttons are laid out in the strip unclipped, so expect them to draw over
   the content at zero height. It is also all-or-nothing: Quilt adds one
   `tabHeight` to every group's size limits, so there is no way to keep
   strips where a group has several tabs.

3. **Add "locked" and "edit layout" modes to Quilt (phase 3), and make locked
   the default.** One upstream addition — a `showTabs` switch on `DockStyle`
   — with this rule in `DockStack`:

   ```qml
   // A strip is needed to switch tabs, or to rearrange. Otherwise it is noise.
   readonly property bool showStrip: style.showTabs || panelIds.length > 1
   readonly property real stripHeight: showStrip ? style.tabHeight : 0
   ```

   Everywhere `DockStack` uses `style.tabHeight` it uses `stripHeight`, and
   `LayoutTree.js` asks the area for a per-stack strip height rather than
   reading one `tabHeight` from its options. Split lines keep working with no
   strips at all, because `SplitHandles` does not depend on them.

   Nocturne then binds `style.showTabs: layoutEditing`, where `layoutEditing`
   is a session-only toggle on the window (a title-bar button, a "Edit
   layout" item in the rail's footer, or Ctrl+Shift+L). Locked, the window
   looks exactly like today's Nocturne, and the seams can still be dragged.
   Editing, the strips slide in and panels can be dragged, tabbed and popped
   out. A group the user made with several tabs keeps its strip in both
   modes, so its tabs can always be switched.

   This is the answer to the original goal: **Nocturne's look by default, the
   flexibility one toggle away.**

---

## Fonts, scaling and accessibility

- Tab titles get Nocturne's family through `fontFamilyTitle`; size, weight
  and capitalisation through `fontSize`, `fontWeightStrong`,
  `titleCapitalization`. If tabs should read like Nocturne's small section
  headings, set `titleCapitalization: Font.AllUppercase` and
  `titleLetterSpacing: 0.6` in the spec.
- `reduceMotion` turns off Quilt's layout animations along with Nocturne's,
  because the bridge forwards `Theme.prefs.reducedMotion`.
- Quilt's tabs and panel buttons carry accessible names and are keyboard
  reachable; nothing in the bridge changes that.

---

## Where to go next

[Saving layouts and pop-out windows](05-layouts-and-windows.md).
