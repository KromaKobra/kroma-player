# Quilt in Kroma

[Quilt](https://github.com/KromaKobra/quilt) is the framework Kroma's window, panels and controls are built on. Nocturne is the Quilt theme it wears.

| Read | To |
|---|---|
| [Workspace guide](shell/README.md) | See how panels, windows and workspaces behave, and which file owns what |
| [Native modules](native.md) | Install, update or build Quilt |
| [Theme](theme.md) | Use or change the Nocturne theme |
| [Implementation notes](implementation-notes.md) | Change the code behind panels, windows or the editor |
| [Docking preview](docking.md) | Try Quilt's docking without the player |

The [decisions](../architecture/decisions/README.md) from 0019 on have the reasons.

## Who owns what

| Concern | Owner | Notes |
|---|---|---|
| The window and its title bar | **Quilt** (`C.ApplicationWindow`, `C.TitleBar`) | `gui/main.qml`; the native frame repair stays in `app/gui/native_window.py` |
| Panel arrangement: split, resize, windows | **Quilt** (`DockArea`, `DockPanel`) | Kroma's dock shell is `components/docking/DockShell.qml` |
| The split lines between panels, and their limits | **Quilt** (`SplitHandles`, `LayoutTree.js`) | The navigation rail stays outside the dock and uses `gui/components/controls/ElasticResizeHandle.qml` |
| Saving and restoring the arrangement | **Quilt** produces/consumes the JSON; **Kroma** stores it through `settingsVM` | See [storage](shell/README.md#storage-and-going-back) |
| Buttons, fields, menus, tooltips, scroll bars, icons | **Quilt** (`Quilt.Controls`, `Quilt.Style`) | Kroma has no controls of its own that duplicate them |
| Colours, fonts, sizes, timings, glyphs, how each kind of part looks | **Nocturne**, a Quilt theme (`gui/Nocturne/`) | Its [guide](../../gui/Nocturne/README.md) says where to change what |
| The listener's choices: mode, accent, following the artwork, ambient, reduced motion | **Kroma** (`gui/App/Appearance.qml`) | Hands Nocturne to Quilt's `S.Theme`, one way |
| The player bar | **Kroma** (`components/playback/PlayerBar.qml`) | The window's footer, outside the `DockArea` |
| Which page is showing, history, editors | **Kroma** (`RouteScope`, `LiveRoutes`, `NavigationHistory`) | |
| Everything a view draws, every view model it talks to | **Kroma** | Built from Quilt's controls and parts, in Quilt's roles |

The rule that keeps this clean: **Quilt never imports Nocturne, and Kroma's
components never import Nocturne either.** Components read Quilt's roles
through `S.ThemeScope.instance` and name a kind of part or a text style for
anything only Nocturne draws. Only `App/Appearance.qml` imports the theme, so
the GUI loads under any other Quilt theme; `tests/test_theme_guards.py` checks
it under Soft and Bauhaus.

```mermaid
flowchart TB
  subgraph pkg["gui/"]
    main["main.qml<br/><i>C.ApplicationWindow, dock shell, player bar</i>"]
    appearance["App/Appearance<br/><i>the listener's choices</i>"]
    views["views/ and components/<br/><i>read S.ThemeScope.instance</i>"]
    noct["Nocturne/<br/><i>the Quilt theme</i>"]
  end
  subgraph quilt["Quilt (native modules)"]
    dock["Quilt<br/><i>DockArea, DockPanel</i>"]
    style["Quilt.Style, Quilt.Controls<br/><i>Theme, parts, controls, icons</i>"]
  end
  main --> dock
  main --> views
  appearance --> noct
  appearance --> style
  views --> style
  dock --> style
```

## Two facts about Quilt that matter here

- **A panel is created once and given a new parent, never made again.** What is inside keeps its scroll position, model and bindings when the panel moves, even to another window.
- **Quilt owns each panel's `visible`, `parent` and geometry.** Never bind or set those on a `DockPanel`.
