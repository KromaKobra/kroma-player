# Edit where you are

> **Status: built (2026-12-23).** [What turned out differently](#what-turned-out-differently) is at the end. The [workspace guide](../quilt/shell/README.md#edit-where-you-are) and [decision 0024](../architecture/decisions/0024-editing-happens-over-the-page.md) say how it is now.

Read this if you are changing where a track, artist, album or playlist is edited, or what happens to unsaved edits.

**Prerequisites:** [Workspace guide](../quilt/shell/README.md) · [Edit a track's metadata](../architecture/04-workflows/edit-track-metadata.md) · [0019](../architecture/decisions/0019-panels-are-places.md) · [0020](../architecture/decisions/0020-back-is-for-the-whole-window.md)

## Why

Editing is something you do to what is in front of you. Today it is a place you are sent to. The three editors are pages, so they follow the rules for pages:

| Today | What goes wrong |
| --- | --- |
| An editor counts as a library page | Edit a track from Queue or Details, and the editor replaces whatever the library panel had |
| The track editor belongs to Songs | The sidebar says Songs, wherever the track was |
| An editor takes the place of a page | Edit from a list, and the list is gone. Fixing ten tracks means going back and forth ten times |
| An artist or album page and its editor share one model | Some pages refuse to open while an editor is open: *Close the editor to open this page* |

Lyrics never had these problems, because they are edited where they are read.

## Goals

- Edit opens over the page you clicked in, in the same panel and the same window.
- The page stays. Closing the editor shows it as it was, with its scroll position and selection.
- In a wide panel the list stays in sight, and you can go through it track by track.
- Tracks, artists, albums and playlists are edited the same way.
- Unsaved edits can be saved from the question that asks about them.

**Not goals:** editing several tracks at once, new fields, a playlist's description or cover, dragging the editor's edge to resize it, saving without being asked, changing how lyrics are edited.

**It has failed if** Edit ever changes a panel you did not click in, edits are lost or land on the wrong track, clicking around in a list keeps asking questions, or closing the editor leaves you somewhere other than where you were.

## What it looks like

In a wide panel, the page gets narrower and the editor stands beside it:

```
┌ Songs ──────────────────────────────────────────────────┐
│ 1  ▣ First song     Artist    │ Edit track        ‹ › × │
│ 2  ▣ Second song    Artist  ◀ │ Unsaved changes         │
│ 3  ▣ Third song     Artist    │─────────────────────────│
│ 4  ▣ Fourth song    Artist    │ Title    [Second song ] │
│ 5  ▣ Fifth song     Artist    │ Artists  (Name ×) (+)   │
│ 6  ▣ Sixth song     Artist    │ Albums   (Name ×) (+)   │
│                               │─────────────────────────│
│                               │         Revert   [Save] │
└───────────────────────────────┴─────────────────────────┘
```

In a narrow one it covers the page. The panel keeps its name, so it is clear what is underneath:

```
┌ Queue ────────────────┐
│ Edit track      ‹ › × │
│ Second song           │
│───────────────────────│
│ Title                 │
│ [Second song        ] │
│ Artists               │
│ (Name ×) (+)          │
│───────────────────────│
│       Revert   [Save] │
└───────────────────────┘
```

| The panel is | The editor is | Left for the page |
| --- | --- | --- |
| 880 px or wider | 460 px, labels beside the fields | 420 px or more |
| 660 to 879 px | 360 px, labels above the fields | 300 px or more |
| Narrower | Over the whole page | Nothing until it closes |

- 460 px is the least at which labels fit beside the fields. 300 px is the least at which a track list keeps its row numbers. The Songs panel in the Library Management workspace is about 700 px wide, so its list stays in sight.
- Revert and Save stay at the bottom and do not scroll away. Revert shows only when there is something to revert.
- The editor slides in from the right. The page takes its new width at once, so a list is laid out only once. **Reduce motion** skips the slide.

## Where it opens

| Edit is chosen | The editor opens over |
| --- | --- |
| On a track in any list: Songs, an album, an artist, a playlist, Search, a source, Queue, history | That list |
| In Details | Details |
| On an artist, album or playlist in a grid or list | That grid or list |
| On an artist's, album's or playlist's own page | That page |

- A panel in a window of its own works the same, in that window.
- **There is one editor at a time.** Choosing Edit somewhere else moves it there. For the record that is already in it, unsaved edits move along and nothing is asked.
- Double-clicking a track in Songs still opens the editor.
- The sidebar goes on lighting the page. Editing a queued track lights Queue.
- An artist or album chip in the track editor is a link from the page underneath. It opens where that page's own links open.

## Going through a list

**A plain click on another row moves the editor to it.** The keyboard stays in the list. Ctrl and Shift clicks, sweeping over rows, right clicks and picking tracks up do not move it.

**‹ and ›, or Alt+Up and Alt+Down, go to the row before or after.** They select it and scroll to it. The keyboard stays in the field it was in, so you can correct the same field on one track after another.

- An editor over Details follows the list that Details follows. That list can be in another panel.
- An editor follows only rows of its own kind. An album editor over an album's page ignores clicks on its tracks.
- ‹ and › keep to the order the list had when you got to a row. If saving a title sorts the track somewhere else, › still goes to the row that was next.
- They are hidden where there is no list, and grayed out at its ends.
- While a refresh or an album repair is running, the editor stays on that record, whether you click or use ‹ ›.

**With unsaved edits**, moving on asks first. A click waits out a possible double-click before it asks, so double-clicking to play is not interrupted. Choosing **Keep editing** selects the row of the track you are editing again.

## Closing it

×, Escape and Back close it. So does choosing the page underneath in the sidebar, which is how you ask for it back when it is covered.

- **Opening the editor is a step of Back**, and Forward opens it again. Moving from row to row is not a step, so one Back closes it however far you went.
- **Escape** first undoes what was typed in the field it is in, as it does everywhere, then closes the editor. In the list beside it, it deselects as before.
- **Saving keeps it open.** The fields show what was really stored, such as `2021` for a date, and the next track is one click away.
- If the record is deleted, the editor closes and a message says so. The page stays, unless it was about that record too.

## Unsaved edits

One question replaces the three there are now:

> **Save changes to “Second song”?**
> Your changes have not been saved.
>
> Keep editing · Discard · **Save**

Enter saves, and Escape keeps editing. If saving is refused, for a date that is not one, say, the editor stays with the message it shows today. If saving would replace the track's artwork, the question about that comes next, and **Cancel** there keeps you in the editor.

| What happens | Unsaved edits |
| --- | --- |
| The editor is closed, moved to another record, or its panel is closed | Kroma asks |
| Something else opens in its panel | Kroma asks |
| Typing in the search box puts Search in its place | No question. Back returns to the editor with the edits in it |
| A workspace, a layout or undo takes its panel or its page away | No question. The edits are there the next time that record is edited, and editing another one of its kind asks |
| Its panel is moved, or gets a window | The editor goes along |
| Kroma is closed | Kroma asks, as now |

- Typing a search while the editor covers Search puts it away the same way, since the results would be hidden. Where it stands beside the results it stays.
- An offer to refresh from the source after a new id is made only if the editor stays on that record. **Refresh from** is still there later.
- The editor is not part of a saved layout and does not come back after a restart. Its page does.

**Ctrl+S saves** in the window the editor is in. It does nothing today, though shuffle already makes way for it. It stays shuffle when nothing is being edited there.

## Approaches

| | For | Against |
| --- | --- | --- |
| **An editor over the page you clicked in (chosen)** | What you edit stays in view. Nothing else moves. One rule for every kind | The most work: Back, saved layouts and unsaved edits all treat editors as pages today |
| Keep the pages, and open them in the panel you clicked | Small. Fixes the wrong panel and the wrong name | The list still goes, and editing from Queue replaces the queue |
| A pop-up window, like Get Info in iTunes | Never touches the panels | Covers what you may be checking against. The album repairs would open on top of it |

## My calls

You did not decide these, so check them while reading:

1. One editor at a time in all of Kroma. Today a track and an album can be edited side by side.
2. Saving leaves the editor open.
3. A click moves the editor, and asks if there are unsaved edits. The other choice is to stay put and say nothing, which risks typing into the wrong track.
4. A playlist's **Rename…** becomes **Edit…**, with only its name to edit for now.
5. A restart does not bring the editor back.

## How it works

- **The editor is not a page.** `Editing.qml` knows which panel it is in and which record it has. `DockShell.shows` keeps the page underneath, so the sidebar, headings, links, moving panels and saved layouts need no rules for editors.
- **The page stays alive when it is covered.** It is drawn at zero opacity and disabled, and not hidden. Hiding it would tell it to give up its selection.
- **Back is an entry in the panel's history.** The entry for a page with an editor over it is the page's own entry with `editing: { kind, id }`. Back, Forward, their tooltips and the list behind them work on it as on any other.
- **Pages and editors stop sharing a model.** `artistVM` and `albumVM` are for the pages. `artistEditVM` and `albumEditVM` are for the editor. There is still one editor for each kind, so two unsaved versions of a record cannot exist. The two album models share the list of albums being worked on, so a unify from the page and a refresh from the editor cannot run at once.
- **The numbers in `Workspace.routes` stay.** Sessions and history use them. The three editor names stay in the list and are retired, as `start` is.
- **Saved layouts stay at version 3.** One that shows an editor opens with the page it belonged to: Songs for the track editor, and the record's own page for the other two.

---

# Build steps

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to do this task by task. Steps use checkbox (`- [ ]`) syntax for tracking. **Never commit.** Where a plan would normally commit, run the task's tests and leave the changes in the working tree.

**Goal:** Edit opens over the page it was chosen on, and that page is there when it closes.

**Architecture:** One `Editing` object holds the panel and the record. One `EditSheet` is drawn in that panel, beside or over its page, with a form for each kind. History entries say whether an editor was open, so `LiveRoutes` opens and closes it on the way through.

**Tech stack:** Python and PySide6 models, QML and JavaScript, Quilt's docking and controls at the pinned release, pytest with `QJSEngine` and offscreen windows.

## Global constraints

- Widths: 460 px beside from 880 px of panel, 360 px beside from 660 px, over the page below that. A panel is at least 220 by 220 px.
- One editor in all windows. Kinds are `track`, `artist`, `album` and `playlist`.
- `Workspace.routes`, `titles` and `icons` keep their length and order. The saved layout version stays 3.
- Every message, label and tooltip is as written above.
- Tests run offscreen: `.venv/bin/python scripts/test-gui FILES` for windows, `.venv/bin/python -m pytest -q FILES` for the rest. None of this needs `KROMA_TEST_ONSCREEN`.
- Before Task 5, finish the work on `gui/components/tracks/TrackTable.qml` that is in the working tree for the queue-drop plan. Both change that file.
- Every test file named below that exists passed before any of this: 32 files, offscreen, in two runs. `python3 scripts/check-docs` had 120 problems, and 31 more from this plan, all of them files and functions it says to create.

## Review focus

1. Title is typed, saved, and Alt+Down goes to the next track. Escape must not bring back the *last* track's title. A text field remembers the text it had when it got the keyboard. (Tasks 4 and 5)
2. A save sorts the track to the far end of the list. › goes to the row that was next, and not to the far end. (Task 5)
3. A track is in the queue twice. ‹ and › go on from the row that was clicked, and not from the first copy. (Task 5)
4. The record is deleted while its editor covers Queue. The queue is there again, with a message. (Task 3)
5. Tracks are dragged over a queue that is covered by the editor. They are not dropped into it. (Task 6)

## Files

| File | Is for | Task |
| --- | --- | --- |
| `gui/components/shell/Editing.qml` (new) | What is being edited and where: opening, moving on, closing, saving, asking | 3 to 6 |
| `gui/components/editing/EditSheet.qml` (new) | What it looks like: header, form, Revert and Save, the slide | 3 |
| `gui/components/dialogs/UnsavedDialog.qml` (new) | The one question | 4 |
| `gui/views/editing/PlaylistEditView.qml` (new) | The form for a playlist | 7 |
| `app/viewmodels/playlist_edit_view_model.py` (new) | A playlist's staged name | 2 |
| `gui/views/editing/` | The three forms, without a header, a scroll view of their own or questions about leaving | 3 |
| `gui/components/docking/PagePanel.qml` | Room for the editor beside or over the page | 3 |
| `gui/components/docking/Panels.js`, `Workspace.js`, `Layouts.js` | The widths. Editors leave the lists of pages. Old layouts | 3 |
| `gui/components/shell/LiveRoutes.qml`, `RouteScope.qml`, `PageCatalog.qml` | History entries and commands. All special cases for editor pages go | 1, 3 |

## Task 1: Pages and editors stop sharing a model

Nothing looks different after this, except that *Close the editor to open this page* can no longer appear.

**Files:** `app/bootstrap.py`, `app/main.py`, `app/viewmodels/album_edit_view_model.py`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/RouteScope.qml`, `gui/components/docking/Workspace.js`, `gui/views/library/ArtistView.qml`, `gui/views/library/AlbumView.qml`, `gui/views/editing/ArtistEditView.qml`, `gui/views/editing/AlbumEditView.qml`, `gui/components/editing/AlbumUnifyDialog.qml`, `gui/components/editing/AlbumSplitDialog.qml`, `docs/architecture/03-components/viewmodels.md`, `docs/VIEWMODELS.md`.

**Produces**

| Context property | Service | Holds |
| --- | --- | --- |
| `artistVM` | `artist_view_model` (new) | The artist page's record. Never staged |
| `artistEditVM` | `artist_edit_view_model` | The editor's |
| `albumVM` | `album_view_model` (new) | The album page's record, and the repairs in its menu |
| `albumEditVM` | `album_edit_view_model` | The editor's |

- Both of a pair are instances of the class there is now. `AlbumEditViewModel` takes `jobs: set[int] | None = None`, the albums being worked on, and `app/bootstrap.py` gives both the same set. `persist_app_state()` shuts both down.
- `AlbumUnifyDialog` and `AlbumSplitDialog` have `required property var vm` in place of `albumVM`.
- `Workspace.editors` goes, with `held` in `destinationIn()`, the refusal in `claim()`, and the function `plan`. Whoever called `plan(state)` uses `state`.

Steps:

- [ ] Write the failing tests:
  - in `tests/test_album_tracklist.py`, `test_two_models_do_not_work_on_one_album_at_once`: with `jobs = {5}`, a model that has album 5 open emits `error_occurred` with *Already working on this album — unifying must wait* from `unify()`, and starts no thread. When a job ends, its album leaves the set.
  - in `tests/test_quilt_navigation.py`, `test_typing_in_an_editor_leaves_the_page_alone`: artist 1's page and artist 1's editor side by side, `artistEditVM.name = "Half typed"`: `artistVM.name` and the panel's title are unchanged. After `save()` both say *Half typed*.
  - in the same file, `test_any_artist_opens_while_one_is_edited`: with artist 2's editor open in another panel, opening artist 1's page shows it, and `navigationToast` is not shown.
- [ ] Run them and see them fail: `.venv/bin/python -m pytest -q tests/test_album_tracklist.py` and `.venv/bin/python scripts/test-gui tests/test_quilt_navigation.py`.
- [ ] Implement.
- [ ] Change the tests that load a page through `artist_edit_view_model` or `album_edit_view_model` to the new services: `tests/test_album_page_actions.py`, `tests/test_artist_page_actions.py`, `tests/test_album_artwork.py`, `tests/test_album_contributor_chips.py`, `tests/test_library_types.py`, `tests/test_stats_qml.py`, `tests/test_title_bar.py`, `tests/test_quilt_navigation.py`. In `test_the_page_of_one_record_survives_editing_another` the page is still `artist` and not an extra page.
- [ ] Run those files, `tests/test_panels.py`, `tests/test_tab_navigation.py` and `tests/test_quilt_workspaces.py`, then `python3 scripts/check-docs`: nothing new.

## Task 2: A model for editing a playlist

**Files:** create `app/viewmodels/playlist_edit_view_model.py` and `tests/test_playlist_edit.py`. Change `app/bootstrap.py`, `app/main.py`, `docs/architecture/03-components/viewmodels.md`, `docs/VIEWMODELS.md`.

**Produces:** `playlistEditVM`, the service `playlist_edit_view_model`, a `PlaylistEditViewModel(playlist_service)` with the members the others have:

- `load(int)`, `save()`, `revert()`, `clear()`
- `playlistId`, `hasPlaylist`, `name` (writable), `coverHash`, `trackCount`, `isDirty`, `canSave`, `isSaving`
- `playlist_changed`, `dirty_changed`, `saving_changed`, `saved(int)`, `error_occurred(str)`

Steps:

- [ ] Write the failing tests: a typed name is staged and reaches the service only on `save()`. A name of spaces gives `canSave == False`. The name is stored without spaces around it, and `saved` carries the id. `revert()` puts the old name back. `playlist.deleted` for the open one clears it. `playlist.updated` while a name is staged keeps what was typed and compares with the new name.
- [ ] See them fail, implement on the pattern of `ArtistEditViewModel`, see them pass: `.venv/bin/python -m pytest -q tests/test_playlist_edit.py`.
- [ ] `python3 scripts/check-docs`: nothing new.

## Task 3: The editor opens over the page

The switch. Editor pages are gone at the end of it. The dialogs for unsaved edits stay as they are until Task 4.

**Files:** create `gui/components/shell/Editing.qml`, `gui/components/editing/EditSheet.qml`, `tests/test_editing.py`. Change `gui/components/docking/Panels.js`, `gui/components/docking/Workspace.js`, `gui/components/docking/Layouts.js`, `gui/components/docking/PagePanel.qml`, `gui/components/docking/DockShell.qml`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/RouteScope.qml`, `gui/components/shell/PageCatalog.qml`, `gui/main.qml`, the three files in `gui/views/editing/`, and the tests in the table below.

**Produces**

- `Panels.sheet(width)` returns `{ beside, width }`.
- `Workspace.retired`: `["start", "trackEditor", "artistEditor", "albumEditor"]`. `known` in `Layouts.js` refuses all four, and `repaired` puts the page they belonged to in their place. `Workspace.editing` and the editors in `parents` and `records` go.
- `PagePanel`: `body` for the page as now, `side` for the editor, `sheet` (from the function of that name in `Panels.js`), `edited`, `covered`. `takeKeys()` goes to the editor when the page is covered.
- `LiveRoutes.editing`, an `Editing` with:

  | Member | |
  | --- | --- |
  | `panel`, `kind`, `entity` | Where it is and what it has. `panel` is `""` for none |
  | `model`, `dirty` | The kind's view model, and whether it has unsaved edits |
  | `open(kind, id, panel)` | Loads the record, unless it is there with unsaved edits, and shows the editor. False if it has gone |
  | `close()` | Asks if it has to, then takes the panel back to its page |
  | `putAway()` | Hides it. What is staged stays in the model |

- `LiveRoutes.edit(kind, id)`: over the page the command came from (`origin`), or else the panel in use. `RouteScope.editTrack()`, `editArtist()` and `editAlbum()` call it.
- `LiveRoutes.entry(id)`: `describe()` of the panel's page, with `base` as its key. When the editor is there it adds `editing: { kind, id }`, the key `base + "|edit:" + kind`, and the label *Edit track · Second song*. `keep()`, `seed()` and `open()` use it.
- A form has `title`, `status`, `takeKeys()` and `busy`, which is true during a save or a job on its record and disables Revert and Save. `EditSheet` draws the rest. It is made once, in `PageCatalog`, and its parent is the `side` of the panel it is in.

**How history and the editor meet**

- `open(id, route, how)` ends by making the editor match `route.editing`: it opens, stays, or is put away. A record that has gone fails the step like a page that has gone.
- An editor of the same kind that is already in that panel changes its record and the entry in place. Anything else is a new entry.
- When the editor goes to another panel, the panel it leaves gets a plain entry for its page.
- `close()` goes back to the nearest earlier entry that has the same `base` and no `editing`, if only entries with that `base` are in between. If there is none, it makes the current entry a plain one.
- `fallback()` passes over entries with the `base` of the page that is being left.
- `apply()` and `removePlace()` in `DockShell.qml` put the editor away when its panel has gone or shows another page.

Steps:

- [ ] Add to `Panels` in `tests/test_panels.py`:

  ```python
  @property
  def editor(self):
      """The page the editor is over, the kind and the record. None when nothing is edited."""
      now = self.content.property("routes").property("editing")
      place = now.property("panel")
      return (self.state("shows")["shows"][place], now.property("kind"), now.property("entity")) if place else None
  ```

  `sound()` also checks that the panel of the editor exists, that its model has that record, and that a panel's latest entry has `editing` exactly when the editor is in it.
- [ ] Write the failing rules tests. In `tests/test_panel_rules.py`: `sheet` for 220, 659, 660, 879, 880 and 1200 gives `(False, 220)`, `(False, 659)`, `(True, 360)`, `(True, 360)`, `(True, 460)`, `(True, 460)`. In `tests/test_layouts.py`: a saved `trackEditor` opens as `songs`, an `artistEditor` with entity 5 as `artist` with entity 5, and either as the next filler when that page is on another panel.
- [ ] Write the failing tests in `tests/test_editing.py`. `live` comes from `tests/test_panels.py`, `Albums` and `wall` from `tests/test_quilt_navigation.py`:

  ```python
  @pytest.mark.parametrize("page", ["songs", "queue", "details", "search", "home"])
  def test_edit_opens_over_the_page_it_was_chosen_on(live, page):
      live.lay("albums", page)
      before = live.tree, live.places(), live.state("homes")
      live.link(page, "editTrack", 1)
      assert live.editor == (page, "track", 1)
      assert (live.tree, live.places(), live.state("homes")) == before


  def test_closing_it_shows_the_page_as_it_was(live, wall):
      live.lay("albums")
      albums = Albums(live)
      before = albums.browse()  # scrolls, and selects an album
      live.link("albums", "editAlbum", 1)
      live.click("editorClose")
      assert live.editor is None
      assert (albums.first, albums.selected) == before
  ```

  - `test_it_stands_beside_a_wide_page_and_covers_a_narrow_one`: at 1200 px the page's body is 740 px wide and the editor 460. At 600 px each is 600, and the body has opacity 0 and is disabled.
  - `test_the_sidebar_lights_the_page`: editing from Queue leaves `dock.lit` and the window's `viewIndex` as they were.
  - `test_the_panel_keeps_its_name`: the heading still says *Queue*.
  - `test_back_closes_it_and_forward_opens_it`: the tips are `Back to Songs (Alt+Left)` and `Forward to Edit track · …`.
  - `test_choosing_the_page_underneath_closes_it`: `nav_Songs`, at both widths.
  - `test_there_is_one_editor`: track 1 over Songs, then album 1 over Albums in the next panel. Only the second is open, and Back closes it without bringing the first one back.
  - `test_the_same_record_takes_its_edits_along`: track 1 is half typed over Queue, then edited from Songs: no question, the editor is over Songs, and the text is there.
  - `test_a_deleted_record_closes_it` over Queue, Details and the record's own page. The first two keep their page, the last falls back as today, and the message is shown.
  - `test_resizing_keeps_what_was_typed`: from 1200 to 600 px and back with half a title typed: the text and the keyboard are still in Title.
  - `test_reduced_motion_has_no_slide`: the editor is at its place at once.
  - `test_a_chip_opens_where_the_page_opens_links`: from the track editor over Queue, an artist chip opens in the library panel, and the editor stays over Queue.
  - `test_a_restart_opens_the_page_only`: the session that is written while editing over Songs opens with Songs and no editor.
  - `test_a_split_artist_closes_it`: the message about the split is still on screen afterwards.
- [ ] Run them and see them fail: `.venv/bin/python scripts/test-gui tests/test_editing.py`.
- [ ] Implement. The page is given its new width before the slide starts, after the `arranging` signal of `DockShell.qml`, so grids hold their top row. Messages about a finished split or a deleted record go through `navigationFailed`'s toast, since the form's own goes with it.
- [ ] Change the older tests to what is true now:

  | File | Now |
  | --- | --- |
  | `tests/test_panels.py`, `tests/test_quilt_navigation.py`, `tests/test_back_and_forward.py`, `tests/test_quilt_music_panels.py`, `tests/test_player_bar.py`, `tests/test_instrumental_import.py` | The page stays in `live.tree`, and `live.editor` says what is edited |
  | `tests/test_closed_panels.py`, `tests/test_closing_motion.py`, `tests/test_pull_to_close.py`, `tests/test_arranging.py`, `tests/test_windows.py`, `tests/test_quilt_windows.py` | The panel is found by its page: `close-songs`, `heading-songs`. The case with two editors in `test_pull_to_close.py` has one, and still asks once |
  | `tests/test_tab_navigation.py`, `tests/test_title_bar.py` | `viewIndex` and the lit entry are those of the page underneath |
  | `tests/test_quilt_workspaces.py`, `tests/test_quilt_shell.py`, `tests/test_layouts.py` | Opening a saved layout never opens an editor. Edits left behind by a workspace are there when that track is edited again |
- [ ] Run every file named in this task.

## Task 4: One question, Escape and Ctrl+S

**Files:** create `gui/components/dialogs/UnsavedDialog.qml`. Change `gui/components/shell/Editing.qml`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/RouteScope.qml`, `gui/components/shell/WindowKeys.qml`, `gui/components/editing/EditSheet.qml`, `gui/views/editing/TrackEditView.qml`, `gui/main.qml`. Tests in `tests/test_editing.py`.

**Produces**

- `UnsavedDialog`, named `unsavedDialog`, with `name` and the signals `saved` and `discarded`. It replaces `replaceEditorDialog`, `discardEditsDialog` and `closeGuard`. `quitGuard` stays.
- `RouteScope.unsavedAsked(var question, string windowId)` with `{ name, save, discard }` replaces `discardRequested`, `replaceRequested` and `confirmDiscard`.
- `Editing.ask(proceed, windowId)`: true if it asked. `proceed` runs after a save that worked, or after discarding. `name` in the question is the stored name and not the typed one.
- `Editing.save(then)`: saves, after the artwork question if `editVM.artworkWillChange`. `then` runs only if nothing is left unsaved. That question moves from `TrackEditView.qml` to `gui/main.qml`, named `artworkDialog`, since edits can be saved while their form is not on screen.
- `Editing.leaving`: true during a save that has a `then`. Forms make no offer to refresh while it is.
- `EditSheet.refocus()`: takes the keyboard out of the field and gives it back, so the field remembers what it holds now. It runs after every save.

Steps:

- [ ] Write the failing tests:
  - `test_the_question_can_save`, for ×, Back, `nav_Songs`, closing the panel and editing another track. *Save* stores the title and does what was asked. *Discard* does it without storing. *Keep editing* and Escape change nothing: `state()`, `history()` and `places()` are equal to before.
  - `test_a_refused_save_stays`: a release date of `nonsense`, ×, *Save*: the editor is open with the text, and nothing was stored.
  - `test_saving_from_the_question_asks_about_artwork`: *Cancel* in `artworkDialog` leaves the editor open and dirty. *Save* there saves and closes.
  - `test_no_offer_for_a_record_that_was_left`: a new recording id, ×, *Save*: the offer to overwrite does not open. With Save alone it does.
  - `test_escape_undoes_typing_then_closes`: type in Title, Escape gives the old title, and Escape again closes without a question.
  - `test_escape_after_saving_closes` (review focus 1): type, Ctrl+S, Escape: closed, and the new title is stored.
  - `test_ctrl_s_saves_in_the_window_the_editor_is_in`: with the keyboard in a field and in the list beside it. From another window it toggles shuffle.
- [ ] See them fail, implement, see them pass. `guard()` and `answer()` in `tests/test_quilt_navigation.py` look for `unsavedDialog`, and `answer(live, True)` discards as before.
- [ ] Run `tests/test_editing.py`, `tests/test_panels.py`, `tests/test_quilt_navigation.py`, `tests/test_windows.py`, `tests/test_closed_panels.py`, `tests/test_closing_motion.py`, `tests/test_pull_to_close.py`, `tests/test_player_bar.py`, `tests/test_tab_navigation.py`, `tests/test_title_bar.py`.

## Task 5: Going through a list

**Files:** `gui/App/TrackSelection.qml`, `gui/components/tracks/TrackTable.qml`, `gui/components/library/LibraryEntityView.qml`, `gui/components/shell/Editing.qml`, `gui/components/editing/EditSheet.qml`, `gui/components/shell/WindowKeys.qml`. Tests in `tests/test_editing.py`.

**Produces**

- Both kinds of list have `recordKind` (`"track"`, or `viewKey`), `recordAt(row)` (the id, or 0 for a row that is no record), `rowOfUid(uid)`, `choose(uid)` (selects one row and scrolls to it) and the signal `picked(var uid, int id)`.
- `picked` is sent last in `handleClick()`, for a plain click that leaves one row selected. `openContext()` in `LibraryEntityView.qml` uses `prepareActivation()`, so that a right click sends none.
- `TrackSelection.within(item)`: the list on screen inside an item, or null.
- `Editing.list`: `TrackSelection.within()` of the page underneath, or `TrackSelection.table` over Details. It is null unless its `recordKind` is the editor's `kind`.
- `Editing.move(uid, id)`: another record in place, asking first if it has to. `Editing.step(by)`. `Editing.before` and `after`: the neighbors' uids, or -1. They are read once, on arriving at a row. If one has gone by then, the row beside the current one is used.

Steps:

- [ ] Write the failing tests:
  - `test_a_click_moves_the_editor`, in Songs as a list and as tiles, an album's page, a playlist, Queue and the Albums grid. The keyboard stays in the list, and one Back closes the editor.
  - `test_only_a_plain_click_moves_it`: Ctrl, Shift, a sweep, a right click and Escape leave `live.editor` as it was.
  - `test_the_editor_over_details_follows_the_list`: `live.lay("songs", "details")`, edit from Details, click another row in Songs. When the playing track changes, the editor stays.
  - `test_an_album_editor_ignores_its_tracks`.
  - `test_the_arrows_go_through_the_list`: the row is selected and on screen, Alt+Down and Alt+Up do the same, the ends are disabled, and over Home there are none.
  - `test_the_same_field_on_the_next_track` (review focus 1): with the keyboard in Title, type, Ctrl+S, Alt+Down. Title still has the keyboard and shows the next title. Type, Escape: it shows *this* track's title.
  - `test_a_save_that_sorts_the_track_away` (review focus 2): sorted by title, rename the second track to `zzz`, save, ›: the editor has the track that was third.
  - `test_a_track_that_is_queued_twice` (review focus 3): queue 1, 2, 1, 3, click the third row, ›: track 3.
  - `test_a_running_job_holds_the_editor`: with an album refresh running, a click on another album and ‹ › leave `live.editor` as it was.
  - `test_double_clicking_to_play_does_not_ask`: a half-typed title over an album's page, double-click another row: it plays, there is no question, and the editor has not moved. One click asks after the double-click interval, and *Keep editing* selects the edited row again.
- [ ] See them fail, implement, see them pass. `move()` calls `EditSheet.refocus()` around the load.
- [ ] Run `tests/test_editing.py`, `tests/test_library_display_options.py`, `tests/test_play_from_lists.py`, `tests/test_track_drop.py`, `tests/test_album_tracklist.py`, `tests/test_quilt_music_panels.py`.

## Task 6: Search, windows, closing and everything at once

**Files:** `gui/components/shell/LiveRoutes.qml`, `gui/components/docking/ClosingPanel.qml`, `gui/components/docking/DockShell.qml`, `gui/components/editing/EditSheet.qml`. Tests in `tests/test_editing.py`, `tests/test_narrow_pages.py`, `tests/test_panels_random.py`, `tests/test_windows_random.py`, `tests/test_closing_motion.py`.

**Produces:** `ClosingPanel.editor`, true when the editor was in the panel that closes, so that it is drawn there until the panel is gone.

Steps:

- [ ] Write the failing tests:
  - `test_typing_a_search_keeps_the_edits`: from an editor over Songs, and from one that covers Search. No question. Back brings back the page, the editor and the text. Beside the results the editor stays.
  - `test_the_editor_goes_where_its_panel_goes`: swapped, given a window, and moved back, with half-typed text. Its questions and messages show in the window it is in.
  - `test_a_closed_panel_comes_back_with_its_editor`, with Back.
  - `test_a_workspace_leaves_the_edits`: open Listening, edit the same track again: the text is there. Editing another track asks.
  - `test_nothing_is_dropped_on_a_covered_list` (review focus 5): carry a track from Songs over a Queue that is covered. The queue is unchanged, and no outline is drawn.
  - In `tests/test_closing_motion.py`: the editor is drawn in the closing panel until it goes.
- [ ] In `tests/test_narrow_pages.py`, replace the three editor pages with `songs editing`, `artist editing` and `album editing`, at 220, 320, 700 and 900 px.
- [ ] In both random tests, add saving, discarding, ‹ and ›, and clicks on rows to what can happen. `sound()` checks the rest.
- [ ] See the new ones fail, implement, and run every GUI test: `.venv/bin/python scripts/test-gui`. Then `.venv/bin/python -m pytest -q -m "not gui" -n 6 --dist loadfile`.
- [ ] Look at it: screenshots of the editor over Songs at 1200, 700 and 320 px, in the dark and the light theme, with artwork behind it.

## Task 7: Playlists

**Files:** create `gui/views/editing/PlaylistEditView.qml`. Change `gui/components/editing/EditSheet.qml`, `gui/components/library/LibraryCollectionMenu.qml`, `gui/components/library/PlaylistActions.qml`, `gui/components/dialogs/NameDialog.qml`, `gui/views/library/PlaylistsView.qml`, `gui/views/library/PlaylistPage.qml`, `gui/components/docking/BrowsePage.qml`, `gui/components/shell/PageCatalog.qml`, `gui/components/shell/RouteScope.qml`. Tests in `tests/test_editing.py`.

**Produces:** `RouteScope.editPlaylist(id)`, and `editPlaylistRequested(int playlistId)` on the pages. `renameRequested` and `openRename` in `NameDialog.qml` go. Making a playlist keeps its dialog.

Steps:

- [ ] Write the failing tests: `test_a_playlist_is_edited_over_its_page` from the grid, its own page and an extra page. The menu says **Edit…**. After Save the grid, the panel's heading and the sidebar's pin have the new name. Deleting the playlist closes the editor.
- [ ] See them fail, implement, and run `tests/test_editing.py`, `tests/test_narrow_pages.py` with `playlist editing` added, and `tests/test_wiring.py`.

## Task 8: Documents

- [ ] Write decision 0024, *Editing happens over the page*: the context and approaches from here, that an editor is no page, and what would reverse it, which is people regularly editing two things side by side. Add it to the index.
- [ ] Update [the workspace guide](../quilt/shell/README.md) (*Where a page opens*, *Unsaved edits*, *Keyboard*, the table of files), [the implementation notes](../quilt/implementation-notes.md), [Edit a track's metadata](../architecture/04-workflows/edit-track-metadata.md) (*Trigger*, and where the artwork question is), [viewmodels](../architecture/03-components/viewmodels.md) (*Editors*), [VIEWMODELS](../VIEWMODELS.md), and the shortcut table and *Pages and the panels they open in* in `gui/README.md`.
- [ ] Set this plan's status, and add what turned out differently.
- [ ] `python3 scripts/check-docs` reports nothing new.

---

# What turned out differently

- **Lists say less about a click.** `picked` has only the row's uid. Finding the record means walking the list, and every click would have paid for that. A second signal, `acted`, takes back the question a click is waiting to ask, when the click turns out to be a double-click or a menu opens.
- **Songs keeps its order after a save**, until it is read again. So a renamed track sorts away later than the plan thought. › still goes by the neighbors from when the row was reached.
- **‹ and › at an end of the list** are looked up again when rows are added or removed.
- **A press on the page beside the editor takes the keyboard from it**, also where nothing on the page would. Otherwise the space bar would go on typing.
- **Choosing Edit on another row** of the list the editor is over moves it as a click does, so it is no step of Back.
- **Undo and Back bring a closed panel back with its editor** since Task 3. An older test needed it.
- **The question shows in the window the editor would come to**, or in the one it is in when it closes. The answer is carried out once the question has closed, so that a second one about artwork can open after it.
- **A warning from a save that closes the editor** is shown by the window. The editor's own message would go with it.
- **A deleted playlist** used to make its page leave before it was gone, which asked about unsaved edits and then deleted it behind the question. Now the page is taken away afterwards, as for any other record.
- **A name typed in Artists or Albums counts without Enter.** It becomes a chip when the box loses the keyboard, and before anything asks or saves. It used to be dropped without a word, and a click on another row made that easy to do.
- **What is typed during a refresh stays.** It used to be replaced when the refresh ended. Save is grayed out until then, in the editor and in the question.
- **The track editor follows the library**, as the other two did. Taking a track off the album beside the editor left that album in the editor, and saving put the track back.
- **How a job ended is said by the window** once the editor has closed or has another kind of record in it.
- **The page of an album and its editor know of each other's jobs.** With one model for both that was so by itself. With two, an album could be split while its files were being rewritten.
- **`playlistsVM` no longer renames.** The menu row was the only thing that asked it to, and `playlistEditVM` does it now.
