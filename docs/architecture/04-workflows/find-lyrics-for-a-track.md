# Find lyrics for a track

Read this if you are changing where lyrics come from, how they are stored, how
the user corrects them, or what the Lyrics panel shows while it waits for
them.

**Prerequisites:** [viewmodels](../03-components/viewmodels.md) ·
[Threading](../cross-cutting/threading.md) ·
[ADR 0008](../decisions/0008-lyrics-are-mirrored-into-the-database.md).

---

## 1. Trigger

Four of them, and they end in the same write.

`gui/components/playback/LyricsPane.qml` offers Search when a track has no lyrics.

```qml
onClicked: lyricVM.fetchLyrics()
```

The other two need no click. Opening the tab makes the view model active, which
loads the playing track's lyrics and, the first time only, starts the walk that
copies the library's embedded `LYRICS` tags into the table:

```qml
Binding {
    target: lyricVM
    property: "active"
    value: lyrics.visible
}
```

and playing a track whose file has a tag but whose row does not exist yet copies
that one track's on the spot.

The fourth is the user typing. The lyrics header in the same view carries an
edit button and a retime button, and both end at `LyricsService.save()` with the
third source, `manual`:

```qml
onClicked: root.beginEdit()
onClicked: lyricVM.beginRetime()
```

---

## 2. Sequence

The mic button, which is the path with the most in it:

```mermaid
sequenceDiagram
    participant QML as LyricsPane (main)
    participant VM as LyricsViewModel (main)
    participant W as LyricsFetchWorker (QThread)
    participant L as lookup_lyrics
    participant SVC as LyricsService (main)
    participant DB as tracks.db
    participant F as the track's .opus
    participant Bus as EventBus

    QML->>VM: fetchLyrics()
    Note over VM: freezes (track_id, title, artist)<br/>on this thread — the ORM object stays here
    VM->>W: start
    VM-->>QML: fetching_changed (button disables)
    W->>L: lookup_lyrics(title, artist)
    L-->>W: an LRC document, or None
    alt found
        W-->>VM: found(track_id, content) (queued)
        VM->>SVC: save(track_id, content, 'search')
        SVC->>DB: upsert into lyrics (committed)
        SVC->>F: update_opus_tags LYRICS (best effort)
        SVC-->>Bus: lyrics.updated(track_id)
        Bus-->>VM: _on_lyrics_updated
        VM-->>QML: lyrics_changed (pane swaps)
    else nothing found
        W-->>VM: not_found(track_id) (queued)
        VM-->>QML: fetch_failed("No lyrics found for this track")
    end
    W-->>VM: done
    Note over VM: own_worker tears the thread down;<br/>references released on finished, not done
    VM-->>QML: fetching_changed (button enables)
```

---

## 3. Step by step

### Reading — `LyricsViewModel._load()`

| Step | Where | What |
|---|---|---|
| 1 | `LyricsViewModel._read_lyrics()` | `LyricsService.get(track_id)` — a primary-key lookup on the shared session. The normal path, and the whole reason the table exists |
| 2 | `LyricsViewModel._port_tag()` | On a miss, `read_lyrics_tag()` opens *that one file*. Anything found is stored with source `tag` and used. This is what makes the table correct for a library whose walk never ran — and, with the walk, what makes the table rebuildable from the files |
| 3 | `app/lyrics/parse.py` | `is_synced()` decides LRC or plain text; `parse_lrc()` splits a document into parallel timestamp and line lists |
| 4 | `LyricsViewModel._on_position_changed()` | Scans the timestamps as the playhead moves and emits `current_line_changed` when the index moves. The scan starts at **-1**, not 0: a document whose first words land at 00:12 has no current line before then, and starting at 0 lit that line through every intro in the library |

`_load()` guards against re-entry, because step 2 writes, and a write emits
`lyrics.updated`, which lands back on `_on_lyrics_updated()` for the same track.

### Fetching — `LyricsViewModel.fetchLyrics()`

| Step | Where | What |
|---|---|---|
| 1 | `LyricsViewModel.fetchLyrics()` | Refuses if `is_fetching`, or if nothing is playing. Freezes `(track_id, title, artist)` off the ORM object **here**, on the UI thread |
| 2 | `app/lyrics/workers.py` | `LyricsFetchWorker.run()` calls `lookup_lyrics()` and emits `found` / `not_found` / `failed`, then `done` last on every path |
| 3 | `app/lyrics/lookup.py` | `lookup_lyrics()` searches by title and **lead** artist. It never raises: a provider failure is `None`, which is "no lyrics" |
| 4 | `LyricsViewModel._on_fetch_found()` | Writes through `LyricsService.save()` — on the UI thread, which is the only place the shared session may be touched. The service commits the row and then mirrors it into the file's `LYRICS` tag |
| 5 | `app/viewmodels/worker_threads.py` | `own_worker()` disposes of the thread. References are released in `_on_fetch_stopped`, hung off `finished`, never off `done` |

Not gated behind any plugin's consent, and no plugin is involved: lyrics are a
core feature, and agreeing to a plugin's terms is about obtaining a *recording*,
not reading public text about one. It is also the same search the fetch path
makes unprompted.

### Editing — `LyricsViewModel.saveLyricsFor()`

| Step | Where | What |
|---|---|---|
| 1 | `gui/components/playback/LyricsPane.qml` | `beginEdit()` seeds a **local** `ListModel` from `synced_lines` and `synced_timestamps`. The draft lives in the GUI, and the view model hears about it exactly once |
| 2 | `LyricsViewModel._read_times()` | Turns whatever QML handed over into seconds-or-`None`, via `parse_timecode()`. A field that is not a timecode raises, and the save is **refused** rather than treating the typo as a request to clear the field — the rule `docs/VIEWMODELS.md` states for the track editor |
| 3 | `app/lyrics/parse.py` | `format_lrc()` serialises the parallel lists back into a document, with the `[ar:]` block `parse_lrc_header()` set aside at load time put back on the front |
| 4 | `LyricsViewModel._store()` | `LyricsService.save()` with source `manual` — or `LyricsService.delete()` when the document came back empty, because `save("")` is a deliberate no-op and clearing the editor has to be heard somewhere |

The draft remembers the track it was opened on and names it when it saves. The
queue can move on underneath an open editor, and Nocturne keeps the draft when
its page or panel is hidden, so "the playing track" is not a safe answer by
then.

The one-call shape is not an optimisation. A per-line setter would have to
rewrite the `QVariantList` the editor's own fields are reading, and Qt drops a
text field's binding the moment somebody types into it.

### The row operations — `app/lyrics/editing.py`

Everything *structural* the editor does — split a paste into rows, insert
beneath, drag one somewhere else, re-sort a row whose time was retyped — is a
change to the draft, not to the library, so it never reaches
`LyricsService`. What it does reach is a set of rules that have to be the same
wherever lyrics are edited, and those live in a pure module of their own.

| Step | Where | What |
|---|---|---|
| 1 | `gui/components/playback/LyricsPane.qml` | The draft is a `ListModel`, and `insertLines()`, `retimeMoved()`, `resortLine()` and `splitPaste()` are the four ways it changes shape. Each asks the view model what timecodes the affected rows should carry rather than working one out |
| 2 | `LyricsViewModel.insertionTimes()` / `sortedIndex()` / `splitPastedLines()` / `parseTimes()` | Thin slots over the module below, taking the raw text of the timecode fields so a GUI carries no copy of the parser. Called on a *commit* — a drop, a button, a paste, Enter — never per keystroke |
| 3 | `app/lyrics/editing.py` | `times_for_insert()` finds the nearest **timed** neighbours and hands them to `insertion_times()`; `sorted_index()` places one re-timed line and disturbs nothing else; `split_pasted()` breaks a block on any newline flavour |
| 4 | `LyricsViewModel.saveLyricsFor()` | Unchanged. However the rows got there, the document leaves by the one door |

The two ends of a document are deliberately not interpolated: a line inserted
above everything takes 00:00.00, because a line put there starts where the track
does, and one inserted below everything takes a second after the last, because
there is nothing beneath it to aim at. Only a line landing *between* two timed
lines is a midpoint.

### The two editors — where to change what

A draft opens in one of two editors, decided once in `beginEdit()` from
`is_synced` and never re-decided from the document, so it cannot change editor
underneath somebody as they type times into it.

| A document with… | opens in | because |
|---|---|---|
| timings | `gui/components/playback/LyricsTimeline.qml` | it can be laid out in proportion — every line is a block as tall as it is long, and judging a timing is looking at it |
| no timings | the rows in `gui/components/playback/LyricsPane.qml` | there is nothing to lay out proportionally. The notice above them points at the retime pass, which is the tool for giving a document its first set of timings |

A document that *has* timings can be switched to the rows and back —
`toggleEditorMode()`, behind the button in the editor header. Retyping a batch
of words is faster in a list than in a timeline, and which job is at hand is not
something the document knows. `canUseTimeline` is what the button is offered on;
`timelineDraft` is which of the two is showing. A document with no timings has
only the one editor, so it gets no button and the toggle refuses.

Both edit the same `ListModel` and both leave by `saveLyricsFor()`. The split is
where to look when something is wrong:

| If the thing that is wrong is… | it is in… |
|---|---|
| what a timecode *becomes* — an insert, a re-sort, a paste, a boundary release | `LyricsPane.qml`. The timeline never computes a timecode; it reports a gesture and the draft functions apply it, exactly as the rows do |
| where a block *is*, or how tall — the playhead, the zoom, a drag's clamp | `LyricsTimeline.qml`. One scale rule, `y = t * pxPerSec`, and `clampBoundary()` is the whole of what a drag is allowed to do |
| the numbers the layout reads | `refreshSeconds()` and `LyricsViewModel.parseTimes()`. The draft stores timecodes as the text of a field; this is the parallel numeric column, refreshed on structural changes only |

A boundary is the start time of the block beneath it, so dragging one grows one
block, shrinks the other and touches nothing else — `moveBoundary()` writes the
number and the text together. It clamps short of both neighbours rather than
reordering: in a timeline the order *is* the time, and a line that has to move
that far is a line to retype in the gutter, where `resortLine()` already handles
the re-sort.

**Ctrl held, the same drag is the other gesture entirely.** `shiftBoundary()`
moves the line under the pointer *and everything below it*, each keeping the gap
it had — which is the correction for a document whose timings are right relative
to each other and wrong relative to the track. Grab the top boundary and the
whole sheet slides; grab the boundary where a document starts running late and
only the part from there on does. It keeps the same lower limit as an ordinary
drag, because the line above is still standing still, and has no upper one at
all, because everything below is coming with it and there is nothing down there
to run into.

Which of the two a drag is, is latched at the press — a gesture that changed its
mind halfway would leave part of the document already shifted. Both are stated
as the *new absolute time* of the boundary rather than as a delta, which is what
makes a cancelled drag a repeat of the same call with the time it started at
rather than a second code path. A line with no time is left alone by a shift:
there is nothing to offset, and offsetting it anyway would quietly sync a
document nobody asked to sync.

Reaching the clipboard at all is the awkward part. QML has no clipboard API, and
the outbound half of the app already works around that with a hidden read-only
`TextInput` whose own copy action is the whole mechanism. `Clipboard.qml` is the
same trick inbound — with a **`TextEdit`**, because a single-line input is
exactly what cannot be trusted to carry the newlines this exists to find.

### Retiming — `LyricsViewModel.markLine()`

The session lives in the view model rather than in the GUI, because it drives
playback and a GUI holds no playback logic.

| Step | Where | What |
|---|---|---|
| 1 | `LyricsViewModel.beginRetime()` | Snapshots the lines — from `synced_lines`, or from `_plain_lines()` when the document is unsynced, which is one of the two cases the feature exists for. Then `pause()` and `seek(0.0)`: **armed at the top, not playing, nothing lit**, so the session starts on the user's beat rather than in a race between hitting play and hearing the first lyric |
| 2 | `LyricsViewModel.markLine()` | "The next line starts now": advances the index, stamps `PlayerViewModel.position` against the line it is about to light, and lights it. The first call also starts the track. Marking the last line calls `finishRetime()` itself |
| 3 | `LyricsViewModel.undoMark()` | Clears the lit line's mark, steps back, and **seeks to where the line now lit began**. Un-marking alone would leave the playhead past the moment that has to be caught. Taking back the first press undoes the opening gesture whole — paused, back to 0:00, nothing lit |
| 4 | `LyricsViewModel.finishRetime()` | Refuses unless `can_finish_retime` — a line the user never reached keeps the time it arrived with, so a synced document can be half-retimed, and an unsynced one has to be carried to the end. Then through `_store()`, exactly as an edit does |

While a session runs `_on_position_changed()` returns early and
`current_line_index` answers the line last marked instead: the user is stamping the
line they can hear, and the stored timings are the ones being replaced.

**A press marks a line's start, not its end**, and that is the whole of what
makes a session and the playback agree:

> the line highlighted at time *t* during a session is the line highlighted at
> time *t* on playback.

It is worth being precise about why the other reading fails, because it is the
plausible one and it shipped twice. A press does land on the moment the lit line
*stops* — but a stored timestamp is a line's **start**, so stamping the outgoing
line gives every line the time of the one after it, and playback then runs a
line behind the session. The fix is not an offset applied somewhere; it is that
the line a press stamps and the line a press lights have to be the same line.

`tests/test_lyrics_edit.py` pins that sentence directly: it marks a session at
0s, 12s and 20s, then replays the stored document and asks which line is lit at
5s, 13s and 21s.

### Filling the table — `LyricsTagSweepWorker`

| Step | Where | What |
|---|---|---|
| 1 | `LyricsViewModel._maybe_start_sweep()` | Runs once, when `active` first becomes true. Returns immediately if `LyricsSettings.tag_sweep_done` |
| 2 | `LyricsViewModel._sweep_targets()` | Builds frozen `(track_id, path)` pairs from `track_ids_without_lyrics()` and `track_path()` — on the UI thread, from the session |
| 3 | `app/lyrics/workers.py` | `LyricsTagSweepWorker.run()` opens each file with `read_lyrics_tag()` — pure filesystem work, no database, and **read-only**, which is what makes it safe to interrupt or repeat — and emits `batch` every `SWEEP_BATCH` tracks |
| 4 | `LyricsViewModel._on_sweep_batch()` | `LyricsService.save_many()`, one commit per batch, on the UI thread. Source `tag`, so nothing is written back to the files it just read |
| 5 | `LyricsViewModel._on_sweep_finished()` | Sets the marker. **Only** on a run that reached the end — `cancelled` deliberately does not, so an interrupted walk resumes rather than being written off |

---

## 4. Where state lands

| What | Where |
|---|---|
| The document | `lyrics.content` in `tracks.db`, one row per track, `track_id` as the primary key |
| Where it came from | `lyrics.source` — `'tag'`, `'search'` or `'manual'`. Not derivable, unlike whether it is LRC, and `'manual'` is the one that says a person wrote this and a re-search would be overwriting their work |
| Whether the walk has run | `lyrics_tag_sweep_done` in `settings.json`, via `app/settings/lyrics.py` |
| The announcement | `lyrics.updated` on the event bus, carrying the track id |
| On an exported copy | A `LYRICS` Vorbis comment (Opus) or a `USLT` frame (MP3), written by `app/exporter/export.py` from `ExportItem.lyrics` |

The row and the file tag are written by the same call, in that order, and only
by `LyricsService`. The table is therefore rebuildable from the files and the
files are never the thing that goes missing — see
[ADR 0008](../decisions/0008-lyrics-are-mirrored-into-the-database.md).

---

## 5. Failure modes

| What goes wrong | What happens |
|---|---|
| Every lyric provider is down, or one raises | `lookup_lyrics()` logs and returns `None`. The user sees "No lyrics found for this track", and the track keeps everything else it has — the row in [degradation](../cross-cutting/degradation.md) |
| The user skips to another track mid-search | The result still arrives and is still stored, against the track it was searched for. `_on_lyrics_updated()` compares ids, so the pane does not swap under the new track |
| The window closes during the first-run walk | `persist_app_state()` calls `LyricsViewModel.shutdown()`, which cancels at the next file. Everything already batched is committed; the marker stays clear and the next run continues |
| A file in the walk is missing or unreadable | `read_lyrics_tag()` swallows it and returns `None`. One bad file does not stop a library-wide walk |
| The settings marker is lost | One redundant walk, which reads only, finds nothing new and sets it again. This is why it does not need a durable home |
| A track is deleted | Its lyrics row goes with it, by `ON DELETE CASCADE`, with no service involved |
| A timecode in the editor is not a timecode | `_read_times()` raises, `edit_failed` names the line, and **nothing is written**. The GUI keeps the editor open on top of the text that was refused |
| The track ends, or is skipped, during a retime | `_on_track_changed()` cancels the session. Nothing is stored — a session belongs to one track, and stamping the next song's playhead onto the last song's words is worse than losing the pass |
| The window closes during a retime | `shutdown()` cancels it, for the opposite reason it lets the walk keep what it wrote: this is unfinished work nobody approved |
| The file cannot be retagged | Logged, and nothing else. On Windows the audio backend holds the playing track's file open — and the playing track is exactly what the mic button targets — so the row is committed first and `save()` still reports success. The table is what the app reads; the file catches up on the next write |

---

## 6. Where to change what

| I want to… | Do this |
|---|---|
| Use a different lyrics provider | `lookup_lyrics()` in `app/lyrics/lookup.py`. One function, three callers, and they cannot drift |
| Support another lyric format | `is_synced()`, `parse_lrc()` and `format_lrc()` in `app/lyrics/parse.py`. Pure functions — add a case and a test in `tests/test_lyrics_parse.py`. Remember the writing side: a format that can be read and not written is one the editor silently converts away from |
| Change what the editor can do | `saveLyricsFor()` on `LyricsViewModel` is the editor's only write, and it takes a whole document. The row-by-row part is the local `ListModel` in `gui/components/playback/LyricsPane.qml` — adding a column means adding it there, to `draftTimes()`/`draftWords()`, and to the delegate |
| Change how a new line is timed | `insertion_times()` in `app/lyrics/editing.py`, and a case in `tests/test_lyrics_editing.py`. Every path that creates a row — the plus button, a paste, a drop — comes through it, so there is one place to change and one place it can go wrong |
| Change how a row is dragged | `dragTo()` and `endDrag()` in `gui/components/playback/LyricsPane.qml`. Hand-rolled on a plain `MouseArea` like every other drag in the package; `components/ArtistChips.qml` is the one to match, not `components/TrackTable.qml` |
| Let another field take a multi-line paste | Do what each row's field in `gui/components/playback/LyricsPane.qml` does: in `Keys.onPressed`, take `StandardKey.Paste` when `Clipboard.lines()` has more than one line, and hand them to `splitPaste()`. `Clipboard.qml` is what reads it, and it is a `TextEdit` for a reason |
| Change how a retime behaves | The five slots on `LyricsViewModel` (`beginRetime()` … `cancelRetime()`). The keys that reach them are the focus-scope `Keys.onPressed` in `gui/main.qml`, which checks `is_retiming` before deciding what space means |
| Delete a track's lyrics | `LyricsService.delete()` exists and announces itself; it clears the file's tag too, and has no caller yet |
| Rebuild the table from the files | Drop the `lyrics` rows and clear `app.lyrics_tag_sweep_done`. The walk is idempotent and read-only, and only ever looks at tracks with no row |
| Show progress while the walk runs | `LyricsTagSweepWorker` already emits per batch; add a signal on the view model and bind it |
| Change the export button in the lyrics header | `suggestedExportFile()` and `exportLyricsFor()` on `LyricsViewModel`, and `beginExport()` in `gui/components/playback/LyricsPane.qml` |
| Export a sidecar `.lrc` file with each exported track | `app/exporter/export.py`, beside `_tag_opus()`. `ExportItem.lyrics` is already on the snapshot |

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_lyrics_store.py` | The table appearing on a database that predates it, the upsert, `track_ids_without_lyrics()`, the cascade, and one event per write |
| `tests/test_lyrics_parse.py` | `is_synced()` and `parse_lrc()` against LRC, plain text, empty and malformed documents; and the writing side — the round trip, the header block surviving it, and every shape a typed timecode arrives in |
| `tests/test_lyrics_edit.py` | A refused timecode leaving the document alone, an emptied editor deleting, the highlight staying off until the first line is sung, and the retime session end to end: arming paused at zero, the opening press stamping nothing, an undo rewinding, finishing early keeping the old timings, and an unsynced retime refusing to finish early |
| `tests/test_lyrics_editing.py` | The insertion rule at both ends of a document and between two lines, a re-timed line moving and nothing else moving with it, and a pasted block breaking on every newline flavour |
| `tests/test_lyrics_editor_qml.py` | The editor's rows, through the real QML: a paste becoming rows, insert and remove, a drag re-timing only what moved, a cancelled drag reverting, and a half-typed timecode not moving anything |
| `tests/test_lyrics_export.py` | The export button: the suggested name and type, the document written as stored, the track staying the one the dialog was opened on, and a failed write being reported |
| `tests/test_lyrics_backfill.py` | A tagged library swept in, a second sweep skipped, an interrupted sweep keeping what it wrote, and the lazy per-track fallback |
| `tests/test_lyrics_fetch.py` | Found / not-found / raising, and that a raising lookup surfaces as `fetch_failed` rather than escaping |
| `tests/test_export.py` | Lyrics reaching both the Opus copy and the MP3 copy |
| `tests/test_track_edit.py` | A refresh from the source writing lyrics to the table and *not* to the file |

---

## 8. What is *not* here

Writing a `LYRICS` tag from anywhere but `LyricsService.save()`.
`app/lyrics/tags.py` offers a reader and no writer on purpose: a second way to
write the file would be reachable without the row, and the whole guarantee in
[ADR 0008](../decisions/0008-lyrics-are-mirrored-into-the-database.md) is that
the row is written first, every time. The editor changed who can supply the
text, not who writes it: `saveLyricsFor()` and `finishRetime()` both end at
`LyricsService.save()` like everything else.

Also not here: an undo history for the editor. A draft lives in the GUI until it
is saved, and cancelling drops it whole — which is the only state worth having,
because the thing being edited is one document rather than a session of changes.
