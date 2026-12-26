# Testing

Read this if you are about to write a test, or need to know which of the
fifty-three test files to extend for the change you are making.

**Prerequisites:** [Containers](../02-containers.md).

---

## Running them

```bash
pytest              # the whole suite
pytest tests/test_track_query.py
pytest -k artist
```

No display needed, no vault needed, no network. That is not an accident and the
next two sections are why.

---

## The headless convention

`tests/conftest.py` sets three environment variables **before importing anything
from `app`**, and all of them have to be set that early to work:

```python
# Must be set before any Qt application is constructed, so the QML tests can
# build a real engine without needing a display.
if os.environ.get("KROMA_TEST_ONSCREEN") != "1":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

# Read by app.utils.library_paths: it turns the "fall back to the configured
# vault" behaviour into a hard error, so an unset library root can never quietly
# resolve to the developer's real music library.
os.environ["KROMA_TESTING"] = "1"

# Each QML garbage collection is done in one go.
os.environ.setdefault("QV4_GC_TIMELIMIT", "0")
```

`QT_QPA_PLATFORM=offscreen` is what lets tests build a genuine
`QQmlApplicationEngine` and load real QML on a machine with no display —
`tests/test_qml_type.py` and `tests/test_nocturne_loads.py` do exactly that. It is
forced, because a desktop session often exports the variable itself. To watch a
window-manager bug, set `KROMA_TEST_ONSCREEN=1`.

Offscreen there is no desktop to drag anything from one window to another.
`tests/test_window_drag.py` sends the events one would, and `scripts/check-window-drag`
drags with a real pointer on two desktops of its own, which nobody sees: X11 and KWin on
Wayland. They report the end of a drag differently, so run both after a change to
`PlaceDrag`, `WindowDrag`, `PanelDrop`, `CarriedTracks`, `TrackDrop` or `Pointer`. It needs
Xvfb, xdotool and KWin.

`KROMA_TESTING=1` is the more interesting one. `library_root()` normally falls
back to the configured vault when nothing has pinned a root, which under test
resolves to **the developer's real vault** — so `Track.file_path` on a seeded
test track would name a genuine audio file, and any code path that retags or
deletes would act on it. `_under_test()` turns that fallback into a hard error
with a message pointing at the fixture:

> Refusing to fall back to the real vault — point the path helpers at a
> temporary directory first.

**This happened once, before the guard existed.** The guard and the autouse
fixture below are both consequences of it.

`QV4_GC_TIMELIMIT=0` prevents a crash inside Qt 6.12. By default Qt collects QML's
garbage a few milliseconds at a time, and that can free a value that a JavaScript
`WeakMap` still holds. The next lookup ends the process with a segmentation fault.
Quilt kept its icons in one before `v1.1.0-dev.3`. Tests hit it most, since they load
many windows in one process, but the application could too, and it does not set this.
So do not use a `WeakMap` in QML.

The whole suite being able to run headless rests on one design property: **the
list models never depend on an event loop to be correct.** The coalescing flush
is exposed as `flush_now()` so a test can drive it directly — which is also how a
caller would force a synchronous read.

---

## The autouse fixtures

Two fixtures apply to every test whether it asks or not, and both exist because
a test that forgets them does something worse than fail.

### `isolated_library_root`

Points the path helpers at a throwaway vault under `tmp_path`, and puts the
previous value back afterwards. Autouse, so every test is hermetic by default.
Tests that want a vault of their own can still call `set_library_root()` —
whatever they set is saved and restored, so no test leaks its root into the next.

### `no_cover_network`

Stubs `fetch_first` **in `app/importer/import_workers.py`** so cover fetches
never reach the network. Autouse for a reason worth reading in full,
because it is not merely about speed:

> The import queue prefetches the next row's artwork while the current one is
> being written, so *any* test that drives a stash — including ones that care
> only about aborting — spawns a real HTTP fetch for every queued row unless
> something stops it. The prefetch thread outlives the row it was started for,
> and a test that finishes while it is still in a socket read drops the view
> model with a live thread under it, which is a **hard crash rather than a
> failure.**

It patches the name the *workers* call, deliberately not the one in
`app/importer/stash.py`: the tests that exercise the URL walk itself call
`stash.fetch_first()` directly and must still reach the real thing. A test wanting artwork out of a prefetch patches this same name with its
own stub, which wins because it is applied later.

---

## The fixtures you ask for

| Fixture | Gives you |
|---|---|
| `db` | A seeded SQLite library in a temporary directory, plus the shared session |
| `repo` | A `TrackRepository` over it |
| `cache` | A `TrackRowCache` with a capacity large enough not to evict during a test |
| `event_bus` | A fresh `EventBus` |
| `library` | The library context installed, as bootstrap would, and cleared afterwards |
| `queries` | A statement counter attached to the engine |
| `qt_app` | One `QGuiApplication` for the whole session |

### The synthetic library

```
1200 tracks · 40 artists · 5 genres · 60 albums
```

Every track gets a title, album, duration, bpm, key, release date, ISRC, external
id (`youtube:video`, through the id map) and cover hash, one artist and one genre. All of it is derived from the index,
so any test can predict what row *n* contains.

**Twelve hundred is a deliberate number**, not a round one:

> Deliberately more than 500 tracks so the `IN (...)` chunking in the repository
> is exercised by an ordinary full-library fetch.

`_ID_CHUNK` in `app/repositories/track_repository.py` is 500. A 400-track fixture
would leave the chunking path untested by everything that merely reads the
library. It also comfortably exceeds `PAGE_SIZE` (128), so paging, prefetch and
the settle window are all real rather than degenerate.

### `qt_app`

Session-scoped, because Qt permits only one application object per process. A
`QGuiApplication` rather than a `QCoreApplication` because the QML tests need a
GUI application object; on the offscreen platform it costs nothing extra. It sets
the same `Fusion` style `main()` does, so the GUI-loading tests do not drown in
"the current style does not support customization" notices.

### `queries` — counting statements

```python
def test_resort_reads_nothing(model, queries):
    ...
    queries.reset()
    model.sortField = "album"
    model.flush_now()
    assert len(queries) == 1        # the id query, and no row reads
```

`QueryCounter` listens on `before_cursor_execute` and records every statement.
Its docstring says why it exists:

> Several of the guarantees in this design are about *how many* queries a thing
> costs, not just what it returns — "one query before first paint", "a re-sort
> reads no rows". Those are only testable by counting.

If you change anything in the library core, this is the fixture that will tell
you whether you changed its cost.

---

## Which file to extend

### Library core and track lists

| File | Covers |
|---|---|
| `tests/test_row_cache.py` | Tier filling, LRU eviction, invalidation, and the "not fetched" versus "fetched and NULL" distinction |
| `tests/test_track_query.py` | Filters, sort, the coalesced first query, and the add/update/delete reactions |
| `tests/test_qml_type.py` | That `TrackQuery` is instantiable from real QML under `Kroma.Library 1.0` |
| `tests/test_delegate_reuse.py` | That a page read names only the roles it could have filled |
| `tests/test_scroll_tabs.py` | `setVisibleRange()`, the settle window, and demand for pages the viewport has left |

### Playback and queue

| File | Covers |
|---|---|
| `tests/test_queue_playback.py` | Loading, advancing, and the two decks |
| `tests/test_queue_policy.py` | The three queue rules: resilience, the listen threshold, and Next as a deliberate "done with this" |
| `tests/test_queue_session.py` | The saved queue: restored whole, refused when damaged, and overruled by an earlier version that ran since |
| `tests/test_queue_rules.py` | What sits under them: up next, the collection, passes, shuffle and repeat, including random actions on fixed seeds |
| `tests/test_shuffle_mix.py` | The order a shuffle comes up with, compared with a plain random one over many fixed seeds |
| `tests/test_shuffle_traits.py` | The tags a shuffle reads, in how many queries, and how long the button takes with 10,000 songs |
| `tests/test_autoplay_queue.py` | When the queue asks for similar songs, where they go among its parts, and what removes them |
| `tests/test_autoplay_search.py` | Which songs count as similar, in a library made for it, and that a private session never opens the history file |
| `tests/test_autoplay.py` | The two together with the real services: answers that come too late, nothing found, a failed search, and closing during one |
| `tests/test_leaning.py` | How much each song pulls on a shuffle, and how long that takes to read from a long history |
| `tests/test_adaptive_playback.py` | Shuffle and Autoplay leaning with the real services, and everything that makes them stop |
| `tests/test_player_bar.py` | The shuffle and repeat buttons, their keys, and Play and Shuffle on every page, in the real window |
| `tests/test_queue_panel.py` | The queue page's headings and the gaps they lie in, frame by frame: while songs play, scroll, move and are dragged. A selection across a gap, the last line and its Autoplay switch, and Clear |
| `tests/test_queue_removal.py`, `tests/test_queue_dismiss.py` | Removal paths and what happens to selection |
| `tests/test_audio_device.py` | `resolve_output_device()` when the saved device is gone |
| `tests/test_mpris.py` | Metadata conversion, the adaptors, and inertness without a bus |

### Import

Over twenty files, because it is the largest subsystem and its states are the
easiest thing in the app to get subtly wrong. Almost all of them use the fake
providers in `tests/fakes/providers.py` — a `FakeRegistry` that answers from
dictionaries — so they run with no plugin process and no network.

| File | Covers |
|---|---|
| `tests/test_import_states.py` | The six-state classifier |
| `tests/test_import_progress.py`, `tests/test_import_button.py` | Progress reporting and the action surface |
| `tests/test_import_cancel.py`, `tests/test_import_abort.py` | Cancelling a search, and aborting a stash queue |
| `tests/test_import_append.py`, `tests/test_import_mixed_list.py` | Several sources gathered into one list |
| `tests/test_import_remove.py`, `tests/test_import_clear.py` | Rows leaving, by hand and by `clear_imported` |
| `tests/test_import_unmatched.py` | Rows nothing matched, and upgrading them later |
| `tests/test_import_from_source.py`, `tests/test_import_from_web.py`, `tests/test_import_album.py` | The three side doors past the scan |
| `tests/test_csv_import.py` | Reading a CSV, and the id columns a plugin adds |
| `tests/test_import_no_plugins.py` | A plain install: a folder imports with its own artwork, and nothing online is offered |
| `tests/test_import_options.py`, `tests/test_import_options_card.py` | The options card, and the rule it counts and applies |
| `tests/test_import_skeleton.py` | The placeholder rows a run draws before its results land |
| `tests/test_instrumental_import.py` | Installing a file as an existing track's instrumental |
| `tests/test_cover_prefetch.py` | The one worker that runs beside another |
| `tests/test_download_cap.py` | One fetch at a time, and a refusal that says why |

### Plugins

| File | Covers |
|---|---|
| `tests/test_plugin_manifest.py` | What a `plugin.json` may say, and what it is refused for |
| `tests/test_plugin_package.py`, `tests/test_plugin_compile.py`, `tests/test_plugin_signing.py` | The `.kpp` file: hostile and damaged ones, what compiling leaves in it, who signed it |
| `tests/test_plugin_install.py` | What is refused leaves nothing behind, atomic upgrade and rollback, uninstall |
| `tests/test_plugin_process.py` | The process and the protocol: concurrency, cancel, timeout, crashes, backoff, idle stop, safe mode |
| `tests/test_plugin_consent.py` | The three consent gates |
| `tests/test_external_ids.py` | Where ids are kept, and the rules for writing one |
| `tests/test_plugin_toggle_preserves_data.py` | Off, uninstalled, edited around, reinstalled — nothing lost |
| `tests/test_no_online_services_in_core.py` | That the core names no online service |
| `tests/test_plugin_parts.py`, `tests/test_plugin_functions.py`, `tests/test_plugin_interface.py` | What a plugin inside Kroma is made of: its folder, its functions, its files |
| `tests/test_plugin_inside.py` | Running one, and taking back what it was given |
| `tests/test_plugin_launch.py`, `tests/test_plugin_launch_guard.py` | Real launches with good and broken ones. There is always a window |
| `tests/test_plugin_restart.py`, `tests/test_restart.py` | What waits for a restart, and restarting |

The process tests start the real fixture plugin, `tests/fixtures/plugins/echo/`,
through the real `app/plugins/host_entry.py`, and carry the `plugin_process`
marker. `tests/fakes/plugin_env.py` points every plugin folder at the test's own
temp directory, so nothing a test installs reaches the developer's real
plugins.

### Artists

| File | Covers |
|---|---|
| `tests/test_artists.py` | The service: rename, conflict refusal, orphan sweep |
| `tests/test_artist_edit.py` | Staged edits, and that a kept source is not announced deleted |
| `tests/test_artist_identify.py` | Working an artist's id out from their tracks, through a fake identity provider |
| `tests/test_artist_enrichment.py` | Portrait fetch on the way in, and that it never fails a track |
| `tests/test_artist_artwork.py` | Portraits sharing the cover store |
| `tests/test_artist_order.py` | Per-track credit order |
| `tests/test_artist_migration.py` | The `position` backfill against a database that predates the column |
| `tests/test_artists_grid.py`, `tests/test_artist_chips.py` | The list model and the editor's chip input |

### Everything else

| File | Covers |
|---|---|
| `tests/test_wiring.py` | The registry graph and the context properties |
| `tests/test_worker_threads.py` | `own_worker()` — connection order and reference lifetime |
| `tests/test_nocturne_loads.py` | Every QML file finds its imports, and the window loads against the real backend without a warning |
| `tests/test_startup.py` | The real `main()`, in its own process: a fresh vault, an upgraded one, and an interface that cannot load |
| `tests/test_loading_window.py` | The real `run.py`, in its own process: the loading window from before the import until the interface has drawn |
| `tests/test_native_window.py` | The frameless-window repair, and that it is a no-op off Windows |
| `tests/test_backup.py` | Manifest round-trip, identity refusal, the WAL snapshot, `.part` sweeping |
| `tests/test_export.py` | Naming, collisions, formats, and the `.part` discipline |
| `tests/test_cover_cache.py`, `tests/test_cover_masks.py` | The store, dedup, and the provider's byte-bounded LRU |
| `tests/test_search_modes.py`, `tests/test_web_search_rows.py`, `tests/test_web_status_cell.py` | Mixed results, web rows, and per-row status |
| `tests/test_playlist_ordering.py` | Position bookkeeping and the reorder round-trip |
| `tests/test_track_edit.py` | Staged edits, the retag, and the refresh-from-source offer |
| `tests/test_settings_tabs.py` | The typed façades and their defaults |

---

## Conventions worth following

**Drive the flush, do not sleep.** `flush_now()` exists so a test never waits on
a timer. A test containing `time.sleep` is a test that will be flaky on a loaded
machine.

**Count queries when you are claiming a cost.** If the change you are making is
"this should not re-read rows", the assertion is `len(queries)`, not a comment.

**Pin the reason, not the implementation.** The queue tests assert the three
rules from `app/queue/queue_manager.py`'s docstring — a track passed over does
not leave the queue, a track heard briefly does not enter history, Next always
records the play — rather than asserting the shape of `_displace_current()`.

**A worker test must join its thread.** See
[Threading](threading.md); a test that drops a view model with a live thread
under it crashes the runner rather than failing.

**Never write outside `tmp_path`.** The autouse fixture makes that the default;
do not undo it.

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a field to the catalog | Extend `tests/test_row_cache.py` for the tier, and `tests/test_track_query.py` if it is sortable or filterable |
| Add a migration | Add a test to `tests/test_artist_migration.py` — it is the pattern for "build a database without the column, migrate, assert" |
| Add a view model | `tests/test_wiring.py` will fail until it is registered; add behaviour tests in a file named for the feature |
| Add a worker | Extend `tests/test_worker_threads.py` if the ownership wiring is unusual; otherwise test the subsystem |
| Change something that costs queries | Use the `queries` fixture and assert the count. That is the only way the guarantee survives the next refactor |
| Test QML | Copy `tests/test_qml_type.py`. It builds a real engine on the offscreen platform |
| Test a GUI component | Build the engine with `gui_engine()` from `tests/conftest.py`: it adds `gui/` and Quilt to the import path and sets Nocturne's theme, as `tests/test_gui_engine.py` shows |
