# Tracks dropped on the queue go to Up next

> **Status: built (2026-12-23).** Still to do by hand: a try on the desktop.

Read this if you are changing where tracks land when they are dropped on the queue.

**Prerequisites:** [Drag to select tracks, and to carry them](TRACK_DRAGGING_PLAN.md) · [Shuffle and repeat](SHUFFLE_AND_REPEAT_PLAN.md) · [VIEWMODELS](../VIEWMODELS.md)

## Why

Tracks dropped among the songs of an album become part of that album. Shuffle then mixes them in, repeat plays them every time round, *Clear Up next* leaves them, and playing another album throws them out. Someone who drags a song to the queue wants to hear it, as with *Play next* and *Add to queue*. Those put it in *Up next*, and a drop should too.

## What happens

| Tracks from elsewhere, held over | The line is | They go |
| --- | --- | --- |
| *Up next* | Between the two tracks | There |
| The album, or similar songs | At the end of *Up next*, which is tinted | To the end of *Up next*, as with *Add to queue* |
| The same, with the end of *Up next* scrolled out of view | Not drawn. A label at the top says "Add to Up next" | The same |
| Anything, with nothing in *Up next* | Under the playing track | There. The heading appears once they are dropped |
| A queue built by hand | Between the two tracks | There, as before. It has no *Up next* |

- **The line never lies.** It is where they land, or it is not drawn.
- **Tracks that are in the queue already can still be dragged anywhere in it**, by the number or by carrying them. Someone who moves one into the album means it. That is also how to put a new song between two songs of the album: drop it, then move it.
- The list does not scroll down under tracks that are held below *Up next*, because there is nothing for them there.

**Not goals:** what *Play next* and *Add to queue* do, dropping on playlists, moving tracks within the queue.

---

# Implementation phases

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to do this phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. **Never commit.** Leave the changes in the working tree.

**Goal:** Tracks from elsewhere always land in *Up next* when the queue has one, and the queue shows where before they are let go.

**Architecture:** `QueueManager` alone decides which row a drop ends up at, and `insert_at` keeps to it whoever calls. The queue view asks it through one slot. `TrackTable` stays general: it gets a function from the row under the pointer to the row tracks will go to, and draws the difference.

**Tech stack:** Python, PySide6, QML, pytest with offscreen windows.

## Global constraints

- Tests run offscreen. GUI files run side by side with `.venv/bin/python scripts/test-gui FILES`.
- The label says exactly "Add to Up next".
- Lists that do not set the new properties, such as playlists, behave as before.

## Review focus

1. The playing track ends while tracks are held over the album, so the end of *Up next* moves up a row.
2. Nothing is loaded in the player, so row 0 is a row like any other.
3. Similar songs have become what is playing. The queue then has no album part, and still has an *Up next*.
4. *Up next* is longer than the view, and its end is further down.
5. Tracks carried from the queue itself, over the album. Nothing may snap.

## Phase 1: Where they land

**Files:** `app/queue/queue_manager.py`, `app/viewmodels/queue_view_model.py`, `docs/VIEWMODELS.md`, `tests/test_queue_rules.py`.

**Produces**

- `QueueManager.insert_row_for(to: int) -> int`: the row that tracks put down at *to* go to. Never above a loaded track, and never below *Up next*, unless the queue was built by hand. `insert_at` and `parts_after_insert` both begin with it.
- `queueVM.insertRowFor(to) -> int`, the same for QML.

- [x] Tests:
  - `test_a_block_lands_where_it_is_put`: the row is the one `insert_row_for` gave. Without a hand-built queue it is at most `1 + up next`, and all of the block is in *Up next*. With one it is any row, as before. Covers review focus 2 and 3.
  - `test_below_up_next_they_join_the_end_of_it`: album 1 to 4 with 11 and 12 added. Dropped at 3, 4 and 6 gives `[1, 11, 12, 21, 2, 3, 4]` and parts `(3, 3, 0)`.
  - `test_a_dropped_song_is_kept`: dropped at the end of an album, it survives another album and goes with *Clear Up next*.
  - `test_a_queue_built_by_hand_takes_them_anywhere`.
  - The view model's tests of adding at a row, with the new rows.
- [x] See them fail, implement, see them pass.

## Phase 2: What the queue shows

**Files:** `gui/components/tracks/TrackTable.qml`, `gui/views/playback/QueueView.qml`, `tests/test_track_drop.py`.

**Consumes** `queueVM.insertRowFor(to)`.

**Produces**, on `TrackTable`

- `insertRowFor`: a function from a row to the row that tracks from elsewhere go to, or null.
- `insertHint`: what the label says.
- `dropRow` is where they land, as before. `_divertedDrop` is whether that is not where the pointer is.
- Items named `dropSection` (the tint) and `dropHint` (the label).

- [x] Tests:
  - `test_the_line_is_where_they_land`: over the album the line is at the end of *Up next*, and they land there.
  - `test_up_next_is_tinted_while_they_are_held_below_it`, from its heading to the line, and not while they are over *Up next*.
  - `test_a_label_when_up_next_is_out_of_view`: the line is hidden and the label shows. Scrolled back, the other way round.
  - `test_without_up_next`, also from over the album.
  - `test_a_queue_built_by_hand_takes_them_anywhere`.
  - `test_it_does_not_scroll_away_from_up_next`, and with a long *Up next* it does scroll (review focus 4).
  - `test_the_queue_moves_on_while_held_below_up_next` (review focus 1).
  - `test_within_the_queue_nothing_snaps` (review focus 5), besides `test_within_the_queue_it_moves`, which passes unchanged.
- [x] See them fail, implement, see them pass.
- [x] Look at a picture of it in each state.

## Phase 3: Finish

- [x] Update `gui/README.md`, `gui/components/README.md`, and the row about the queue in the [dragging plan](TRACK_DRAGGING_PLAN.md).
- [x] The GUI tests that involve lists, the queue, dragging and windows, and every test that is not a GUI test. `.venv/bin/python scripts/check-docs` reports nothing new.
- [x] Set this plan's status.
- [ ] **You try it** on your desktop.
