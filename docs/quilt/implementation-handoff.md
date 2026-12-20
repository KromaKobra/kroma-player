# Implement live workspaces in Kroma Player

Implement this in the shipping Nocturne UI, including migration, cleanup, tests and documentation. Work through the stages below. A preview, a plan or a second optional shell does not complete the task.

## Authority and starting point

Start from the current checkout containing prototype 2 (commit `f10317d`). Preserve subsequent work. This brief supersedes conflicting older plans. Run `.venv/bin/python scripts/preview-quilt --live` and read [LivePreview.qml](../../gui/nocturne/previews/LivePreview.qml) for the interaction reference. [Design rationale](live-workspaces.md), [existing behavior](shell/README.md) and [build guide](native.md) provide context. The prototype's sample data, five fixed hosts, fake transport, blanket layout restores and hard-coded fit thresholds are disposable.

**No panel is privileged.** Reject designs that retain an invisible Main instance as the router, designate a replacement Main, or use last focus to decide what a rail click overwrites. Quilt's serialized `layout.main` names a window tree and remains valid. A required panel ID named `main` does not.

## Behavior to ship

- Keep the title bar, collapsible left rail and bottom transport outside Quilt. Only the central canvas docks. Keep Nocturne's visuals, accessibility preferences, artwork and real player. Start fresh on Home. Restore valid sessions including empty ones. Reset returns to Home without interrupting playback.
- Each view can close, move, stack and detach, including Home and the last view. An empty canvas offers a sidebar hint and accepts new views. Closing a view never stops the underlying player or cancels a background job.
- Rail click reveals an existing matching destination, including a hidden stack member or detached view. With no match, open in an empty canvas, replace the displayed view in a single group, or show explicit targets on multiple groups. Preserve other stack members. Escape or cancellation changes nothing. Visible views may all be highlighted. Keyboard focus still matters for typing, shortcuts and accessibility.
- Ctrl+click opens beside, asking for a target when ambiguous. Stack when a split cannot fit. Rail drag to an edge splits, center stacks. Drag a heading to move the existing instance. Show the actual target before commit. Never initiate a layout drag from track rows, selection, text or artwork. Offer keyboard and menu equivalents. Keep Ctrl+B and Ctrl+I.
- Render one heading per visible view. No tab strip. Only grouped views show sibling icons beside the heading, with accessible names, tooltips and a named menu when space is limited or icons are ambiguous. Keep the active view identifiable. Provide close and detach controls, and restore visible focus after switching or closing. Verify real drag targets and keyboard traversal with Quilt chrome hidden.
- Splits respect content minima. Only lone right-edge Details gets pull-to-hide, with release preview, reversal, Escape and reopen. Resizing a window never closes a view. The × closes only that view.
- Detached windows have no duplicate rail or transport. Closing a secondary window returns its views. Keep one playback session, route shortcuts once, and place dialogs and menus in their owner's window. Recover missing screens and respect Wayland placement. Retain the existing opt-in gate for unverified native behavior and report remaining verification.
- Changes are live. Remove Customize Layout, Done, Cancel and lock mode. Keep named workspaces in the title bar, including built-ins, save as, update, manage, reset and recovery of the last unsaved layout. Never overwrite a named preset by rearranging it. Provide bounded layout undo, one entry per completed structural gesture, independent of text undo. Never replay playback state or discard newer edits.

## Implementation sequence

1. **Capture behavior before deleting anything.** Run baseline tests. Inventory all routes in [MainPanel.qml](../../gui/nocturne/components/shell/MainPanel.qml), rail destinations, pins, search, title-bar actions, player links, editor transitions and shortcuts. For each, record identity, state owner, opening policy, close guard and test coverage. Capture representative v1 fixtures before changing the writer. Keep a short removal checklist in the implementation notes.
2. **Separate routing from presentation.** Move global commands and shared services out of MainPanel. Give each live panel a stable instance ID and a route descriptor separate from its title. Scope history, scroll, selection and filters to the relevant instance. Internal links navigate in their originating view unless explicitly opened elsewhere. Give global search an explicit destination. Expose history controls in the relevant view so their target is clear. Do not clone a singleton view model and assume it is independent.
3. **Port real views.** Cover Home, Now Playing, Queue, Search, Library modes, Playlists, artist/album/playlist records, Source, Listening history, Details, Lyrics and Artwork. Preserve Settings, Import, Backing tracks and all editors as reachable workflows. Reuse the existing independent browse models and limits. Keep one authoritative queue and editing session per record. Reveal an existing singleton or explicitly move it. Keep live edits through moves, undo and workspace changes. Honor existing unsaved-change guards on replacement, close and quit. Pause hidden rendering and release closed subscriptions.
4. **Replace the shell wiring.** Update [main.qml](../../gui/nocturne/main.qml), NavRail, TitleBar, WorkspaceActions and [DockShell.qml](../../gui/nocturne/components/docking/DockShell.qml). Centralize placement decisions. Quilt owns geometry, docking and native windows. Nocturne owns destinations, lifecycle and presentation. Reuse the existing Python/PySide6 bridge. If Quilt itself must change, make the pinned build reproduce it, including packaging and CI. A sibling checkout alone is insufficient.
5. **Migrate before enabling writes.** Update [Workspace.js](../../gui/nocturne/components/docking/Workspace.js) and [WorkspaceStore.qml](../../gui/nocturne/components/docking/WorkspaceStore.qml). Version Nocturne's envelope separately from Quilt's tree format. Keep session keys `window.workspace` and `window.workspace.unsaved` separate from preference `workspaces`. Inspect each actual schema. Convert built-ins too.
   - Extract legacy nav, preserve width and collapse, map hidden nav to collapsed. Resolve old Main using available route data, falling back to Home when absent. The v1 snapshot does not contain a complete Main history. Avoid duplicate singletons. Preserve valid groups, proportions, browse descriptors, windows and names. Repair active tabs and flatten empty branches.
   - Permit zero panels. Validate identities and references across all windows, then instantiate and register views before applying the tree. Handle deleted records, unknown versions and corrupt entries without losing unrelated layouts. Retain original data for rollback. Do not overwrite unreadable originals during fallback startup. Prove a second launch is stable.
   - Persist settled changes only, flush on shutdown before window teardown, and exclude transient gestures, drafts and media state. Use settingsVM and the existing session/preferences split.
6. **Remove superseded code in the same refactor.** Follow the deletion rules below. Update the current user guide, developer instructions and test fixtures to match the shipped UI. Remove any temporary rollout switch once the new shell is the default.

## Deletion rules

Delete obsolete code once its responsibilities have moved or intentionally ended. No need for approval per unused helper. Keep unrelated work intact.

| Candidate | What must survive |
|---|---|
| Mandatory nav/Main dock IDs, hosts, raise-on-navigation hooks and validation rules | Legacy read conversion, fixed rail, reachable routes and empty layouts |
| Edit snapshots, lock flags, edit-only menus, draft rollback and duplicate row geometry | Gesture cancellation, undo, recovery, sidebar sizing and settled persistence |
| MainPanel monolith, tab-top cache, stack transitions, borrowed Queue/Lyrics parents and global key forwarding | History, editor guards, models, media shortcuts, shared column preferences, selection and draft ownership |
| Temporary prototype controls, fake content and obsolete tests | Equivalent real-shell interaction tests before retiring the preview or CLI |
| Old imports, properties, signals, bindings, resources, build entries, flags and docs | Check dynamic QML loading, qmldir, Python calls, packaging, CI and external GUI contracts before removal |

**Keep the deprecated FixedShell recovery path for this scope.** It remains reachable through `--fixed-shell` and failed Quilt imports. Preserve its behavior without forcing a hidden Main into the live shell. If retaining it requires the entire obsolete router, document that cost and propose a separate retirement decision. Do not silently remove recovery, v1 readers, public APIs, user libraries, settings or unrelated features. Update tests that assert obsolete UI while retaining their underlying regression coverage.

## Verification and delivery

Use the activated project environment. Install Quilt with `python scripts/fetch-quilt` if missing or changed. Run from the repository root.

```sh
python scripts/build-gui
python scripts/smoke-quilt --shell
python -m pytest -q tests/test_quilt_*.py tests/test_tab_navigation.py tests/test_gui_bundle.py tests/test_gui_packages.py tests/test_smoke_mode.py
python -m pytest -q
git diff --check
```

Add automated tests against the compiled production shell with disposable settings and library data. Record baseline failures and skipped tests separately. Verify these scenarios.

- Play an album, open Queue beside it, select a queue row, click Artists and choose Albums. Repeat after focusing the opposite pane. Queue and playback survive both. Cancel the target chooser and verify no change.
- Stack three views, switch by icon and keyboard, verify one heading and no extra strip. Close the original view, then every view. Restart empty, reopen from the rail, undo a close and reset. Test narrow 940 × 600 and wide layouts, rail collapse and Details drag reversal.
- Move an editor with a draft, change workspaces, cancel a guarded replacement and return. Verify selection, independent browsing, hidden rendering and unchanged playback. Check repeated open/close cycles for retained objects or duplicate subscriptions.
- Load v1 default, grouped, closed-nav, browse and detached fixtures, including named and unsaved copies. Test malformed data, missing records, rollback, repeated restart and explicit preset updates.
- Exercise detached windows on X11, Wayland and Windows, including focus, native close, drag across windows, mixed DPI and unplugging a display. Test explicit fallback and missing Quilt imports. Offscreen captures alone cannot certify desktop behavior.

Deliver the working changes, a concise list of removed and deliberately retained code, migration and rollback instructions, screenshots of the real shell, commands and results, and any unverified platform behavior. State remaining gaps plainly.
