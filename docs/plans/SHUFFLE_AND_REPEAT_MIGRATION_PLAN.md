# Build shuffle and repeat

> **Status: all eight phases are done (2026-12-22).** Phases 1 to 6 have to be released together. Phases 7 and 8 can go with them or follow later.

Read this if you are implementing shuffle, repeat or Autoplay in Kroma Player.

**Prerequisites:** [Shuffle and repeat](SHUFFLE_AND_REPEAT_PLAN.md) explains what each control should do and why. This document covers only how to get there. If the two disagree about behavior, that one wins.

## The phases

| Phase | What you will notice | Status |
| --- | --- | --- |
| 1. Queue core | Nothing, apart from two bugs fixed | Done |
| 2. Switches and saved state | Nothing new on screen except one setting | Done |
| 3. Player bar | Shuffle and repeat work | Done |
| 4. Queue panel | The queue shows *Up next* and what follows it | Done |
| 5. Playing from lists | Double-clicking a song plays the album from there | Done |
| 6. Desktop controls and documentation | Media widgets show both switches | Done |
| 7. Better shuffle | Artists and albums are spread out | Done |
| 8. Autoplay | Music can continue when the queue ends | Done |

**Release phases 1 to 6 together.** Phases 7 and 8 can each follow in their own release. Every phase leaves the app working, so commit after each one.

Phase 5 changes daily use the most. It comes late on purpose, so you can live with the rest first and judge it by itself.

## Instructions for whoever implements this

- Do one phase at a time, in order. Finish its *Done when* list before starting the next.
- Record failing tests before you begin, so you can tell old failures from new ones. `scripts/check-docs` already reports 123 problems and exits non-zero.
- After each phase run `python -m pytest -q -m "not gui"` and `python scripts/test-gui`. Tests run offscreen. Ask before using `KROMA_TEST_ONSCREEN=1`.
- Keep `app/queue/` free of Qt. Keep queue rules out of QML.
- Never test against a real vault.

## The queue model

This section is the reference for every phase. `QueueManager` in `app/queue/queue_manager.py` keeps its name and its public reading methods. What it stores changes.

| State | Holds |
| --- | --- |
| Current | The entry in row 0. Empty only when the whole queue is empty |
| Up next | Added songs, songs picked for *Play 3 songs*, and barely heard songs that were interrupted |
| Rest | What remains of the collection in this pass, in the exact order shown |
| Similar | Autoplay's songs, until the first of them plays |
| Collection | Every song in its own order, each with a fixed position number, so a queue built by hand can hold a song twice |
| Unshuffled order and resume point | The order to return to when shuffle turns off, and how far playback has got in it |
| Heard | Positions finished in this pass |
| Shuffle, repeat | The two switches |

`queue_entries()` still returns one flat list: current, *Up next*, rest, similar. Row 0 stays the playing song, so Home, MPRIS and the Windows controls keep working. Next still removes the first row and Previous still inserts one, so today's animations survive. A new collection, a new pass or a toggle resets the list.

Each entry gains three fields: its position, its pass number, and whether it was only interrupted.

### Turning shuffle on

1. Take interrupted collection songs out of *Up next*. Call them *waiting*.
2. *Shown* is the current song if it belongs to the collection, then *waiting*, then the rest.
3. The unshuffled order becomes every song not in *shown*, in its old order, followed by *shown*. The resume point goes just after the current song.
4. The rest becomes a mix of every collection song that is not heard, not current and not in *Up next*.

### Turning shuffle off

1. Take *waiting* out of *Up next* as before.
2. If the current song belongs to the collection, the resume point goes just after it in the unshuffled order. If it does not and something was waiting, the resume point goes at the first waiting song. Otherwise it stays put.
3. The rest becomes the unshuffled order from the resume point, without songs that are heard, current or in *Up next*.

### Rules that are easy to get wrong

1. **Next takes from *Up next*, then the rest, then a new pass if repeat is on, then similar songs.** If none of those has a song, playback stops.
2. **Only a song taken from the rest moves the resume point.** Songs from *Up next* and songs brought back by Previous do not.
3. **A new pass starts from the collection's own order,** not from the last mix or from dragged rows. A mixed pass must not open with the song that just played.
4. **Previous un-hears a song only if its history entry has the current pass number.** Anything older plays as a one-off.
5. **Starting a collection keeps *Up next*.** Songs still waiting in a hand-built queue move there too, unless they came with an album or repeat has already played them. Interrupted songs from an old album or playlist are dropped. The song that was playing goes to history if it was listened to.
6. **A hand-built queue is a collection too.** It begins when songs are added to an empty queue, or when a song is played with nothing else waiting and repeat all is off. While it plays, *Add to queue* adds to the end of the collection, and *Play next* adds right after the current song.
7. **A dragged block takes on the part of the queue it lands in.** On the line between two parts, it keeps the part its first row came from. A song that joins the rest gets a new position, after the row above it.
8. **Removing a song removes it from the collection,** so repeat cannot bring it back.
9. **When nothing is loaded, row 0 is an ordinary row.** This happens after a restart. It can be moved or removed, and the next row takes its place without being recorded.

### How far this is tested

I built a throwaway model of these rules and ran random actions against it and today's `QueueManager`. With both switches off, the rows and history matched over about 720,000 steps, including drags, multi-row plays and hand-built queues. *Add to queue* was compared only in hand-built queues, because elsewhere its place changes on purpose.

With the switches in use, these held throughout:

- Turning shuffle on and off again restored the order.
- Each song played once per pass, with no repeat at the join between passes.
- *Up next* kept its order through toggles and new collections.

The model has no interface, saved state, playback or backing tracks. Those need the tests listed below.

## 1. Queue core

**Done on 2026-12-21.** The new code is in `app/queue/queue_manager.py` and `app/queue/order.py`, and the tests are in `tests/test_queue_rules.py`.

**Goal:** replace the inside of the queue without changing what anyone sees.

1. Rebuild `QueueManager` on the state above. In this phase `set_queue()` always creates a hand-built collection, which behaves exactly like today's list.
2. Have every edit report what changed. Playing and toggling return a `QueueMutation`, inserting returns the range used, removing returns the rows that went, and moving returns its steps. `QueueViewModel` replays those as row signals and works nothing out for itself.
3. Add a new file under `app/queue/` holding one function that mixes a list. It takes the random source as an argument, so tests can fix the seed. Phase 7 replaces its contents.
4. Fix the bug with removing the playing song. Today, if you remove it from the queue, the next song is skipped and recorded in history without being heard. While a song is loaded, leave row 0 out of removals, and hide the menu item when it is the only row selected. If the playing track is deleted from the library, move on to the next song.
5. Fix a second bug, found on the way. If you had listened to a song and it was also the last one in history, playing another row put it back in the queue instead of letting it go. Repeat would have triggered this constantly.

**Tests:** `tests/test_queue_policy.py`, `tests/test_queue_playback.py`, `tests/test_queue_removal.py` and `tests/test_queue_dismiss.py` pass without changes to their existing tests. Two other files needed one edit each, because they removed the playing row: `tests/test_library_collection_behavior.py` and the queue helper in `tests/test_wiring.py`.

**Done when**
- [x] The app behaves as before, apart from the fixed bugs. The new class matched the old one over about 33 million random steps on six seeds, comparing rows, history, selection and what each action reported.
- [x] The randomized test passes on several seeds.

`QueueManager.loaded` says whether row 0 is the song the player has open. The player sets it, and a restored queue starts with it off.

## 2. Switches and saved state

**Done on 2026-12-21.** The switches and `playCollection` are in `app/viewmodels/player_view_model.py`. Saving is in `app/queue/session.py` and `app/queue/snapshot.py`.

**Goal:** the backend fully supports shuffle and repeat, before any button exists.

1. In `app/viewmodels/player_view_model.py`, add:
   - `shuffle`, a writable true or false;
   - `repeatMode`, a writable `"off"`, `"all"` or `"one"`;
   - `playCollection`, taking the songs, the starting row (or none) and whether to turn shuffle on, off or leave it.
2. Check for missing tracks by asking only for ids, in every play action. The old check read whole tracks and took 136 ms for 10,000 songs, which would be felt on a double-click. The new one takes 10 ms. If tracks are dropped, adjust the starting row to match.
3. When a song ends with repeat one on, load it again through `load_track()`, so listening history counts a new play. Next must still move on.
4. Make `can_go_next` true when repeat is on, and signal it when the queue or repeat changes. It used to update only with the track. The Linux and Windows media controls follow it.
5. Fix `_skip_tracks_without_backing()`. It stopped after the rows left in the queue, which is too early once repeat can start a new pass. If nothing in the collection has an instrumental, stop playback without going round.
6. Store the switches in `app/settings/playback.py`, beside the volume.
7. Save the whole queue state under a new session key with a version number. Keep writing `queue_entries` and `queue_track_ids` so an older Kroma still opens. If their ids differ from the new state, an older version has run since, so use the old list.
8. When only the old keys exist, entries marked `queued` become *Up next* and the others become the collection.
9. In `gui/views/settings/tabs/PlaybackTab.qml`, turn *Queue saved on exit* into an on/off setting, *Remember the queue*. It reads and writes the old limit, where 0 means off, so nothing has to be converted and older versions agree with it.
10. If the last song waiting is deleted while it plays and repeat is on, start a new pass. Phase 1 left this open.

**Tests:** `tests/test_queue_session.py` covers a restart, a session from an older version, a damaged session and tracks deleted between launches. `tests/test_queue_rules.py` checks that a restored queue goes on exactly like the original. The player tests are in `tests/test_activity_playback.py`, `tests/test_activity_provenance.py` and `tests/test_wiring.py`.

**Done when**
- [x] A test can turn both switches on, play two full passes, restart and carry on in the same order.
- [x] Repeat one records a separate play each time.

**Good to know for later phases**
- From QML, `playCollection(entries, start, shuffle)` always takes three arguments. Pass `-1` for no starting row and `null` to leave shuffle alone.
- It already records the chosen song as a direct play and the rest as context, which is step 6 of phase 5.
- Until phase 3, the Play buttons still make a plain list, so *Add to queue* still goes to the end. The exception is a queue saved by an older version, which step 8 splits the first time it opens.

## 3. Player bar

**Done on 2026-12-21.** The buttons are in `gui/components/playback/PlayerBar.qml` and the page buttons share `TrackTable.playAll()`.

**Goal:** shuffle and repeat become usable.

1. In `gui/components/playback/PlayerBar.qml`, add shuffle on the left of Previous and repeat on the right of Next, using the existing `transportButton` style. An active button gets the accent color and a small dot. Remove the comment that explains why there are none.
2. Add a repeat-one icon to `gui/Nocturne/Icons.js`. The "1" takes the place of the upper arrow, because inside the loop it is too small to read.
3. In `gui/components/shell/RouteScope.qml`, add `Ctrl+S` and `Ctrl+R`. Ignore `Ctrl+S` while an editor is open, where people expect it to save. List both in `gui/views/settings/tabs/AboutTab.qml`.
4. Point the Play and Shuffle buttons on the Songs, album, artist, playlist and Search pages at `playCollection`. Play turns shuffle off, Shuffle turns it on.
5. Delete the three shuffles in `gui/components/library/DetailHero.qml`, `gui/views/library/LibraryView.qml` and `gui/views/search/SearchView.qml`.
6. Point *Play* on Home's cards at `playCollection`, moved here from phase 5. The old call ignored a lit shuffle button and deleted songs added by hand.
7. Stop a mouse click in the player bar from taking the keyboard. After a click on Next, `Space` skipped again instead of pausing, and the two new buttons would have done the same.

From here a real collection exists, so *Add to queue* starts using its new place. Phase 4 follows immediately, because it labels it.

**Tests:** `tests/test_player_bar.py` covers both buttons by mouse and keyboard, their names for screen readers, the smallest window, the shortcuts, and Play and Shuffle on all five pages.

**Done when**
- [x] No QML file shuffles anything.
- [x] Toggling shuffle never interrupts the song, and the artwork and lyrics do not flicker with repeat one. Checked by comparing about 600 frames around the moment a real file looped.

**Good to know for later phases**
- *Play* on an album, artist or playlist card in the library still goes through `playEntries()` until phase 5. It plays in order even when shuffle is on.

## 4. Queue panel

**Goal:** the panel explains what will play and why.

1. Give `QueueViewModel` the number of songs in each part, the collection's name, and a slot to clear *Up next*. Look the name up by type and id, and refresh it when an album, artist or playlist is renamed. If it was deleted, use "Next".
2. In `gui/views/playback/QueueView.qml`, add the *Up next* and *Next from …* dividers. **Do not add rows or change row heights.** The drag code in `gui/components/tracks/TrackTable.qml` multiplies row numbers by one fixed height, and five other lists share it. The first version squeezed them into the 16 px between two rows' artwork, which was too cramped. `TrackTable` now opens a 40 px gap for each: the list still counts equal rows, and every row below a gap is drawn lower. A selection does not run across a gap.
3. While a drag is in progress, move the divider to where it would end up if the song were dropped now.
4. Use the table's existing `listFooter` for the line at the end: "Ends here", "Then starts again" or "Then reshuffles and starts again".
5. Turn *Clear* into a two-item menu when *Up next* has songs. *Clear everything* keeps today's confirmation.
6. Fix the blank rows that appear when a song is added while you are scrolled past the end of *Up next*. This is a fault in Qt's list. Phase 1 made it easy to reach, because *Add to queue* now inserts in the middle.

**Tests:** `tests/test_queue_panel.py` covers dividers with each part empty and full, in the narrow docked panel, after scrolling, during a drag in each direction across a divider, and with songs selected on both sides of one. It checks every frame, so a divider that jumps and comes back counts as a failure. The rules behind it are in `tests/test_queue_rules.py`.

**Done when**
- [x] The dividers always sit between the right two rows.
- [x] Every other song list looks and drags exactly as before. Checked by comparing pictures of the Songs, album, artist, playlist and Search pages with the version before, including a drag in a playlist. All were identical.

**Good to know for later phases**
- `QueueManager.source` records where the collection came from when it starts, and is saved with the queue. Songs from several albums already give "Next from your selection", which phase 5 needs.
- *Clear Up next* removes what was added. A song of the album that was skipped or moved up goes back to its place in the album, so repeat does not lose it.
- Phase 8 needs a third divider. Add another `RowDivider` in `QueueView.qml`, its row to `headingsFor()` and `gapsFor`, and one more line to the `ending` texts.

## 5. Playing from lists

**Done on 2026-12-22.** The property is `playsAsCollection` in `gui/components/tracks/TrackTable.qml`, and `playFrom()` beside it does the work.

**Goal:** a song chosen in an album plays the album from there.

1. In `gui/components/tracks/TrackTable.qml`, add a property saying that this list plays as a collection. Turn it on for the album, artist, playlist and Songs pages. Leave it off for Search, History and Import.
2. On those pages, a double-click or a press on the artwork's play button calls `playCollection` with the row number. Double-clicking in Songs still opens the editor.
3. Update the right-click menu there: *Play from here*, *Play only this song*, *Play next*, *Add to queue*. A selection keeps *Play 3 tracks*, which plays only those. *Play from here* looks up where the song is when it is chosen, because an import can add songs above it while the menu is open.
4. Point *Play* on album, artist and playlist cards at `playCollection`. The code is in `gui/components/library/LibraryEntityView.qml` and `gui/components/library/LibraryCollectionMenu.qml`. Home's cards already do this since phase 3. Several albums played together form one collection, headed "Next from your selection".
5. Delete the old play action that threw the whole queue away, and update the tests that call it. Keep `playEntries()` for one-off songs.
6. Check that the song you chose counts as a direct play and the rest as context, so Home's recommendations keep their meaning. `playCollection` does this since phase 2.

One change to know about: *Play* on a card used to put the album in front of whatever was queued. It now replaces the old album. Your *Up next* songs stay.

**Tests:** `tests/test_play_from_lists.py` clicks its way through each page and card in the real window.

**Done when**
- [x] Double-clicking a song in an album, artist, playlist or Songs list continues from that song. A playlist holds a song once, so there is no second copy to tell apart.
- [x] Playing a single song from Search returns to the album afterwards.

## 6. Desktop controls and documentation

**Done on 2026-12-22.** The Windows half was checked against the official interface definitions and simulated controls, not on a Windows computer. Try both switches there before releasing.

1. **Linux:** in `app/system/mpris.py`, add `Shuffle` and `LoopStatus`. Off, one and all map to `None`, `Track` and `Playlist`. Replace the test in `tests/test_mpris.py` that expects both to be missing.
2. **Windows:** in `app/system/smtc.py`, add the matching properties and change requests. Set initial values at startup, because Windows sends no change requests until a value has been set.
3. **Decisions:** write an ADR that replaces [0006](../architecture/decisions/0006-mpris-omits-shuffle-and-repeat.md). It is [0018](../architecture/decisions/0018-shuffle-and-repeat-are-modes-the-queue-holds.md).
4. **Reference pages:** update [context](../architecture/01-context.md), [play a track](../architecture/04-workflows/play-a-track.md), [system integration](../architecture/03-components/system-integration.md), [the view model reference](../VIEWMODELS.md), [the interface README](../../gui/README.md) and [the components README](../../gui/components/README.md).
5. **Personalization:** [that design](../../design/music-personalization.md) described shuffle as an action started from five places. Point it at the mixing function instead.

**Tests:** `tests/test_mpris.py` sets and reads both switches over the real bus, `tests/test_smtc.py` covers Windows, and `tests/test_player_bar.py` moves them from every side at random and checks that nobody disagrees.

**Done when**
- [x] The player bar, media keys and desktop widget always show the same state.
- [x] `scripts/check-docs` reports nothing new.
- [x] The whole list under [Before release](#before-release) passes.

## 7. Better shuffle

**Done on 2026-12-22.** The mix is `mix()` in `app/queue/order.py`. `QueueManager` gets the tags from `TrackService.song_traits()`.

Replace the plain random mix from phase 1 with one that spreads out artists and albums. The method is step 2 of the shuffle section in [the personalization design](../../design/music-personalization.md), with every song weighted equally.

- Skip artist spacing when playing an artist, and album spacing when playing an album. A queue built by hand always gets both, even if its first song came from an artist's page.
- Read artist and album ids in one query the first time a collection is mixed, and keep them until it ends.
- It must stay quick enough to press the button repeatedly. Measure it with 10,000 songs.

Three things differ from step 2 as it was written:

- **A song that is turned down comes back soon,** not anywhere in what is left. Drawing again from everything held back an artist with half of a 100-song playlist until about 12 of their songs played in a row at the end. The plain mix ended with 1 or 2.
- **An artist with over a third of the songs is asked for one song in between,** because two do not fit.
- **The whole list is spread out,** not only the first 50 songs.

The mix also follows on from what was just heard. *Shuffle* never opens with the song already playing, and two releases of one recording get at least five other songs in between, or fewer in a list of about ten songs or less.

| Songs | Back-to-back by one artist, plain mix | Now |
| --- | --- | --- |
| 10 artists with 5 songs each | 4.0 | 1.6 |
| Library of 1,000 | 27 | 10 |
| 50, of which 20 by one artist | 7.6 | 4.7 |
| 100, of which 50 by one artist | 24 | 18 |

With 10,000 songs, pressing the button again takes about 20 ms. Starting a list with shuffle on takes about 105 ms, up from 21 ms, because that is when the tags are read.

**Tests:** `tests/test_shuffle_mix.py` counts over 400 seeds and compares with a plain random order. `tests/test_shuffle_traits.py` covers reading the tags and the time with 10,000 songs. What the queue tells the mix is in `tests/test_queue_rules.py`.

**Done when**
- [x] Every song still plays once per pass.
- [x] Across many seeds, back-to-back songs by one artist are clearly rarer than with the plain mix.

**Good to know for phase 8**
- `mix(songs, rng, traits, before)` orders any list. Pass the end of the queue as `before`, so the first similar song does not repeat the last artist.
- It yields songs one at a time, so collect them if you need the whole order.

## 8. Autoplay

**Done on 2026-12-22.** `QueueManager` says when it wants songs and where they go. `find_similar()` in `app/activity/similar.py` finds them, and `app/viewmodels/autoplay.py` runs that on a thread.

1. Add an `autoplay` switch to `app/settings/playback.py`, off by default. Show it on the line at the end of the queue, and in Settings under Playback.
2. When two songs or fewer are left, repeat is off and Autoplay is on, find about 20 similar songs on a background thread. Follow the worker pattern `HomeViewModel` uses, and discard the result if the queue has changed since.
3. Choose library songs that share an artist, a genre or one of your playlists with the collection that is ending. Prefer songs that share more. Leave out anything already in the queue or played in the last day. Order them with the function from phase 7.
4. With a private session on or listening history off, read no history. Use only tags, playlists and what is in the current queue.
5. Show them under *Similar to Discovery*. They become the collection when the first one plays. Turning repeat on removes them.
6. Base later batches on the original collection, not on the last batch, so the music does not drift.

Personalized scores can replace the matching later without changing the queue.

These points were left open, and were settled like this:

- **At most 5 of the 20 songs are by one artist,** for as long as there are others. Otherwise an album by an artist you have a lot of is followed by that artist alone.
- **Another release of a song already in the queue counts as that song,** and is left out.
- **A song you remove is not offered again** until you play something else.
- **A song you drag in among the similar ones stays** when repeat or Autoplay takes the rest away.
- **Turning Autoplay off does not cut the music short.** Similar songs that are already playing go on to their end.
- **The switch at the end of the queue is hidden while repeat is on,** because it would do nothing. The one in Settings stays.
- **When nothing similar is left,** the last line says "No more similar songs".
- **When songs without an instrumental are skipped,** only songs that have one are added.
- **A version without Autoplay does not see the songs that are lined up.** It would take them for part of the album.

With 10,000 songs, the similar ones are there about 40 ms after an album is started, and 56 ms after a list of 9,900. The search never held the window up for more than 27 ms.

**Tests:** `tests/test_autoplay_queue.py` covers the queue, `tests/test_autoplay_search.py` the choice of songs, and `tests/test_autoplay.py` both with the real services. The random actions in `tests/test_queue_rules.py` now include Autoplay. The headings and the switch are in `tests/test_queue_panel.py`.

**Done when**
- [x] With Autoplay off, playback stops exactly as before.
- [x] In a library with nothing similar, playback stops without an error.
- [x] A private session reads nothing from listening history.

## Before release

Checked on 2026-12-22. The upgrade was tried with queues saved by the code of 1.4.0 itself. With 10,000 songs no action held the window up for more than 95 ms.

- [x] Turning shuffle on or off never interrupts the song playing.
- [x] Turning it on and straight off again leaves the collection in the same order.
- [x] Each song plays once per pass, and no song plays twice in a row between passes.
- [x] *Up next* keeps its order through every toggle and survives starting another collection.
- [x] Previous returns to the song heard last, shuffled or not, even across collections.
- [x] With repeat one, a song that ends plays again and Next moves on.
- [x] After a restart, the switches, the order and the collection are as they were left.
- [x] Upgrading with a queue saved by the current version loses no songs.
- [x] A 10,000-song library starts, toggles and drags without a visible pause.
