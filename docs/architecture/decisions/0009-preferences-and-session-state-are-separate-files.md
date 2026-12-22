# 0009. Preferences and session state are separate files, and a GUI keeps none of its own

**Status:** Accepted · **Date:** 2026-09
**Affects:** `app/session.py`, `app/settings/document.py`, `app/settings/file.py`,
`app/settings/store.py`, `app/viewmodels/settings_view_model.py`,
`app/bootstrap.py`, `app/main.py`, `app/backup/layout.py`, and Nocturne's `Theme.qml` (since replaced by `gui/App/Appearance.qml`, `ViewPrefs.qml` and `Session.qml`)

> **Since [ADR 0017](0017-kroma-ships-one-interface.md) (2026-12)** there is one
> interface. The two files, their shape and the boundary below are unchanged.
> What went is everything about *which* interface: the `selected_gui` key, the
> package manifest that named the scope, and the installer. The scope is now the
> constant `gui.nocturne`.

## Context

Everything a user could change was persisted through two unrelated mechanisms,
and one of them was in the wrong place.

**`session.json` held one flat `settings` bag** mixing three unlike things:
disposable session state (the queue, the history, window geometry), durable
preferences (the download consent record, the backup destination, the separation
interpreter path), and GUI presentation state (column widths). They shared one
lifetime and one blast radius. `load_session()` returns `{}` on **any** error, so
a torn write to the queue also revoked the download agreement and forgot which
drive backups went to.

**Nocturne kept its look in a `nocturne.ini`** inside `gui/` — a QSettings file
written by a QML `Settings` object pointed at `Qt.resolvedUrl("../nocturne.ini")`,
i.e. *inside the GUI package directory*. That was wrong in four independent ways:

- it wrote into the install tree, which is read-only in a Nix or packaged build;
- backups never carried it — `DATA_FILES` listed only `session.json` and
  `vault.json`;
- it forced defensive complexity into app/gui/installer.py, where the
  user-modified check and the install step each carried long docstrings
  explaining that they had to ignore and preserve this one file or GUI updates
  would either never run or wipe the user's theme;
  *(that complexity is gone as of
  [ADR 0010](../decisions/0010-guis-ship-as-compiled-kpi-bundles.md) — a compiled
  bundle has nowhere inside it to write, which removes the problem rather than
  defending against it;)*
- a build cut from a tree containing the file would have shipped a developer's
  personal accent inside the bundle, and a refresh would then have overwritten
  every user's copy.

The stated reason for that location — *"Kroma Player sets no organization name,
so QSettings cannot derive a storage location"* — had been **stale for some
time**: `app/main.py` sets both `setOrganizationName("kroma")` and
`setApplicationName("kord")`.

The real blocker was different, and it is the one worth recording: **`Theme.qml`
is a `pragma Singleton`, and QML singletons cannot see root-context properties.**
`settingsVM` is a root-context property. A theme file is a singleton by nature —
every component reads it — so it had no way to reach persistence at all, and
reaching for `QtCore.Settings` was the only thing left.
`gui/components/tracks/ColumnLayouts.qml` documented the same limitation from
the other side: it is *not* a singleton, specifically so it could be handed
`settingsVM`.

## Decision

**Two files, one shape, and the backend does the nesting.**

- **`<vault>/.data/settings.json`** — durable. *How you like it*: everything in
  the Settings tab, plus every GUI look-and-feel preference. Written through
  `write_json_atomic()`.
- **`<vault>/.data/session.json`** — disposable, `"version": 2`. *Where you
  were*: the queue, the history, the window, which page was open, which GUI to
  load next. Written in place, error swallowed, as it always was.

Both share one shape and one reader/writer, `app/settings/document.py`:

```json
{"version": 1, "app": {"<key>": …}, "gui": {"<package>": {"<key>": …}}}
```

**`nocturne.ini` is gone.** Its keys are re-homed into the two documents under
`gui.nocturne`. A leftover copy used to need sweeping, because the installer
deliberately carried unshipped files across every update and it would otherwise
have lingered forever; since
[ADR 0010](0010-guis-ship-as-compiled-kpi-bundles.md) a package is a read-only
compiled bundle, so nothing can accumulate inside one and there is nothing to
sweep.

**The `app`/`gui` boundary moves from string-prefixing to structural
containment.** The old `gui_key` helper is deleted. A GUI hands over a leaf key and
`SettingsStore.gui_set()` places it at `doc["gui"][package][key]`, where
*package* comes from the loaded interface's manifest — already validated — and
never from QML.

**Leaf keys stay flat dotted strings.** Nesting on every dot would make
`columns.queue` — a key whose *value* is JSON — indistinguishable from a real
two-level path, and round-tripping it would need escaping rules.

**The store is registered as a QML singleton type**, `Kroma.Settings`, alongside
the existing `settingsVM` context property. That is what removes the reason a GUI
had to keep a file of its own. It is additive, so no `GUI_API_VERSION` bump.

**No migration.** `SESSION_VERSION` goes to `2` and both files reset to defaults
once. This is free rather than lossy-by-accident: `load()` already returns `{}` on
a version mismatch, so discarding the old file needed no new code. Users lost,
exactly once: accent, theme mode, column widths, sort orders, window size, queue
and history, the download consent (re-asked — it fails closed, which is correct),
and `lyrics_tag_sweep_done` (the sweep re-runs once; it is idempotent).

## Consequences

**Good.**

- **The two documents have independent lifetimes.** Deleting `session.json`
  gives a fresh-looking launch with every preference intact; a torn queue write
  can no longer revoke the download agreement. That property is the point of the
  split, and `tests/test_settings_documents.py` pins it in both directions.
- **A read-only install works.** Settings save on a Nix or packaged build, which
  the old location could not survive.
- **Backups carry preferences.** `DATA_FILES` gained `settings.json`; a restored
  vault comes back with its accent, its backup destination and its consent record.
- **The installer got simpler and its docstrings got shorter.** It no longer has
  to reason about a specific GUI's state file.
- **A second GUI can store its own preferences** without inventing a file, and
  without colliding.
- **One live bug is fixed on the way through.** `GuiViewModel.select()` mutated
  its own copy of the session dict and called `save_session()` directly, while
  `SettingsStore` held a shallow copy that never saw the change — so the next
  flush, 750 ms after any column drag, wrote the boot-time value back and
  silently reverted the user's choice of GUI. Selection now goes through the
  store: one writer, one write path.

**The cost: a QML singleton registration with two sharp edges**, both found by
running the test suite rather than by reading the docs.

- **It must happen once per process.** Qt caches each compiled QML file against
  the type ids current when it was compiled, so a second registration invalidates
  every unit compiled before it. The symptom is not a complaint about the
  singleton — it is the *next* engine reporting `Theme.qml` as unavailable and
  loading no window.
- **It registers a factory, not an instance.** Qt refuses to let one registered
  instance be reached from two engines. So each engine builds its own
  `SettingsViewModel` over the one store — which is the part that decides where a
  value lands, and the part that has to be shared.

Neither matters to the application, which builds one engine. Both matter to the
tests, which build twenty-two.

**Also true.** `Theme.prefs` had to stay a real `QtObject` with real properties
rather than becoming reads of `SettingsStore.value()`: `value()` is a `Slot`, not
a notifying property, and binding ~40 call sites to it would have left the
interface unable to repaint on an accent change. The properties are seeded from
the store and written back on change, guarded until `Component.onCompleted` so a
first launch does not write every default straight back.

## Alternatives

**One file, keep the flat bag, just add the ini's keys to it.** The cheapest
change, and it leaves the blast radius exactly as it was: a queue write still
takes the download agreement with it when it tears. The whole reason to touch
this was that one lifetime was being shared by state with three different values.

**Give QSettings a proper home instead of a file in the package.** The stated
reason for the package location was stale, so this was available: an organisation
name is set, and QSettings would have found a per-user path on its own. But it
puts a GUI's preferences *outside the vault*, which breaks the property that a
vault is a portable, self-contained library — copy it to another machine and the
interface comes back at defaults. It also leaves two persistence mechanisms in
the app for no gain.

**Nest the leaf keys on every dot.** Prettier files, and `columns.queue` becomes
ambiguous with a real two-level path the moment anything stores JSON under a
dotted name — which Nocturne does, six times. Escaping rules to disambiguate
would be more machinery than the readability is worth.

**Let the GUI do its own namespacing and trust it.** The `app`/`gui` split is a
security boundary — it is what stops a GUI granting itself the download
permission — and a boundary a caller enforces on itself is not one.

**Register `settingsVM` as a singleton instance rather than a factory.** The
obvious reading of the Qt API, and what this was first written as. Qt permits
exactly one engine per registered instance; the second engine gets a singleton
with no methods and a warning that names neither the cause nor the file.
