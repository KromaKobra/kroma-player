# Ship Nocturne with Kroma Player

## Assignment for the implementing agent

Implement this migration end to end in the current checkout. Kroma ships exactly one UI, Nocturne, with the installed application. Retire the public GUI API, interchangeable interfaces and the entire Kroma Player Interface (.kpi) format, including developer tools and test probes. Preserve Nocturne's appearance and behavior apart from controls and text specific to replaceable GUIs. Keep Quilt, workspaces, the internal Python–QML bridge and the separate plugin system.

Start by reading the current diff, including staged changes and untracked test helpers. This plan was written while Quilt and GUI tests were being edited. Reconcile those edits in place. Do not reset the checkout, overwrite unrelated work, change the Quilt pin, or touch anyone's real vault. Use disposable directories for migration tests. Record baseline failures before editing. Work through all phases and report results without publishing a release.

## Design decisions

- Keep `gui/nocturne/` as the single source tree. Include its runtime files as PyInstaller application data at the same relative path. This is embedding at the installation level. The QML remains readable inside the installation. No separate resource archive, compiler, manifest, installation step, or supported override path is needed.
- Use the same file-based QML loading path in development and frozen builds. A checkout sees QML edits on the next run. A packaged installation runs independently of the checkout, working directory, vault contents and environment variables formerly used to select a GUI.
- Keep backend services independent of Qt Quick presentation. Retain ViewModels, image providers, internal registrations, native window integration, gestures and Quilt. Remove only the public compatibility promise and package-specific code. Avoid a wholesale rewrite of context properties or a redesign of the shell.
- Preserve the existing on-disk settings and session keys under `gui.nocturne`. Leave other GUI namespaces, legacy selection keys, vault files and old backups intact and inert. No destructive cleanup, schema bump, new plugin API, theme format or replacement GUI abstraction is part of this work.

## 1. Protect shared code and establish the new entry point

1. Move `version_tuple` from `app/gui/manifest.py` into `app/update/release.py` if the updater is its only remaining consumer. Otherwise put it in a small shared version utility. Preserve comparison semantics, including the updater's separate padding and validation. Move the applicable tests from `tests/test_versions.py` and update imports before deleting the manifest.
2. Add a small private path helper in `app/gui/nocturne.py`. Resolve the application root from `Path(sys._MEIPASS)` when frozen and `Path(__file__).resolve().parents[2]` in a checkout. Resolve Nocturne under `gui/nocturne`. Reuse an existing equivalent application root helper if available. Never search the current directory or vault.
3. In `app/main.py`, replace the bundle loader with a private QML loading function taking an engine, a known import root and an entry file. The normal startup wrapper always loads Nocturne's `main.qml`. Only internal preview and smoke code needs other entries. Add the Nocturne root to the engine import path for the `Nocturne` module, then call `quilt.add_import_path(engine)` so the staged native modules take precedence. Load the absolute file with `QUrl.fromLocalFile`.
4. Retain warning collection, signal disconnection, root-count checks and actionable Quilt diagnostics. Missing files, import errors or no new root must make startup return nonzero with the failing path. Never fall back to an old interface. Keep the first-run vault picker, type registration order, engine ownership, media controls and shutdown persistence working.
5. Delete the vault-specific QML cache setup. Let Qt manage its normal cache and honor existing Qt diagnostics and cache overrides. Check a warm restart and a changed source file. Do not introduce a new cache manager without a measured need.

## 2. Disconnect package selection and preserve state

- In `app/bootstrap.py`, remove official installation, GUI resolution and the `resolved_gui` and `gui_view_model` services. In `app/main.py`, remove `guiVM`, resolution checks, mounting, fallback and cache helpers. Keep the rest of `CONTEXT_PROPERTIES` as an internal mapping.
- In `app/viewmodels/settings_view_model.py`, make the Nocturne scope a private constant. Remove the package constructor parameter and `guiPackage` property. Update all call sites, especially the per-engine settings singleton factory in `app/main.py`, to share the same store while retaining per-engine QObject ownership. Keep delayed flushing and the durable/session split.
- In `app/settings/store.py`, remove the selected-GUI accessor and constant. Keep the existing scoped storage helpers for this migration. Ignore old `selected_gui` and `backup_guis` values, even when malformed. Do not copy a third-party GUI's preferences into Nocturne. Preserve unknown keys when rewriting files.
- In `gui/nocturne/views/settings/tabs/AppearanceTab.qml`, remove GUI discovery, selection, restart notice, folder and refresh actions, and corresponding search entries. Keep appearance controls. In `AboutTab.qml`, remove package, build ID and GUI API details and refresh calls. Keep the application version and useful credits. Remove obsolete references in settings navigation, search metadata, translations and tests if present.
- Delete `app/viewmodels/gui_view_model.py`. Keep app and plugin settings, theme, panel state, sidebar pins, playback and queue persistence unchanged.

## 3. Retire GUI backup support safely

- Remove the interface option from `gui/nocturne/components/dialogs/BackupDialog.qml`, `app/viewmodels/backup_view_model.py`, `app/settings/backup.py`, `app/backup/plan.py`, `app/backup/layout.py` and `app/backup/apply.py`. Update option validation, summaries, defaults, and serialized metadata together. Verify that no remaining selection disables or enables the backup action incorrectly.
- New backups must exclude the entire legacy `.data/gui/` subtree, even when copying a vault with an old index, packages, source files or cache. Keep preferences and workspaces included according to the existing settings option. Check whether any broad data-directory traversal needs an explicit exclusion.
- Exercise the existing backup reader and subsequent backup against an old destination containing the former option and GUI files. Tolerate obsolete fields, preserve unrelated content and avoid treating retired files as deletions to propagate. Verify legacy GUI files never enter plan.extras, including with delete_extras enabled. Confirm ordinary extra files still follow the existing deletion policy. Never load restored packages. Update `app/vault/vault_version.py` documentation. Keep existing compatible vault and backup versions.

## 4. Make Quilt tools independent of GUI packages

- Keep `app/gui/quilt.py` responsible for the native runtime and import path. Replace manifest cloning in `preview_of` with fixed paths for `QuiltPreview.qml`, `DockPreview.qml` and `QuiltShowcase.qml` under Nocturne's previews directory. Update `scripts/preview-quilt` to use the shared loader and preserve all preview modes.
- Keep `packaging/quilt/probe/main.qml` as a standalone smoke fixture. Ship it at the same relative path via the spec. Load it directly from the application root in a separate engine with Quilt imports. Remove the probe's `gui.json` and all probe compilation from `scripts/fetch-quilt` and `scripts/build-quilt`. Preserve pinned download verification, staging, native module checks and license handling.
- In `app/smoke.py`, remove resolved GUI lookups and manifest conditions. Always exercise Nocturne, the independent Quilt probe and the Nocturne theme preview. Keep the existing report structure, stage names, shader checks, warning checks and `--quilt-shell` assertions expected by `scripts/smoke-quilt` and installer tests. Use a fixed Nocturne label where the report needs one.
- Handle reused build directories. The fetch script can return early on a matching hash and the spec collects the entire runtime tree. Exclude old probe bundles and sidecars from packaging even if the staged runtime predates this change. Test both cached and fresh runtimes.

## 5. Remove the distribution machinery and update releases

1. Once consumers are migrated, remove `bundle.py`, `compiler.py`, `gui_paths.py`, `installer.py`, `manifest.py` and `resolver.py` from `app/gui/`. Simplify its `__init__.py` to remove eager imports and exports. Keep native helpers. Delete `scripts/build-gui` and `gui/nocturne/gui.json`. Retire `KROMA_GUI`, `KROMA_GUI_DIR` and `KROMA_NO_GUI_BUILD`. Do not replace them with another selection mechanism.
2. In `kroma-player.spec`, replace the two package data entries with the Nocturne runtime tree. Preserve relative paths for QML, qmldir, JS, images, fonts, licenses and previews. Exclude local caches, editor artifacts and generated bundles. Deduplicate the existing Barlow entries while keeping the vault picker's expected font paths. Keep VaultSetup.qml. Replace the probe bundle prerequisite with checks for the actual staged Quilt modules and application entry files. Preserve native plugin and playback collection.
3. Remove GUI API and KPI format constants, minimums and diagnostic keys from `app/versions.py`. Remove GUI version imports and output fields from `scripts/release-manifest`. Verify the updater accepts both previous release JSON containing extra GUI fields and new JSON without them. Preserve application, plugin API, KPP, vault and other independently owned versions. Do not bump the app version as part of this refactor.
4. Remove build-gui steps and stale fixture references from both GitHub workflows and `packaging/build-appimage`. Review `flake.nix`, `.gitignore`, release validation, installer smoke tests and contributor commands. Remove only dependencies used exclusively by the retired compiler. Native Quilt builds may still need Qt tools. Keep the existing platform matrix and smoke coverage.
5. Do not delete user-owned or ignored files in place. Prove that stale local `gui/nocturne.kpi` and its sidecar have no effect and never appear in a new distribution.

## 6. Replace obsolete tests with behavior tests

Migrate tests alongside the code they cover. Search all fixtures and untracked helpers. Preserve the in-progress `tests/conftest.py` and `tests/test_gui_engine.py` theme setup. Use the same startup loader in integration tests. Keep isolated component tests lightweight.

| Area | Required proof |
|---|---|
| Startup | From a different working directory, a fresh vault loads Nocturne without creating .data/gui. A preexisting vault with an alternate selection, corrupt index, arbitrary package and old environment overrides loads the same Nocturne. Compare legacy files before and after. |
| Failure | Missing main.qml or a broken Quilt import produces useful diagnostics and a nonzero result. No old package is tried. |
| State | Seed both settings and session documents with Nocturne and unrelated scopes. Change a preference, flush, restart and verify workspace, theme, column state and unrelated keys. Verify fresh defaults when only another GUI has state. |
| Backup | Exercise defaults, no options, legacy metadata, an existing destination and exclusion of the retired subtree. Check that existing backups remain usable and no GUI files are deleted. |
| UI | Appearance, About and Backup open without binding warnings or obsolete search results. Native controls, theme, docking, workspace restore, previews and first-run fonts still work. |
| Release | Build with no prebuilt GUI artifacts. Inspect output for missing assets and any .kpi or sidecar. Launch frozen from an empty directory. Check old and new update manifests and plugin compatibility. |

Replace the useful coverage of `tests/test_gui_bundle.py` and `tests/test_gui_packages.py` before removing obsolete cases. Migrate all imports of their helpers, especially the rcc fixture. Review `test_quilt_runtime.py`, `test_quilt_shell.py`, `test_quilt_workspaces.py`, `test_fetch_quilt.py`, `test_wiring.py`, `test_settings_documents.py`, `test_settings_tabs.py`, `test_backup.py`, `test_versions.py`, update tests, and Nocturne capture helpers. Replace tests of fallback with failure diagnostics. Retain tests of genuine runtime isolation and theme behavior.

## 7. Update documentation and verify

Follow docs/CONVENTIONS.md. Remove the public GUI authoring guide and swap workflow from active documentation. Salvage useful ViewModel semantics, especially lyrics editing, in internal developer documentation. Update README, CONTRIBUTING, build/install guides, Nocturne README, Quilt guides, architecture indexes, startup and backup descriptions, versioning, diagrams and code comments. Update documentation checks to follow the internal reference while retaining unrelated validations. Add a decision superseding ADRs 0001 and 0010, preserve historical reasoning and fix broken links. Include a user-facing upgrade note explaining that external interfaces stop loading, old files remain on disk and new backups omit them.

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

Keep GUI tests in separate processes as CI does. Inspect the packaged tree and exercise an upgrade from a previous installation using disposable data. Run platform-specific installer and AppImage checks where supported. Distinguish local verification from pending CI results.

Audit remaining references with the following search, including hidden workflows and untracked sources. Classify every match. Historical records, this plan, migration notes and deliberate legacy test fixtures are expected.

```sh
rg --hidden -n -i -g '!.git' -g '!build' -g '!dist' -g '!.venv' \
  '\.kpi\b|kpi_format|gui_api|gui\.json|build-gui|KROMA_(GUI|NO_GUI_BUILD)|guiVM|guiPackage|selected_gui|resolved_gui|includeGuis|backup_guis|app\.gui\.(compiler|installer|resolver|bundle|gui_paths|manifest)|\.data/gui'
```

## Completion report

Summarize changes, removed public surface, preserved data, tests run, baseline failures, skipped platform checks and any remaining risks. Include evidence that a packaged build starts without a source checkout or GUI package, and that old files survive an upgrade. Do not claim unrun checks passed.
