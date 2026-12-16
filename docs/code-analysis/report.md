# Kroma Player code analysis

2026-11-08 · branch `unstable` at `4262357` ("improved scrolling (trackpad support broken)")

## Summary

Yes, there are real problems. The review found five high-severity bugs, two real
security vulnerabilities and six performance problems that freeze or slow the
interface, plus about twenty smaller issues.

Most of the serious trouble has one cause. Import and download workers write through
the single database session the whole app shares, and the events they fire run Qt
model and audio-player code on the worker's thread. `PlaylistsViewModel` already
shows the fix; the other event subscribers don't use it.

Fix these first:

1. Make event-bus handlers run on the GUI thread, and give each worker its own
   database session ([H1](#h1-one-database-session-is-shared-across-threads),
   [H2](#h2-qt-models-and-the-audio-player-are-changed-from-worker-threads)).
2. Make importing a track all-or-nothing, and stop imports cleanly at the track id
   limit ([H3](#h3-imports-can-leave-tracks-with-no-audio-file-hard-limit-of-65535-imports)).
3. Match album names with Unicode-aware lowercasing
   ([H4](#h4-albums-with-non-ascii-capitals-are-duplicated-on-every-import)).
4. Load separation model checkpoints with `weights_only=True`
   ([S1](#s1-loading-a-separation-model-can-run-arbitrary-code)).

Findings marked **confirmed** were reproduced with a script against the real code
(see [Reproduction scripts](#reproduction-scripts)). Timings come from a synthetic
library of 20,000 tracks, 2,000 albums and 3,000 artists on tmpfs, so anything that
commits a lot is slower on a real disk.

---

## High-severity bugs

### H1. One database session is shared across threads

**Where:** `app/bootstrap.py:102`, `app/importer/stash.py:105`,
`app/importer/fetch.py:173`, `app/viewmodels/search_view_model.py:767`,
`app/viewmodels/import_view_model.py:2162`

The app creates one SQLAlchemy `Session`, and every repository and service uses it:

```python
# app/bootstrap.py:102
session = db_manager.create_session()
```

Import and download workers then create tracks through it, off the GUI thread:

```python
# app/importer/stash.py:105 — runs on ImportStashWorker / FetchAudioWorker threads
track_id = track_service.create_track_with_relationships(track_info)
```

The docstring at `search_view_model.py:724-735` already explains why this is unsafe
("a SQLAlchemy session is not thread-safe. Two workers finishing at once can
interleave their flushes…"). But the one-writer guards are separate per view model:

- search allows one download at a time (`_downloading_uid`, `search_view_model.py:767`);
- import allows one stash at a time (`_stash_active`, `import_view_model.py:2162`).

Neither checks the other, so a search download and an import stash can write at the
same time. Separately, the GUI thread keeps using the same session the whole time a
stash runs: row fetches when list rows are painted, the `TrackQuery` requery that the
worker's own `track.added` triggers, and any edit the user makes. Workers also read
through it for artist enrichment (`ArtistRepository.identities_for_names`) and write
lyrics through it (`LyricsService.save`).

**What can go wrong**

- A GUI-thread commit (adding to a playlist, saving an edit) commits a worker's
  half-built track.
- "Session is already flushing" or cursor errors, and an import that succeeded is
  reported as failed.
- List rows that stay blank. `TrackRowCache.fetch` logs and swallows a failed fetch,
  and `TrackListModel._mark_unresolved` (`app/library/list_model.py:387`) then marks
  the whole batch unresolved, so those rows aren't requested again until the list
  reloads.

**Fix:** give each worker its own short-lived session from
`db_manager.session_factory` (`DatabaseManager.session_scope` already exists) with
repositories built on it, or hand the final write back to the GUI thread. Either way,
use one app-wide writer guard rather than one per view model.

### H2. Qt models and the audio player are changed from worker threads

**Confirmed** (`repro_thread.py`). **Where:** `app/events/event_bus.py:22-26` and its
subscribers.

`EventBus.emit` calls each handler directly, on whatever thread emits:

```python
# app/events/event_bus.py:22
def emit(self, event_type: str, *args, **kwargs) -> None:
    if event_type in self._subscribers:
        for handler in self._subscribers[event_type]:
            handler(*args, **kwargs)
```

Workers emit `track.added` (inside `create_track_with_relationships`),
`backing_track.added`, and, through a plain lambda, `plugins.changed`. These
handlers then run on the worker thread:

| Handler | Location | What it does on the worker thread |
| --- | --- | --- |
| `AlbumsViewModel._on_albums_changed` | `app/viewmodels/albums_view_model.py:218` | `beginResetModel()`, full reload through the shared session, `endResetModel()` |
| `ArtistsViewModel._on_artists_changed` | `app/viewmodels/artists_view_model.py:216` | the same |
| `PlayerViewModel._on_backing_availability_changed` | `app/viewmodels/player_view_model.py:611` | `audio_backend.crossfade_to()`: `QMediaPlayer.setSource()`, stops a `QVariantAnimation` |
| `PinsViewModel._schedule_refresh` | `app/viewmodels/pins_view_model.py:38` | `QTimer.start()`, which Qt refuses from another thread, so pins don't refresh after an import |
| `AlbumsViewModel` / `ArtistsViewModel._on_plugins_changed` | `albums_view_model.py:146`, `artists_view_model.py:131` | `dataChanged.emit()` |

Emitting `track.added` from a thread named `import-worker` showed both grid models
calling `beginResetModel()` on `import-worker`.

The audio case is the normal flow of the instrumental feature. The mic button
generates an instrumental for the playing track. `SeparationWorker` installs it on its
own thread (`app/separation/workers.py:104` → `BackingTrackService.install` →
`mark_available` → `emit`). With instrumental mode on, `_category_for` returns `bt`
and the player crossfades from the worker thread. The comment above the handler even
says it "can arrive on a worker thread".

The `plugins.changed` case: `app/bootstrap.py:137` forwards the host's Qt signal
through `lambda: event_bus.emit("plugins.changed")`. A lambda has no receiver object,
so PySide runs it on the emitting thread. The host emits from `_start()`, which
always runs on a worker because `PluginProcess.call` refuses the main thread.

**Fix:** `PlaylistsViewModel` already does this right
(`app/viewmodels/playlists_view_model.py:156`): its handler only emits a Qt signal,
and the reload happens in the slot on the model's own thread. The best place to fix
it once is `EventBus` itself: make it a `QObject` and deliver every event to the GUI
thread through a queued signal, so no subscriber has to remember.

### H3. Imports can leave tracks with no audio file; hard limit of 65,535 imports

**Confirmed** (`repro_ceiling.py`). **Where:** `app/importer/stash.py:105-130`,
`app/utils/library_paths.py:138`, `app/services/track_service.py:959`,
`app/audio/qt_multimedia_backend.py:563`

`finalize_and_stash` commits the database row before the file is in the vault, with
no cleanup if a later step fails:

```python
# app/importer/stash.py
track_id = track_service.create_track_with_relationships(track_info)  # :105 commits the row
...
track_info["local_id"] = normalize_local_id(track_id)                  # :125 can raise
tag_opus_file(opus_path, track_info, ...)                              # can raise
_stash_to_library(opus_path, track_id)                                 # :130 can raise (disk full, permissions)
```

Any failure after the first line leaves a track in the library with no audio, and
every retry adds another.

One trigger is certain. File names encode the track id as four hex digits, and
anything above `0xFFFF` is rejected:

```python
# app/utils/library_paths.py:138
if numeric < 0 or numeric > 0xFFFF:
    raise ValueError("local_id must be within 0000 to FFFF")
```

Deleted ids are never reused (SQLite only reuses the highest one), so this is a
lifetime limit of 65,535 imports, not a library-size limit. Only the backing-track
view model checks it. In the repro, the stash raised `ValueError` and row 65536
stayed in the database with no file.

Knock-on effects:

- `delete_track` only catches `OSError` around `track_path()`
  (`track_service.py:959`), so deleting such a row raises `ValueError` after the
  database delete has already committed.
- The player only handles `InvalidMedia` on the idle deck
  (`qt_multimedia_backend.py:563`) and never connects `errorOccurred`, so the queue
  stops silently on a track whose file is missing or unreadable.

**Fix:** create the row, tag and move the file, then commit; or delete the row in an
`except` block. Check the id limit before importing and say so to the user; plan a
wider file-name format. Skip to the next track on `InvalidMedia` or `errorOccurred`
on the playing deck.

### H4. Albums with non-ASCII capitals are duplicated on every import

**Confirmed** (`repro_album.py`). **Where:** `app/repositories/album_repository.py:97,127`,
`app/repositories/artist_repository.py:81,284`

Album lookup compares SQLite's `lower()` with Python's `str.lower()`:

```python
# app/repositories/album_repository.py
.filter(func.lower(Album.name) == name.strip().lower())   # :97
func.lower(Album.name) == wanted,                          # :127, wanted = name.strip().lower()
```

SQLite's built-in `lower()` only changes ASCII letters: `lower('Évolution')` stays
`'Évolution'`, while Python gives `'évolution'`. The lookup never matches, so
`get_or_create` makes a new album for every track. Three tracks tagged "Évolution"
became three albums; three tagged "Discovery" became one.

The same mismatch appears in:

- `ArtistRepository.get_by_name_insensitive` (`artist_repository.py:81`): the rename
  conflict check misses names like "ÉDITH" vs "Édith".
- `ArtistRepository.identities_for_names` (`artist_repository.py:284`): known artists
  with such names look unknown, so enrichment fetches their details again on every
  import.
- All `ilike` searches: case-insensitive matching only works for ASCII.

**Fix:** register a Unicode-aware function on each connection in
`_configure_sqlite` (`app/database/connection.py`), for example
`dbapi_connection.create_function("ulower", 1, lambda s: s.casefold() if s else s, deterministic=True)`,
and use it on both sides of these comparisons. Alternatively store a normalized name
column with an index. Libraries that already have duplicates need a one-off merge.

### H5. Closing the window during an import

**Where:** `app/bootstrap.py:448` (`persist_app_state`),
`app/viewmodels/import_view_model.py`, `track_edit_view_model.py`,
`artist_edit_view_model.py`

`persist_app_state` shuts down search, backing tracks, export, backup, updates, album
editing, lyrics and playlists. `ImportViewModel` has no `shutdown()` at all, and
neither do `TrackEditViewModel` or `ArtistEditViewModel`. A stash still running when
the window closes is never cancelled or waited for. When `_main()` returns, the view
models are torn down while the thread runs: the stash is cut off partway (temp files
left behind, possibly a row with no file as in H3), and Qt can abort with "QThread:
Destroyed while thread is still running". That abort is what
`app/viewmodels/worker_threads.py` exists to prevent.

**Fix:** give these view models a `shutdown()` that cancels and waits with a timeout,
as `ExportViewModel.shutdown` does, and call them from `persist_app_state`.

---

## Security

### S1. Loading a separation model can run arbitrary code

**Where:** `app/separation/sidecar/separate.py:584`

```python
state = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
```

`weights_only=False` unpickles the whole file, so a crafted checkpoint runs code with
the user's permissions. Users download these models from third-party sites. PyTorch
made `weights_only=True` the default in 2.6 for exactly this reason.

**Fix:** load with `weights_only=True`. If a model really needs more, ask before
falling back. Accept `.safetensors`.

### S2. Updates are only as trustworthy as the GitHub account

**Where:** `app/update/release.py:237-296`, `app/update/download.py:241`

The updater checks the download's SHA-256 against `release.json`, which is uploaded
to the same GitHub release as the installer. That catches corruption, but anyone who
can publish a release (a stolen token, a compromised CI job) can publish a matching
checksum. The Windows installer isn't code-signed, and the AppImage is replaced and
executed directly (`app/update/apply.py:182-213`).

**Fix:** sign `release.json` (minisign or ed25519), embed the public key in the app,
and verify the signature before trusting any checksum. Authenticode-sign the Windows
installer.

### S3. Predictable plugin temp folder in shared `/tmp`

**Where:** `app/plugins/paths.py:83-87`

`temp_root()` is `/tmp/kroma-plugins-<pid>`, created with `mkdir(exist_ok=True)`. On
a multi-user Linux system another user can create that folder first (pids are
guessable) and read or replace the audio plugins fetch before it is imported.

**Fix:** use `tempfile.mkdtemp(prefix="kroma-plugins-")` and keep the path; the
stale-folder sweep can still match the prefix.

### S4. Release workflow permissions

**Where:** `.github/workflows/release.yml`

`permissions: contents: write` applies to every job, including build jobs that
`pip install` third-party packages, and actions are pinned to tags (`@v4`) rather
than commit SHAs.

**Fix:** default to `contents: read`, grant write only to the publishing job, and pin
actions by SHA.

### Checked and found sound

- Plugin package install (`app/plugins/installer.py`) rejects `..`, absolute paths,
  drive letters, symlinks, duplicate names and oversized files, and checks the
  resolved path again during extraction.
- The plugin icon provider (`app/plugins/icons.py:33`) keeps resolved paths inside
  the plugin folder.
- Export file names (`app/exporter/naming.py`) strip separators and control
  characters and handle Windows reserved names.
- ffmpeg, plugins and the separation sidecar are started with argument lists, never a
  shell.
- Backups always target a dedicated `venombackup_*` folder or an existing backup, and
  deleting extras only touches the backed-up subfolders.
- The update file's hash is checked again just before it is applied.

---

## Performance and lag

Time spent on the GUI thread per user action. A 60 Hz frame is 16.7 ms.

| User action | GUI-thread time | Finding |
| --- | --- | --- |
| Add 2,000 tracks to a playlist | about 19.7 s (1.7 s measured commits + about 18 s of reloads at 9 ms each) | P2 |
| Select all 20,000 tracks with the info panel open | 2.36 s | P3 |
| Any single track added, edited or deleted | about 97 ms (55 + 15 + 17 + ~10) | P1 |
| First play of a track with new artwork | 49 ms | P6 |
| Library search, two-letter query | 21–31 ms | P8 |
| Click a row in a 20,000-row list | 15 ms | P8 |

### P1. Every track event reloads whole views, with no batching

Each `track.added`, `track.updated` or `track.deleted` triggers, synchronously:

- `AlbumsViewModel._reload` (`albums_view_model.py:204`; `list_all` plus
  `album_metadata`): 55 ms;
- `ArtistsViewModel._reload` (`artists_view_model.py:199`): 15 ms;
- each `TrackQuery` re-running its full id query (6–13 ms) and replacing its rows with
  `beginResetModel()` (`app/library/list_model.py:437`), which rebuilds every list
  delegate;
- `totalDuration` recomputed over every id (17 ms), which the Library and Artist
  pages display.

Every page in `main.qml` is created once and never unloaded, so hidden pages pay this
too. During an import it runs once per track (on the worker thread, see H2), and once
per track edit or delete otherwise. `PinsViewModel` already avoids this with a
zero-interval single-shot timer.

**Fix:** coalesce into one refresh per event-loop turn on the GUI thread, as pins
do; update rows in place for `track.updated`; insert or remove rows instead of
resetting when the change is known.

### P2. Adding many tracks to a playlist commits and reloads once per track

**Where:** `app/services/playlist_service.py:123`

```python
for track_id in track_ids:
    if self.playlist_repo.add_track(playlist_id, track_id):   # 4 queries + a commit
        added += 1
        self.event_bus.emit('playlist.track_added', playlist_id, track_id)
```

Each `add_track` runs an existence check, a max-position query and a max-modified
query, then commits. Each event reaches `PlaylistsViewModel._on_playlists_changed`,
whose `_reload_requested` signal uses the default connection type; on the GUI thread
that is a direct call, so every track runs a full grid reset and `get_summaries()`
(9 ms). For 2,000 tracks: 1.7 s of commits plus about 18 s of reloads.
`remove_tracks` also emits one event per track.

**Fix:** one transaction for the batch (one position query, a bulk insert), one
event, and a coalesced grid reload.

### P3. Info panel with a large selection runs one query per selected track

**Where:** `app/viewmodels/sidebar_view_model.py:225`

```python
for tid in self._selected_ids:
    track = self._track_service.get_track_by_id(tid)
    ...
    total_bytes += _file_size_bytes(track)
```

One `SELECT` and one `stat()` per track, on every selection change while the panel is
open: 2.36 s for select-all on 20,000 tracks. It also loads every `Track` into the
long-lived shared session, which the repository's own comments say to avoid.

**Fix:** one `SUM(duration_seconds)` query (chunked `IN`), and file sizes computed
lazily or on a worker.

### P4. App-wide Python event filter (latest commit)

**Where:** `app/gui/scroll_gesture.py:35-56`

`_ScrollInterrupts` calls `app.installEventFilter(self)`, so every event delivered
anywhere in the application (paint requests, timers, hover moves, queued signals)
passes through Python. Measured with `bench_filter.py`: 2.1 µs extra per event, about
12 times the base cost. The GUI thread also has to take Python's global interpreter
lock for every event, so it waits whenever a Python worker thread is busy, for
example during an import.

**Fix:** install the filter on each `QQuickWindow` that hosts a controller, or only
while a coast is running. It only needs presses, key presses, wheel and deactivation
events.

The trackpad breakage named in the commit message wasn't diagnosed here; it needs
on-screen testing.

### P5. A hidden animation keeps the window redrawing during playback

**Where:** `gui/nocturne/components/playback/LyricsTimeline.qml:206`

```qml
onPositionChanged: root._placePlayhead(true)   // restarts a 260 ms NumberAnimation
```

The timeline is only visible while editing lyrics
(`gui/nocturne/views/playback/NowPlayingView.qml:1148`), but it isn't in a `Loader`
and its page is never unloaded. It restarts the animation on every position update
for as long as music plays. While any animation runs, Qt keeps its render loop
going, so the window, including the full-window blurred backdrop, keeps redrawing.

**Fix:** `onPositionChanged: if (root.visible) root._placePlayhead(true)` (the
existing `onVisibleChanged` already re-places the playhead), or load the timeline
only while editing.

### P6. MPRIS cover export on the GUI thread, never cleaned up

**Where:** `app/system/mpris_art.py:63-80`

Each new cover is decoded from 512 px AVIF and written as PNG synchronously on track
change: 49 ms the first time each cover plays, and about 418 KiB per cover in
`.data/mpris-art`, never pruned. The comment at `app/backup/layout.py:47` describes
these as JPEGs that get rewritten; they aren't.

**Fix:** JPEG at about quality 85 (tens of KiB), written off the GUI thread, with an
LRU cap.

### P7. Dependencies tab runs programs from a property getter

**Where:** `app/viewmodels/dependencies_view_model.py:52`, `app/plugins/programs.py:76`

The `programs` property calls `programs.status()`, which runs `<program> --version`
with `subprocess.run(..., timeout=10)` for ffmpeg and each plugin's programs. Results
are cached, but `refresh()` clears the cache, and the next QML read then runs every
program on the GUI thread.

**Fix:** probe on a worker and publish the result when it arrives.

### P8. Smaller costs

- Library search runs on the GUI thread, with unbounded results ranked in Python
  (`search_view_model.py:419`, `track_repository.py:316`): 21–31 ms per debounced
  query.
- Selection: `TrackTable.qml:834` (`onSelectedIdsChanged: reportSelection()`), plus
  `LibrarySelection.rowOf()` and `selectedTrackIds()`, walk every row and call the
  Python `uidAt()` slot per row: 15 ms per click at 20,000 rows. `TrackListModel`
  already has `selectedRows()` and `selectedTrackIds()` slots that do this in one
  call.
- `probe_media_file` opens each file with mutagen twice (`media_probe.py:183,248`).
- Startup queue restore (`bootstrap.py:279` → `TrackRepository.get_by_ids`,
  `track_repository.py:684`) loads full `Track` objects with joined artists and genres
  only to check the ids still exist, in one unchunked `IN`.
- `LyricsRepository.set_many` runs one `SELECT` per row.
- `AlbumRepository.move_tracks` rebuilds `set(wanted)` for every element.
- No index on `playlist_tracks.track_id` (scanned by `touch_for_track_removal` and by
  the `ON DELETE CASCADE` on every track delete) or on `track_genres.genre_id`.
- `PluginIconProvider` (`app/plugins/icons.py:46`) decodes images on the GUI thread
  (no `ForceAsynchronousImageLoading`).
- `LyricsViewModel._on_position_changed` scans every line on every position tick; a
  `bisect` would do.

---

## Lower-severity bugs and robustness

| # | Issue | Where | Effect | Fix |
| --- | --- | --- | --- | --- |
| L1 | Tags are written in place | `app/importer/tagging.py:182` (`update_opus_tags`) | mutagen rewrites the vault's only copy in place; a crash or power loss mid-save can corrupt the track. Used by edits, lyrics and album unify. | Copy to a temp file, tag it, `os.replace`. |
| L2 | Vault pointer written non-atomically | `app/config/kord_config.py:92` | A crash mid-write corrupts `kord-config.json` and sends the user back to vault setup. | Use the existing `write_json_atomic`. |
| L3 | Failed settings saves are forgotten | `app/settings/store.py:274`, `app/settings/document.py:90` | `document.save` swallows errors but `flush` clears the dirty flags anyway. Most settings are only written at exit, so a crash loses the session's changes. | Keep the flags set on failure; flush on a timer. |
| L4 | Malformed session stops the app launching | `app/bootstrap.py:279` | `int(tid)` on unchecked `session.json` values raises at startup. | Skip values that aren't ints. |
| L5 | One failing event handler skips the rest | `app/events/event_bus.py:25` | The exception reaches a service that has already committed; the loop also iterates the live list. | Catch and log per handler; iterate a copy. |
| L6 | A plugin's log level can kill its reader thread (**confirmed**) | `app/plugins/process.py:510` | `getattr(logging, level)` returns non-ints for names like `BASIC_FORMAT`; `Logger.log` raises `TypeError`, which `_read_loop` doesn't catch, so the host stops reading that plugin. | Accept only known level names. |
| L7 | Idle-plugin stop races a new call | `app/plugins/host.py:665` | `stop_idle` can stop a plugin between `_ensure_started` returning it and the worker's `call`, which fails with "not running". | Hold `record.start_lock` while stopping, or retry once. |
| L8 | Result after shutdown raises in the reader thread | `app/plugins/process.py:495-501` | `set_result` after `_fail_pending` raises `InvalidStateError`. | Catch it. |
| L9 | Missing covers stay blank until restart | `app/artwork/cover_provider.py:153` | The 1×1 placeholder for a missing blob is cached, even after the cover is written. | Don't cache misses, or invalidate on `put`. |
| L10 | Large cover size never regenerated | `app/artwork/cover_service.py:95` | `_ensure_tiers` returns when the thumbnail exists, so a crash between the two writes leaves the 512 px size missing for good. | Check each size. |
| L11 | Search wildcards not escaped (**confirmed**) | `app/repositories/track_repository.py:420,500`; `album_repository.py:266`; `artist_repository.py:182` | "100%" also matches "1000 Days"; "a_b" matches "axb". | Escape `%`, `_` and `\` and pass `escape`. |
| L12 | Stale backup lock | `app/backup/scan.py:242` | After a crash, `backup.lock` must be deleted by hand, though it records the pid and host. | Treat it as stale when that pid is gone on the same host. |
| L13 | ffmpeg has no timeout or cancel | `app/utils/proc.py:47` | A hung ffmpeg blocks its worker, and cancelling waits for it. | Use `Popen` and kill it on cancel. |
| L14 | Failed row fetches stay blank | `app/library/list_model.py:387` | A fetch that raises marks the whole batch unresolved until the list reloads. | Only mark rows unresolved after a fetch that succeeded. |
| L15 | Track ids can be reused | `app/models/track.py:133` | Without `sqlite_autoincrement`, deleting the newest track frees its id. A `bt/` file left behind (locked on Windows) would be inherited by the next import. | Set `sqlite_autoincrement` (needs a table-rebuild migration), or clear leftovers on import. |
| L16 | "Date added" uses the UTC date | `app/models/track.py:150`, `app/models/playlist.py:36` | Evening imports west of UTC show tomorrow's date. | Use the local date, or store a timestamp. |
| L17 | Array collapsing rewrites string values | `app/settings/document.py:57` | The regex also changes matching text inside JSON strings (`"[1,2]"` becomes `"[1, 2]"`). | Format with the JSON encoder, not a regex. |
| L18 | `TrackQuery.detach()` is never called | `app/library/track_query.py:200` | Harmless while pages are permanent. A GUI that creates `TrackQuery` in a `Loader` would leak it and call into deleted objects; it also skips `plugins.changed`. | Call it on destruction and unsubscribe all four events. |
| L19 | Window icon path is relative | `app/main.py:476` | Source runs started outside the repo have no icon (frozen builds are fine). | Resolve against the module path. |
| L20 | Separation cancel leaves children running | `app/separation/runner.py:167` | `terminate()` stops only the sidecar, not processes it starts. | Start it in its own process group and kill the group. |

---

## Test suite

Run offscreen, as `tests/conftest.py` sets up: 2,433 passed, 8 failed, 8 skipped in
10 minutes. Rerun on their own, 6 of the 8 failed again.

| Test | Result alone | What it points to |
| --- | --- | --- |
| `test_sidebar.py::test_concept_destinations_use_existing_library_modes` | fails | Out of date: looks for `nav_Home`, which is commented out at `NavRail.qml:47` since `4f6a937` ("release v1.3.0"). |
| `test_sidebar.py::test_window_routes_home_library_and_persists_sidebar` | fails | Same cause. |
| `test_sidebar_header.py::test_held_resize_moves_toggle_before_release_in_both_directions[False]` and `[True]` | fail | Same cause. |
| `test_library_display_options.py::test_song_selection_and_context_actions_survive_a_layout_switch` | fails | Likely regression: the selection is lost when switching between list and grid (`[] == [8, 7]`). |
| `test_import_button.py::test_the_menu_opens_under_the_button_and_hangs_left` | fails | Layout regression: the import menu lands about 47 px off its button's right edge. |
| `test_album_contributor_chips.py::test_too_many_names_are_held_back` | passes | Order-dependent: fails only in the full run. |
| `test_sidebar_header.py::test_reversing_relocation_continues_from_displayed_position` | passes | Order-dependent. |

Whether the two regressions come from the latest scrolling commit wasn't checked.
The suite also prints a SQLAlchemy "not in session" warning dozens of times from the
fixture at `tests/conftest.py:161`; that is noise in the test helper, not an app bug.

---

## Suggested order of fixes

1. Deliver event-bus events on the GUI thread (H2), and give workers their own
   session with one app-wide writer guard (H1).
2. Make the stash all-or-nothing, check the id limit, and skip unplayable tracks (H3).
3. Unicode-aware name matching, plus a merge for existing duplicate albums (H4).
4. Shutdown for the import and editor view models (H5); `weights_only=True` (S1).
5. Coalesce track-event reloads and batch playlist adds (P1, P2); fix the info
   panel's selection totals (P3); narrow the scroll event filter (P4); guard the
   hidden lyrics animation (P5).
6. Atomic tag writes and config writes (L1, L2), then the rest of the table.
7. Signed update manifest (S2) and the remaining hardening (S3, S4).

---

## Reproduction scripts

In `docs/code-analysis/scripts/`. Run them with the project's virtualenv from the
repository root, for example `.venv/bin/python docs/code-analysis/scripts/repro_album.py`.
Each builds a throwaway vault in a temporary folder and never touches yours.

| Script | Shows |
| --- | --- |
| `repro_album.py` | H4: "Évolution" tracks become separate albums |
| `repro_ceiling.py` | H3: a committed row with no file past id `0xFFFF` |
| `repro_thread.py` | H2: grid models reset on the emitting worker thread |
| `repro_like.py` | L11: unescaped search wildcards |
| `bench_reload.py` | P1, P2, P3, P8 timings on a 20,000-track library |
| `bench_filter.py` | P4: per-event cost of the app-wide filter |
| `bench_qml_slots.py` | P8: per-click selection scan from QML |

Coverage: the entry points, database layer, repositories, services, threading,
plugins, updater, backup, importer, exporter, artwork, audio, settings and the latest
scrolling commit were read in depth. The largest view models and most QML views were
skimmed, so there may be more of the same in those.
