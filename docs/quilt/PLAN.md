# Nocturne on Quilt

Migrate Kroma Player one working phase at a time. Preserve Nocturne's default appearance, keyboard behavior, artwork colors, and responsiveness. Give users a way to rearrange panels, save workspaces, and move panels across monitors.

This is the implementation plan. The [earlier design notes](README.md) describe an older Quilt revision. In particular, copying QML into a GUI bundle no longer provides a working Quilt installation.

## Prompt for one AI session

Copy this block into an agent working from the Kroma repository. Replace N with a phase number, or use “first incomplete”.

> Read docs/quilt/PLAN.md and implement phase N only. Read the handoff notes and verify prerequisites against the current code in Kroma and the sibling Quilt repository. Respect local instructions and preserve unrelated work in both repositories. Briefly state the intended changes, then implement, test, and document them. You may improve Quilt under the framework criteria in this plan. Keep the change usable on its own. If an earlier prerequisite is missing, repair it within scope or record the specific blocker. Do not start a subsequent phase. Update the checklist and append a handoff with evidence, including anything unverified. Finish with the result, how to try it, and the next phase. Do not commit, push, publish, or release unless requested.

## Progress

Check a box only once the phase's exit checks pass. Record partial work under [Handoff log](#handoff-log). Resume partial phases from that evidence.

- [x] 01 — Capture the existing experience and performance
- [ ] 02 — Load and package native Quilt modules ([Linux verified locally, hosted CI pending, Windows deferred](native.md))
- [x] 03 — Build the Nocturne theme and representative controls ([theme.md](theme.md), Linux only)
- [x] 04 — Make docking fit the existing shell ([docking.md](docking.md), Linux fixture)
- [x] 05 — Replace the fixed shell with three panels ([Linux opt-in candidate](shell/README.md))
- [x] 06 — Add layout editing and session recovery ([Linux opt-in candidate](shell/README.md#customize-one-layout-phase-06))
- [x] 07 — Extract music panels and manage their activity ([Linux opt-in candidate](shell/README.md#music-panels-phase-07))
- [x] 08 — Support independent browsing panels ([Linux opt-in candidate](shell/README.md#browse-panels-phase-08))
- [x] 09 — Add named workspaces and presets ([Linux opt-in candidate](shell/README.md#named-workspaces-phase-09))
- [x] 10 — Enable detached windows ([Linux offscreen, desktop use gated](shell/README.md#detached-windows-phase-10))
- [x] 11 — Switch to Quilt by default (revised scope, release validation deferred)

## Decisions that apply throughout

- Keep Python responsible for playback, storage, services and ViewModels. Keep Nocturne replaceable as a GUI bundle. Ship Quilt's native dependencies with the application. Preserve existing third-party GUI loading and avoid making those GUIs import Quilt.
- Keep the title bar, player bar, ambient backdrop and global overlays outside the main dock. Start with one navigation rail, one central router and an optional details panel. Keep the existing main view tabs distinct from dock groups.
- Default to a locked workspace with normal sidebar resizing. Expose rearrangement through **Customize Layout**. Make new capabilities opt-in until verified. Keep a working fallback during the shell migration, with one shell instantiated at a time.
- Keep the last active layout in disposable session state. Treat explicitly saved user presets as durable preferences. Respect [the settings and session boundary](../architecture/decisions/0009-preferences-and-session-state-are-separate-files.md). Never write test data into a user's vault.
- Verify the live GUI contract in the source and [manifest](../../gui/nocturne/gui.json). Older documentation disagrees about the API version. Review compatibility and update the contract when changing what the host exposes to GUI packages.

### When to change Quilt

Apply these criteria in **every** phase. Check the current public API, tests and examples before proposing additions. The sibling checkout is available at `../quilt` from Kroma's root. If it is missing, use the pinned source revision recorded by the build.

1. Describe the missing behavior and a second plausible use outside music software. A collapsible file browser or a tabless single viewport qualifies. Playback commands and library navigation belong in Nocturne.
2. Try existing public configuration or ordinary QML composition first. Change Quilt when it can solve the problem cleanly for other applications, especially where the layout engine owns geometry, input or lifetime. Avoid app-specific branches and private API dependencies.
3. Preserve existing behavior by default, including saved layouts, keyboard access and existing examples. Prefer a small optional property or signal. Avoid speculative abstractions, background timers, extra windows and per-delegate work for unused features.
4. Compare the same representative Quilt example before and after, with the feature disabled and enabled. Measure the relevant cost using the protocol below. A disabled feature should add no recurring work or meaningful measured overhead. If the cost exceeds measurement noise, investigate, simplify or keep the behavior in Kroma. Document the result and tradeoff.
5. Make reusable changes in Quilt itself. Add regression tests, update its public reference and demonstrate the feature in a small example. Run Quilt's `./run-tests.sh` from its root. Update Kroma's dependency reference and rebuild against the tested version. Record any uncommitted dependency across repositories so a clean checkout can reproduce it before release.

### Verification and performance protocol

Run focused tests with the selected Kroma interpreter, for example `python -m pytest -q tests/test_live_resize.py`. Rebuild with `python scripts/build-gui` when the GUI changes and exercise the compiled package too. Use the repository's offscreen test defaults. Follow [local test instructions](../../CLAUDE.md) for desktop tests. Offscreen tests alone cannot establish native drag behavior, GPU frame pacing or multi-monitor correctness.

Use the same machine, runtime, renderer, scale, window size, library fixture, artwork cache state and scripted actions for comparisons. Record the fixture size, build revisions and run instructions. Separate cold launches from warm launches. Repeat each scenario at least five times, record the median and spread, and compare frame-time distributions including p95. Repeat noisy results before drawing conclusions.

| Scenario | Record |
|---|---|
| Launch to usable library | Elapsed time, resident memory and loaded modules |
| Idle and playing for a fixed interval | CPU, memory, recurring updates and audio interruptions |
| Scroll a large track list and album grid | Frame times, missed frames, delegate creation and artwork requests |
| Drag a divider continuously | Frame times, grid reflows and work deferred until release |
| Repeatedly open, hide and close panels | Live instances, active timers, subscriptions and retained memory |
| Switch workspaces and detach panels | Restore time, extra windows, memory and focus failures |

Compare the default workspace with phase 01. Measure extra visible content separately. For new features, compare equivalent content with the feature off and on. Investigate reproducible regressions outside baseline variation. Treat playback interruptions, unbounded growth, lost edits and visible input stalls as blockers. Document residual costs explicitly. Do not infer a performance result from a successful import or a control microbenchmark.

## Phase 01 — Capture the baseline

**Goal** — Establish what must survive before changing the UI.

1. Read [main.qml](../../gui/nocturne/main.qml), [Theme.qml](../../gui/nocturne/Nocturne/Theme.qml), [LiveResize.qml](../../gui/nocturne/Nocturne/LiveResize.qml), the GUI loader and existing sidebar, navigation and selection tests. Map who owns sizes, focus, routing, session keys and open editors.
2. Create reproducible fixtures and a capture procedure for light, dark, artwork accent, reduced motion, narrow and wide windows, expanded and collapsed navigation, and open and closed details. Capture representative screenshots and key dimensions.
3. Record the applicable baseline scenarios above. Add missing behavioral tests, including keyboard navigation, track selection, sidebar thresholds, and playback while browsing. Record pre-existing failures separately.

**Exit** — Another agent can reproduce the baseline from documented commands and fixtures. Reference images, measurements and test results are locatable. Production behavior is unchanged.

## Phase 02 — Load and package Quilt

**Goal** — Prove the native dependency works before Nocturne requires it.

At planning time, Kroma `55d3573` and Quilt `2de3c65` were inspected. Quilt.Style uses native C++ and compiled shaders. A system PySide6 smoke test created a custom ThemeSpec and restored three panels. Kroma's virtual environment failed to load the same plugin with a missing `Qt_6.12_PRIVATE_API` symbol. Both reported PySide6 6.12.1. Recheck with the current toolchains.

1. Inspect Quilt's root and Style CMake files, [app/main.py](../../app/main.py), [the packaging spec](../../kroma-player.spec), developer environments and release workflows. Choose and document a reproducible, pinned Qt SDK and PySide6 runtime pairing per platform. Account for Quilt's Qt 6.8 minimum and Shader Tools. Align dependency declarations.
2. Build shared QML modules from a pinned Quilt revision. Support a local sibling override for development. Stage the generated module metadata, plugins, backing libraries, resources and runtime dependencies in an app-owned location. Verify library discovery without system Qt paths or the source tree. Avoid shipping a second Qt runtime.
3. Register the trusted module import root before loading the GUI. Keep application binaries outside the replaceable bundle. Test import precedence, missing or incompatible plugins, useful diagnostics and recovery with an existing GUI.
4. Automate a smoke test using the actual application engine setup. Load a small bundled GUI with a ThemeSpec, styled control and three panels. Render a frame, close one panel, restore the saved JSON and verify the original IDs and arrangement. Exercise Linux and Windows packaging in CI or equivalent clean environments.

**Exit** — The development interpreter and clean packaged builds load the modules and pass the smoke test without the sibling checkout. Existing GUI bundle and package tests still pass. Record platform evidence separately. Keep Nocturne's existing shell active.

## Phase 03 — Build the Nocturne theme

**Goal** — Make Quilt content visually consistent before converting the shell.

1. Create a Nocturne ThemeSpec in the GUI package. Map the existing palette, artwork accent, typography, metrics, radii, motion and accessibility preferences. Keep one authoritative set of values and use qualified imports to disambiguate Theme, Icon, Menu and ToolTip.
2. Style panel surfaces, tabs, dividers, handles, drop indicators and focus states. Preserve translucent surfaces over the ambient backdrop. Verify initialization before first paint and live changes without rebuilding the UI.
3. Build a small preview with a standard control, a custom music control and a dock group. Reuse Quilt primitives where they match. Preserve specialized seek, volume, selection and artwork interactions. Avoid replacing every track delegate in this phase.

**Exit** — Compare the preview to phase 01 images, including keyboard focus, hover, disabled and pressed states. Verify light, dark, artwork changes, scaling and reduced motion. No duplicate preference store or binding loops.

## Phase 04 — Make docking fit Nocturne

**Goal** — Prove the required interactions in a small three-panel fixture. Apply the Quilt criteria above to each gap separately.

1. Hide tab chrome for single-panel groups while locked. Keep multi-tab groups navigable. Verify layout bounds, minimum sizes, hit testing, drop zones and keyboard focus all agree when a strip appears or disappears.
2. Separate layout editing from ordinary resizing. Prevent rearrangement, unintended closing and detaching while locked. Preserve access to legitimate panel toggles. Use existing panel restrictions wherever sufficient.
3. Reproduce rail collapse, details dismissal, remembered expanded sizes, threshold dragging and reduced-motion behavior. Test narrow windows and resizing from both sides. Consider a reusable collapsed extent or programmatic sizing API only if public Quilt behavior falls short.
4. Connect live resize to a supported signal or property. Check whether the current resize state needs documenting. Verify cancellation, release and animation completion clear the state. Preserve visible dividers without stacking redundant layers.

**Exit** — The fixture reproduces the measured sidebar behavior and can enter and leave editing without layout drift. Existing Quilt applications retain their defaults. Record which changes landed in Quilt, which stayed local, and their measured cost.

## Phase 05 — Replace the fixed shell

**Goal** — Ship a testable candidate for the familiar default window.

1. Extract the existing central FocusScope and router as one panel. Preserve navigation history, in-app tabs, shortcuts, drag and drop, selection clearing and editor lifetime. Pass dependencies explicitly where extraction breaks QML scope.
2. Create a single main DockArea with stable IDs `nav`, `main` and `details`. Keep main non-closable. Preserve initial sidebar widths, collapse state and details visibility from existing session keys. Give Quilt sole ownership of outer panel geometry. Remove competing resize handles from hosted content.
3. Keep title-bar native interactions, player, backdrop and global overlays at window level. Route resize activity to LiveResize. Respect dock minimums and external chrome. Keep pop-outs disabled and editing locked by default.
4. Provide a temporary development switch to compare old and new shells against the same fixture. Adapt tests that rely on old object ownership while preserving user-visible assertions.

**Exit** — Compare both shells at phase 01 sizes. Exercise sidebar, elastic resize, right sidebar, live resize, tab navigation, grid reflow and selection tests. Verify audio continues through navigation. Record and resolve unexpected screenshot differences and performance regressions.

## Phase 06 — Layout editing and session recovery

**Goal** — Let users customize one workspace safely.

1. Add discoverable Customize Layout, Done, Cancel, reopen-panel and Reset Layout actions. Capture a snapshot on entry. Keep ordinary resizing available outside editing. Keep recovery actions reachable even when panels are hidden.
2. Use Quilt's public save, restore and reset APIs. Store versioned, GUI-specific data through settingsVM session methods. Debounce changes, flush settled state on shutdown, and protect the last valid snapshot during startup, cancellation and teardown. Avoid a second Quilt autosave store.
3. Restore after panel registration and before presenting the settled UI. Validate required panels and sizes. Fall back safely on malformed or incompatible state. Migrate existing sidebar settings when no workspace exists and preserve the old keys while fallback remains available.

**Exit** — Test rearrange, split, tab, close, reopen, cancel, reset and restart. Cover empty, corrupt, unknown-version and missing-panel layouts. Verify required content remains reachable and divider dragging does not write session data on every frame.

## Phase 07 — Extract music panels

**Goal** — Make useful content independently dockable without duplicating expensive work.

1. Start with Queue as a complete example. Then extract lyrics, artwork and track information where the existing UI supports them. Keep the default arrangement familiar and make additional panels optional. Reuse the same actions and shared playback state.
2. Define ownership of selection, current track and editing state for each panel. Preserve unsaved lyric or metadata edits across movement, tab changes and closing. Avoid two competing editors for the same record.
3. Use visibility, current-tab state and lazy loading to stop unnecessary timers, artwork requests, animation and subscriptions. Preserve inexpensive state across reactivation. Measure before adding generic lifecycle machinery to Quilt.
4. Convert shared controls incrementally where the phase 03 preview demonstrates parity. Benchmark any change in repeated track or album delegates independently.

**Exit** — Each new panel works docked, tabbed, hidden and reopened. Track changes reach visible content immediately and hidden content catches up on return. Repeated operations do not multiply event handlers, playback commands or model instances.

## Phase 08 — Independent browsing panels

**Goal** — Let two browsing panels show different content simultaneously.

1. Audit shared artist, album, playlist, search and editor ViewModels. Separate panel-specific navigation, filters, selection and scroll state from shared repositories, caches, queue and transport. Keep the default router intact.
2. Implement two independent artist views first. Give each instance a stable ID and explicit owner. Route keyboard commands and selection to the focused panel. Cancel or ignore stale async results and release instance resources on removal.
3. Extend the proven pattern to applicable album and playlist views. Preserve existing GUI bindings. Define how edits propagate across views and prevent conflicting saves. Avoid duplicating the entire library model for each panel.
4. Save the minimal instance descriptors needed for restoration. Recreate and register dynamic panels before restoring Quilt layout JSON. Handle deleted entities and unavailable sources gracefully.

**Exit** — Two artist panels retain different routes, selections and scroll positions through refresh and restart. Closing one leaves the other functioning. Verify rapid navigation, stale results, shared updates and bounded memory after repeated creation and destruction.

## Phase 09 — Named workspaces and presets

**Goal** — Let users switch tasks without rebuilding a layout.

1. Provide Default, Listening and Library Management presets composed from available panels. Keep Default equivalent to phase 05. Allow saving, duplicating, renaming and deleting personal layouts. Preserve built-ins and prevent accidental overwrites.
2. Keep Quilt's layout payload separate from application metadata such as workspace name, schema version and panel descriptors. Use the existing durable preferences mechanism for named presets and session storage for the active working copy. Exclude transient selections and editor drafts from shared layout definitions.
3. Validate and stage a target workspace before replacing the current one. Preserve unsaved work and restore the previous workspace on failure. Keep playback and the queue continuous.

**Exit** — Test all preset operations, duplicate names, failed restores, new and retired panel IDs, deleted entities and restart. Clearing session state retains named presets. Switching repeatedly does not leak views or change playback.

## Phase 10 — Detached windows

**Goal** — Support moving appropriate panels between windows and monitors.

1. Use Quilt's window component hook. Reuse theme, scale, focus and shortcut behavior. Audit popups, menus, tooltips, dialogs and coordinate mapping for assumptions about the main window. Keep global transport actions single-dispatch.
2. Start with panels safe to detach. Preserve editor state when moving between hosts. Define return-on-close behavior, main-window shutdown and layout saving order. Avoid stale window references or writes after teardown.
3. Restore into available screen bounds and handle display removal, mixed scale factors and unsupported window positioning. Verify Windows frameless behavior before applying custom chrome to secondary windows. Prefer working native decorations when needed.
4. Cover programmatic detach, redock, close and restore offscreen. Separately record desktop checks for real pointer drags, cancellation, focus, monitor changes and native window behavior on supported Linux and Windows environments.

**Exit** — A user can detach lyrics, move another panel into that window, restart, close the window and recover both panels. No lost edits, invisible windows or orphan processes. Record desktop checks that remain unverified and keep the affected behavior gated until validated.

## Phase 11 — Validate and switch the default

**Goal** — Make the Quilt shell the normal startup path with a documented recovery route.

1. Repeat the phase 01 captures and measurements on the same fixtures. Compare default and customized workspaces separately. Investigate differences in startup, memory, frame times, idle activity and playback. Publish a concise before/after table with limitations in the repository.
2. Run the full Kroma suite with `python -m pytest`, rebuild the GUI and run Quilt's full suite against the recorded dependency. Verify clean Linux and Windows packages, launch without developer paths, upgrade from an old session, alternate GUI selection, layout reset and recovery from missing modules.
3. Make the new shell default after the checks pass. Remove the temporary comparison path and obsolete geometry code once rollback is reproducible using a known-good build and preserved compatible state. Keep user presets and unrelated GUI packages intact.
4. Update build instructions, GUI contract, workspace help and dependency upgrade procedure. Retire obsolete design guidance. Record final revisions, release risks and recovery instructions. Leave publishing to a separate request.

**Exit** — Default appearance and interactions match the agreed baseline, all required tests and package checks have evidence, remaining costs are documented, and recovery has been exercised.

## Handoff log

Append one entry per session here. Link large reports or fixtures instead of pasting logs. Use repository-relative paths and include both revisions when Quilt changes.

```text
Phase NN — date — complete / partial / blocked
Starting revisions and local changes in Kroma and Quilt
What changed and how to try it
Quilt decision, other use case and measured overhead (if applicable)
Tests and commands, platforms, results and evidence paths
Baseline differences and unresolved checks
Recovery steps and next phase or exact resume point
```

### Phase 01 — 2026-12-18 — complete

Started at Kroma 55d3573 with this plan, README and 02-vendoring-quilt already staged under docs/quilt. Preserved the index. Sibling Quilt b03f6a6 was clean and remains unchanged. The current Style build uses native code and shaders. Measuring the existing shell required no framework change. No earlier handoff entries or phase dependencies.

- [Baseline and reproduction commands](baseline/README.md) cover ownership, fixtures, three reference PNGs and dimensions. Run `sh tests/capture-nocturne.sh` with the Kroma virtual environment active. Outputs go to a fresh temporary directory. No production files or GUI packages changed.
- Linux offscreen, software, scale 1, PySide6 6.12.1. The seven focused pytest files listed in the report passed before additions (91) and after (96 in 103.63 s). Added shortcut/history, selection, both exact thresholds and playback command checks. Sandbox audio IPC blocked the first attempt. Reran offscreen with local audio access.
- Five cold/warm pairs passed with advancing silent Opus playback across browsing. See [measurements](baseline/measurements.md) and [raw results](baseline/runs.json). All 30 PNGs verified, with consistent geometry and accents. Album scroll timings varied. Software captures leave masked covers blank. Desktop rendering, physical missed frames, audible gaps, exact delegate allocations and all backend subscriptions remain unverified. No workspace or detach behavior exists yet.
- The documentation checker reports 159 unrelated issues outside docs/quilt. Full suites, compiled package and desktop checks were not run. No rollout or rollback is needed. Keep the reference files and rerun in a fresh directory for comparisons. Next is phase 02, native module loading and packaging. Recheck SDK compatibility there.

### Phase 02 — 2026-12-18 — partial, platform verification pending

Started at Kroma 55d3573 with phase 01 work and earlier documentation changes present. Quilt b03f6a6 was clean. The Kroma index changed during this session and includes an intermediate snapshot. The latest work is in the working tree. No staging, commits or publishing by the agent.

- Phase 01 fixtures and handoff were present. Reproduced the distribution QML cache generator's private symbol mismatch with PySide6 6.12.1. Built shared modules from the pinned remote and sibling override with cache generation disabled and compiled shaders retained. No missing framework feature or Quilt edits. The official Nocturne shell is unchanged. API 18 remains compatible, with optional native imports documented.
- [Native build, smoke commands, recovery and evidence](native.md). Run `python scripts/build-quilt` then `python scripts/smoke-quilt`. The source and Linux PyInstaller probes rendered and restored nav/main/details in order with the same sizes. A relocated copy loaded Qt and all four module pairs from its own directory. Removing the Style plugin failed the Quilt stage while Nocturne passed. The probe shares the real engine to avoid double ownership of its image provider.
- Fedora 45 offscreen, Qt SDK and PySide6 6.12.1. All 39 focused tests in the guide passed with one existing SQLAlchemy fixture warning. Both smoke reports had zero QML warnings. Local Qt Multimedia reported unavailable SSL symbols. Network playback was not tested. The documentation checker still reports the same 159 existing problems. No full suite, desktop, Nix, AppImage or installer run.
- Resume by verifying the Linux and Windows quilt-package jobs in checks.yml on clean runners. The workflow definitions parsed locally. No Windows runner or CI dispatch was available in this session. Fix any platform failures and record both reports before checking phase 02. Phase 03 (Nocturne theme) has not started.

### Phase 03 — 2026-12-18 — complete on Linux

Started at Kroma 55d3573 with the phase 01 and 02 work staged, and Quilt b03f6a6 clean. Phase 02 is still unticked because its CI jobs have not run. Its source smoke test, 39 focused tests and pinned revision were checked again first and passed, so this phase went ahead on Linux. The staged work was left as it was. Nothing was staged, committed or published.

- Added Nocturne's theme for Quilt in `gui/nocturne/components/docking/` and a side-by-side preview. [theme.md](theme.md) explains how to use it, its two lifetime rules, the deliberate differences and the timings. Try it with `python scripts/preview-quilt`. Sizes and colours that were repeated across controls moved into `Theme.qml` with the same values. `main.qml` does not load any of the new files, so Nocturne still runs from source without Quilt.
- `scripts/smoke-quilt` gained a `quilt_theme` stage, and the quilt-package CI job now runs `tests/test_quilt_theme.py`. `tests/test_gui_packages.py` now resolves Quilt as the app does, and leaves out files that import it when it is not built. Without that, the ordinary CI job would have failed.
- No Quilt change. One defect to consider there: a control that is restyled after its ThemeSpec is destroyed reads a null metrics object and crashes, in `QuiltPart::restyle`. Any app that declares its spec inside a window can hit it on close. Keeping the spec in a singleton avoids it here.
- Fedora 45, Qt and PySide6 6.12.1. The 57 focused tests pass. A PyInstaller 6.22.3 build passed every smoke stage with no QML warnings. The preview rendered offscreen in software, and on an AMD RX 7700 XT with OpenGL and Vulkan in an invisible KWin session. Scales 1, 1.5 and 2 were tested in software only.
- Against phase 01: the existing window's light and artwork pictures are identical. The dark one differs only in the last visible cover, as it did before this phase, because covers load asynchronously. In the preview, sidebar and page colours are within one level of the phase 01 pictures. The line between them is slightly dimmer in dark mode.
- Full suite, in six parallel groups: 2895 passed. Two failures were the package test described above, now fixed. Three fail the same way on an untouched copy of the staged tree: `test_too_many_names_are_held_back`, `test_the_menu_opens_under_the_button_and_hangs_left` and `test_song_selection_and_context_actions_survive_a_layout_switch`. `test_sidebar_header.py` fails now and then on both copies when the machine is busy. The documentation checker still reports the same 159 problems, none under docs/quilt.
- Unverified: Windows, hosted Linux, Nix, AppImage and installers, a visible desktop session, fractional scale on a graphics card, screen readers, and a real tab drag (the drop indicator was drawn on its own).
- To undo this phase, remove `components/docking`, `previews`, `scripts/preview-quilt` and the theme test, and revert the smoke stage. The `Theme.qml` values can stay. No settings or session data changed.
- Next is phase 04, docking behaviour in a three-panel fixture, starting from `QuiltBridge` and the preview. Dock tabs cannot be reached from the keyboard in Quilt today, which belongs there. Run the Windows quilt-package job before phase 05, when Nocturne's own window starts to depend on Quilt.

### Phase 04 — 2026-12-18 — complete on Linux

Kroma started at 55d3573 with phases 01–03 staged. HEAD advanced externally to f3501e0 during the session. Quilt started clean at b03f6a6. No agent staging, commit or publication in either repository. Verified the phase 01 sidebar sizing code, the API 18 manifest and host, and the phase 03 singleton theme and native runtime (23 tests before integration). Phase 02 still tracks clean hosted verification. The user deferred Windows until the end of the migration.

- Run `python scripts/build-quilt` then `python scripts/preview-quilt --dock`. [Docking preview, measurements and recovery](docking.md) covers controls, defaults and test commands. The sample uses the existing sidebar gestures and LiveResize. F6 changes edit mode without changing saved geometry. Closing grouped details preserves the resized split. The real shell, playback, session and settings formats are unchanged.
- Quilt gained optional single-strip hiding and a maximize restriction, keyboard navigation for grouped tabs and a documented resize property. Fixed dashboards and tabless viewports can use them. Updated the minimal example, docking reference and DockArea tests in the sibling. Both repositories have uncommitted changes. Kroma applies the runtime diff in packaging/quilt/docking.patch to the temporary pinned checkout. The local override needs the sibling changes. Verified the applied files match. The measured example had no idle swaps and the drag timing ranges overlapped on repeat.
- Fedora 45 x86-64 offscreen, Qt SDK and PySide6 6.12.1. Built the sibling override during development and the patched pin for integration. Ran scripts/build-gui, scripts/preview-quilt --dock --capture and scripts/smoke-quilt (source, zero QML warnings). The eight pytest modules test_quilt_docking, test_quilt_theme, test_gui_packages, test_quilt_runtime, test_sidebar_elastic, test_live_resize, test_right_sidebar and test_gui_bundle passed all 102 cases with one existing SQLAlchemy fixture warning. Added the docking tests to the quilt-package job.
- Quilt's ./run-tests.sh stops at the same qmllint warnings on b03f6a6 and the edited tree (ComboBox.qml 398, PropertyRow.qml 46, Section.qml 64). Direct offscreen qmltestrunner with -import build/quilt/qml -input tests passed 380 including all docking cases. CompoundFields::test_date_paste_and_limits alone failed and reproduced on b03f6a6 at line 424, yielding January 1 instead of December 31, 2030. Kroma scripts/check-docs still reports 159 unrelated findings.
- Unverified here are native desktop drag and drop, GPU pacing, screen readers, hosted runners, Windows, frozen and installer builds with this patch, and the full Kroma suite. The fixture exercises grouped layouts by restore and Quilt tests exercise drop targeting. Phase 05 will need the actual shell comparison and playback checks.
- Recovery requires no user data changes. Leave the preview closed to keep using the existing player. To withdraw the dependency changes, remove the preview integration and docking tests, remove the patch and apply step together, and rebuild from the original pin. Next is phase 05, replacing the fixed shell behind a fallback. No phase 05 changes here.

### Phase 05 — 2026-12-18 — complete on Linux

Started at Kroma f3501e0 with phase 04 edits present and Quilt b03f6a6 with the phase 04 changes staged. Kroma's phase 04 files were staged externally during this session. Left the index and unrelated changes in both repositories alone. Verified the sibling runtime diff against packaging/quilt/docking.patch, the staged native modules, phase 03 singleton theme, phase 04 gestures and the API 18 host and manifest. No further Quilt changes or API additions. No commits, pushes or releases.

- [Try the candidate and reproduce the checks](shell/README.md). Build the modules and GUI, then launch with `python run.py --quilt-shell`. Omit the switch to recover the fixed row. A failed optional import falls back automatically. Both layouts use the same session keys and one set of views. There is no saved dock tree to migrate or delete.
- MainPanel owns the router, history, pages and focus. The window owns global chrome, overlays and sidebar session state. The loader creates one geometry provider. The candidate has a locked nav/main/details DockArea, with details parked when closed. Kept the phase 04 approach to sizing. Fixed startup focus, a constraint feedback loop at narrow widths and a click on the Songs margin caught by the overlaid grip. The smoke probe now uses a local theme so it cannot replace the live shell's theme.
- Fedora 45, Qt and PySide6 6.12.1, offscreen. Ran scripts/build-gui and rebuilt the probe bundle against the existing patched runtime. The source and an isolated PyInstaller 6.22.3 portable build passed scripts/smoke-quilt with and without --shell, zero QML warnings in all four reports. The candidate reports quilt_shell true. Extended the quilt-package workflow to check the candidate. The missing-import test intentionally uses a broken test copy and confirms the fixed window remains usable.
- All 195 candidate and component cases in the guide passed in three groups (115, 50, 30). The fixed subset passed 78 cases covering tabs, title, sidebars, live resize and library input. Theme, docking, compiled shell, GUI package and smoke tests passed 41 cases. Existing SQLAlchemy fixture warning in two groups. Replaced the flaky 40 ms header sleep with bounded polling for the same intermediate position. The documentation checker reports 159 pre-existing findings, none under docs/quilt.
- [Measurements and raw data](shell/measurements.md) cover five cold and five warm processes per shell, the three phase 01 sizes, local Opus playback, two scrolls, drag and ten details cycles. Playback continued on the original track. Visible bounds and accents matched. Thumbnail readiness, playhead timing and small glyph raster differences remain. Quilt added about 50 ms cold, 37 ms warm and under 5 MiB launch RSS to the current fixed row. Drag p95 rose by less than 1 ms against that row. Keep the switch while assessing desktop cost.
- Unverified here are visible native window interactions, GPU pacing and effects, audible underruns, network playback, hosted CI, installer formats, the full Kroma suite and Windows (deferred by request). The separate phase 04 Quilt lint and date-test findings remain. Next is phase 06, layout editing and session recovery. Neither has been started.

### Phase 06 — 2026-12-18 — complete on Linux

Started clean at Kroma b5f5219 and Quilt a775407. Verified the API 18 host and manifest, session methods, registered panels, phase 04 runtime diff (matches packaging/quilt/docking.patch ignoring whitespace), and the sibling's DockArea, DockManager, serialization and tests. Seven docking prerequisite cases passed. Used the staged native runtime and public APIs. No changes in Quilt, no new GUI contract, staging, commit or publication. Phase 02 hosted packaging checks remain open.

- [Try, recover and inspect the session](shell/README.md#customize-one-layout-phase-06). Launch with `python run.py --quilt-shell`, choose Customize Layout, then Done or Cancel. Reset Layout followed by Done restores the familiar row. Omit the switch for the fixed fallback. New title controls replace search and history while editing. Custom layouts use Quilt's split handles and Ctrl+B toggles Navigation visibility. The default row retains the phase 05 grips and collapse behavior.
- Linux offscreen, PySide6 6.12.1, disposable libraries with local audio IPC (the sandbox blocked audio initialization). Ran `python scripts/build-gui` and `python scripts/smoke-quilt --shell`, build f48d5e39012a0453, quilt_shell true, no QML warnings. `python -m pytest -q tests/test_quilt_shell.py tests/test_settings_documents.py` passed 41. The compiled tests click edit and recovery actions, restore a reordered split with grouped tabs, close and reopen, navigate to a hidden Main, and reject empty, corrupt, unknown-version, missing-Main and invalid-size data. Verified disk state with a new SettingsStore and recreated the window in the same engine. A preliminary two-engine test crashed on teardown because of shared cover provider ownership and was replaced.
- Repeated `python -m pytest -q tests/test_quilt_shell.py -k transaction` five times. Each 16-step pointer drag held over 400 ms emitted zero workspace writes before release and one on immediate shutdown. The restored tree matched and shutdown during a reset draft preserved the saved value. Median pytest duration 2.69 s (2.65–2.71), including waits and setup. This measures write frequency, not rendering performance.
- In Quilt, `XDG_CONFIG_HOME=$(mktemp -d) QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software /usr/lib64/qt6/bin/qmltestrunner -import build/quilt/qml -input tests/tst_dock_area.qml` passed all 48 including tab insertion, split and edge drops. The first run without a writable configuration directory failed only Quilt's own QSettings autosave case. Nocturne leaves that feature disabled.
- Broader regression runs during implementation used `python -m pytest -q tests/test_{gui_packages,quilt_theme,quilt_docking,title_bar,sidebar_header}.py` (49 passed, existing SQLAlchemy warning) and `KROMA_TEST_QUILT_SHELL=1 python -m pytest -q tests/test_{quilt_shell,sidebar,sidebar_elastic,right_sidebar,live_resize,tab_navigation,title_bar,sidebar_header}.py` (104 passed, one timing failure at test_sidebar_header.py:132, 8.61 px against an 8 px bound). All nine candidate sidebar header tests passed on an isolated rerun. Left the assertion unchanged. The docs checker still reports 159 unrelated issues, none under docs/quilt.
- Unverified here are native desktop tab dragging, a separate process restart with the same vault, GPU pacing, full baseline and playback comparisons, full suites, frozen packaging, hosted CI and Windows. Split and tab checks use public restore in Kroma and simulated drops in Quilt. Next is phase 07, extracting music panels and managing activity. No phase 07 work started.

### Phase 07 — 2026-12-18 — complete on Linux, offscreen

Started clean at Kroma 8aa6a05 and Quilt a775407. Verified that the sibling's runtime diff matches packaging/quilt/docking.patch, that the staged native runtime loads, the API 18 host and manifest, and the phase 05 and 06 shell and tests (111 related cases passed before any edit). Phase 02 hosted packaging checks remain open and did not block this work. Nothing was staged, committed, pushed or released.

- [Try the panels and read who owns what](shell/README.md#music-panels-phase-07). Launch with `python run.py --quilt-shell`, choose Customize Layout, Add Panel, then Queue, Lyrics or Artwork, then Done. The familiar row has none of them. Details already is the track information panel, so it was not duplicated.
- Queue and Lyrics borrow the one view each has, by visual parent. Artwork holds no state and has its own instance, built when first seen. Now Playing was split into LyricsPane and ArtworkPane, with their markup moved rather than rewritten. Lyric drafts now survive navigation, moving, tabs, closing and track changes. They save to the track they were opened on, through the new `lyricVM.saveLyricsFor`. Before, leaving the page discarded a draft, and a save after a track change wrote the old song's words onto the new one. API 18 has not shipped, so the addition is listed under version 18 without a bump.
- TrackSelection now tracks every list on screen and which was used last, so two lists do not fight over Details. When a panel hides, the dock moves the keyboard to Main. Qt otherwise leaves it with the hidden field, and typing would continue there. Retime keys need visible lines. The lyric playhead scan, the timeline crawl, Details, Home and History now stop while hidden and catch up on return.
- Quilt decision: no change. `isOpen`, `visible` and the public layout calls were enough, and the view models already had activity flags, so there is no case for lifecycle machinery. No shared control was converted and no track or album delegate changed, so there was no delegate to benchmark.
- Workspace version stays 1. Phase 06 sessions load with the new panels closed. A phase 06 build rejects a layout that contains them and starts from the familiar row.
- Fedora 45, Python 3.15.3, PySide6 6.12.1, offscreen. `python scripts/build-gui` produced build 4e8a07c7c7485efd. `python scripts/smoke-quilt` passed with and without --shell, no QML warnings. tests/test_quilt_music_panels.py has 28 cases on a compiled bundle: adding from the title bar, docked, tabbed, hidden, closed, reopened and restarted panels, malformed and older layouts, drafts, metadata edits, Details ownership, keys and repeated cycles. Reverting each of eight fixes in a scratch copy made at least one of them fail.
- The full suite ran in both shells, 2956 tests each. The same three tests failed in each: test_song_selection_and_context_actions_survive_a_layout_switch, test_the_menu_opens_under_the_button_and_hangs_left, and test_too_many_names_are_held_back (only when its whole file runs). All three also fail at 8aa6a05. The docs checker reports 153 findings, down from 159, none under docs/quilt.
- [Measurements](shell/README.md#what-it-costs) use five alternating warm runs per revision and shell. The familiar row is unchanged within the ranges. A track change takes 4.5 ms with the panels closed, 4.6 hidden and 9.0 visible. Ten open and close cycles added no objects in any run.
- Found and left alone: Customize Layout widens Navigation from 240 to 360 px in a 1440 px window. 8aa6a05 does the same.
- Unverified: dragging a panel's tab with a real pointer (tests use Quilt's public layout calls and the title bar menu), native window behavior, GPU pacing and effects, audible underruns, long sessions, large queues in a panel, cold starts, frozen packaging, hosted CI and Windows. The minimum-size cap at the screen's size was only exercised on the 800 × 800 offscreen screen.
- Recovery: omit the switch, or use Reset Layout and Done. Next is phase 08, independent browsing panels. Main still owns one router and one set of pages, which is where it starts. No phase 08 work has begun.

### Phase 08 — 2026-12-18 — complete on Linux, offscreen

Started clean at Kroma 4412276 and Quilt a775407. Verified that the sibling still matches packaging/quilt/docking.patch, that the staged native runtime loads, and the phase 05 to 07 shell and tests (80 related cases passed before any edit). Phase 02 hosted packaging checks remain open and did not block this work. Nothing was staged, committed, pushed or released.

- [Try the panels and read what is separate and what is shared](shell/README.md#browse-panels-phase-08). Launch with `python run.py --quilt-shell` and choose Open in new panel from the menu of an artist, album or playlist. The fixed shell and the familiar row are unchanged.
- Each panel owns its record, list, history, selection, scroll position and column fit. Database, row cache, covers, queue, playback and the editors stay single. Search, library lists, imports and plugin source pages stay in Main, as application state or as the place panels are opened from.
- Four read-only QML types (LibraryArtist, LibraryAlbum, AlbumTracks, PlaylistTracks) and writable ids on two view models were added to API 18, which has not shipped. Third-party GUIs can use them without Quilt. The artist, album and playlist pages take their record as a property, so Main and the panels use the same files.
- One editor per kind of record, in Main, is what rules out conflicting saves. A save reaches every list through the event bus. An editor whose record changed elsewhere takes the new values and keeps what was typed.
- Late results, existing bug: a plugin refresh or identification that finished after the user had opened another artist, album or track was written to the one now open. It now goes to the one it was started for.
- Memory, existing bug: PySide never frees the Python half of an object QML created from a Python type. Pages used to live as long as the application, so it did not show. The list types, ScrollGestureController and WheelForwarder now give up their data when destroyed. 160 cycles of opening and closing two panels grew the heap by 8.3 MiB before the last two were fixed, and by nothing measurable after.
- Customize Layout no longer widens Navigation from 240 to 360 px, which phase 07 had found and left alone. A first browse panel would have made the same jump.
- Quilt decision: no change. `addPanel`, `removePanel` and the public layout calls were enough for panels created at run time.
- Workspace version stays 1 with an optional `panels` list. Phase 06 and 07 sessions load. A phase 07 build rejects a layout with browse panels and starts from the familiar row.
- Fedora 45, Python 3.15.3, PySide6 6.12.1, offscreen. `python scripts/build-gui` produced build 97693fde01c34a26. `python scripts/smoke-quilt` passed with and without --shell, no QML warnings. tests/test_quilt_browse_panels.py has 35 cases on a compiled bundle, tests/test_library_types.py 9 and tests/test_late_results.py 12. Undoing each of 13 changes in a scratch copy made at least one of them fail.
- The full suite ran in both shells, 3012 tests each. The same three tests failed in each as at 4412276: test_song_selection_and_context_actions_survive_a_layout_switch, test_the_menu_opens_under_the_button_and_hangs_left, and test_too_many_names_are_held_back (only when its whole file runs). The docs checker reports 153 findings, as before, none under docs/quilt.
- test_reversing_relocation_continues_from_displayed_position, an animation test against the wall clock, failed in one of four full runs and in 2 of 30 repeats of its file on a loaded machine, against 0 of 30 at 4412276. On its own it passed 70 of 70 at both. It loads only the sidebar, which this phase did not change, so load is the likely cause, but that is not proven.
- The dock tests could hang for good, in about 1 of 90 runs. `QTest.qWait` keeps Python's lock, and a cover read at that moment waits for it while holding Qt's. They now use `wait()` from tests/nocturne_shell.py, and 144 runs passed. Other test files still call `qWait` with the same small risk. The application is not affected.
- [Measurements](shell/README.md#what-browse-panels-cost) use five alternating warm runs per revision and shell. Without a browse panel the timings overlap, with about 2 MiB more memory. A panel shows its rows in 71 to 76 ms. Two visible artist panels cost no track-change time that stands out from the drift of the run. About 20 MiB stays in use after the first panels close and does not grow.
- Unverified: pressing and dragging with a real pointer and keyboard (tests synthesize both), native window behavior, GPU pacing and effects, long sessions, libraries far above 1200 tracks in several panels, real plugin sources answering late (tests use stand-ins), cold starts, frozen packaging, hosted CI and Windows.
- Recovery: launch without --quilt-shell, or use Reset Layout, which closes the browse panels. Next is phase 09.

### Phase 10 — 2026-12-18 — complete offscreen, native desktop checks pending

Started clean at Kroma 0038d77 and Quilt a775407. Phase 09 has code, tests and a shell guide in that Kroma commit despite the missing handoff and unchecked box. Verified the preset and session paths, API 18 on both sides, the staged runtime and the sibling Quilt diff from b03f6a6 against packaging/quilt/docking.patch with diff -w. Concurrent edits appeared in WorkspaceActions.qml and test_quilt_workspaces.py and were left alone. No Quilt edits or new GUI contract. Quilt's DockWindow hook, ReturnPanels and shared manager already cover the window lifetime and moves.

- [Try, recover and run the desktop checks](shell/README.md#detached-windows-phase-10). Use `python run.py --quilt-shell --quilt-windows`. Lyrics and Artwork can detach during Customize Layout. The working session and named layouts validate secondary trees and geometry. Omitting the second flag brings those panels into Main. Native frames only.
- Linux offscreen, Python 3.15.3 and PySide6 6.12.1, disposable vaults with local audio IPC. A sandboxed prerequisite run stalled and was stopped. A workspace run spanning the concurrent menu capitalization change failed one title test. Reran `python -m pytest -q tests/test_quilt_workspaces.py tests/test_quilt_music_panels.py tests/test_quilt_shell.py` with 86 passing during implementation. After the final focus fix, `python scripts/build-gui` produced 07d32d09c6c32762 and `python scripts/smoke-quilt --shell` passed with quilt_shell true and no QML warnings.
- `python -m pytest -qs tests/test_quilt_windows.py` passed all seven on the compiled bundle. Tests cover moving Artwork to detached Lyrics, saving, recreating the window and reading settings from disk in the same engine, returning both on close, redocking, invalid trees, cancellation, fallback, draft continuity, hidden editor focus, playlist popup and a single volume step. Five detach/close cycles each returned to the original window count. Main close destroyed the secondary. Offscreen Qt reports unsupported raise and size hint operations. The test tracks have no playable files.
- In test_same_content_restore, five alternating warm switches with Lyrics and Artwork visible, 1440 × 900 Main and eight fixture tracks, took 8.64 ms median (7.87–10.18) together and 9.33 ms (8.71–14.34) with Lyrics detached. These are synchronous calls only. RSS sampled after settling drifted from 398324 to 400464 KiB over ten switches. The paired differences ranged from −52 to +400 KiB, with zero or one extra window as expected. This short run cannot establish long term retention, input latency or frame pacing.
- Unverified are a separate process restart, audible continuity, prolonged use, real pointer drags and cancellation, native focus and frames, display removal, mixed DPI, GPU behavior, Windows and hosted packaging. Keep native behavior behind both flags. Phase 02 hosted checks remain open. Next is phase 11, validation and the default decision. No default change or phase 11 work here.

### Phase 09 — 2026-12-18 — complete on Linux, offscreen

Started clean at Kroma aacd757 and Quilt a775407. The sibling's runtime diff matches packaging/quilt/docking.patch, the staged native runtime loads, and the 97 phase 03 to 08 dock cases passed before any edit. Phase 02 hosted packaging checks remain open and did not block this work. The code was committed externally as 0038d77 while the checks were running, and phase 10 landed on it as 21da26f before this entry was written. The agent staged, committed and published nothing, and left phase 10's files alone.

- [Try the workspaces, and read where they are kept and what happens when one cannot be opened](shell/README.md#named-workspaces-phase-09). Launch with `python run.py --quilt-shell` and press the panel button beside Customize Layout. Default, Listening and Library Management are built in. Others can be saved, updated, duplicated, renamed and deleted.
- Named workspaces are the durable preference `workspaces`. Quilt's layout sits unchanged beside the name and the panel descriptors, without scroll positions, selections or drafts. `window.workspace` stays at version 1 with an optional `preset`. Phase 08 at aacd757 opened two sessions written by this version.
- A target is checked, and its browse panels are made, before the arrangement on screen is replaced. If that fails, the old one stays or is put back. An arrangement left unsaved is kept in the session, one at a time.
- The four older sidebar keys are now written only from the familiar row in Default. Another arrangement no longer changes what the fixed shell starts with.
- Found on the way: with Main behind a tab, the keyboard could stay with a list hidden in it, so the space bar did not pause. Focus now moves out to the page. A browse panel that failed while being set up would also have stayed registered.
- Quilt decision: no change. `saveLayout`, `restoreLayout`, `addPanel` and `removePanel` were enough. No host API or GUI contract change either.
- Fedora 45, Python 3.15.3, PySide6 6.12.1, offscreen. tests/test_quilt_workspaces.py has 49 cases on a compiled bundle: every preset operation, taken names, 12 broken definitions, a panel that cannot be made, retired and new panel ids, a deleted playlist, restart from the files on disk, a deleted session.json, drafts, the queue and repeated switching. Undoing each of 16 changes in a scratch copy made at least one fail.
- The full suite ran in both shells on an isolated copy of 0038d77 plus the final menu wording and one test fix, 3061 tests each: 3050 passed, 8 skipped and 3 failed. The three are the ones phase 08 lists, and they also fail at aacd757. `python scripts/build-gui` there produced build ad21de927640aaa2, and `python scripts/smoke-quilt` passed with and without --shell, no QML warnings. With phase 10 on top, at 21da26f, all 128 cases of the shell, music, browse, workspace and window tests pass.
- Run the dock tests apart from the rest when running test files in parallel. Some older tests write temporary QML files into gui/nocturne, and a dock test that compiles the folder at that moment fails with an rcc error. One process for the whole suite is not affected.
- [Measurements](shell/README.md#what-workspaces-cost) use five alternating warm runs per revision and shell. Launch, memory and idle cost are unchanged within the ranges. A switch takes 9 to 46 ms, up to 79 until the next frame.
- Known limits: SQLite can give a deleted playlist's id to a new one, which a saved workspace then opens. Only the last unsaved arrangement is kept. Listening grows a window lower than about 670 px.
- The quilt-package CI job now also runs the workspace tests. It still leaves out the music, browse and window tests of phases 07, 08 and 10.
- Unverified: a separate process restart (the tests reread both files in one process), a real pointer and keyboard, native window behavior, GPU pacing, audible gaps, long sessions, screen readers, frozen packaging, hosted CI and Windows.
- Recovery: choose Default, or Reset Layout and Done, or launch without --quilt-shell. Deleting session.json returns to Default and keeps the named workspaces. Next is phase 11, after the desktop checks that phase 10 lists. No phase 11 work has begun.

### Phase 11 — 2026-12-18 — default switched, validation deferred by request

Started at Kroma 21da26f with phase 09 documentation and measurement edits present. Preserved those changes. Quilt a775407 is unchanged. The user narrowed this phase ahead of the GUI refactor. Earlier opt-in launch instructions are obsolete.

- Follow the [native build guide](native.md) and launch with `python run.py`. Nocturne defaults to Quilt. The fixed shell is deprecated and remains available through `--fixed-shell` or automatic fallback on dock load failure. Detached windows still require `--quilt-windows`. The comparison fixture explicitly selects its shell.
- Updated the build, workspace and API documentation. Older fixed-layout guidance needs revision during the refactor. No GUI API change or release.
- Verification limited to `python scripts/build-gui` and `git diff --check`. No test suite, runtime smoke, benchmark repeat, desktop, packaging, upgrade or recovery validation this phase. The original release checks above remain outstanding before release. Next is the planned GUI refactor.
