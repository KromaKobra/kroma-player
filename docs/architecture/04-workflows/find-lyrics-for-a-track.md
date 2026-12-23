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

The fourth is the user typing. The ⋮ menu in the panel's heading has *Edit words*
and *Edit timings* (*Add timings* when there are none), and both end at
`LyricsService.save()` with the third source, `manual`:

```qml
onEditRequested: mode => root.open(mode)     // "words" or "timings"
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
| 3 | `app/lyrics/parse.py` | `is_synced()` decides LRC or plain text; `parse_lrc()` splits a document into parallel timestamp and line lists, in the order they are sung. A line with several times, as a chorus can have, is in them once for each |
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

### Editing — three screens over one document

The ⋮ menu says which one opens. All of them hold a draft until Save, and Cancel asks first
if the draft is not what it was when it opened. The buttons are in the panel's heading
(`LyricsHeading.qml`).

| Entry | Opens | The draft is in |
|---|---|---|
| *Edit words* | `gui/components/playback/LyricsWordsEditor.qml`, one page of text | the page itself |
| *Edit timings* | `gui/components/playback/LyricsTimingEditor.qml`, with the timeline in `LyricsTimeline.qml` | `LyricsTimingViewModel` |
| *Add timings* | the same, but it begins with `LyricsTapAlong.qml` | `LyricsTimingViewModel` |

Between `beginEdit()` and `endEdit()` on `LyricsViewModel`, a search for that track stores
nothing and says so. Its result would otherwise replace what the draft was made from.

A draft remembers the track it was opened on and is stored for that one. The queue can move
on underneath an open editor, and the draft stays when its page or panel is hidden, so "the
playing track" is not a safe answer by then.

### Edit words — `LyricsViewModel.saveWordsFor()`

| Step | Where | What |
|---|---|---|
| 1 | `gui/components/playback/LyricsPane.qml` | Opens the page with what `beginEdit()` returns: every line without its time, blank ones too. Saving compares with those lyrics, whatever is stored by then |
| 2 | `LyricsViewModel.checkWords()` | Says what a save would do: `estimated`, `losesTimings`, `deletes`. The pane asks before the last two |
| 3 | `app/lyrics/editing.py` | `carry_times()` finds out which line is which again and gives each the time it had |
| 4 | `LyricsViewModel._store()` | `LyricsService.save()` with source `manual`, or `LyricsService.delete()` for an empty page, because `save("")` is a deliberate no-op |

A page of text has no times in it, so step 3 compares the words. In order:

1. A line that was pasted with a timecode has that time.
2. A line that is the same, or alike enough, keeps its time. `_ALIKE` is how alike. Lower, and
   unrelated lines match by accident.
3. As many other lines in the place of some take the times of those, and count as estimates.
4. What is left gets a time between its neighbours from `times_for_insert()`, and is an
   estimate too.

If fewer than a quarter of the lines match (`_SAME_SHEET`), it is taken for another song's words
and no time is kept. That is what `losesTimings` reports.

`LyricsService.estimated()` remembers which lines were estimated, and *Edit timings* marks them.
They stay estimates through more edits of the words, until the timings are saved or the lyrics
are replaced. It is in memory only.

### Edit timings — `LyricsTimingViewModel`

| If the thing that is wrong is… | it is in… |
|---|---|
| what a drag, a typed time or an undo does to the lyrics | `TimingDraft` in `app/lyrics/timing_draft.py`. No Qt, and tested without a window |
| when it opens, saves or refuses | `LyricsTimingViewModel` |
| where a line is drawn, the zoom, following the song | `LyricsTimeline.qml`. One rule, `y = time * pxPerSec`, with no least height |
| the buttons and the keys | `LyricsTimingEditor.qml` |

The top of a line is when it starts, so dragging it makes one line longer and the other shorter
and touches nothing else. It stops short of its neighbours instead of passing them. A line that
has to go further is given a time by typing it, and `TimingDraft.retype()` puts it in order.

With Ctrl, or with *Move later lines too* on, `TimingDraft.shift()` takes every later line along
at the distance it had. That is for lyrics which are right by themselves and late for the
song. It has no upper limit, because nothing down there stands still.

`beginDrag()` and `endDrag(keep)` go around a drag and make it one step to undo. The timeline's
repeaters count the lines and look their values up. Given the lists themselves, they would make
every line again on each step of a drag, and the mouse would lose what it holds.

Lines that start together, such as words and their translation, share one block with one edge.
A drag moves all of them. A typed time is for one line, and takes it out of the block.

The window undoes the arrangement of its panels with Ctrl+Z as well. Both editors claim the
key with `Keys.onShortcutOverride` or they would never see it. `RouteScope.keeperOf()` tells the
panel to hand the keyboard to the one that is open.

### Tap along — `LyricsTimingViewModel.tap()`

It drives playback, so it is in the view model.

| Step | Where | What |
|---|---|---|
| 1 | `beginTap(index)` | Pauses and seeks to a little before that line (`LEAD_IN`). Nothing is marked, so a pass starts on the listener's beat and not in a race |
| 2 | `tap()` | Plays, if the song is paused. If it plays, the next line starts now. The last line ends the pass |
| 3 | `untap()` | Takes the last one back and **seeks to where the line before it began**. Without that the playhead would be past the moment that has to be caught |
| 4 | `endTap()` / `dropTap()` | Keeps what was tapped as one step in the draft, or puts the old times back. Neither stores anything |

The keys are in `gui/components/shell/RouteScope.qml`, which has them for the player the rest of the
time, and `lyricTimingVM.tapping` decides. They count only while the lines can be seen.

**A tap marks a line's start, not its end**, and that is the whole of what makes a pass and the
playback agree:

> the line that is lit at a moment while tapping is the line that is lit at that moment when the
> song is played.

The other reading is plausible and it shipped twice. A tap does land on the moment the lit line
*stops*. But a stored time is a line's **start**, so giving it to the outgoing line gives every
line the time of the one after it, and playback runs a line behind. The fix is not an offset. The
line a tap marks and the line a tap lights have to be the same line. `tests/test_lyrics_timing.py`
pins that sentence.

Seeking back lights the line that was tapped last before that moment, and the next tap goes on from
there. The times of later lines stay until they are tapped again, so seeking forward or ending the
pass loses none of them.

A line that was not tapped keeps its time. One that would now be on the wrong side of a tapped line
gets an estimate, in `TimingDraft.settle()`. That can also be a line above the pass, because a pass
starts before its first line does.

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
| A typed time cannot be read | `LyricsTimingViewModel.retype()` refuses it with `failed`, and the line stays where it was |
| The track was deleted while its lyrics were being edited | `edit_failed` or `failed` says so, nothing is written, and the editor stays open |
| The track ends, or is skipped, while tapping | `_on_track_changed()` ends the pass, or the next song would be tapped onto these words. What was tapped stays in the draft. The same goes for a track on repeat that starts over |
| A search finds lyrics for a track that is open in an editor | `fetch_failed` says that they were not used, and nothing is stored |
| The window closes with unsaved lyrics | `LyricsPane.dirty` makes it ask first |
| The file cannot be retagged | Logged, and nothing else. On Windows the audio backend holds the playing track's file open — and the playing track is exactly what the mic button targets — so the row is committed first and `save()` still reports success. The table is what the app reads; the file catches up on the next write |

---

## 6. Where to change what

| I want to… | Do this |
|---|---|
| Use a different lyrics provider | `lookup_lyrics()` in `app/lyrics/lookup.py`. One function, three callers, and they cannot drift |
| Support another lyric format | `is_synced()`, `parse_lrc()` and `format_lrc()` in `app/lyrics/parse.py`. Pure functions — add a case and a test in `tests/test_lyrics_parse.py`. Remember the writing side: a format that can be read and not written is one the editor silently converts away from |
| Change which line keeps which time after *Edit words* | `carry_times()` in `app/lyrics/editing.py`, and a case in `tests/test_lyrics_editing.py` |
| Change what an estimate is | `insertion_times()` in the same module. Every estimate comes through it |
| Change what a drag may do | `TimingDraft.move()` and `TimingDraft.shift()`, and a case in `tests/test_lyrics_timing_draft.py` |
| Change how tapping behaves | The five slots on `LyricsTimingViewModel` (`beginTap()` … `dropTap()`). The keys that reach them are the `Keys.onPressed` in `gui/components/shell/RouteScope.qml` |
| Delete a track's lyrics | `LyricsService.delete()` exists and announces itself; it clears the file's tag too. Saving an empty page of words calls it |
| Rebuild the table from the files | Drop the `lyrics` rows and clear `app.lyrics_tag_sweep_done`. The walk is idempotent and read-only, and only ever looks at tracks with no row |
| Show progress while the walk runs | `LyricsTagSweepWorker` already emits per batch; add a signal on the view model and bind it |
| Change what is in the ⋮ menu | `gui/components/playback/LyricsMenu.qml`, and a signal through `LyricsHeading.qml` to `LyricsPane.qml` |
| Change how lyrics are exported | `suggestedExportFile()` and `exportLyricsFor()` on `LyricsViewModel`, and `beginExport()` in `gui/components/playback/LyricsPane.qml` |
| Export a sidecar `.lrc` file with each exported track | `app/exporter/export.py`, beside `_tag_opus()`. `ExportItem.lyrics` is already on the snapshot |

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_lyrics_store.py` | The table appearing on a database that predates it, the upsert, `track_ids_without_lyrics()`, the cascade, and one event per write |
| `tests/test_lyrics_parse.py` | `is_synced()` and `parse_lrc()` against LRC, plain text, empty and malformed documents; and the writing side — the round trip, the header block surviving it, and every shape a typed timecode arrives in |
| `tests/test_lyrics_edit.py` | Saving a page of words: the times and the header surviving it, an empty page deleting, a deleted track refused, estimates remembered until someone times them, and the highlight staying off until the first line is sung |
| `tests/test_lyrics_editing.py` | Which line keeps which time once the words were edited, and the insertion rule at both ends of a document and between two lines |
| `tests/test_lyrics_timing_draft.py` | What a drag, a typed time and tapping do to a draft, and one step of undo for each |
| `tests/test_lyrics_timing.py` | The timing view model: opening, refusing, saving, and tapping end to end |
| `tests/test_lyrics_words_qml.py`, `tests/test_lyrics_timeline_qml.py`, `tests/test_lyrics_tap_qml.py` | The three screens, with real input in the real window: focus, keys, dragging, zoom, and every width |
| `tests/test_lyrics_export.py` | Exporting: the suggested name for each type, an `.lrc` written as stored and a `.txt` with only the words, the track staying the one the dialog was opened on, and a failed write being reported |
| `tests/test_lyrics_menu_qml.py` | The panel's heading: what the ⋮ menu offers and does, and Cancel and Save while something is edited |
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
text, not who writes it: `LyricsViewModel.saveWordsFor()` and
`LyricsTimingViewModel.save()` both end at `LyricsService.save()` like everything else.

Also not here: an undo across a save. The page of words and the timings each undo their own
steps while they are open, and closing them ends that.
