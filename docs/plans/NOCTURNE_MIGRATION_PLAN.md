# Ship Nocturne with Kroma Player

> **Status: complete (2026-12-21).** All seven phases are done. This plan is kept as a record, so it names files that no longer exist, and `scripts/check-docs` skips it. For how things are now, read [the interface](../architecture/03-components/interface.md) and [ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md).
>
> | Phases | Where |
> | --- | --- |
> | 1 and 2 | `bd87aed` |
> | 3 and 4 | `3af8383` |
> | 5 and 6 | `6feb04d` |
> | 7 | the documentation changes that follow `6feb04d` |
>
> Still open when it was closed: the Windows build and installer, the finished AppImage and Nix have not been run with these changes. The release workflow covers the first two. The [upgrade note](../install.md#coming-from-140-or-older) for people with an interface of their own has to go into the next version's changelog as well.

Read this if you are deciding whether to retire interchangeable interfaces or implementing that change.

Prerequisites — [Architecture](../architecture/01-context.md), [original GUI decision](../architecture/decisions/0001-the-gui-is-loaded-from-disk.md) and [bundle decision](../architecture/decisions/0010-guis-ship-as-compiled-kpi-bundles.md).

## Recommendation and release decision

**Proceed with one installed Nocturne UI and flatten the source tree now.** The repository ships one GUI manifest. At revision `2d7da39`, the six package modules listed in phase 5, the GUI picker ViewModel and the build script total 1,645 lines before counting integration and tests. Some logic will remain. The main benefit is deleting the install, selection, compatibility, cache and fallback paths that have to agree on every release. Quilt already provides controls, themes and workspace layout. The existing `gui_engine` tests demonstrate that source QML works for components. Frozen startup and upgrade still need proof. Assume no performance gain.

This retires a feature advertised in the [README](../../README.md). Quilt themes and workspaces preserve customization within Nocturne. They cannot replace an entirely different interface. Document the change for custom GUI users before release.

## Assignment for the implementing agent

Implement this migration end to end in the current checkout. Kroma ships exactly one UI, Nocturne, with the installed application. Retire the public GUI API, interchangeable interfaces and the entire Kroma Player Interface (.kpi) format, including developer tools and test probes. Preserve Nocturne's appearance and behavior apart from controls and text specific to replaceable GUIs. Keep Quilt, workspaces, the `App` and `Nocturne` QML modules, the internal Python–QML bridge and the separate plugin system.

The Quilt migration is already committed on this branch (`a6b6cb0`): Quilt owns the window, dock shell, standard controls, icons and theme system; `gui/nocturne/Nocturne/` is a Quilt `ThemeSpec` (the old `Nocturne/Theme.qml` is gone); and `gui/nocturne/App/` holds `Appearance`, `ViewPrefs`, `Session` and shared helpers. Check `git status` before editing, preserve any unrelated changes, do not change the Quilt pin, and do not touch anyone's real vault. Use disposable directories for migration tests. Record baseline failures before editing. Work through all phases and report results without publishing a release.

## Design decisions

- **Flatten `gui/nocturne/` into `gui/`.** There is only one UI now, so the extra `nocturne/` package nesting is unnecessary (superseding the directory layout left over from multi-GUI support and Phase 8 of `docs/quilt/theme-migration.md`). Use `git mv` to move `App/`, `Nocturne/`, `assets/`, `components/`, `previews/`, `views/`, `main.qml` and `README.md` up into `gui/`, delete `gui/nocturne/gui.json`, and remove the empty `gui/nocturne/` directory. Include `gui/`'s runtime files as PyInstaller application data at the same relative path, excluding stale `.kpi` / `.kpi.json` artifacts sitting at `gui/` root. This is embedding at the installation level. The QML remains readable inside the installation. No separate resource archive, compiler, manifest, installation step, or supported override path is needed.
- Use the same file-based QML loading path in development and frozen builds. A checkout sees QML edits on the next run. A packaged installation runs independently of the checkout, working directory, vault contents and environment variables formerly used to select a GUI.
- Keep backend services independent of Qt Quick presentation. Retain ViewModels, image providers, internal registrations (`Kroma.Library` and `Kroma.Settings`), native window integration, gestures and Quilt. Remove only the public compatibility promise and package-specific code. Avoid a wholesale rewrite of context properties or a redesign of the shell.
- Preserve the existing on-disk settings and session keys under `gui.nocturne` (which `App/Appearance.qml`, `App/ViewPrefs.qml` and `App/Session.qml` read through `Kroma.Settings`). Leave other GUI namespaces, legacy selection keys, vault files and old backups intact and inert. No destructive cleanup, schema bump, new plugin API, theme format or replacement GUI abstraction is part of this work.

## 1. Protect shared code, flatten `gui/`, and establish the new entry point

After implementing the loader below, exercise it in a full window test and a disposable frozen build with the phase 4 probe and phase 5 data files. Check theme, fonts, docking and a cold and warm launch from an empty working directory. If that fails, fix packaging or import order before deleting the working path. Keep this experiment private. Land the production switch, tools, spec and CI together so no intermediate release depends on missing artifacts. Migrate tests with each change. Roll back a failed cutover by reverting the application changes together. No vault conversion should need undoing.

1. Move `version_tuple` from `app/gui/manifest.py` into `app/update/release.py` if the updater is its only remaining consumer. Otherwise put it in a small shared version utility. Preserve comparison semantics, including the updater's separate padding and validation. Update `tests/test_versions.py` (which imports both `GuiManifest` and `version_tuple`) and any other imports before deleting the manifest.
2. The outer directory reserved space for multiple official GUIs. Use git mv to move it to a unique temporary sibling first. This frees the name for the inner Nocturne module on case-insensitive filesystems. Move App/, Nocturne/, assets/, components/, previews/, views/, main.qml and README.md from there into `gui/`. Remove the old gui.json once its consumers are migrated. Check for untracked files before moving, preserve local content and remove only an empty temporary directory. Verify exact casing in the Git index and a clean Windows checkout. Leave ignored bundles and sidecars untouched. Subsequent UI paths are relative to the flattened `gui/` root.
3. Add a small private path helper in the new `app.gui.nocturne` module. Resolve the application root from `Path(sys._MEIPASS)` when frozen and `Path(__file__).resolve().parents[2]` in a checkout. Resolve the GUI root directly at `root / "gui"`. Update `app/vault/vault_setup.py`'s `font_dir()` from `root / "gui" / "nocturne" / "Nocturne" / "fonts"` to `root / "gui" / "Nocturne" / "fonts"` (or derive it from this helper). Never search the current directory or vault.
4. In `app/main.py`, replace the bundle loader with a private QML loading function taking an engine, a known import root and an entry file. The normal startup wrapper always loads `main.qml`. Only internal preview and smoke code needs other entries. Add `gui/` to the engine import path so both the `App` and `Nocturne` QML modules resolve (including `App/Appearance.qml`, which installs the Nocturne `ThemeSpec` into Quilt's `S.ThemeScope`), then call `quilt.add_import_path(engine)` so the staged native modules take precedence. Load the absolute file with `QUrl.fromLocalFile`. Note that `tests/conftest.py`'s `gui_engine` already implements this import order and theme bootstrap.
5. Retain warning collection, signal disconnection, root-count checks and actionable Quilt diagnostics. Missing files, import errors or no new root must make startup return nonzero with the failing path. Never fall back to an old interface. Keep the first-run vault picker, type registration order, engine ownership, media controls and shutdown persistence working.
6. Delete the vault-specific QML cache setup. Let Qt manage its normal cache and honor existing Qt diagnostics and cache overrides (such as `QML_DISK_CACHE_PATH`, used by `tests/capture-nocturne.sh`). Check a warm restart and a changed source file. Do not introduce a new cache manager without a measured need.

## 2. Disconnect package selection and preserve state

- In `app/bootstrap.py`, remove official installation, GUI resolution and the `resolved_gui` and `gui_view_model` services. In `app/main.py`, remove `guiVM`, resolution checks, mounting, fallback and cache helpers. Keep the rest of `CONTEXT_PROPERTIES` as an internal mapping.
- In `app/viewmodels/settings_view_model.py`, make the Nocturne scope a private constant. Remove the package constructor parameter and `guiPackage` property. Update all call sites — especially the per-engine settings singleton factory in `app/main.py`, `scripts/preview-quilt` and test fixtures — to share the same store while retaining per-engine QObject ownership. Keep delayed flushing and the durable/session split used by `App/Appearance.qml`, `App/ViewPrefs.qml` and `App/Session.qml`.
- In `app/settings/store.py`, remove the selected-GUI accessor and constant. Keep the existing scoped storage helpers for this migration. Ignore old `selected_gui` and `backup_guis` values, even when malformed. Do not copy a third-party GUI's preferences into Nocturne. Preserve unknown keys when rewriting files.
- In `views/settings/tabs/AppearanceTab.qml`, remove the `onActiveChanged` `guiVM.refresh()` call and the Quilt-built `Interface package` `SettingsGroup` (discovery, selection, restart notice, folder and refresh actions, and search keywords). Keep the appearance, colour, atmosphere and motion controls. In `views/settings/tabs/AboutTab.qml`, remove the `guiVM.refresh()` call, package, build ID and GUI API details, and `interface API` search keywords. Keep the application version (`updatesVM.currentVersion`), keyboard shortcuts and useful credits (e.g. Nocturne/Quilt/Barlow). Remove obsolete references in settings navigation, search metadata, translations and tests if present.
- Delete `app/viewmodels/gui_view_model.py`. Keep app and plugin settings, theme, panel state, sidebar pins, playback and queue persistence unchanged.

## 3. Retire GUI backup support safely

- Remove the interface option from `components/dialogs/BackupDialog.qml`, `app/viewmodels/backup_view_model.py`, `app/settings/backup.py`, `app/backup/plan.py`, `app/backup/layout.py` and `app/backup/apply.py`. Update option validation, summaries, defaults, and serialized metadata together. Verify that no remaining selection disables or enables the backup action incorrectly.
- New backups must exclude the entire legacy `.data/gui/` subtree, even when copying a vault with an old index, packages, source files or cache. Remove the GUI root from `selected_roots()`. Both source and destination use `layout.walk` in `app/backup/scan.py`. Preserve the unconditional copy of `DATA_FILES`, including settings and session. There is no settings checkbox. With a valid directory and otherwise idle dialog, each of tracks, backing or history alone must enable backup. All three off must disable it even if legacy GUI backup was enabled. Update `BackupOptions` callers including `tests/test_vault_startup.py` and check for positional arguments shifting into `delete_extras`.
- Exercise the existing backup reader and subsequent backup against an old destination containing the former option and GUI files. Tolerate obsolete fields, preserve unrelated content and avoid treating retired files as deletions to propagate. Verify legacy GUI files never enter `plan.extras`, including with `delete_extras` enabled. Confirm ordinary extra files still follow the existing deletion policy. Never load restored packages. Update `app/vault/vault_version.py` documentation. Keep existing compatible vault and backup versions.

## 4. Make Quilt tools independent of GUI packages

- Keep `app/gui/quilt.py` responsible for the native runtime and import path. Replace manifest cloning in `preview_of` with fixed paths for `QuiltPreview.qml`, `DockPreview.qml` and `QuiltShowcase.qml` under `previews/`. Update `scripts/preview-quilt` to point at `gui/` (via `app.gui.nocturne`), remove `build_bundle`/`inspect_bundle`/`ResolvedGui`, use the shared file-based loader, drop the removed `SettingsViewModel` package argument, and preserve all preview modes (`--capture`, `--only`, `--platform`, `--dock`, `--showcase`). Keep its `appearance(engine)` helper importing `App`.
- Keep `packaging/quilt/probe/main.qml` as a standalone smoke fixture. Ship it at the same relative path via the spec. Load it directly from the application root in a separate engine with Quilt imports. Remove `packaging/quilt/probe/gui.json` and all probe compilation from `scripts/fetch-quilt` and `scripts/build-quilt`. Preserve pinned download verification, staging, native module checks and license handling.
- In `app/smoke.py`, remove resolved GUI lookups and manifest conditions. Always exercise Nocturne, the independent Quilt probe and the Nocturne theme preview. Keep the existing report structure, stage names, shader checks, warning checks and `--quilt-shell` assertions (`nocturneDock` remains the live shell's `objectName`) expected by `scripts/smoke-quilt`, `scripts/smoke-upgrade` and installer tests. Keep the report value `nocturne`. Disconnect temporary warning handlers and close preview windows. Preserve Quilt’s own resource URLs, including the LayoutTree import in `components/docking/DockShell.qml`.
- Handle reused build directories. The fetch script can return early on a matching hash and the spec collects the entire runtime tree. Exclude old probe bundles and sidecars from packaging even if the staged runtime predates this change. Test both cached and fresh runtimes.

## 5. Remove the distribution machinery and update releases

1. Once consumers are migrated, remove `bundle.py`, `compiler.py`, `gui_paths.py`, `installer.py`, `manifest.py` and `resolver.py` from `app/gui/`. Simplify its `__init__.py` to remove eager imports and exports. Keep native helpers (`quilt.py`, `native_window.py`, `pointer.py`, `scroll_gesture.py`, `wheel_forwarder.py`). Delete `scripts/build-gui` and `gui/nocturne/gui.json` (plus the empty `gui/nocturne/` directory). Retire `KROMA_GUI`, `KROMA_GUI_DIR` and `KROMA_NO_GUI_BUILD`. Do not replace them with another selection mechanism.
2. In `kroma-player.spec`, replace the two `.kpi` package data entries with the flattened `gui/` runtime tree. Preserve relative paths for QML (`App/`, `Nocturne/` including `Nocturne/look/`, `assets/`, `components/`, `views/`, `previews/`, `main.qml`), `qmldir`, JS, images, fonts (all 18 Barlow TTFs and `OFL.txt` under `Nocturne/fonts/`), and licenses. **Explicitly exclude `*.kpi`, `*.kpi.json`, local caches (`__pycache__`, etc.), editor artifacts and `README.md` if unwanted** — critical now that ignored local `gui/nocturne.kpi` and `gui/nocturne.kpi.json` sit directly inside `gui/`. Remove the explicit `Barlow-Regular.ttf`/`Barlow-Bold.ttf`/`OFL.txt` loop once `gui/` provides those exact paths (`Nocturne/fonts/...`), so they are not duplicated. Keep `app/vault/VaultSetup.qml`. Replace the `build/quilt-runtime/probe.kpi` prerequisite with checks for the actual staged Quilt modules and application entry files. Preserve native plugin and playback collection. Compare packaged paths against tracked runtime files in CI.
3. Remove GUI API and KPI format constants, minimums and diagnostic keys from `app/versions.py`. Remove GUI version imports and output fields from `scripts/release-manifest`. Verify the updater accepts both previous release JSON containing extra GUI fields and new JSON without them. Preserve application, plugin API, KPP, vault and other independently owned versions. Do not bump the app version as part of this refactor.
4. Remove `build-gui` steps and stale fixture references from `.github/workflows/checks.yml`, `.github/workflows/release.yml` and `packaging/build-appimage`. Review `flake.nix`, `.gitignore` (update the `gui/*.kpi` comment while keeping legacy local bundles ignored), `scripts/check-docs`, release validation, installer smoke tests and contributor commands. Remove only dependencies used exclusively by the retired compiler. Native Quilt builds may still need Qt tools. Keep the existing platform matrix and smoke coverage.
5. Do not delete user-owned or ignored files in place (local `gui/nocturne.kpi` and `gui/nocturne.kpi.json` currently sit ignored in `gui/`). Prove that stale local `gui/nocturne.kpi` and its sidecar have no effect and never appear in a new distribution.

## 6. Replace obsolete tests with behavior tests

Migrate tests alongside the code they cover. Search all fixtures and helpers. Keep the committed Quilt test setup intact: `tests/conftest.py` (`gui_engine`, updating its docstring where it mentions `qrc:` bundles and `_load_gui`), `tests/test_gui_engine.py`, `tests/test_app_module.py` and `tests/test_theme_guards.py` (which copies `GUI`, swaps `Nocturne/Nocturne.qml` for `Soft`/`Bauhaus`, and loads via `nocturne_shell.load_window`). Use the same startup loader in integration tests. Keep isolated component tests lightweight.

| Area | Required proof |
|---|---|
| Startup | From a different working directory, a fresh vault loads Nocturne without creating `.data/gui`. A preexisting vault with an alternate selection, corrupt index, arbitrary package and old environment overrides loads the same Nocturne. Compare legacy files before and after. |
| Failure | Missing `main.qml` or a broken Quilt import produces useful diagnostics and a nonzero result. No old package is tried. |
| State | Seed both settings and session documents with Nocturne and unrelated scopes. Change a preference, flush, restart and verify workspace, theme, column state and unrelated keys. Verify fresh defaults when only another GUI has state. |
| Backup | Exercise defaults, no options, legacy metadata, an existing destination and exclusion of the retired subtree. Check that existing backups remain usable and no GUI files are deleted. |
| UI | Appearance, About and Backup open without binding warnings or obsolete search results. Native controls, theme, docking, workspace restore, previews, `Soft`/`Bauhaus` theme-independence guards and first-run fonts still work. |
| Release | Build with no prebuilt GUI artifacts. Inspect output for missing assets and any `.kpi` or sidecar. Launch frozen from an empty directory. Check old and new update manifests and plugin compatibility. |

Concrete test migrations required before deleting `app/gui/gui_paths.py`, `app/gui/manifest.py`, `app/gui/compiler.py`, `app/gui/bundle.py`, `app/gui/installer.py` and `app/gui/resolver.py`:

- **Update `tests/conftest.py` `GUI = REPO_ROOT / "gui"`** (removing the Phase 8 rename comment and updating `gui_engine`'s docstring where it mentions `qrc:` bundles and `_load_gui`).
- **Update hardcoded `gui/nocturne` paths (~20 test files)** to `conftest.GUI` or `app.gui.nocturne`: `test_album_chips.py`, `test_artist_chips.py`, `test_column_sort.py`, `test_cover_masks.py`, `test_delegate_reuse.py`, `test_home_qml.py`, `test_live_resize.py`, `test_lyrics_editor_qml.py`, `test_native_scrolling.py`, `test_quilt_showcase.py`, `test_right_sidebar.py`, `test_scrollbar_priority.py`, `test_scrollbar_visibility.py`, `test_search_removals.py`, `test_settings_controls.py`, `test_sidebar.py`, `test_sidebar_elastic.py`, `test_sidebar_header.py`, `test_sidebar_pins.py`, `test_songs_header.py`, `test_title_bar.py`, plus `test_mpris.py` docstring comment.
- **Replace `bundled_gui_root` imports (~34 files outside `test_gui_bundle.py`/`test_gui_packages.py`)** with `app.gui.nocturne` or `conftest.GUI` (dropping `/ "nocturne"`): `nocturne_browse.py`, `nocturne_capture.py`, `nocturne_panels.py`, `nocturne_workspaces.py`, `test_album_artwork.py`, `test_album_contributor_chips.py`, `test_album_page_actions.py`, `test_album_search_rows.py`, `test_artist_page_actions.py`, `test_artists_grid.py`, `test_chip_stack.py`, `test_column_resize.py`, `test_contributor_chips_fit.py`, `test_delegate_reuse.py`, `test_grid_reflow.py`, `test_import_abort.py`, `test_import_append.py`, `test_import_button.py`, `test_import_clear.py`, `test_import_mixed_list.py`, `test_import_no_plugins.py`, `test_import_options_card.py`, `test_import_progress.py`, `test_import_skeleton.py`, `test_instrumental_import.py`, `test_lyrics_editor_qml.py`, `test_queue_dismiss.py`, `test_scroll_tabs.py`, `test_settings_tabs.py`, `test_tab_navigation.py`, `test_tile_size.py`, `test_track_selection_qml.py`, `test_update_dialog.py`, `test_web_status_cell.py`.
- **Remove `test_gui_bundle.rcc` (and `make_source`) imports** from all Quilt tests: `test_quilt_shell.py` (whose `compiled` fixture should load directly from source, copying the tree only for the `"missing"` fault case, and is also imported by `test_quilt_windows.py`, `test_quilt_workspaces.py`, `test_quilt_navigation.py`, `test_quilt_music_panels.py` and `test_quilt_browse_panels.py`), `test_quilt_runtime.py`, `test_quilt_theme.py`, `test_quilt_docking.py` and `test_quilt_showcase.py`.
- **Replace `tests/test_gui_bundle.py` and `tests/test_gui_packages.py`** after extracting useful coverage: keep file-based all-QML dependency compilation (`test_every_qml_file_resolves_dependencies` without the `"bundle"` case) and API load verification. Replace tests of fallback with failure diagnostics. Retain tests of genuine runtime isolation and theme behavior.
- **Update targeted references**: `test_quilt_workspaces.py` (uses `cleared.settings.guiPackage`), `test_wiring.py` (asserts `singleton.guiPackage`), `test_settings_documents.py` (`selected_gui`, `GuiViewModel`, `resolve_gui`, `ensure_official_gui_installed`, `gui_bundle_path`, `bundled_gui_source`), `test_settings_tabs.py` (verify Appearance/About search without removed GUI entries), `test_backup.py` (`includeGuis` and `.data/gui/nocturne.kpi`), `test_fetch_quilt.py` (`no_probe` stubbing `app.gui.compiler.build_bundle` and asserting `probe.kpi`), `test_versions.py` (`GuiManifest` and `version_tuple`), `test_update_apply.py` (`KROMA_GUI_DIR` env passthrough test), `test_install_kind.py` (docstring mention of `KROMA_NO_GUI_BUILD`), `test_lyrics_edit.py` (comment citing `docs/GUI_API.md`), and `test_smoke_mode.py` / update tests.

## 7. Update documentation and verify

Follow `docs/CONVENTIONS.md`. Remove the public GUI authoring guide and swap workflow from active documentation. Salvage useful ViewModel semantics, especially lyrics editing (cited by `components/playback/LyricsPane.qml` and `tests/test_lyrics_edit.py`), in internal developer documentation. Update `README.md`, `CONTRIBUTING` (if present), build/install guides, `README.md` (currently references `KROMA_GUI`, GUI API 18, `gui.json` and `gui/nocturne/`), `components/settings/README.md`, `app/system/mpris.py`, `docs/quilt/` guides (including `docs/quilt/theme-migration.md`, distinguishing the completed flattening from any future product rename), architecture indexes, startup and backup descriptions, versioning, diagrams and code comments. There are ~47 files under `docs/` and `README.md` that mention `gui/nocturne`; update all active ones to `gui/`. Update documentation checks to follow the internal reference while retaining unrelated validations (note `check-docs` is currently `continue-on-error: true` in `.github/workflows/checks.yml`). Add a decision superseding ADRs 0001 and 0010, preserve historical reasoning and fix broken links. Include a user-facing upgrade note explaining that external interfaces stop loading, old files remain on disk and new backups omit them.

Compare `scripts/check-docs` diagnostics against the baseline by path and message. Resolve new issues and stale references in changed areas. Preserve unrelated validations and report remaining failures even though CI allows this check to fail. Archive or revise this plan when the named package files are removed.

Use the repository's supported Python environment and native dependencies. Follow the playback and Quilt setup actions in CI. Run the following from the repository root, with the build prerequisites installed. Use an isolated build output if existing local artifacts need preserving.

```sh
python scripts/build-playback
python scripts/fetch-quilt
python scripts/smoke-quilt
python scripts/smoke-quilt --shell
python -m pytest -q -m "not gui"
python scripts/test-gui
python scripts/check-docs
python -m PyInstaller --noconfirm kroma-player.spec
python scripts/smoke-quilt dist/kroma-player
python scripts/smoke-quilt --shell dist/kroma-player
python scripts/smoke-plugin-host dist/kroma-player
git diff --check
```

The normal smoke wrapper clears GUI environment overrides. Add a separate subprocess test that actually passes them and asserts they are ignored. For the upgrade check, seed a disposable old vault and backup, record relative paths and hashes of legacy GUI files, then compare them after startup, shutdown and a backup with extra deletion enabled.

Keep GUI tests in separate processes as CI does. Inspect the packaged tree and exercise an upgrade from a previous installation using disposable data. Run platform-specific installer and AppImage checks where supported. Distinguish local verification from pending CI results.

Audit remaining references with the following search, including hidden workflows and untracked sources. Classify every match. Check exact casing separately because the search also finds the retained Nocturne module. Historical records, this plan, migration notes and deliberate legacy test fixtures are expected.

```sh
rg --hidden -n -i -g '!.git' -g '!build' -g '!dist' -g '!.venv' \
  '\.kpi\b|kpi_format|gui_api|gui\.json|build-gui|KROMA_(GUI|NO_GUI_BUILD)|guiVM|guiPackage|selected_gui|resolved_gui|includeGuis|backup_guis|\bguis\b|bundled_gui_root|test_gui_bundle|gui[\\/]nocturne|app\.gui\.(compiler|installer|resolver|bundle|gui_paths|manifest)|\.data/gui'
```

## Completion report

Summarize changes, removed public surface, preserved data, tests run, baseline failures, skipped platform checks and any remaining risks. Include evidence that a packaged build starts without a source checkout or GUI package, and that old files survive an upgrade. Do not claim unrun checks passed.
