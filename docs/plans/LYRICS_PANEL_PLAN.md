# The lyrics panel, rebuilt

> **Status: built (2026-12-23), all six phases.**

Read this if you are changing how lyrics are shown, edited, timed or exported.

**Prerequisites:** [Find lyrics for a track](../architecture/04-workflows/find-lyrics-for-a-track.md) · [Panels that remember](PANELS_PLAN.md) · [VIEWMODELS](../VIEWMODELS.md)

## Why

| Today | What goes wrong |
| --- | --- |
| Synced lines are drawn at 13 px, the current one too. They are meant to be 19 and 27 | An animation on `font.pixelSize` keeps the theme's size from ever arriving. Lyrics cannot be read from a distance |
| A row under the title says LYRICS and holds four icons | It repeats the title, and the icons have to be learned |
| The list goes back to the current line whenever the line changes | Nobody can read ahead |
| Words are edited in the timings editor, or in a list with a timecode, a grip and two buttons per line | Fixing a typo means working around timings. Pasting and selecting across lines is clumsy |
| Retime begins at the top and stores its result the moment it ends | Fixing the last verse means tapping through the whole song, and a bad pass replaces good timings |
| Cancel drops a draft without asking, and Search replaces lyrics someone wrote | Work is lost in one click |

## What it should do

### Reading

- **Synced lyrics are centered**, every line the same size, the current one bright. A line never changes size, so the text never reflows as the song moves on.
- **Lyrics without timings are left-aligned**, smaller, and scroll freely.
- **Size follows the panel.** `height` is what the lyrics have, below the heading.

| | Synced | Not synced |
| --- | --- | --- |
| Side padding | 6 px up to 240 px wide, then a tenth of the extra width, up to 64 px | The same |
| Widest column | 820 px, centered | 620 px, centered |
| Text | 5.6% of the column, from 16 to 42 px, and at most a tenth of `height` | 3.6% of the column, from 15 to 22 px |

- **It follows the song until someone scrolls**, by wheel, touchpad or scroll bar. Then it stays put and a translucent **Sync** button appears at the bottom, centered. Following starts again with Sync, a click on a line (which also plays from there), or another song. Seeking does not start it again.
- **Resizing is not scrolling.** While following, the current line stays in the middle. Scrolled away, the line that was in the middle stays there.

### The ⋮ menu

It is in the panel's heading, in the corner, and always visible when there are lyrics. *Open in new window* and *Close* appear to its left on hover.

| Synced | Not synced |
| --- | --- |
| Edit words | Edit words |
| Edit timings | Add timings |
| Search again | Search again |
| Export ▸ *Synced (.lrc)*, *Plain text (.txt)* | Export as .txt |

With no lyrics there is no menu, and the page offers *Search* and *Write* as now. *Search again* asks before it replaces lyrics that were edited by hand.

### Edit words

One page of text. Typing, selecting, pasting and undo work as in a notes app. The heading reads *Edit words*, with **Cancel** and **Save** in place of the menu.

**The font stays Barlow.** A monospaced font makes the same lines about 42% wider, so a thin panel wraps much more, and a wrapped line looks like two. Nothing here lines up in columns. While any line wraps, a small mark in the margin shows where each real line begins. Timecodes are what has to line up, and Barlow's tabular figures already do that.

Timings follow the words when a synced sheet is saved:

| A line that is | Gets |
| --- | --- |
| Unchanged, or recognisably the same | The time it had |
| Rewritten past recognition, in the same place | The time that was there, as an estimate. *Edit timings* marks it |
| New | An estimate between its neighbors, marked too |
| Blank | The time it had, if it is an instrumental break that was there before. Otherwise none, and it stays in the file and on this page |
| Pasted with a timecode, such as `[00:12.50]Words` | That time, without the timecode in the words |

After a save with estimates, a message says how many lines were estimated and offers *Check*, which opens *Edit timings*.

Two saves ask first: one where no line matches the old sheet, which removes the timings, and an empty page, which deletes the lyrics.

### Edit timings

The timeline stays: a line is as tall as it is long, and dragging its top edge changes when it starts. What changes:

- Words are only shown. Each line has its time beside it, and a click on the time lets you type one.
- A bar at the bottom has **Play**, **Tap along**, **Move later lines too**, follow and zoom. *Move later lines too* is what Ctrl+drag does, where it can be found. Ctrl+drag stays.
- Undo and redo, with one step for each drag, typed time or tapping pass.
- It works at 220 px. There is no second editor to fall back to.
- Estimated lines say so until timings are saved. Kroma does not write these marks to disk, so they also go when it closes.

**Tap along** begins at the selected line, or the first. Space plays when the song is paused. While it plays, Space marks where the next line starts, Backspace takes the last one back, Enter stops and Escape drops the pass. It starts 3 seconds before the line, so it can be heard coming. The result goes into the draft and is stored by Save like any other change.

**This changes a rule on purpose.** Today the first press starts the song *and* marks line one at 0:00, so line one is lit through any intro. Now the first press only starts the song, and line one is marked when it is sung.

Lyrics without timings have only the tapping screen, and Save waits until every line has a time.

**Cancel** asks before it drops changes, on both pages. Ctrl+S saves and Escape cancels.

## Approaches considered

| Menu placement | Trade-off |
| --- | --- |
| **In the heading (chosen)** | Lyrics start right under the title. Headings need a shared spot for a page's own buttons |
| In a row under the title, like Songs | Costs a nearly empty row, most of all in short panels |
| Floating over the lyrics | Least work, but it covers words in thin panels |

**Not goals:** word-by-word highlighting, translations, other providers, a choice of size or alignment in Settings, a new column in the database.

---

# Implementation phases

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to do this phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. **Never commit.** Leave the changes in the working tree, and stop after each phase so Kroma can look and commit.

**Goal:** Lyrics that can be read at any panel size and are left where someone scrolls them, with words and timings edited in a place of their own.

**Architecture:** `LyricsPane.qml` becomes a small switch between three screens, each in its own file. How large the text is, is worked out in a plain JavaScript file that is tested without a window. What an edit does to timings is pure Python in `app/lyrics/`. The timings draft and tapping move out of QML and `LyricsViewModel` into a view model of their own.

**Tech stack:** Python 3, PySide6, QML, Quilt at its pinned release, pytest with offscreen windows.

## Global constraints

- Work in the worktree `.claude/worktrees/lyrics-panel`, on the branch `lyrics-panel`, which is from `unstable`.
- Tests run offscreen. Ask before using `KROMA_TEST_ONSCREEN=1`.
- Every page works at 220 px wide, in light and in dark mode.
- Do not change Quilt, add fonts, or change the database.
- Colors and sizes come from the theme, apart from the sizes in the table above.
- Labels are exactly: *Edit words*, *Edit timings*, *Add timings*, *Search again*, *Export*, *Synced (.lrc)*, *Plain text (.txt)*, *Export as .txt*, *Sync*, *Tap along*, *Move later lines too*, *Cancel*, *Save*.
- `format_lrc` stays the only writer of a document, and `LyricsService` the only writer of the table.

## Review focus

The cases most likely to hurt someone. Each has a test in the phase named.

1. **A touchpad scroll.** Qt's `movementStarted` does not fire for one, though it does for a wheel. Following has to stop all the same. (Phase 1)
2. **A panel resized while its lyrics are scrolled away.** They stay on the same line, and are not taken back to the song. (Phase 1)
3. **Another song's words pasted over a synced sheet.** Kroma asks. It neither keeps old times on new words nor drops them silently. (Phase 3)
4. **Ctrl+Z in Edit timings.** It undoes a timing. `WindowKeys.qml` uses the same keys to undo rearranging panels. (Phase 4)
5. **Space held down while tapping.** One line is marked, not all that are left. (Phase 5)

## Files

New files are in the folder named, and are marked.

| File | Role | Phase |
| --- | --- | --- |
| `LyricsLayout.js` (new, `gui/components/playback/`) | Padding, column and text size for a panel | 1 |
| `LyricsReader.qml` (new, same) | Synced and plain lyrics, following, Sync | 1 |
| `LyricSyncStyle.qml` (new, `gui/Nocturne/look/`) | The translucent button | 1 |
| `gui/components/playback/LyricsPane.qml` | Shrinks to which screen shows, whose draft it is, the empty page, dialogs and toasts | 1 to 5 |
| `gui/components/docking/PanelChrome.qml`, `gui/components/docking/DockShell.qml`, `gui/components/shell/RouteScope.qml`, `gui/components/shell/PageCatalog.qml` | The spot for a page's buttons | 2 |
| `LyricsHeading.qml`, `LyricsMenu.qml` (new, `gui/components/playback/`) | The menu, or Cancel and Save | 2 |
| `app/lyrics/parse.py`, `app/services/lyrics_service.py` | The whole sheet, plain words, where lyrics came from | 2 |
| `app/lyrics/editing.py` | Which line keeps which time | 3 |
| `LyricsWordsEditor.qml` (new, `gui/components/playback/`) | The page of text | 3 |
| `timing_draft.py` (new, `app/lyrics/`) | The timings draft and its undo, without Qt | 4 |
| `lyrics_timing_view_model.py` (new, `app/viewmodels/`) | The draft and tapping for QML, as `lyricTimingVM` | 4, 5 |
| `gui/components/playback/LyricsTimeline.qml` | Read-only words, selection, thin panels | 4 |
| `LyricsTimingEditor.qml`, `LyricsTapAlong.qml` (new, `gui/components/playback/`) | The timeline with its bar, and the tapping screen | 4, 5 |

The app works after every phase. Until phase 3, *Edit words* opens today's rows, and until phase 4 *Edit timings* opens today's timeline.

## How to check a phase

Run these side by side. They share nothing.

```sh
.venv/bin/python -m pytest -q -p no:cacheprovider -m "not gui" -n 4
.venv/bin/python scripts/test-gui -j 4 $(ls tests/test_lyrics_*qml.py) tests/test_lyrics_export.py tests/test_quilt_music_panels.py tests/test_panel_controls.py
.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_narrow_pages.py -k lyrics
```

## Phase 1: Reading at every size

**Files:** `LyricsLayout.js`, `LyricsReader.qml`, `LyricSyncStyle.qml` (new), `gui/components/playback/LyricsPane.qml`, `gui/Nocturne/NocturneLook.qml`. Tests: `test_lyrics_layout.py`, `test_lyrics_reader_qml.py` (new), `tests/test_player_bar.py`.

**Produces**

- `measure(width, height, synced)`, giving `{padding, column, size, gap}`. `size` is a whole number of pixels, and `gap` between synced lines is 0.62 of it.
- `LyricsReader`: `property bool following`, `function sync()`. Its scroller is named `lyricsScroller`, each line `lyricsLine` with `isCurrent`, and the button `lyricsSync`.

**Decisions**

- A `Flickable` with a `Column` and `Repeater`, not a `ListView`. A `ListView` guesses the height of lines it has not built, so the middle would be a guess too.
- Space above and below the lines lets the first and last reach the middle. Before the first line is sung, it waits in the middle unlit.
- Any `contentY` the reader did not write is a person scrolling. That is the rule `LyricsTimeline.qml` already uses, and it holds for touchpads. A resize by itself does not change `contentY`.
- Text size is set on the label, never animated. Only its color is.

- [x] Tests of `measure`: `(220, 600)` gives padding 6 and size 16. `(420, 600)` gives 24 and 21. `(620, 700)` gives 44 and 30. `(1600, 800)` gives padding 390, column 820 and size 42. `(900, 200)` gives size 20. Not synced, 220 wide gives 15 and 900 wide gives column 620 and size 22. From 220 to 2000 wide, neither the column nor the size ever shrinks as the panel grows.
- [x] Tests of the reader:
  - `test_a_line_is_as_large_as_the_layout_says`, read from `font.pixelSize`. This fails today with 13.
  - `test_no_line_changes_size_as_the_song_moves_on`.
  - `test_synced_is_centered_and_plain_is_left_aligned`.
  - `test_the_current_line_is_in_the_middle`, for the first, a middle and the last line.
  - `test_scrolling_stops_following`, by wheel, touchpad and scroll bar. After three more lines `contentY` has not moved, and Sync shows.
  - `test_what_starts_following_again`: Sync, a click on a line, another song. A seek does not, and neither does the same song on repeat.
  - `test_resizing_is_not_scrolling`: following, the line stays in the middle. Scrolled away, so does the one that was there, and `following` stays false.
- [x] See them fail, implement, see them pass. `test_player_bar.py` looks for the lines through `timestamps` and `contentItem`. Point it at `lyricsLine`.
- [x] Drag a split across a 100-line song with `LiveResize` active and time the frames. If one takes over 8 ms, change the text size only when the drag ends.

**What building it showed**

- A wheel turned while the lyrics are on their way to a line was overruled before it moved anything. So `movementStarted` counts too, but only then.
- Lines that were sung are as bright as those to come once someone has scrolled, because they are being read again.
- Laying out 100 lines at each step of a drag takes 1.6 ms, and 6 ms at worst. Nothing has to wait for the drag to end.
- The old list stays in `LyricsPane.qml` until phase 5, and only shows a retime.

## Phase 2: The ⋮ menu and export

**Files:** the four heading files, `LyricsHeading.qml`, `LyricsMenu.qml` (new), `gui/components/playback/LyricsPane.qml`, `app/lyrics/parse.py`, `app/services/lyrics_service.py`, `app/viewmodels/lyrics_view_model.py`. Tests: `tests/test_lyrics_parse.py`, `tests/test_lyrics_export.py`, `tests/test_panel_controls.py`, `test_lyrics_menu_qml.py` (new).

**Produces**

- `PanelChrome.pageSlot`, an item at the right end of the heading. What is put in it may have a `title`, shown in place of the page's, and `busy`, which hides *Open in new window* and *Close*. Both stay in the right-click menu.
- `DockShell.headingOf(page)` and `RouteScope.heading(key)`, which are to `pageSlot` what `hostOf` and `host` are to a panel's body.
- `parse_document(text) -> tuple[list[Optional[float]], list[str]]`: every line after the header, also those without a time. `plain_words(text) -> str`: the same without times.
- `LyricsService.source(track_id) -> Optional[str]`, and `lyricVM.edited_by_hand`.
- `lyricVM.suggestedExportFile(synced)` and `lyricVM.exportLyricsFor(trackId, destination, synced)`.
- `LyricsPane`: `open(mode)` with `"words"` or `"timings"`, `save()`, `cancel()`, `editing`.

**Decisions**

- The menu is made when it is opened, as the panel menu is, and has no icons. Below 300 px, Cancel and Save are the icons `x` and `check` with tips.
- An `.lrc` goes out as stored. The `.txt` of synced lyrics has no timecodes and no `[ar:]` block, and keeps its blank lines.

- [x] Tests:
  - `test_the_menu_for_synced_and_plain_lyrics`: the exact entries, in order. No menu without lyrics.
  - `test_export_offers_both_only_when_synced`, and what each file then holds.
  - `test_the_heading_becomes_the_editors`: *Edit words* with Cancel and Save, then *Lyrics* and the menu again.
  - `test_nothing_is_under_the_title_but_lyrics`: no LYRICS label, and the reader starts where the heading ends.
  - `test_searching_again_asks_only_about_lyrics_edited_by_hand`.
  - `test_cancel_asks_only_after_a_change`.
  - The heading fits at 220 px, reading and editing, and can still be dragged by the rest of it.
- [x] See them fail, implement, see them pass. Remove the old header row.

**What building it showed**

- A search can take a while. If someone writes lyrics during one, theirs are kept and Kroma says so.
- A spinner next to the ⋮ shows that *Search again* is running, because nothing else on the page changes.
- "Add timings" and "Edit timings" shrink a little at 220 px. A page's own name is still cut off instead, because it can be any length.
- The `.txt` of plain lyrics leaves out an `[ar:]` header too, if they have one.
- Until phase 3, *Edit words* opens the old rows. Until phase 4, *Edit timings* keeps a small row with *Retime*, zoom and follow. Retiming still ends with Escape, without asking, until phase 5.

## Phase 3: Edit words

**Files:** `app/lyrics/editing.py`, `app/viewmodels/lyrics_view_model.py`, `LyricsWordsEditor.qml` (new), `gui/components/playback/LyricsPane.qml`. Tests: `tests/test_lyrics_editing.py`, `tests/test_lyrics_edit.py`, `test_lyrics_words_qml.py` (new), `tests/test_quilt_music_panels.py`. The row editor goes, and the file with its tests.

**Produces**

- `carry_times(old_lines, old_times, text) -> Carried`, with `times`, `lines`, `estimated` (indexes) and `matched` (how many kept a time).
- `LyricsService.save` takes `estimated`, indexes into what `parse_document` gives, and `LyricsService.estimated(track_id)` gives them back. They are only in memory. Any later save or delete for that track replaces them, a search included.
- `lyricVM.beginEdit(trackId)`, giving every line without its time, and `lyricVM.endEdit()`.
- `lyricVM.checkWords(trackId, text)`, giving `{estimated, losesTimings, deletes}`, and `lyricVM.saveWordsFor(trackId, text)`.

**How lines are matched**

1. Take pasted timecodes off first. Those lines are settled.
2. Compare lines without case, punctuation or extra spaces, using `difflib.SequenceMatcher` over the whole sheet. Equal lines keep their times, so a repeated chorus stays in order.
3. Within a replaced stretch, pair lines in order for the greatest total likeness. A pair needs a likeness of at least 0.6.
4. As many other lines in the place of some take their times, and are listed as estimated. Give the rest `times_for_insert` between their settled neighbors, and list them as estimated.
5. A timed blank line belongs to the line above it, and keeps its time while that line is there.

A trial of steps 2 to 4 did what is wanted for typos, added, split, joined and removed lines, and a rewritten verse. It took 2.7 seconds for 400 rewritten lines, so long stretches skip step 3 and are estimated. That is measured in letters, because lines can be long too.

**Decisions**

- A plain `TextArea` in a `Flickable`. Quilt's own is a form field: it stops growing at 8 lines, and Escape puts the old text back.
- The page uses `measure(width, height, false)`, so it is as wide as plain lyrics.
- The draft belongs to the track it was opened on. The notice about a track that is not playing stays.

- [x] Tests of `carry_times`: each row of the table under *Edit words*, each edit named above, a chorus sung three times with the second one removed, and a break that keeps its time. 400 rewritten lines take under 0.3 seconds, marked `speed`.
- [x] Tests of saving: a sheet without timings stays without. Estimated lines are reported, and forgotten when something else is saved. A pasted `.lrc` makes one synced. The `[ar:]` block survives. `test_words_that_match_nothing_ask_first`, and `test_an_empty_page_asks_first`.
- [x] Tests of the page: it opens with the sheet, blank lines included. Undo takes back a paste. A draft outlives moving, closing and the next song, and saves to its own track. Marks show only while a line wraps, one for each real line.
- [x] See them fail, implement, see them pass. Remove the rows, and `split_pasted` and its slot.

**What building it showed**

- With a likeness of 0.5, 19 to 28% of the lines of two unrelated sheets matched by accident, so Kroma would never have asked. With 0.6 it is 3 to 8%. A sheet counts as another song's words when under a quarter of its lines match.
- A short line changes a lot with one word added. So as many other lines in the place of some take their times, marked as estimates.
- `[Intro: Someone]` and `[Chorus: Someone]` are lines to read. They were taken for a header like `[ar:]`, and a pasted sheet lost its first line.
- The header of a pasted `.lrc` replaces the stored one.
- Saving while the song was paused left the wrong line lit, because it was only looked up as the song moved. It is looked up after every load now.
- Page Up and Page Down work, which a plain `TextArea` leaves out.
- Qt cuts the text of a `TextArea` off where its padding begins. With room below the text as padding, the last lines were missing in a short panel.

## Phase 4: Edit timings

**Files:** `timing_draft.py`, `lyrics_timing_view_model.py`, `LyricsTimingEditor.qml` (new), `gui/components/playback/LyricsTimeline.qml`, `gui/components/playback/LyricsPane.qml`, `gui/components/shell/RouteScope.qml`, `app/bootstrap.py`, `app/main.py`. Tests: `test_lyrics_timing_draft.py`, `test_lyrics_timing.py` (new), `tests/test_lyrics_timeline_qml.py`, `tests/test_native_scrolling.py`.

**Produces**

- `TimingDraft(times, lines, estimated)`, without Qt: `move(index, seconds)`, `shift(index, seconds)`, `retype(index, seconds) -> int`, `undo`, `redo`, `changed`, `complete`. `begin` and `end(keep)` go around a drag and make it one step.
- `lyricTimingVM`: `is_open`, `track_id`, `playing`, `times`, `lines`, `estimated`, `changed`, `complete`, `can_undo`, `can_redo`, the slots `open`, `beginDrag`, `endDrag(keep)`, `save` and `close`, the draft's own as slots, and the signals `draft_changed` and `failed(message)`. `retype` takes the text of the field.
- `LyricsPane.dirty`, true only after a change. `RouteScope.dirty` reads it in place of `editing`.

**Decisions**

- The limits a drag has, 0.05 seconds from its neighbors, move from the timeline into `TimingDraft`. Undo needs to know them, and they can then be tested without a window.
- The timeline's `Repeater` counts lines and looks its values up. Given the list itself, it would rebuild every line on each step of a drag and lose the pointer.
- The editor claims Ctrl+Z, Ctrl+Shift+Z and Ctrl+S with `Keys.onShortcutOverride`, or the window's own shortcuts get them first.
- Blank lines without a time are kept and not drawn. A timed one is drawn as ♪. In a sheet that has timings, a line with words and no time gets an estimate when the editor opens.
- Times are 66 px wide beside the words. Below 320 px the bar shows icons.

- [x] Tests of the draft: the rules `test_lyrics_timeline_qml.py` has for drags and Ctrl+drags, now without a window. One undo step for each drag. A drag that is cancelled leaves none. Undo back to the start is not a change. Saving keeps blank lines and the header.
- [x] Tests of the screen: the words cannot be edited. A typed time moves its line. An unreadable one is refused, and says so. *Move later lines too* and Ctrl do the same. `test_ctrl_z_undoes_a_timing_and_not_the_panels`. Estimated lines are marked, and not after saving. All of it can be reached at 220 px.
- [x] See them fail, implement, see them pass. Remove `saveLyricsFor`, `insertionTimes`, `sortedIndex` and `parseTimes` from `lyricVM` once nothing calls them.

**What building it showed**

- A line stops being marked as an estimate once it was dragged, typed or tapped. Undo brings the mark back.
- The first line can start at 0:00. The old timeline stopped it 0.05 seconds later.
- A line is held where it was taken hold of, and no longer jumps to the pointer.
- The time beside the playhead is gone. It covered the times of the lines, and the player shows it.
- The timeline stops following the song while a line is held or a time is typed. After a typed time, the line is brought into view.
- A panel gives the keyboard to its page as a whole, so after another page was shown in it Ctrl+Z was the window's again. `RouteScope.keeperOf` names the page that wants its keys back.

## Phase 5: Tap along

**Files:** `lyrics_timing_view_model.py`, `timing_draft.py`, `LyricsTapAlong.qml` (new), `gui/components/shell/RouteScope.qml`, `gui/components/docking/BrowsePage.qml`, `app/viewmodels/lyrics_view_model.py`. Tests: `test_lyrics_timing.py`, `tests/test_quilt_music_panels.py`. The retime tests in `tests/test_lyrics_edit.py` move there.

**Produces**

- `lyricTimingVM.tapping`, `tap_index` (the line last marked, -1 for none), and the slots `beginTap(index)`, `tap`, `untap`, `endTap` (keeps the pass) and `dropTap`.
- `RouteScope.retiming` becomes `tapping`, and BrowsePage reads that. The retime members leave `lyricVM`, whose `current_line_index` is then only about playback.

**Rules**

- A pass begins paused, 3 seconds before its first line, or at 0:00.
- The line lit while tapping is the line lit at that moment when the song is played.
- `untap` seeks to where the line that is now last began, and to where the pass began if there is none.
- Lines that were not reached keep their times. One that is now earlier than the last line tapped is estimated after it.
- Marking the last line ends the pass. So does the song changing, and what was tapped stays in the draft.
- There is also a large button that does what Space does, for a mouse or a touch screen.

- [x] Tests: each rule. `test_space_plays_first_and_then_marks`. `test_a_held_space_marks_one_line`. A pass from the middle leaves the lines above alone. Stored lyrics do not change before Save. One undo takes back a whole pass. Without timings: Save is off until every line has one, and a pass can go on from where the last stopped.
- [x] See them fail, implement, see them pass.

**What building it showed**

- The lines to tap are shown by `LyricsReader`, as they will look when the song is played, with the next one in the accent color.
- After seeking back during a pass, the next tap is for the line that comes next there.
- Lyrics where some lines have no time yet have no timeline. They show the page to tap along on, and a pass goes on from the first line without a time. It begins at the line before that one, to hear it coming.

## Phase 6: Finish

- [x] Update the [workflow document](../architecture/04-workflows/find-lyrics-for-a-track.md), `docs/VIEWMODELS.md`, `docs/architecture/03-components/viewmodels.md` and `gui/components/README.md`. In `VIEWMODELS.md`, change only the part about lyrics, because the queue's part is being changed on `unstable`.
- [x] `tests/test_narrow_pages.py` opens reading, words, timings and tapping at 220 and 320 px.
- [x] Look at pictures of each screen at 220, 420, 620 and 1200 px, and in a short panel, in light and dark mode.
- [x] An independent review of the whole branch. What it found is below.
- [x] Every test that is not a GUI test, and `scripts/test-gui` for all that are. `scripts/check-docs` reports nothing new.
- [x] Set this plan's status, and note what changed while building.
- [x] **You try it** on your desktop, with a real song you know the words to.

**What the review found, now fixed**

- A line with several times, `[00:10.00][00:50.00]Words`, showed the second one as words, and *Edit words* lost the times after it. Every line is now read once for each time it has, in the order of the song. A sheet with lines out of order reads right as well.
- With *Reduce motion* on, *Sync* did nothing until the next line.
- While tapping, a song on repeat that started over lost the whole pass with the next tap. It now ends the pass and keeps it. A slip on the seek bar loses nothing either.
- A tap in the 3 seconds before a pass's first line could come before the line above it. That line now makes room and is marked as an estimate.
- Ctrl+S in the time field dropped what was typed.
- Lines that start together, such as words and their translation, hid each other in the timeline. They share a block, are dragged together, and light up together. A typed time is for one of them.
- A search that ended during an edit replaced the lyrics the edit was made from. It now leaves them and says so.
- Estimated lines lost their mark after a second save of the words.
- A first line like `[Coro: Ana]` was taken for a header and hidden. Only the header tags that exist are one now.
- After a visit to another page, Ctrl+Z over unsaved words undid the arrangement of the panels.
- Smaller ones: Ctrl+S too early stopped a pass, Escape during a drag asked about discarding, words with `[12:30 sharp]` in them came up blank, and rewriting very long lines held up the window.

**Left as it was**

- `[offset:]` is kept in the file and not applied while the song plays.
- Times inside a line, `<00:12.00>`, are shown as words.
