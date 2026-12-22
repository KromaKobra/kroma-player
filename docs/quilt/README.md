# Quilt as Nocturne's panel framework

> **Start with the [build guide](native.md) and [workspace guide](shell/README.md).** The [implementation notes](implementation-notes.md) cover live workspaces. There one tab is for browsing and the rest of the window is arranged around it, as the [main area plan](main-area-plan.md) set out. Any page can be in that tab, and the tab can be anywhere. The notes below are historical and describe a shell with a fixed main panel. Current Quilt.Style requires native Qt modules and shaders. The pure-QML vendoring instructions in this guide are obsolete. [theme.md](theme.md) describes the theme as built.

Read this if you want Kroma Player's interface to have **movable, resizable,
tabbable, pop-out panels** while still looking and behaving like Nocturne.

**Prerequisites:** [the interface](../architecture/03-components/interface.md)
(how it is loaded), and a rough idea of [how Nocturne is laid
out](../../gui/README.md#layout).

Documents 1 to 6 also predate [ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md). Where
they speak of a GUI package, a `.kpi`, `gui.json` or a GUI API version, that
system no longer exists.

**Reviewed against:** kroma-player `7cb6cfe` (GUI API 18, Qt 6.12) and the Quilt
repository at `13e5d53` ("quilt themes support"). In this folder, a path that
starts with `quilt/` means the root of the Quilt repository
(`~/Projects/code/quilt`), not this one.

---

## The idea in one paragraph

Quilt is a pure-QML docking layer: a `DockArea` lays out `DockPanel`s that the
user can drag, split, tab, resize, maximize and pop out into their own windows,
and it saves the arrangement as JSON. It never owns what a panel *shows*. So you
keep every Nocturne view, component, view-model binding and token exactly as
they are, and replace **only the hand-built shell in
`gui/main.qml`** — the anchors that pin the navigation rail to the left,
the view stack to the middle and the details panel to the right — with a
`DockArea` holding three panels. Quilt then provides the flexibility, and a
small theme bridge makes Quilt's chrome (tab strips, split lines, drop previews)
draw in Nocturne's colours, fonts and translucent material. Nothing in the
backend changes, the GUI API does not change, and the package stays one
self-contained `.kpi`.

```
 Today (hand-built shell)                     With Quilt (same look, flexible)
 ┌──────────────────────────────────────┐     ┌──────────────────────────────────────┐
 │ TitleBar                             │     │ TitleBar                     (fixed) │
 ├──────┬────────────────────┬──────────┤     ├══════════════════════════════════════┤
 │ Nav  │ view stack         │ Info     │     │ DockArea                             │
 │ Rail │ (FocusScope)       │ Panel    │     │ ┌──────┐┌──────────────┐┌──────────┐ │
 │      │                    │          │     │ │ nav  ││ main         ││ details  │ │
 │ own  │                    │ own      │     │ │panel ││ panel        ││ panel    │ │
 │spring│                    │ spring   │     │ └──────┘└──────────────┘└──────────┘ │
 ├──────┴────────────────────┴──────────┤     ├══════════════════════════════════════┤
 │ PlayerBar                            │     │ PlayerBar                    (fixed) │
 └──────────────────────────────────────┘     └──────────────────────────────────────┘
   AmbientBackdrop behind everything            AmbientBackdrop behind everything
```

---

## Reading order

| # | Document | What it answers |
|---|---|---|
| 1 | [How the two fit together](01-how-the-two-fit.md) | What Quilt owns, what Nocturne keeps, which parts become panels and why the router stays |
| 2 | [Vendoring Quilt into the package](02-vendoring-quilt.md) | Which folders to copy, how they get into the `.kpi`, import names, keeping the copy in sync |
| 3 | [Building the dock shell](03-building-the-dock-shell.md) | The new `main.qml`, step by step, with the code for every panel |
| 4 | [Your look on top](04-your-look-on-top.md) | Bridging Nocturne's `Theme` into Quilt's, transparent panels over the ambient backdrop, painters for tabs and panels |
| 5 | [Saving layouts and pop-out windows](05-layouts-and-windows.md) | Persisting through `settingsVM` instead of Quilt's autosave, and making pop-outs look like Nocturne |
| 6 | [Rollout, testing and risks](06-rollout-and-testing.md) | A phased plan with exit criteria, how to test it headless, and every known sharp edge |

If you only read one, read [3](03-building-the-dock-shell.md); if you only read
two, add [4](04-your-look-on-top.md).

---

## Decisions this folder makes for you

Each is argued in the document named; collected here so they can be disagreed
with in one place.

| Decision | Why | Where |
|---|---|---|
| Vendor `Quilt/` (docking + `Style/` only) inside the package | A GUI package must be self-contained; the bundle's root is already on the import path | [2](02-vendoring-quilt.md) |
| Always import Quilt **qualified** (`import Quilt as Q`, `Quilt.Style as S`, `Quilt.Controls as C`) | Quilt has a `Theme`, `Icon`, `Menu` and `ToolTip` whose names collide with Qt's | [2](02-vendoring-quilt.md#name-collisions) |
| Title bar and player bar stay outside the dock | They are window chrome, not content; the title bar is the frameless drag region | [1](01-how-the-two-fit.md#what-becomes-a-panel) |
| The whole view stack is **one** panel at first | `navigate()` and its history, tabs and editors keep working untouched | [1](01-how-the-two-fit.md#why-the-router-stays) |
| Nocturne is a Quilt theme, and nothing else; Quilt's `S.Theme` is the only theme components read | One place to change a colour, the theme; the GUI still works under any other Quilt theme | [theme-migration.md](theme-migration.md), [theme.md](theme.md) |
| The listener's look choices live in `App/Appearance.qml`, which hands the theme to Quilt | A choice is not a colour; accents and artwork-following keep working | [theme.md](theme.md) |
| Layouts persist through `settingsVM.setSessionValue`, never Quilt's `autoSaveKey` | [ADR 0009](../architecture/decisions/0009-preferences-and-session-state-are-separate-files.md): a GUI keeps no settings of its own | [5](05-layouts-and-windows.md#saving-the-layout) |
| Pop-outs ship disabled in the first phase | They are the only part that touches the window manager and the Windows frameless repair | [6](06-rollout-and-testing.md) |
