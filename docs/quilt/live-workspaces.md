# Live workspaces for Kroma Player

Design proposal for Nocturne · December 2026 · No runtime changes

## What a listener should experience

On first launch, see Home, the navigation rail and the player. Click Albums, open a record and press Play. No docking knowledge required. Later, open Queue beside the album, then click Artists. **Artists replaces the album. Queue stays put.** That prediction is the most important test of the design.

```text
First launch                          After opening Queue beside Albums
┌───────────────────────────────┐     ┌──────────────────────────────────────────┐
│  ‹  ›   Search     Workspaces │     │  ‹  ›   Search                Workspaces │
├─────────┬─────────────────────┤     ├─────────┬─────────────────┬──────────────┤
│ Home  ● │ Home            ··· │     │ Home    │ Albums      ··· │ Queue   ··· ×│
│ Albums  │                     │     │ Albums ●│                 │              │
│ Artists │   Recently played   │     │ Artists │   Album grid    │   Up next    │
│ Queue   │                     │     │ Queue   │                 │              │
├─────────┴─────────────────────┤     ├─────────┴─────────────────┴──────────────┤
│ Cover   Track     ◀  ▶  ▶|    │     │ Cover   Track            ◀  ▶  ▶|        │
└───────────────────────────────┘     └──────────────────────────────────────────┘
```

The rail stays on the left and can still collapse to icons. Playback stays at the bottom. Neither can be closed, moved or detached. Keep search, history and Workspaces in the title bar. Restore the last working layout on subsequent launches. Reset layout restores the single group and preserves the current page and playback. Home is the fresh start.

## Where navigation goes

Use one **main tab** for ordinary navigation. It can move between groups in the main window. Show a small rail symbol beside its title when there are multiple panels, with an accessible description, “Navigation opens here.” Keep it in the main window and omit its close button. This is the one deliberate constraint inside the canvas to test. It gives the rail a predictable destination even after clicking Lyrics or editing a playlist. If people repeatedly expect the focused group to change, compare a variant that lets them choose “Open navigation here” on another group.

- A rail click raises the main tab and changes its page. Highlight its route in the rail. Search and title-bar Back/Forward belong to that tab. Browsing inside a companion keeps its own history, selection and scroll. Selecting tracks still drives Details from the last list used.
- For a single shared view such as Queue already open separately, raise it where it lives. Leave the main route and history intact. If Queue is currently in Main and the listener opens it beside Main, transfer it and restore Main's previous page or Home. Never leave an empty borrowed view.
- Ctrl+click a destination or pinned item to **Open beside**. Split to the right of Main if both sides fit. Otherwise open a selected tab in Main's group and briefly explain why. Offer **Open as tab**, **Open beside** and **Open in new window** in the destination menu. Show Ctrl+click there. A new OS window is an explicit choice so a comparison stays visible on the same screen.
- Allow independent copies of browsing destinations. Move an existing singleton on an explicit placement request. Keep one live editor per record and raise it for repeat requests. Keep application settings and commands as actions. Inventory the actual rail entries before enabling placement for each.
- Give rail items a visible menu affordance on hover or keyboard focus, plus right-click and Shift+F10. Keep an always-visible **Add panel** entry in Workspaces for discovery and touch. Include Details, Lyrics and Artwork there.

## Moving, closing and recovering

| Gesture | Result |
|---|---|
| Drag a rail item | Preview a new panel. Commit only on release. Suppress the ordinary click after crossing the platform drag threshold. |
| Drag a tab or a title grip | Move that panel. Never start a layout drag from a song, artwork, text selection or empty page background. |
| Drop at an edge | Preview the actual split rectangle and label the side. Disable splits below the two content minima. |
| Drop in the center or on a strip | Add a tab, with an insertion marker on the strip. Keep the previous tab open. |
| Release beyond the window | Detach only after a clear “New window” preview. Prefer a valid target in another Kroma window. Escape, invalid releases and lost grabs cancel. |
| Click × on a companion | Close just that tab. Select its neighbor, remove an empty group and offer Undo. |
| Close a secondary window | Return its panels as tabs in the main window. Label the menu action “Return all to main window.” |

**Keep the default quiet.** For one tab, integrate the grip and menu into the existing page heading. Avoid a second row that repeats Home. With multiple tabs, show a persistent compact strip with text labels, an active underline, focus outline and overflow list. Keep the active tab visible. Use a small × glyph with a generous hit area on the active companion. Inactive tabs have Close in their menu. Avoid shifting labels on hover. Use one keyboard stop per strip, arrows and Home/End to navigate, Enter/Space to activate if loading is slow. Restore focus to visible content after closing or moving.

**Keep resizing safe.** Normal splits stop at their minima. Prototype pull-to-hide first on a lone Details panel at the edge using the existing resistance and reopen gesture. Show “Release to hide Details” beyond the threshold, allow reversal and Escape, and commit only on release. Never hide a group, draft or panel because the OS resized a window. Compare with × alone before extending this gesture. For cramped existing layouts, offer **Stack as tabs** and keep controls accessible through responsive content and scrolling. Do not silently rewrite a saved split.

**Make every placement possible without dragging.** The panel menu offers Move to group, Split, Move left/right within a strip, Move to window, Return and Close as applicable. Name groups by visible content and highlight the prospective target. Give dividers keyboard steps and a menu of proportions. Retain Ctrl+B and Ctrl+I. Check existing key assignments before adding accelerators.

**Replace Done/Cancel with recovery.** Workspaces offers Undo layout change, Add panel, saved layouts, Save as, Update, Manage and Reset. Treat one completed gesture as one change. Keep a bounded in-memory history of layout changes, independent of text undo and navigation. Undo restores placement without rewinding playback or discarding newer edits. Preserve the existing working copy, explicit named updates and Back to unsaved layout across restart. Never serialize drafts into layout data.

## Evidence and uncertainty

- In [Findlater and McGrenere's CHI study](https://www.cs.ubc.ca/labs/edapt/papers/findlater2004.pdf), 15 of 27 participants preferred user-customizable menus. Static menus were faster than automatically adapting ones. This favors a stable starting point and voluntary customization. The experiment involved menus, so it cannot establish which panel should receive navigation.
- [W3C guidance on dragging](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html) explains why a click-based alternative matters even with keyboard support. Use that principle for the placement menus and divider presets.
- [The W3C tabs pattern](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/) informs keyboard focus and activation. Apply the behavior with native Qt accessibility roles and test with a screen reader.
- The main tab, Ctrl+click placement and pull-to-hide scope are Kroma-specific hypotheses. No listener study has been run for this proposal.

## Implementation order

Start from the [current shell guide](shell/README.md). Quilt is already the default. The existing implementation has named workspaces, eight browse slots for artists, albums and playlists, and opt-in detached Lyrics and Artwork. Preserve the fixed fallback throughout.

1. **Prototype one journey.** In the dock preview, use Home, Albums, Artists, Queue and Details. Build the two states above, including a narrow 940 × 600 case. Compare a stable main tab with focused-group navigation after interacting with Queue. Test the close gesture separately. Decide the routing rule before expanding page coverage.
2. **Separate the rail and migrate layouts.** Move the rail host and resize handle outside Quilt in [main.qml](../../gui/nocturne/main.qml) and [DockShell.qml](../../gui/nocturne/components/docking/DockShell.qml). Keep Quilt responsible for central geometry. In [Workspace.js](../../gui/nocturne/components/docking/Workspace.js), version the Nocturne envelope independently of Quilt. Convert old trees by extracting Navigation, collapsing empty branches, normalizing weights and repairing active tabs. Map hidden Navigation to collapsed. Preserve widths, Main, browse IDs and window assignments. Convert built-ins, session, unsaved recovery and named copies. Validate before writing, retain original data for rollback and isolate invalid entries. Test old grouped, closed and floating fixtures and a second restore.
3. **Enable live changes behind a development switch.** Replace edit gates in DockShell and [WorkspaceActions.qml](../../gui/nocturne/components/shell/WorkspaceActions.qml) with per-panel permissions. Implement undo and cancellation before removing Customize Layout. Reuse settled session writes and [WorkspaceStore.qml](../../gui/nocturne/components/docking/WorkspaceStore.qml). Never persist a preview. Verify reset, restart, named updates and undo after closing the last companion. Keep generic drag targets and split constraints in Quilt, with Kroma policy in Nocturne.
4. **Connect the rail and expand content.** Route placement requests from [NavRail.qml](../../gui/nocturne/components/shell/NavRail.qml) through one coordinator. Start with Queue and pinned records using existing hosts. Then add independent library routes one at a time. Audit shared view models before creating second instances. Keep playback and library data shared, scope route state to each panel and pause hidden rendering. At the browse limit explain how to free a slot. Test concurrent selections, missing records, editor ownership and keyboard routing.
5. **Graduate detached windows by panel type.** Reuse Quilt DockWindow and its return policy. Begin with Lyrics and Artwork under `--quilt-windows`. Add Queue, Details and browsing only after menus, dialogs, focus, selection and shortcuts work in the owning window. Secondary windows get native frames and panel controls only. Test X11, Wayland and Windows, mixed scaling, monitor removal, restart and quitting with live drafts. Keep unverified types docked. Provide a menu route when a compositor prevents drag-out.
6. **Roll out after regression checks.** Extend the existing Quilt shell, docking, workspace, music, browse, window and tab navigation tests. Run the compiled shell smoke test. Compare launch, idle, drag frame times, hidden-panel work and memory after repeated open/close cycles against the [existing measurements](shell/README.md) on matching hardware. Check keyboard-only, reduced motion, high contrast and screen reader use. Release live docking independently of pop-outs if desktop checks are still pending.

## First usability round

Recruit six people for a formative round, split between everyday listeners and people who organize large libraries. Alternate prototype order. Give goals without naming gestures. Record first attempts, assistance, unintended moves, lost context and recovery. Ask where the next page will appear before the participant clicks.

1. Play an album, then find another artist while it plays.
2. Keep upcoming songs visible while browsing. Select a queued song, then open Albums.
3. Put Lyrics and Queue in the same space, switch between them and recover a closed panel.
4. Move Lyrics to a second display, then bring it back. Repeat placement without dragging.
5. Save a layout, change it, restart and recover the named version.

Use these provisional release gates for the prototype. All six should complete ordinary playback without layout help or accidental rearrangement. At least five should independently open Queue alongside browsing and predict the next rail click. Investigate every lost draft, unreachable panel or unintended close before proceeding. If people miss placement commands, revise their visibility before adding onboarding. Repeat with new participants after changes. These are decision thresholds for iteration, not population estimates.

## Try the phase 1 prototype

With Quilt staged, run `.venv/bin/python scripts/preview-quilt --live` from the project root. Add `--capture /tmp/kroma-live` to exercise the sample journey offscreen and save six screenshots.

Click Albums, Ctrl+click Queue, select a queued track and click Artists. Repeat after Reset with the navigation toggle set to Focused panel. Double-click a tile to simulate playback. Drag Details from the rail to the right edge of a single Home view, then pull the divider toward the right edge to dismiss it. Try Undo layout. Drag a rail item to the middle of a panel to stack tabs.

The fixture uses eight fictional tracks and temporary layouts. It exposes Quilt's tab strips when companions are open so you can try dragging panels. Named saves, actual audio, independent browsing histories and full window recovery belong to subsequent phases.
