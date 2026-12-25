# Play a track

Read this if you are changing what happens between a click on a row and sound
coming out — or what happens to everything else in the queue when it does.

**Prerequisites:** [Containers](../02-containers.md) ·
[render-a-track-list](render-a-track-list.md).

---

## 1. Trigger

`gui/components/tracks/TrackTable.qml`, in `playRow()`:

```qml
if (playsAsCollection) playFrom(row)
else playRows([row], trackId > 0 ? [trackId] : [])
```

`playsAsCollection` says that this is a list somebody plays through. The Songs,
album, artist and playlist pages set it, so a song chosen there is followed by the
rest of the page. Search, a plugin source and the import list leave it off.

What a gesture does to the queue depends on which of three calls it makes:

| Gesture | Call | Difference |
|---|---|---|
| Double-clicking a song on an album, artist or playlist page, pressing the play button of a row there or in Songs, *Play from here* | `playCollection(…, row, null)` | **Takes the place of the album or list being played.** Songs added by hand stay |
| A page's own Play or Shuffle button | `playCollection(…, -1, false)` or `(…, -1, true)` | The same, and sets the shuffle switch |
| *Play* on an album, artist or playlist card, in the library or on Home | `playCollection(…, -1, null)` | The same, and follows the shuffle switch |
| A row in Search, Home or History, a pinned song, *Play only this song*, *Play 3 tracks* | `playEntries()` | Tracks go to the front; **the existing queue survives below them** |
| A row in the queue | `play_queue_rows()` | The same, by index |
| Transport buttons, media keys | `next()`, `previous()`, `toggle_playback()` | See [navigation](#navigation-and-the-three-rules) |

---

## 2. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main thread)
    participant PVM as PlayerViewModel
    participant QM as QueueManager
    participant QVM as QueueViewModel / HistoryViewModel
    participant TS as TrackService
    participant AB as QtMultimediaBackend
    participant Audio as audio server
    participant MP as MprisService

    QML->>PVM: playCollection([{id: 41}, {id: 42}, {id: 43}], 1, null)
    PVM->>TS: existing_ids([41, 42, 43])
    Note over PVM,TS: one query — tracks that have left the library are dropped
    PVM->>QM: play_collection(entries, 1, null, listened)
    QM->>QM: displace the current track per the policy
    QM-->>PVM: QueueMutation
    PVM->>QVM: notify_played / notify_removed / notify_inserted / notify_reset
    PVM->>QVM: refresh_selection()
    PVM->>QM: current()
    PVM->>TS: get_track_by_id(42)
    PVM->>AB: load(path, category)
    PVM->>AB: play()
    AB->>Audio: a stream named "Kroma Player"
    AB-->>PVM: playback_state_changed, position_changed
    PVM-->>QML: is_playing_changed, current_track_changed
    PVM-->>MP: the same signals
    MP-->>MP: PropertiesChanged on the session bus
```

---

## 3. Step by step

### Resolving what to play

`existing_ids()` checks every id without reading any track data, and entries whose
track is gone are dropped. A queue entry is little more than `{"id": n}` — the row cache fills
in everything else when something paints it, which is why restoring a
five-hundred-track queue at startup costs one query.

### The queue decides what happens to everything else

`QueueManager` is where the three rules live, and they are worth stating in full
because everything about the queue follows from them:

> - **The queue is resilient.** A track leaves it only by being played through,
>   by being skipped with the Next button, or by being removed by hand. Nothing
>   leaves it by being *passed over* — jumping to the bottom of the queue plays
>   that track and leaves everything above it exactly where it was. What is left
>   of an album goes when another list is started in its place, and what was added
>   by hand stays even then.
> - **A track heard for less than the listen threshold never lands in history.**
>   If something else starts playing while it is still that young, it does not
>   disappear: it drops to `queue[1]` and plays next.
> - **The one exception is the Next button** (and a track reaching its end),
>   which is a deliberate "done with this" and always records the play. **The
>   Previous button is the opposite exception:** a rewind records nothing,
>   however long the outgoing track played for.

All of them are implemented in **exactly one place** — `_displace_current()` —
and every navigation method routes through it:

```python
current, self._current = self._current, None
self._queue_selected.discard(current["uid"])   # leaving the queue drops its selection
if not listened:
    return current, False                      # hand it back to be re-seated at queue[1]
return None, self._history_prepend(current)    # heard, so it is gone from the queue
```

`self._listened` on `PlayerViewModel` is set once a track has played for
`PlaybackSettings.listened_threshold_seconds`, and it is **irreversible per
track** — seeking backwards does not un-listen it.

### The queue has four parts

A view sees one flat list with the playing track at row 0. Inside, `QueueManager`
keeps the current track, *up next* (songs added by hand, and barely heard ones
waiting to come back), the rest of the *collection* being played from, and the
*similar* songs Autoplay found to follow it. The collection is also remembered whole,
which is what turning shuffle off and repeating need. The module docstring defines
the words.

`mix()` in `order.py` puts a shuffled collection in order. It draws songs at random,
but usually turns one down when its artist or album has just come up, and keeps two
releases of one recording apart. The queue passes in what was just heard, so the
order also fits what is playing. `TrackService.song_traits()` supplies the tags. They
are read once, the first time a collection is mixed, and never include listening
history.

It can also lean toward songs the listener likes, which then come up sooner. Every song
still plays once. `QueueManager.leaning` supplies that from memory, and says nothing when
the listener has turned it off or nothing may be read. See
[Activity](../03-components/activity.md#what-a-shuffle-leans-toward).

`PlayerViewModel` exposes all of it as `playCollection()`, `shuffle`, `repeatMode`
and `autoplay`. `TrackTable.playAll()` and `playFrom()` hand over the whole list in its
own order and say where to begin; nothing in QML shuffles. A queue built only by
adding songs is a hand-built collection: one plain list, where adding goes to the
end.

`QueueViewModel` tells a view where the parts are and what they are called:
`partRows`, `collectionName`, `similarTo` and `ending`. It looks again after every
change to the rows. Some changes move no row, so `PlayerViewModel` has it look for
those too: a new repeat mode, Autoplay, and playing rows that were already at the
front. The queue page draws its headings from these with `RowDivider`, in gaps that
`TrackTable.gapsFor` opens.

### When the queue runs low

With Autoplay on and repeat off, the queue asks for more when two songs or fewer are
left. Three places share the work:

| Where | Does |
|---|---|
| `QueueManager.similar_wanted()` and `add_similar()` | Says what to look for and what to leave out. Mixes the answer in at the end, or turns it down if the queue is about something else by then |
| `find_similar()` in `app/activity/similar.py` | Finds up to 20 songs that share an artist, a genre or a playlist with the collection |
| `Autoplay` in `app/viewmodels/autoplay.py` | Runs one search at a time on its own thread, and hands the answer to `QueueViewModel` |

When the first similar song plays, those songs become the collection. The queue keeps
what they are similar *to*, so every later batch is based on the same album and the
music does not drift. A song removed by hand is not offered again for that album.

Turning on repeat, or turning off Autoplay, takes back what is lined up. A song
somebody dragged in among them stays. So do similar songs that are already the
collection: they play to their end, and repeat goes round them.

[Activity](../03-components/activity.md#autoplay) says when the search reads listening
history, and what for.

### History is the back-stack

There is no separate previous stack to keep in sync:

> Previous pulls `history[0]` back into the queue and shifts everything else back
> one slot, so pressing Previous repeatedly walks backwards through what was
> played while stacking the tracks it passes at the front of the queue; pressing
> Next then walks straight back forward.

`previous()` is the only place a history row is consumed, and it is the right one
— Previous undoes a play, so that play stops being in the past.

It is also the one navigation method that never *writes* to history, and with
one list serving as both the record and the back-stack it has to be:

> A track recorded on the way past would be in history **and** at `queue[1]`, so
> the next Previous would pull the same track back out and the queue would hold
> it twice. Leaving it unrecorded loses nothing — it is the very next thing
> ahead of the listener, and playing it through is what records it.

A row re-entering the queue gets a **fresh uid**, so it is a distinct instance
from any copy history still holds.

### Telling the views

`QueueManager` returns a `QueueMutation` describing what changed, and
`_apply_mutation()` fans it out so each model emits the correct `begin*`/`end*`
signals rather than resetting.

That precision is why the queue can animate. `notify_played()` takes the removal
and the move **as one call**, not a removal followed by a reorder, because the
steps are indexed against each other's intermediate states and have to be walked
together.

Starting a list, starting it again on repeat and turning shuffle on or off each
make a new list, so those do reset. So does `play_entries()` when it moves more
than one thing at once — a block of new rows arriving while the track that was
playing leaves for history is a creation and a removal together, and no single
row signal says both.

Previous is deliberately not in that company. Every rewind is one insert at the
front of the queue and one removal from the top of history, because the outgoing
track keeps its uid and simply shifts down a slot — which is what lets the queue
animate a rewind rather than blink.

Then both models get `refresh_selection()`:

> navigation also drops selection — a row played through leaves the queue and
> loses it, and one pulled back out of history re-enters as a new instance that
> was never selected. The manager has already done that by the time we get here,
> so each model is asked to re-announce.

Without it the GUI's mirror keeps a uid that no longer exists and the details
panel goes on showing a track that is no longer selected.

### Loading the audio

`load_track()` reads the `Track`, decides the category — `bt` if the instrumental
toggle is on and one exists, otherwise `mix` — and hands
`QtMultimediaBackend.load()` the track and category. The Python adapter resolves
the file and converts dB to linear gain. It loads the Qt plugin built by
`scripts/build-playback` through `QPluginLoader`. The plugin creates a C++
`PlaybackController` for each adapter on the Qt application thread.

### Two trims and a level, one multiplication

`PlaybackController::level()` multiplies the master
volume by two independent trims:

| Trim | Says | Scope |
|---|---|---|
| `Track.gain_db` | this *recording* was mastered away from the rest of the library | both variants of one track |
| `BackingTrackSettings.gain_db` | separation hands back a quieter instrumental than the mix | every instrumental |

[`levelingVM`](../../VIEWMODELS.md#levelingvm--volume-leveling) adds to the first one, in
decibels, before it becomes a factor. `PlayerViewModel` asks `correction_db()` for it in
`load_track()` and keeps the answer until the next track, so a song that is measured or
edited while it plays does not change level.

The trims stack rather than one replacing the other, because a quietly-mastered song
with a quiet instrumental wants both. Only the second is per-deck — during a
crossfade the two decks hold different variants and the whole point of that trim
is that they do not play at the same level, whereas the track gain is the same on
both because it is the same recording.

The track's trim is read in `load()`, off the `Track` already being handed over,
so it is in place before the first sample. `set_track_gain_db()` overrides it
until the next `load()`, which is what the editor's live slider uses — and what
makes abandoning a preview cost nothing.

Neither trim can exceed the output's ceiling. Qt clamps at 1.0, so with the
volume near maximum a boost arrives as full scale; the alternative is turning
everything else down to make room, which is worse.

### Two decks, and why

`PlaybackController` holds **two** `QMediaPlayer` + `QAudioOutput` pairs. One is
active — audible, and the only one whose signals are believed — and the other is
idle, standing by.

> The second deck exists for exactly one reason: switching between a mix and its
> instrumental mid-playback has to be inaudible. Doing that on a single player
> cannot work — `setSource` is asynchronous, so there is a gap between the old
> media stopping and the new one being seekable, and no amount of care hides it.
> With two decks the replacement is already playing, in sync and silent, before
> anything is taken away from the listener.

`crossfade_to()` calls `switchVariant()`. The C++ controller handles the deferred
seek, synchronizes the incoming deck and runs the 150 ms fade. Only active
position, playback state, completion and errors reach Python.

The Python adapter resolves device preferences and watches for hotplug events.
The controller applies the selected device to both decks.

> Qt pins each stream to the device its `QAudioOutput` was holding, and tears the
> stream down and rebuilds it on every `setSource`. So a device chosen anywhere
> else — the system mixer, say — survives exactly as long as the current track,
> and the next one snaps back to whatever the output was constructed with. Owning
> the choice here is what makes it stick.

That is also why `PlayerViewModel` pushes the saved volume, gain and device to
the backend **in its constructor**: the first track has to come out at the saved
level, through the chosen device.

### Navigation and the three rules

| Called | Does |
|---|---|
| `next()` | `advance()` — records the play **however short it was**, the single exception to the threshold. Stops playback if the queue is empty afterwards |
| `previous()` | `previous()` — pulls `history[0]` back and shifts everything down one. Records nothing |
| a track ending | `_on_track_finished()` → `advance()` |

`next()` additionally honours `BEHAVIOR_SKIP`: with the instrumental toggle on
and "skip tracks with no instrumental" set, `_skip_tracks_without_backing()`
walks forward past tracks that have none.

### The desktop hears about it

`MprisService` connects to the same signals QML binds. `Seeked` hangs off
`PlayerViewModel.seeked` rather than `position_changed`, because the latter also
fires several times a second as playback simply advances and a listener cannot
tell a seek from progress by watching it.

---

## 4. Where state lands

| Where | What | When |
|---|---|---|
| `QueueManager` — the queue, its collection and history | in memory | immediately |
| `queue_state`, and flat lists of the queue and history for earlier versions | `session.json`, `app` scope | on shutdown, via `save_queue()` — see [persistence](../cross-cutting/persistence.md#who-saves-the-queue-and-why-it-is-not-the-gui) |
| `volume`, `shuffle`, `repeat_mode`, `autoplay`, `adaptive` | `settings.json`, `app` scope | on change |
| `audio_output_device` / `_name` | `settings.json`, `app` scope | on change |
| the session bus | `PropertiesChanged` | coalesced |

**Playback writes nothing to `tracks.db`.** There is no play count and no
last-played column.

It does *read* one thing from it: `gain_db`, the playing track's level trim,
which `load()` takes off the `Track` it is already handed. Nothing is written
back — the editor is the only thing that sets it.

---

## 5. Failure modes

| What happens | What the user sees |
|---|---|
| An id no longer resolves | Silently dropped before it reaches the queue |
| The audio file is missing | Qt reports an error; the deck does not start. The row stays at the front of the queue |
| The saved output device is gone | `audioOutputDeviceMissing` is true; playback falls back to the system default and the settings list updates itself |
| A device is unplugged mid-playback | `output_devices_changed` fires and the list refreshes — devices come and go while the app runs, and that is exactly when someone is plugging things in |
| Autoplay finds nothing, or its search fails | The line under the queue says "No more similar songs", and playback stops after the last one. It looks again at every new track |
| No session bus | MPRIS registration is skipped at startup. Playback is **identical** |
| The playing track is edited | `track.updated` reaches `_on_track_updated()`, which emits `current_track_changed` so the title bar follows |
| The playing track is deleted | `track.deleted` removes it from the queue and history models, and `PlayerViewModel._on_track_deleted()` moves on to the next row, or stops if there is none |
| The instrumental toggle is on and none exists | `BEHAVIOR_PLAY_MIX` plays the mix; `BEHAVIOR_SKIP` skips forward |

---

## 6. Where to change what

### Change what a gesture does to the queue

`QueueManager`. Every navigation method routes through `_displace_current()`, so
that is the one function to read first. **If a change makes one of the three
rules untrue somewhere, it belongs in `_displace_current()`, not in a caller.**

### Add a playback mode (shuffle, repeat)

Shuffle and repeat show the way, one layer at a time:

1. `QueueManager` holds the state and decides what it means for the queue.
2. `PlaybackSettings` saves it.
3. `PlayerViewModel` offers it as a property with its own notify signal.
4. Each control reads and writes that property: the buttons in
   `gui/components/playback/PlayerBar.qml`, `Shuffle` and `LoopStatus` on
   `_PlayerAdaptor`, and `_update_modes()` in `app/system/smtc.py`.

[ADR 0018](../decisions/0018-shuffle-and-repeat-are-modes-the-queue-holds.md)
says why the queue holds it.

### Change how a shuffle spreads songs out

The gaps and the odds are constants at the top of `app/queue/order.py`. To go by
something new, such as genre, add it to `Traits`, fill it in
`TrackService.song_traits()` and use it in `_chance()`. `tests/test_shuffle_mix.py`
compares the result with a plain random order.

### Change what a shuffle leans toward

How much a score, a recent play or a new song counts is at the top of
`app/activity/leaning.py`, and how many places new songs get is at the top of
`app/queue/order.py`. What a song scores is `app/activity/taste.py`, which Home and
Autoplay go by as well.

### Change what Autoplay picks

`_scores()` in `app/activity/similar.py` says how alike two things are, and `_pick()`
keeps one artist from taking most of the places. The amounts are constants at the top
of the file. How early it looks is `FEW_LEFT` in `app/queue/queue_manager.py`.

### Change what "listened" means

`PlaybackSettings.listened_threshold_seconds` and where `self._listened` is set
in `_on_position_changed()`. Note it is irreversible per track by design.

### Add an audio format

`QtMultimediaBackend` plays whatever Qt Multimedia supports; the constraint is
that the library only ever *stores* Opus. See
[import](../03-components/import.md).

### Change how a level is worked out

Edit `PlaybackController::level()` in `native/playback/playback.cpp`. Both decks
use it during fades, device changes and volume updates. The bounds and dB to
linear conversion live in `app/audio/gain.py`.

### Change crossfade behaviour

See `fadeMs`, `switchVariant()` and `applyLevels()` in
`native/playback/playback.cpp`.

### Add a transport control

A slot on `PlayerViewModel`, a property if it has state, and — if the desktop
should see it — a method on `_PlayerAdaptor` that calls the same slot. **Never
reimplement the logic on the MPRIS side**; it is a mirror.

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_queue_policy.py` | The three rules, including that a passed-over track stays |
| `tests/test_queue_rules.py` | Up next, the collection, passes, shuffle and repeat: one example per rule, then random actions checked against a plain list |
| `tests/test_shuffle_mix.py`, `tests/test_shuffle_traits.py` | How a shuffle spreads songs out, counted over many seeds, and what it reads to do so |
| `tests/test_leaning.py` | How much each song pulls, what was just heard, and what counts as new |
| `tests/test_adaptive_playback.py` | When shuffle and Autoplay lean and when they do not, with the real services and thread |
| `tests/test_queue_session.py` | What comes back after a restart |
| `tests/test_autoplay_queue.py` | When the queue asks for similar songs, where they go, and what removes them |
| `tests/test_autoplay_search.py` | Which songs count as similar, and what the search reads |
| `tests/test_autoplay.py` | Both together, with the real services and thread |
| `tests/test_play_from_lists.py` | What playing a song, a selection or a card on each page does to the queue, by mouse in the real window |
| `tests/test_activity_playback.py` | Repeat, shuffle and `playCollection()` through the player, and what listening history records |
| `tests/test_player_bar.py` | The shuffle and repeat buttons, their keys, and Play and Shuffle on every page, in the real window |
| `tests/test_queue_panel.py` | The queue page's headings, the line and the Autoplay switch at its end, and Clear, in the real window |
| `tests/test_queue_playback.py` | Loading, advancing, previous-as-back-stack |
| `tests/test_queue_removal.py`, `tests/test_queue_dismiss.py` | Removal, and what happens to selection |
| `tests/test_audio_device.py` | `resolve_output_device()` when the saved device has gone |
| `tests/test_native_playback.py` | Native transport, signal filtering and crossfading with silent audio |
| `tests/test_mpris.py` | That the D-Bus surface mirrors the view model |
| `tests/test_instrumental_import.py` | The instrumental toggle's preconditions |

The queue tests assert the **rules** rather than the shape of
`_displace_current()`, which is what lets that function be rewritten without
rewriting its tests.

## Local listening history

Playback still leaves tracks.db unchanged. It now records listening in the separate
activity.db through PlaybackTracker and a bounded writer queue. See
[Activity](../03-components/activity.md) for thresholds, transition reasons,
checkpoint recovery, and identity. Collection provenance and via travel on queue
entries, and so does the Home widget an entry was started from. Session restoration
retains all of these, falling back to
context intent for a legacy bare-id entry. A track that repeat brings round again
plays with context intent, however it was first asked for.
Search/library/Home/history surfaces can carry a sourceType without sourceId, and so
do songs that Autoplay added;
queries and filter values are never provenance. Usage is separately metered by
the same tracker heartbeat and does not affect credited audio listening time.
