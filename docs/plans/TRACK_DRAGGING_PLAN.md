# Drag to select tracks, and to carry them

> **Status: built (2026-12-23), on the branch `track-dragging`.** Still to do by hand: a try on the desktop with the queue in a window of its own. [What differs](#what-differs-from-the-plan) from the plan is at the end. [What was tried](#what-was-tried) lists what throwaway tests showed before.

Read this if you are changing what the mouse does on a track list, or how tracks get into the queue or a playlist.

**Prerequisites:** [Component guide](../../gui/components/README.md) · [VIEWMODELS](../VIEWMODELS.md) · [Windows plan](WINDOWS_PLAN.md)

## Where it stands

Dragging on a track list scrolls it, which the wheel does already. Several tracks are selected with Ctrl and Shift. Tracks reach the queue or a playlist through the right-click menu, and always at a fixed place: next, or at the end. In the queue and in playlists, a row's number is a handle: up and down reorders, right removes.

## Goals

- Drag up or down over tracks to select them. The list scrolls near its edges.
- Drag sideways to pick tracks up, and drop them in the queue or a playlist, exactly where the line shows.
- It works from every track list, between panels and between windows.
- No key has to be held for any of it.

**Not goals:** carrying albums, artists or playlists, dropping on an album, dropping on the sidebar's Queue entry, dragging songs from Home or Statistics, sweeping over tiles, dragging files in or out of Kroma.

**It has failed if** someone who wants to select picks tracks up instead (or the other way round) more than now and then, a click or double click gets lost, the number stops working as it does today, or a drag loses or doubles a track.

## What a drag does

| Press on | Drag | What happens |
| --- | --- | --- |
| The number, in the queue or a playlist | Up, down or right | As today: reorders or removes |
| A track that is not selected | Up or down | Selects every row crossed, and drops the old selection |
| | Sideways | Picks up that track. The selection stays as it is |
| A selected track | Any direction | Picks up the whole selection |
| Any track, with Ctrl | Up or down | Adds the rows crossed to the selection |
| Below the last row | Up | Selects from the last row |
| A tile in the Songs grid | Any direction | Picks up the tile, or the selection it is part of |

- **A drag is what it started as.** It is decided once, after 10 px. It counts as sideways when it has gone at least as far across as up or down.
- Going back over rows deselects them again. Escape brings back the selection from before.
- The wheel, the touchpad and the scroll bar scroll as before. So does a finger on a touch screen, which never selects or picks up.
- Only tracks in the library can be picked up. Dragging a result of a source or an import candidate sideways does nothing. Sweeping over them works, also from one that is selected.
- Another mouse button ends a drag, as Escape does.

## Carrying

```
 Songs                       │  Queue
 1  ▣ First song             │  ▶ ▣ Playing now
 2  ▣ Second song  (dimmed)  │    ▣ Next song
 3  ▣ Third song   (dimmed)  │  ━━━━━━━━━━━━━━━  lands here
 4  ▣ Fourth song            │    ▣ Later song   ◇◇ ②
```

- A tilted cover follows the pointer, as large as a row is high. Several tracks are a loose stack of up to three covers with the number of tracks on it.
- The tracks picked up are dimmed where they came from. Nothing under the pointer lights up as it does without them.
- Over a place that takes them, that place shows it: a line between two rows, or an outline around a pin, a card or an empty list. Anywhere else the cover fades to 60%, so it is clear that letting go does nothing.
- The list under the pointer scrolls near its top and bottom, and with the wheel.
- Escape, or letting go where nothing takes them, sends the cover back. Nothing has changed.

## Where tracks can be dropped

| Place | They go | |
| --- | --- | --- |
| The queue | To the line, which has since come to stay [in *Up next*](QUEUE_DROP_PLAN.md) | Copies. Never above the playing track |
| An open playlist | To the line | Copies |
| The list they came from, if it is the queue or a playlist | To the line | Moves |
| A playlist pinned in the sidebar, or its card on the Playlists page | To the end | Copies |

- **A playlist holds a track once.** One that is there already stays where it is, and a message says so: *Added 2 tracks to Evening. 1 was already there*, or *Already in Evening*. Otherwise the open list shows what happened, and only pins and cards get a message: *Added 3 tracks to Evening*.
- **On the line between two parts of the queue**, new tracks join the part above, as **Add to queue** does. The line is drawn above the heading then. Tracks moved within the queue keep to their own part there, as with the number.
- History is not a place to drop on.

## What was tried

Offscreen, on the real `TrackTable` and the real window, on 2026-12-22.

| Tried | Result |
| --- | --- |
| One `DragHandler` for the whole table, with mouse scrolling off (`acceptedButtons: Qt.NoButton`) | Click, double click, wheel, scroll bar and the number all work as before. The number and the scroll bar keep their own drags |
| Scrolling 1,000 rows away during a drag | The drag goes on. A handler in each row would have died with its row |
| A finger, with mouse scrolling off | Scrolls exactly as far as before |
| A `DropArea` over the queue in the real window, and a tile dragged from Songs | Entered, dropped, right position. The tile is drawn over the title bar, the sidebar and the player when its parent is the window's `contentItem` |
| Writing the selection at every step of a sweep | **Too slow.** One step takes 14 ms at 100 rows, 32 ms at 1,000 and 183 ms at 5,000 |
| Turning the handler off during a drag | **Does not end it.** Escape has to be handled apart |
| Adding to the queue as *Play next* and then moving the rows to their place | Right in 8,000 random queues: by hand, album, similar songs, empty, shuffled, with and without a track loaded |
| Adding 500 tracks to a playlist that is open | **761 ms**, one transaction for each track, and the open list starts over 500 times |

## Approaches

**What decides between selecting and carrying**

| | For | Against |
| --- | --- | --- |
| **Direction (chosen)** | Nothing to hold or to learn first. Panels are mostly side by side, so carrying is sideways anyway | With the queue *below* the list, an unselected track has to be clicked first, or pulled sideways to start |
| Ctrl to select, or to carry | No doubt about which it is | Nobody finds it |
| Always carry | Simple | No selecting by dragging |

**What happens during a sweep**

| | For | Against |
| --- | --- | --- |
| **The table draws the range, and the model is told once, on release (chosen)** | Costs the same for 10 rows and 10,000. Reordering works like this already | The details panel follows only on release |
| Tell the model at every step | Nothing new to draw | Too slow, see above |

**How a place knows what is over it**

| | For | Against |
| --- | --- | --- |
| **Qt's `DropArea` in each place (chosen)** | The same one gets a drag from this window and from another. Overlap and clipping are Qt's problem | Kroma has not used it inside a window before |
| One list of places, as `DockShell` does for panels | Known | Every page would report its rectangles, in every window |

## What each part does

| Part | Job |
| --- | --- |
| `TrackGestures.qml`, new, in `gui/components/tracks/` | The one handler of a table: decides what a drag is, sweeps, picks up |
| `TrackDrag.qml`, new, a singleton in `gui/App/` | What is being dragged anywhere in Kroma, and how to stop it |
| `CarriedTracks.qml`, new, in `gui/components/tracks/` | The tilted covers. One in each window |
| `TrackDrop.qml`, new, in `gui/components/tracks/` | A place that takes tracks: a `DropArea` and its outline |
| `gui/components/tracks/TrackTable.qml` | Draws the swept range, the dimmed rows and the line. Knows which row is where |
| `gui/components/library/LibrarySelection.qml` | Writes a swept range as one change |
| `app/queue/queue_manager.py`, `app/viewmodels/queue_view_model.py` | Adding at any row |
| `app/viewmodels/playlist_tracks_view_model.py`, `app/services/playlist_service.py`, `app/repositories/playlist_repository.py` | The same for playlists, as one transaction |

## Risks

- **How the split feels** cannot be tested offscreen. After phase 1 you can sweep, and after phase 3 pick up, before anything else is built on it. Angle, distance, tilt and size are single numbers in two files.
- **Someone used to dragging the list to scroll it** will select instead. Nothing is lost by it, and a click clears it.
- **After a sweep, dragging from a selected row carries.** To sweep again from there, click first. This is what file managers do.

---

# Implementation phases

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to do this phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. **Never commit.** At the end of a phase, run its tests and leave the changes in the working tree.

**Goal:** Dragging on a track list selects tracks or carries them to the queue or a playlist, in any panel and any window.

**Architecture:** One `DragHandler` per table decides what a drag is. A sweep is a range the table draws, written to the model once. Carried tracks are an item with Qt's `Drag` attached, held in one singleton, and every place that takes them is a `DropArea`. The backend gets one slot, `insertEntriesAt`, with the same name and meaning on both lists.

**Tech stack:** QML and JavaScript, Qt 6.12.1, PySide6, pytest with offscreen windows.

Every phase leaves Kroma working.

```
0 Check ─> 1 Select ─> 3 Pick up ─┬─> 4 Drop in a list ─> 5 Pins and cards ─> 6 Windows ─> 7 Finish
           2 Adding at a row ─────┘
```

## Global constraints

- The kind of drag is decided once, at `Qt.styleHints.startDragDistance`. Sideways means `|dx| >= |dy|`.
- Mouse only. The handler takes `PointerDevice.Mouse | PointerDevice.TouchPad`.
- During a sweep no call goes to the model.
- What is carried is known by uid and track id, never by row. Rows change while a hand is on its way.
- The drag key and mime type is `application/x-kroma-tracks`.
- **Reduce motion** leaves out the gliding. Covers appear and go at once.
- The existing tests of selection, reordering and removing pass unchanged.
- Tests run offscreen. Files run side by side: `.venv/bin/python scripts/test-gui FILES`.

## Review focus

1. The playing track ends during a drag, so every row of the queue moves up by one.
2. A drag starts while the list is still coasting from the wheel.
3. While tracks are carried, one of them is deleted, or the panel they came from closes or changes its page.
4. Hundreds of tracks are dropped on a playlist that is open.
5. The queue holds a track twice, both are selected, and they go to a playlist.

## Phase 0: Check the ground

This plan was written before the windows plan was built.

- [x] Look up what became of `PanelWindow`, `WindowKeys` and `WindowDrag`. All three exist, and `PanelDrop` is the `DropArea` that phase 6 speaks of. They are not on `unstable` yet, so phases 1 to 5 do without them:
  - Escape is a `Shortcut` in `TrackGestures`, which works in any window. `WindowKeys` needs nothing.
  - `TrackDrag` comes in phase 3, without `by`.
- [x] Look again before phase 6, when the windows plan is on `unstable`.
- [x] Run every GUI test, `.venv/bin/python scripts/test-gui`, and note what fails already.

## Phase 1: Select by dragging

**Files:** create `TrackGestures.qml`. Change `gui/components/tracks/TrackTable.qml` and `gui/components/library/LibrarySelection.qml`. Tests in a new `test_track_sweep.py`, with the `table` fixture of `tests/test_track_selection_qml.py`.

**Produces**

- `TrackGestures { table; view }`, with `mode`: `""`, `"sweep"`, `"carry"` or `"none"`, and `cancel()`. A drag in `"none"` does nothing until release.
- `TrackTable.rowAt(y)`: the row drawn at a `y` of the list, with the gaps of the queue counted in. -1 on a heading, above the first row and below the last.
- `TrackTable.sweep`: `{ from, to, kept }` in rows, or null. `kept` has the rows that were selected before, with Ctrl.
- `LibrarySelection.selectRows(from, to, adds)`: one write. `from` becomes the anchor for a later Shift-click.

**How**

- The handler sits on the table and not in the rows, and under them: over them, clicks are lost. It ignores a press on the column header, the page's header, a heading or the queue's ending.
- `_shapeOf` answers from `sweep` while there is one. Without `adds`, that is arithmetic on the row number.
- `edgeScroll` gets its pointer from whichever drag is going on. Its zone of one row and its speed stay as they are. An edge the drag began near waits until the hand has left it or gone further out.
- A press stops the list if it is coasting. Without mouse scrolling, Qt no longer does that by itself.
- A change of the list ends the sweep first and writes what it had, in the same `onRowsAboutToBe…` handlers that exist now, and before a reset.

- [x] Write the failing tests:
  - `test_dragging_down_selects_what_it_crosses`: from row 1 to 4 gives `[1, 2, 3, 4]`, from 4 to 1 the same, and back to 2 before release `[1, 2]`.
  - `test_the_old_selection_goes`, and `test_ctrl_adds`: 8 selected, Ctrl from 1 to 3 gives `[1, 2, 3, 8]`.
  - `test_the_model_is_told_once`: over 5,000 rows, `setSelectedMultiple` is called once and `uidAt` not at all before release.
  - `test_details_follow_on_release`: `sidebarVM` gets one selection.
  - `test_it_scrolls_near_the_edges`, top and bottom, also with the pointer outside the list. Inside, `contentY` stays.
  - `test_escape_brings_the_selection_back`, and the button still down afterwards does nothing.
  - `test_a_swept_range_is_drawn_like_a_selection`: only the first and the last row have round corners.
  - `test_sweeping_past_a_heading`: in a queue with two headings, the rows under the pointer are the ones selected.
  - `test_from_below_the_last_row`.
  - `test_clicks_are_as_before`: click, Ctrl-click, Shift-click after a sweep, double click, and a second click that deselects.
  - `test_the_number_keeps_its_drag`: with a real pointer, two rows down reorders, 120 px right removes, and nothing is selected.
  - `test_wheel_and_finger_scroll`: a finger moves the list and selects nothing.
  - Review focus 1 and 2: `test_the_queue_moves_on_during_a_sweep` keeps the tracks and not the rows, and `test_a_drag_right_after_the_wheel`.
- [x] See them fail, implement, and run them with `tests/test_track_selection_qml.py tests/test_queue_dismiss.py tests/test_queue_panel.py tests/test_native_scrolling.py tests/test_scrollbar_priority.py tests/test_delegate_reuse.py tests/test_column_resize.py tests/test_quilt_browse_panels.py`.
- [x] **You try it** in Songs and in the queue.

## Phase 2: Adding at a row

Nothing to see. No QML changes.

**Files:** `app/queue/queue_manager.py`, `app/viewmodels/queue_view_model.py`, `app/repositories/playlist_repository.py`, `app/services/playlist_service.py`, `app/viewmodels/playlist_tracks_view_model.py`, `app/viewmodels/playlists_view_model.py`, `docs/VIEWMODELS.md`. Tests in `tests/test_queue_rules.py` and `tests/test_playlist_ordering.py`.

**Produces**

- `QueueManager.insert_at(entries, to) -> Optional[tuple[int, int]]`: the rows used, as `insert_tracks` returns them. It is `insert_tracks(entries, 1)` and then `move_rows` to `to`, so there is no new rule about parts.
- `QueueManager.parts_after_insert(count, to) -> tuple[int, int, int]`, the counterpart of `parts_after_move`.
- `queueVM.insertEntriesAt(entries, to) -> int`: how many were added. One pair of row signals. Entries are marked `via: "queued"`.
- `queueVM.partRowsAfterInsert(count, to) -> list`.
- `PlaylistRepository.insert_tracks(playlist_id, track_ids, at=None) -> list[int]`: the ids that were new, in one transaction. `None` is the end. `PlaylistService.insert_tracks` does the same and emits `playlist.track_added` for each. `add_tracks` uses it.
- `PlaylistTracksViewModel.insertEntriesAt(entries, to) -> int`, the same slot as the queue's. One pair of row signals, no reset.
- `playlistsVM.addTracksToPlaylist(playlistId, trackIds) -> int`: how many were new. It returned nothing before.
- An open playlist ignores `playlist.track_added` for a track it already shows. The first event after the transaction reads them all. So does the list of all playlists.
- A track that has left the library by then is skipped when it goes to a playlist.

- [x] Write the failing tests for the queue:
  - `test_a_block_lands_where_it_is_put`: random queues of every kind, shuffled or not, loaded or not. The block is at `to` in its own order, and the others keep theirs.
  - `test_the_parts_after_adding`: `parts_after_insert` equals `part_sizes` after the real thing, for every row of the same queues.
  - `test_on_the_line_it_joins_the_part_above`: with 2 up next and 3 of an album, `to` 3 gives 3 up next and `to` 4 gives 4 of the album.
  - `test_never_above_the_playing_track`: `to` 0 is 1 while a track is loaded.
  - `test_adding_at_a_row_is_one_insert`: one `rowsInserted`, no `rowsMoved`, no reset.
- [x] And for playlists:
  - `test_tracks_go_where_they_are_put`, also in a playlist with gaps in its positions, and after a reload.
  - `test_one_that_is_there_stays`: 8 tracks, adding `[ids[0], new]` at 3 returns 1, and `new` is at row 3.
  - `test_adding_in_the_middle_is_not_a_reset`.
  - Review focus 4 and 5: `test_many_at_once_are_one_transaction_and_one_reset` with 500 tracks and the playlist open, and `test_the_same_track_twice_is_added_once`.
- [x] See them fail, implement, and run `.venv/bin/python -m pytest -q -m "not gui" -n 6 --dist loadfile`.

## Phase 3: Pick up

**Files:** create `CarriedTracks.qml` and `TrackDrag.qml`. Change `TrackGestures.qml`, `gui/components/tracks/TrackTable.qml`, `gui/components/library/LibraryCard.qml`, `gui/components/tracks/SongTile.qml` and `gui/main.qml`. Tests in a new `test_track_carry.py`, with the `live` fixture of `tests/test_panels.py`.

**Produces**

- `TrackDrag.carried`: null, or `{ table, uids, trackIds, entries, covers }`. `trackIds` and `entries` are in the order of the list, and `entries` come from `TrackTable.entriesFor`. `covers` has up to three of `{ hash, title }`, the track under the hand first and then those nearest to it. A row without an object gives an empty one.
- `TrackDrag.point`: the pointer, in the window it started in. `pickUp(what, at)` begins, `cancel()` ends without dropping, and `letGo()` drops and returns whether a place took them. `TrackDrag.covers` is the `CarriedTracks` of that window, which has the drop.
- `TrackTable.carryFrom(row)`: what a drag from that row would carry, or null when none of it is in the library.
- `CarriedTracks`, a child of the window's `contentItem` with `z: 1000`. It has the `Drag` attached, with `Qt.CopyAction`. It needs nothing set, so that phase 6 can put one in every window.

| Look | Value |
| --- | --- |
| Size | 58 px, corners as on a row's cover |
| Tilt | 6° for the top cover, -4° and 1° for the two below, each 5 px further off |
| Place | The pointer is 14 px inside its top left corner |
| Number | From 2 tracks, in the accent colour, top right |
| Picked-up rows | 45% opacity |
| Over nothing that takes them | 60% opacity |
| Dropped | Shrinks into the place, `motion.durationFast` |
| Sent back | Glides to where it was picked up, `motion.duration` |

**How**

- Letting go and losing the pointer both make the `DragHandler` inactive. Only `UngrabExclusive` after that is a hand letting go. Another button ends a drag without it, and a handler that is hidden says nothing at all.
- After such an end the button can still be down, and Qt would begin again. Nothing starts until it is up.
- The covers are one layer, or they would be seen through each other while they are faint.

- [x] Write the failing tests:
  - `test_sideways_picks_up_one_track`, to the left and to the right. The selection stays.
  - `test_a_selected_track_brings_the_others`, in every direction, in the order of the list.
  - `test_ctrl_up_and_down_selects_from_a_selected_track_too`.
  - `test_a_drag_stays_what_it_started_as`: sideways and then down carries, down and then sideways selects.
  - `test_what_is_not_in_the_library_stays`: a source result alone starts nothing, and a mixed selection carries only library tracks.
  - `test_the_stack_shows_how_many`: no number for 1, `2` for 2, three covers and `40` for 40.
  - `test_it_is_drawn_over_everything`: title bar, sidebar and player.
  - `test_a_tile_is_picked_up_in_every_direction`, and a click and a double click on a tile are as before.
  - `test_escape_and_letting_go_change_nothing`: queue, playlist and selection are the same, and no row is dim.
  - Review focus 3: `test_the_list_goes_away_during_a_drag`, for a closed panel, another page and a deleted track.
- [x] See them fail, implement, and run them with the tests of phase 1, `tests/test_grid_selection_qml.py` and `tests/test_grid_reflow.py`.
- [x] Look at it: one track, two and twelve, light and dark, with artwork and without.
- [x] **You try it.** Is it easy to pick up when you mean to, and to select when you mean to?

## Phase 4: Drop in the queue or a playlist

**Files:** create `TrackDrop.qml`. Change `gui/components/tracks/TrackTable.qml`, `gui/views/playback/QueueView.qml`, `gui/views/library/PlaylistPage.qml`, `gui/App/Fmt.qml`. Tests in a new `test_track_drop.py`.

**Produces**

- `TrackDrop { takes }`, with `over`: tracks it takes are above it, and `dropped(var carried)`. It is on only while something is carried.
- `TrackTable.takesTracks`, off by default. On for the queue without its history, and for playlists. It is not `reorderable`, which an album has too.
- `TrackTable.dropRow`: where they would land, or -1. It is the first row whose middle is below the pointer, or the end, and never less than `_minDropRow`. It follows the pointer and `contentY`.
- `TrackTable.landsUnderGap`, a function like `gapsFor`. It gets `{ rows, to }` for a move or `{ count, to }` for new tracks, and says whether the line goes under the heading at that row. `QueueView` answers it from `partRows`, `partRowsAfterMove` and `partRowsAfterInsert`.
- `Fmt.tracksAdded(added, asked, name)`: the three messages under [Where tracks can be dropped](#where-tracks-can-be-dropped). `asked` counts a track once.
- `TrackTable.tracksSkipped(int added, int asked)`, a signal. `PlaylistPage` shows the message.

**How**

- `queueVM.insertEntriesAt` leaves out tracks that have gone from the library while they were carried. The playlist's does already.
- Same list means both are the queue, or both have the same playlist as `sourceId`, so a playlist open twice counts too. Then it is `moveRows`, with rows looked up from the uids at that moment and `to` less the moved rows above it. Otherwise it is `insertEntriesAt`.
- The line is 2 px in the accent colour, from margin to margin, over the rows. An empty list gets the outline of `TrackDrop` instead.
- The empty playlist says *This playlist is empty — drag tracks here, or right-click one to add it*.

- [x] Write the failing tests:
  - `test_songs_to_the_queue`: tracks 5, 6 and 7 dropped between rows 2 and 3 are rows 3, 4 and 5, and Songs is unchanged.
  - `test_the_line_is_where_they_land`: for every row, in a queue of 1 playing, 2 up next and 3 of an album. At 1 it is under *Up next*, and at 3 above *Next from*. After release, the first new row starts where the line was, give or take a heading that opens.
  - `test_without_up_next`: at 1 the line is above *Next from*, and an *Up next* heading appears.
  - `test_not_above_the_playing_track`, and `test_below_the_last_row_is_the_end`.
  - `test_an_empty_queue_and_an_empty_playlist`.
  - `test_within_the_queue_it_moves`: the same uids in the new order. Dropping them where they are changes nothing. A song of the album on the line stays with the album, and the line is under the heading.
  - `test_queue_to_playlist_and_playlist_to_queue`: the source keeps its rows, and the queue knows the playlist they came from.
  - `test_a_track_that_is_there_already`: both messages, word for word.
  - `test_history_and_albums_take_nothing`.
  - `test_it_scrolls_near_the_edges_and_with_the_wheel`, and the line follows under a still pointer.
  - Review focus 1: `test_the_queue_moves_on_while_carrying`: tracks from the queue land once, and one that has played meanwhile is left out of a move.
- [x] See them fail, implement, and run every GUI test.

## Phase 5: Pinned playlists and cards

**Files:** `gui/components/shell/NavRail.qml`, `gui/components/library/PlaylistDelegate.qml`, `gui/views/library/PlaylistsView.qml`, `gui/main.qml`. Tests in `test_track_drop.py`.

**Produces:** `NavRail.notify(string message)`, shown by the main window. A pin or a card calls `addTracksToPlaylist` and says `Fmt.tracksAdded`.

- [x] Write the failing tests:
  - `test_a_pinned_playlist_takes_tracks`, with the sidebar open and collapsed: they are at the end, and the message is *Added 3 tracks to Evening*.
  - `test_other_pins_do_not`: a track, an album and an artist.
  - `test_a_playlist_card_takes_tracks`, as a grid and as a list.
  - `test_a_drop_opens_nothing`: the page and the panels stay, and the pin can still be clicked and dragged.
- [x] See them fail, implement, and run them with `tests/test_sidebar_pins.py tests/test_sidebar.py tests/test_arranging.py tests/test_library_collection_behavior.py`.

## Phase 6: Between windows

**Files:** `CarriedTracks.qml`, `TrackGestures.qml`, and `WindowDrag` from the windows plan. Tests in `test_windows.py`, which that plan creates. The script `check-window-drag`, also from there.

**How it goes**

1. As the pointer leaves the window, `CarriedTracks` ends its own drag and gives it to the desktop, the way `WindowDrag` does for a panel. The picture is taken when the tracks are picked up.
2. The places need nothing new. A `DropArea` gets both kinds of drag, by the same key.
3. `WindowDrag`'s own `DropArea` lets tracks through to what is under it, and places for tracks ignore panels.
4. Tracks from another running Kroma are ignored, because `TrackDrag.carried` is null in this one.
5. Letting go outside every window does nothing. Unlike a panel, it opens no window.

- [x] Write the failing tests, with drag events sent to the windows:
  - `test_tracks_to_the_queue_in_another_window`, at the line, and to a pin from another window.
  - `test_tracks_let_go_outside_change_nothing`, and Escape there.
  - `test_coming_back_into_the_first_window` drops as usual.
  - `test_a_panel_is_no_track_and_a_track_no_panel`.
- [x] See them fail, implement, and add tracks to `check-window-drag`.
- [ ] **You try it** on your desktop, with the queue in a window of its own.

## Phase 7: Finish

- [x] Your changes to angle, distance, tilt and size, if any. There were none.
- [x] A decision record under the next free number: direction decides, the number stays a handle, and a sweep is written once.
- [x] Update `gui/README.md` (selecting, and the queue), `gui/components/README.md` (`TrackGestures`, `TrackDrop`, `takesTracks`, `landsUnderGap`) and the changelog of the next version, which does not exist yet.
- [x] Every test: `.venv/bin/python scripts/test-gui`, and `.venv/bin/python -m pytest -q -m "not gui" -n 6 --dist loadfile`. `python3 scripts/check-docs` reports nothing new.
- [x] Set this plan's status, and add what turned out differently.

## What differs from the plan

| Plan | Built | Why |
| --- | --- | --- |
| The desktop gets the tracks when the pointer leaves the window | Also at once, when there is another window | One in front of the first could not be dropped on. The same as for panels |
| Over nothing that takes them the covers fade, and the wheel scrolls | Only while Kroma has one window | With two, the desktop draws the covers and keeps the wheel |
| The sidebar and the Playlists page stay as they are during a drag | They scroll near their top and bottom, with `DropScroll.qml` | In a low window the pins are out of sight |
| `NavRail.notify(message)` | `NavRail.tracksDropped(playlistId, name, carried)` | The sidebar shows, and the window changes things |
| The same list means the same `sourceId` when tracks are put down | It is noted when they are picked up | The panel they came from may show something else by then |
| `landsUnderGap` gets `rows` or `count`, and `to` | And `row`, the one with the heading | When that row is carried itself, `to` does not say which heading is meant |
| Lists scroll near their edges | Not at the edge the drag began at, until it has left it | Picking up the top row scrolled the list away from it |
| | The queue does not take the playing track from itself. Of several, the others move | It cannot move |
| | Sidebar entries do not light up under carried tracks | It looked as if they would take them |
| | Rows that move are read again once, not once for each | 100 of 5,000 took 1.3 s, and now 22 ms. Reordering by the number gains from it too |
| The changelog | Not touched | There is none yet for the version after 1.4.0 |

**Known limit:** if a track is deleted from the library while it is carried to a pin or a card, the message counts it as already there.
