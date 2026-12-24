# Nocturne

The interface of [Kroma Player](https://github.com/KromaKobra/kroma-player). It is
plain QML and ships as part of the application.

Kroma means colour, so Nocturne takes its colour from the music: the playing
track's artwork sits blurred behind the whole window and cross-fades as the
queue moves. It runs dark or light, or follows whichever the desktop is on.

---

## Run it

`python run.py` from the repository root loads this folder as it is. Edit a file
and start again to see the change. There is nothing to build, but the native
Quilt modules have to be there: `scripts/fetch-quilt` installs them, as the
[build guide](../docs/building.md) describes.

How the folder is found and packaged is in
[the interface](../docs/architecture/03-components/interface.md). What the QML
can call is in [VIEWMODELS.md](../docs/VIEWMODELS.md).

---

## What it does

- **Lyrics** shows the playing track’s words and follows the playhead for
  synced lyrics. Search or write when a track has no lyrics. Drafts stay with
  the original track when you navigate away or playback changes.
- **Details** shows artwork and metadata for the selected track, totals for
  a multi-selection, or the playing track when nothing is selected. Open it
  from navigation or press **Ctrl+I**.
- **Queue** — the queue and play history behind one toggle, with the playing
  row marked by an animated level meter.
- **Panels** — the window divides into as many as ten panels. All are equal, and
  each always shows one page. A click opens a page in the panel it belongs in and
  never adds one. Dragging, a heading's menu and the layout menu arrange them. See
  [where a page opens](../docs/quilt/shell/README.md#where-a-page-opens).
- **Player** — the panel at the bottom. Settings → Appearance has its layout: Deck
  (the seek bar over the buttons, in an arc or flat), Edge (along the top of the panel)
  or Inline (everything in one row). Compact makes any of them smaller. The seek bar can
  be straight, a wave, or bars as tall as the song is loud there, and the panel can take
  the colours of the cover.
- **Extra records** — *Open in new panel* on an artist, album or playlist shows
  it beside what is there, with its own selection and scroll position,
  up to eight at a time.
- **Workspaces** — the panel button in the title bar divides the window into
  columns or a grid, and switches between Default, Listening, Library Management
  and arrangements saved under a name. See
  [named workspaces](../docs/quilt/shell/README.md#named-workspaces).
- **Search** — the search box always searches your library, as you type:
  songs in a list, with the artists, albums and playlists whose name matched in
  a strip above it and as tabs. `Filter` builds structured conditions (BPM,
  release date, artist, playlist, …) that show as chips; typing `bpm>120` in
  the box makes the same chip. A track source a plugin offers is not a mode of
  the box but somewhere a search is taken: a `Search <source>` button — or
  Enter, when the library found nothing — carries what you typed to that
  source's own page (`views/sources/SourceView`, drawn from `sourceVM`), with
  an arrow back, and typing anything returns to the library. How short a query
  a source takes, and how it pages, is the plugin's to say. With no plugin on
  there is no such button, and nothing else changes.
- **Playlists** — a cover grid that opens into a detail page with its own hero.
- **Songs, Albums, Artists** — the library's three faces. An album or artist
  opens in the panel the click was in — see *Pages and the panels they open in*
  below.
- **Library** — what is stored and how much space it takes. The import buttons
  live in its header, but the run itself happens on a page of its own.
- **Settings** — categories for Appearance, Playback, Backing, Library, Plugins,
  System and About, beside the content on wide windows and above it on compact
  ones. A search shows the matching settings from every category on one page,
  ready to change, with what was typed highlighted. Explanations are behind an
  info button. See the
  [settings component guide](components/settings/README.md) to add more.

Multi-select works throughout with click, Ctrl-click, and Shift-click; the
right-click menu acts on the whole selection. In a track list, dragging up or down
selects too, and dragging sideways picks tracks up, to be put down in the queue or a
playlist. See [Dragging tracks](#dragging-tracks).

---

## Keyboard

The 64-pixel window toolbar contains navigation history, Back, Forward, a
shared search field, and window controls. Blank space across the whole toolbar,
including above the navigation rail, moves the window through Qt's native system
move API; double-clicking it toggles maximize. Controls consume their own input.
Sidebar materials extend to the top edge and reuse the shared artwork blur.
The expanded sidebar's collapse control sits at its header's right edge and
fades in while the sidebar or its header is hovered. Keyboard focus also
reveals it. The wordmark uses the available header width while the control is
hidden, and progressively elides only where the fading control would overlap it.
Collapsing the sidebar moves the same control into its own first
row, where it remains visible; Ctrl+B toggles either presentation. Its vertical
position and the space for that row follow the sidebar's displayed width during
resizing, including threshold previews and reversals before the mouse is released.
The app logo follows that same live width, growing from 20px to 26px around the
icon column's center as the wordmark fades out. Its texture stays at a fixed
resolution while the scene graph scales it.

Every panel keeps its own session history of artist, album and playlist IDs,
library sections, search context and whether the editor was open. Back and Forward sit at the
top right of its heading once there is somewhere to go, and a right click on them
lists where it has been. Alt+Left and Alt+Right use the panel in use, and the
mouse's Back and Forward the one under the pointer. Choosing a new destination
after going back replaces the forward branch. Editing the
same record again finds staged changes as they were; going to another one asks
whether to save them.

Search is available from every page. Typing opens Search and always searches
the library, even when a source's page was on screen; a search is taken to a
source only by its button, by `Ctrl + Enter`, or by Enter when the library found
nothing. A source's page is its own step in history, so Back returns to the
library search it was taken from.
Escape clears text first, then returns focus to the content. Windows uses the
existing native frameless bridge for shell snapping, minimize, maximize, and
restore. Linux window controls remain subject to the compositor's policies,
including tiling window managers; no manual window geometry is used.

| Key | Action |
|---|---|
| `Space` | Play / pause |
| `→` / `←` | Seek ±5 seconds |
| `Ctrl + →` / `Ctrl + ←` | Next / previous track |
| `Ctrl + S` | Save, in the window with the editor; shuffle on / off elsewhere |
| `Alt + ↑` / `Alt + ↓` | In the editor: the previous / next row of the list |
| `Ctrl + R` | Repeat: off, all, one |
| `↑` / `↓` | Volume |
| `Ctrl + F` | Focus and select the global search text |
| `Ctrl + Enter` | On Search: take the text to the first plugin source |
| `Ctrl + Shift + F` | On Search: add a filter |
| `Alt + ←` / `Alt + →` | Previous / next view |
| `Ctrl + 1`…`6` | Jump to a section; again to go to its root |
| `Ctrl + I` | Go to Details |
| `Esc` | Close a dialog, clear the search box, undo typing in a field, close the editor |

Transport keys are bound on a focus scope rather than as global shortcuts, so
typing a space into the search box types a space. The buttons in the player bar
take the keyboard from Tab but not from a click, so these keys go on working
after one is pressed with the mouse.

While you **tap along** with lyrics and can see them, four of them mean something else. It is
the one place in the interface where that is true:

| Key | Action |
|---|---|
| `Space` | Play, then start the next line |
| `Backspace` | Take the last one back and rewind to the line before it |
| `Enter` | Stop and keep what was tapped |
| `Esc` | Stop and keep nothing |

In the lyric editors `Ctrl + Z` and `Ctrl + Shift + Z` undo and redo, `Ctrl + S` saves and `Esc`
cancels.

---

## Notes

**Shuffle and repeat are switches, and the backend holds them.** The two buttons
in the transport show `playerVM.shuffle` and `playerVM.repeatMode` and ask for a
change; nothing in QML orders songs. A page's own *Play* and *Shuffle* buttons
each name an order, so they set the switch too (`TrackTable.playAll()`). A button
that is on has the accent colour and a dot, because the accent comes from the
cover and is sometimes too faint to tell by itself. The reasons are in
[ADR 0018](../docs/architecture/decisions/0018-shuffle-and-repeat-are-modes-the-queue-holds.md).

The desktop's media widget shows and sets the same two switches, so either can
change without a click in the window. Bind to them and keep no copy.

**The player is laid out by a function.** `PlayerLayout.place()` takes a layout,
whether it is compact, a width, how far the arc curves and whether the line is
straight, which needs less height. It says where the buttons, the seek bar, the
times and the song's name go. `PlayerBar` reads its places from there and anchors
nothing, so a change of a setting is a move from one set of places to another, which
`PlayerLayout.between()` works out on every frame. Bind a new thing in the panel to
`root.spot` and it moves with the rest. The seek bar is the same: all that is drawn
along the line, and where the pointer is on it, comes from `SeekLine.js`. In a
window narrower than 940 px, which the main one never is, the least important
buttons leave first. What has no room has no width, and `PlayerBar` hides it. Deck
also gets a flatter arc there, and in cover colours its cover stays a small picture:
the time is at the panel's left end, and a cover can be white.

**What moves in the player is drawn once.** Working out the wave's curves again for
every frame took up to 12 % of a processor core. So the seek bar draws the whole line, and a song that
plays on only moves the edge it is cut off at. The wave is one drawing that slides.
It moves 24 times a second, and stands still with *Reduce motion* and while the
window is hidden.

**In cover colours the player has a theme of its own.** `Appearance.player` is the
app's theme with `NocturneCover` as its palette, or `NocturneCoverLight` in light mode,
set on `PlayerBar` through `S.ThemeScope.spec`. Nothing in the player asks which it
has. White is readable on all of the first one's colours, and black on the second's.

**The window is frameless.** Nocturne draws its own title bar so it can be part
of the layout. Dragging, double-click-to-maximise, and all eight resize edges
are wired to the system window manager, and maximising respects the taskbar.
The bar is Quilt's, but the window buttons are Nocturne's: each is as tall as the
bar, and close reaches the corner, so a maximised window closes with the pointer
thrown there. What goes beside them is `tools`, not Quilt's `trailing`.

**The search box is small until it is used.** It opens to the right while it has
the keyboard or text in it, and always leaves 60 px to drag the window by. Its
glass is the `searchPill` style. The two lights on its rim must move by their
transform and dim by their opacity: without a graphics card, Qt drops the
transform when the gradient changes.

**Preferences are Nocturne's own, and the backend stores them.** The theme mode,
accent, ambient toggle, sort orders, how big the tiles on the artist and album
walls are (`artistTileSize`, `albumTileSize`), whether the album page shows
artwork on its rows (`albumArtwork`), the player's layout, seek bar and colours
(`playerLayout`, `playerArc`, `playerArcAmount`, `playerCompact`, `playerSeekBar`,
`playerCoverColours`) and column widths go to `settings.json`;
the last section,
the current settings tab, window size and workspace layout go to
`session.json`. Both under `gui.nocturne`, apart from the backend's own keys.

The two tile sizes are a target width rather than the column count the slider in
each wall's heading actually steps through: a grid fills its row, so a column
count only means something beside the window it was chosen in, while a width
survives a resize and travels to another machine. They are kept apart from each
other for the same reason `artistSort` and `albumSort` are.

The songs list sorts from its column headers. A click steps a header through its
keys — natural direction first (words A to Z, dates and numbers largest first),
then flipped, then off — and the stacked TITLE header steps through title and
then artist, renaming itself to ARTIST for the second. `librarySort` is `""`
when nothing is chosen, which shows no arrow and lists newest first. The
cycle is `TrackColumns.nextSort`; a column offers a sort through `sortKeys`, and
only for fields the backend catalog marks sortable. Grid view has no headers,
so its ⋯ menu keeps a Sort section over the same two preferences.

Column widths are one key per profile — `columns.queue`, `columns.library`,
`columns.playlist`, `columns.album`, `columns.search`, `columns.webSearch`
(a source page's rows — the key predates the name), `columns.import`. The album keeps its own even though it draws the library's
columns: its rows can drop the artwork, which changes the width the columns have
to share out, and a layout object holds that budget for every table using it.

Three singletons in `App/` hold them: `Appearance` the look choices, `ViewPrefs`
how each collection is shown, and `Session` where you were. They reach the store
through `import Kroma.Settings 1.0` rather than `settingsVM`, because a
`pragma Singleton` cannot see root-context properties. Each holds real properties
— `SettingsStore.value()` is a method, not a notifying property, so binding the
interface to it directly would leave nothing able to repaint on an accent change.
The properties are seeded from the store and written back on change, guarded
until `Component.onCompleted` so a first launch does not write every default
straight back.

This replaced a `nocturne.ini` inside this folder. That location could not be
written in a packaged build, was never carried by a backup, and would have shipped
a developer's accent in any build cut from a dirty tree.

**Rows arrive and leave visibly.** A track list of near-identical rows changes
silently otherwise: something is there, and then it is not, and on a long list
neither which one nor how many is recoverable. So a row that leaves fades out
while the rows below close the gap, and a row that arrives fades in where it
landed while the rows below glide down to make room — `TrackTable`'s `remove`
and `add` transitions and their `*Displaced` partners. Position is the whole of
what an arrival has to say, so it is delivered there rather than travelling in
from an edge.

What a departure has to say is one thing more, and it is the difference between
being got rid of and being over. A row the user removed also flies off the
right-hand edge; a track the player simply moved on from does not. It leaves
queue row 0 through the same removal the context menu uses, so
`queueVM.advance_removed` names it on the way past and it goes without the
gesture — nobody sent it anywhere, so it has no direction to leave in.

The import list is the second half of that. It shows only rows that still have
work in them, so a track leaves the screen as it finishes importing — again not
because anyone threw it out, and again named first, this time by
`importVM.imported_removed`. Both signals reach the same `markAdvanceRemoved`,
which the `remove` transition asks about first.

That one is a departure and not a removal in a second sense too: the row stays in
the list, hidden, and comes back if the setting that hid it goes off. What the
table sees is the same `removeRows` either way, which is the point — the exit is
drawn from what the row is doing, not from what the model is keeping.

**And a row can be thrown out by hand.** The grip that reorders a list also
removes from it: pull a row far enough to the right and let go. Pulling it
meets a resistance that grows until the card will not come any further, and past
a boundary it snaps across and follows the pointer exactly — the snap being the
only warning that letting go now removes something. Coming back over the boundary
puts the resistance back, which is what makes an armed pull something the hand can
take back rather than commit to.

**A drag does one of those two things, never both.** Which one is read off the
first five pixels — rightward and more sideways than vertical removes, everything
else reorders — and then fixed until the button comes back up. Letting go and
grabbing again is what changes its mind. That is not a rule laid on top of the
gesture so much as the thing that keeps it simple: a removal displaces no rows and
a reorder moves no card sideways, so neither half ever has to be talked out of the
other's territory, and `_slotOf` and `_cardShiftFor` each leave a row where it is in
the mode that is not theirs.

**The queue's headings are not rows.** *Up next*, *Next from Discovery* and *Similar to
Discovery* each lie in a gap between two rows, drawn by `RowDivider`. A heading row would break the
drag, which multiplies row numbers by one row height, and that code is shared by
every list. A `RowDivider` holds on to the row below it instead of working out its
place from the row number, because a `ListView` moves its first row about without
always saying so. During a drag, `TrackTable.pendingMove`
says where the block would land and `queueVM.partRowsAfterMove()` says which part
that is, so the heading is already in place when the hand lets go.

**The list does not know about the gaps.** To the `ListView` every row is 58 pixels
tall and touches the next. `TrackTable` then draws each row lower by the gaps above
it, through the same offset a drag moves it with, so a gap opens and closes as
smoothly as rows make way for one. Four things follow from it:

- Anything that has to line up with a row adds `gapsAbove(row)` to its place in the
  list. The mouse needs nothing, because clicks follow the offset.
- The list hides rows it believes have scrolled off the top, which the gaps may
  still have on screen. `displayMarginBeginning` keeps those.
- The footer is wrapped, to sit under the last row as it is drawn.
- A gap that opens or closes above the view would push every row on screen along.
  `_keepStill` scrolls the list by as much, and nothing in view moves.

A selection stops at a gap and starts again after it, each side with its own round
corners (`_shapeOf`).

**Tracks from elsewhere are put down between the rows**, and a 2 px line shows where. It
belongs to the drag described under [Dragging tracks](#dragging-tracks) and not to the
number's. At a heading there are two places for it, above the heading and under it, and
they mean different parts of the queue. `QueueView.landsUnder()` finds out which by asking
`queueVM.partRowsAfterInsert()` or `partRowsAfterMove()` what the parts would be.

**In the queue they always go to *Up next*.** Among the songs of an album they would be
shuffled with it, and gone when another one plays. So over anything below *Up next* the line
stays at the end of it, and that part is tinted, because the line is not where the hand is.
With that out of view, a label at the top says "Add to Up next" and there is no line.
`QueueManager.insert_row_for()` is the rule, and the queue view only asks it. Two things are
exempt: a queue built by hand, which has no *Up next*, and tracks that are moved within the
queue, which can go anywhere in it.

**Artist chips drag too, and share none of that code.** A track's artists are a
credit order and the track editor lets you arrange it, but the chips sit in a
`Flow` so a track with six of them wraps — and none of `TrackTable`'s arithmetic
means anything once a list has two axes and rows of different widths. What
carries over is the rule rather than the implementation: the model is not
committed until the gesture ends, so `changed` reaches `editVM` exactly once
however far the chip travelled.

Where a chip would land is asked of the laid-out delegates rather than computed,
because a `Flow` decides for itself where its lines break and only it knows what
it did. The pointer's line is tested before its side, which is what makes a
wrapped row behave: a chip two lines down is nearer in raw distance than the one
beside it, and landing there is never what the hand meant. The chip being carried
keeps its slot in the `Flow` and is drawn offset from it through a `Translate`,
so the positioner is never fought for control of `x` — and the rest of the row
slides out of the way on the `Flow`'s own `move` transition, which is the whole
of the animation.

That is also why the chips are a `ListModel` and not the JS array they were:
reassigning an array makes a `Repeater` destroy every delegate and build them
again, which mid-drag destroys the chip the pointer is holding. A model move is
one item changing places, and the delegate survives its own gesture.

Underneath the card is a red bed with a trash glyph and the word REMOVE. Only the
strip the card has uncovered is drawn — an unselected row's backdrop is
`transparent`, so a full-width panel behind it would show through and redden a row
from the first pixel of a pull. Which makes the reveal the whole of the staging,
and it comes out in the right order for nothing: the trash clears the clip while
the pull is still being resisted, and the word finishes at the moment the card
snaps. The two axes live on different items for it — the delegate's `Translate`
carries the vertical drag and the horizontal one is on `rowCard` alone, so the bed
is a sibling the card slides off rather than a child it drags along.

Both ways of letting go glide, and neither is a special case. A pull that did not
go far enough returns to its row under `springBack`; one that did is simply
*removed*, then and there, exactly as the context menu removes it — so the rows
leave through `remove` and the list closes up through `removeDisplaced`, the same
departure from the same two transitions. The only thing the gesture adds is where
they start from: `_dismissedShift` keeps the offset the hand let go at, keyed by
uid because the row is out of the model by then, and the exit animates the
delegate's own `x` on top of it. The row carries on from the hand instead of being
yanked back to the left edge to begin again.

Both of those are explicit animations rather than Behaviors, and that is
load-bearing. A Behavior would have to be switched on at the same moment its
target changed, both reading one flag in one change propagation — and QML does not
order those two, so the card would sometimes be written before the Behavior was
armed and blink rather than glide.

**The queue and playlists both have handles**, because both are an order somebody
chose. `TrackTable` looks for `moveRows` and `removeAtRows` on whatever model it
was given rather than naming a view model, so the two pages share every line of
the gesture and a list that offers neither simply has no grip.

One rule is not shared, and it is worth saying which. Queue row 0 is what is
playing, and "queue[0] is what is playing" is an invariant the backend and the player
bar both read off the same index — so it is not a drop
target and it offers nothing to pull on. A playlist has no such row: playing a
playlist copies its ids into the queue and the two go their own way afterwards, so
every row of one has a handle, including whichever is currently playing. That row
keeps its meter at rest and swaps to a grip while you hover it. `_minDropRow`
holds the whole distinction — it is the first row that may be landed on, and
`canDrag` asks it the same question, so the row nothing may be dropped on is
exactly the row that cannot be picked up.

Making it work on playlists was mostly a backend change: the playlist model
answered every edit with a full reset, which reaches a view as "the list is now
something else" and leaves nothing to animate. It emits row signals now. The
awkward part is that the event bus is synchronous and the service announces each
removal as it makes it, so the model hears its own change while it is still
inside the `beginRemoveRows` describing it — hence the guard it holds while
writing.

**And a row can travel.** Playing a track from partway down the queue is neither
an arrival nor a departure for that row: it is the same row, somewhere else. The
backend says so — `rowsMoved`, not a reset — and the `move` and `moveDisplaced`
transitions carry it to the front while the rows it passes close up behind it.
Whatever was playing goes at the same time, fading out of row 0 if it was
listened to and gliding down a slot if it was not, since in that case it never
left the queue at all.

That pair is held to zero duration while `_committing`, which is a drag being
handed over to the model: the block is already where it is going, put there by
the delegate's own Translate offsets, and animating the model's version of the
same move would take it back and re-fly it. `_committing` outlives the commit by
a few frames on purpose — a view transition is not built until the next polish,
so a flag cleared synchronously reads false by the time it is asked.

Rows arriving at the end of the import list get one thing further, since an
append lands below the fold where a fade cannot be seen at all: `revealAdded`
scrolls them into view wearing an accent wash that fades.

**Pages and the panels they open in.** Links, the rail and the
player all end in `navigate()` in `LiveRoutes`, which asks `DockShell` for the panel.
The rule is `target()` in `Panels.js`: the panel that has the page, the one a library
link is in, the one the page was last put in, the latest of its kind, the largest.
With several windows that is about the panels of the window the click was in, which a
page says by running its commands through `from()`, and otherwise about the main one's.
The rail lights every page on screen, Artists for an artist. Finishing a record returns to
what it was opened from, or to its collection when there is nothing to return to.

**Editing.** The editor is no page. A page asks for it with `editTrackRequested(id)` and
the like, which end in `edit()` in `LiveRoutes`, and it opens over that page: beside it in
a panel of 660 px or more, and over all of it in a narrower one. `Editing.qml` knows what
is edited and where, `EditSheet.qml` draws the title, the buttons and the scroll view, and
a form in `views/editing` has the fields. A form says `title`, `status` and `busy`, has
`takeKeys()`, and sends `said(message, error)`. To edit another kind of record, write its
view model, add the form to `EditSheet.qml` and the kind to `kinds` and `record()` in
`Editing.qml`.

A list the editor can go through says what is in it: `recordKind`, `recordAt(row)`,
`uidAt(row)`, `rowOfUid(uid)`, `choose(uid)`, and the signals `picked(uid)` and `acted()`.
`TrackTable` and `LibraryEntityView` both do. See `App/TrackSelection.qml`.

**Any page fits any panel.** The minimum is 220 px, so a page has to work at that
width. Take the side margin from the header's `sideMargin`, which gets smaller with the
panel's heading at 420 px. Put buttons in the `ViewHeader`, which moves them under the
words when they do not fit, and give an editor's fields an `EditRow`.
`tests/test_narrow_pages.py` opens every page at 220 and 320 px, so add a new one there.
A page that can be edited on also has to work at the 300 px that is left beside the editor.

For a fresh layout, launch with `--reset-layout`. Quilt opens the default
workspace and preserves the previous layout until you change the arrangement.

**Settings glides sideways, but not far.** Its seven tabs are laid out left to
right and the pages move as if they were: the one you are leaving slides off
toward its own side while the one you picked comes in from its own, under a
cross-fade. Which side is never tracked. A tab left of the current one waits off
the left edge and one to the right waits off the right — `index < currentIndex`
in `SettingsPane`, and that is the whole of it — so the direction falls out of
the two numbers and cannot get out of step with itself, including for a tab
restored from `session.json` rather than clicked.

The travel is one page margin, not one page width. A full-width slide at
the theme's `motion.duration` is around five thousand pixels a second, which reads as a flinch
rather than a movement, and takes the direction — the only thing the gesture has
to say — down with it. A short offset under a fade is what the eye reads it
from. The fade itself is symmetric and unshaped, the same bare `duration` the
views cross-fade on: two pages whose opacities do not sum to one are both
half-there at once, and that overlap is a smear rather than one page replacing
another.

All seven tabs stay alive, as the views do, so each keeps its scroll position and
the `Connections` declared inside one go on being heard while another is up.
What a tab loses while it is not the one showing is input — `enabled: current`,
which prevents the outgoing tab from handling gestures — and its refresh: each
tab asks the backend for what it needs when it is looked at,
so opening Settings no longer probes audio devices nobody asked about.

---

## Layout

```
main.qml              Window, navigation, view switching, shortcuts, session
Nocturne/             QML module — the Quilt theme and nothing else; see Nocturne/README.md
  Nocturne.qml          the ThemeSpec: type, sizes, timings, palettes, look, fonts, icons
  NocturneLook.qml      which style draws each kind of part; the text styles
  NocturneColors.qml    colours only Nocturne's Look uses
  NocturneDark.qml, NocturneLight.qml  each mode's colours
  NocturneCover.qml, NocturneCoverLight.qml  the player's colours, from the playing track's cover
  Accents.qml           six accent presets, in both modes
  Icons.js              every glyph, as SVG markup on a 24-unit grid
  look/, fonts/         part styles, painters and bundled Barlow family
App/                  QML module — the app's own singletons and helpers
  Appearance.qml        owns the Quilt specs and the choices for mode, accent, artwork, ambient,
                        reduced motion and the player
  ViewPrefs.qml         sort orders, tile sizes, grid or list, compact rows, Home's widgets
  Session.qml           last page, settings tab, library face
  Fmt.qml               duration/date/count formatting
  Ink.js                the accent for words and icons, which reads on the page in both modes
  TrackSelection.qml    the visible track lists and the one in use — see Selection
  BrowsePanels, Clipboard, ScrollBarPriority
  WheelSteps.qml        wheel input read as whole steps, for the rail and tabs
  FocusReveal.qml       scrolls a page to what the keyboard is at
  ScrollGesture.qml     Wayland finger-release momentum using Qt's native flick
  SizeWhileVisible.qml  page sizing that holds while hidden, so resizes skip it
  LiveResize.qml        whether a sidebar edge is moving, for size-sensitive layers
components/           Reusable pieces, grouped by responsibility
  artwork/              covers, shared corner masks, ambient background
  chips/                artist/album pickers and contributor chip stacks
  charts/               bars, an hour grid and ranked rows, drawn with rectangles
  controls/             tick rows, info rows, menu items, page headers, toast,
                        empty-page glyph
  docking/              the panels, their headings, saved layouts and extra record
                        pages, see docs/quilt/shell/README.md
  dialogs/              shared prompts, playlists, backup/export, consent, updates
  editing/              the editor's frame, metadata field rows and album split/unify dialogs
  importing/            import button, legend, options, ImportSources.js
  library/              collection layouts, cards, heroes, badges, display options
  playback/             the player and its layouts, seek/volume, lyrics and artwork panes,
                        meters, focus handle
  search/               chips, filter popup, top-matches strip, messages, Filters.js
  settings/             searchable controls, pane, tab bar, SettingsSearch.js, vault
                        move guide
  shell/                commands and routing, pages, title bar tools, navigation
  statistics/           cards, tiles and the full list of the Statistics page
  tracks/               TrackTable, rows, columns, skeletons, TrackColumns.js
previews/             development windows; scripts/preview-quilt opens QuiltPreview
                      (Quilt's controls with live appearance settings), and with
                      --showcase, QuiltShowcase (every control, kind, text style
                      and icon)
views/                Complete destinations, grouped by feature
  editing/              the editor's forms: TrackEditView, ArtistEditView,
                        AlbumEditView, PlaylistEditView
  importing/            ImportView
  library/              LibraryView, PlaylistsView, PlaylistPage, AlbumView,
                        ArtistView
  playback/             DetailsView, QueueView, BackingTrackView
  search/               SearchView
  sources/              SourceView — any plugin track source's page
  statistics/           StatisticsView
  settings/             SettingsView owns category selection and search
    tabs/                 Appearance, Playback, Backing, Library, Plugins, System, About
```

See the [component directory guide](components/README.md) for placement and
import conventions. `main.qml` composes the shell and destinations; reusable
components do not import views. The standalone vault setup screen remains in
`app/vault/VaultSetup.qml`, alongside its startup controller, because it runs
before there is a vault, and Nocturne needs one.

`NavRail` follows the sidebar concept in `assets/gui-concept`: Home and listening
destinations, a Library group with Songs, Albums, Artists and Playlists, Tools
with Import, an empty Pinned heading, and Settings in the footer. Songs, Albums
and Artists select the existing Library page's corresponding face. Home is a
blank page. The rail lists tabs and nothing else; the backing workbench — a
queue whose work is done by whichever enabled plugin makes backing tracks —
remains reachable through track actions and the transport's mic button, and has
no sidebar button.

The sidebar toggle and **Ctrl+B** switch between a 64px icon rail and the user's
expanded width (200–360px, constrained by available content space). Drag the
right edge to resize; releasing below 156px snaps to the icon rail. Expanding
restores the previous expanded width. Width and collapsed state are saved with
window session state.

With ambient background enabled, the navigation rail uses the theme’s `sidebar` part to reveal
the window's shared blurred artwork through a translucent tint and subtle
reflection. The tint follows light and dark mode and deepens toward the player
bar to keep labels readable. Turning ambient off restores the solid panel fill.

The navigation rail uses `ElasticResizeHandle` for the same frame-synchronized,
critically damped spring and pointer handling. Retargeting preserves velocity;
grabbing interrupts at the displayed width and tracks the pointer directly.
Release hands velocity back to the spring, with a short momentum projection
for collapsing flicks. The frame callback stops when settled.

Settings → Appearance → Reduce motion makes size changes immediate.
Navigation buttons support keyboard focus, accessible names and
collapsed tooltips.

Scrolling the rail moves one slot at a time, and so does scrolling the settings
tab strip — `WheelSteps` accumulates the deltas and reports whole steps, since a
tab change is discrete and a flick's worth of pixels is not. Both step by slot
position rather than by index, and both report the step through the same signal
a click uses, so neither bar starts owning the index it draws.

Import used to live inside the Library page, swapping that page's track list out
from under it whenever a run was in flight. It is its own destination now, so
neither feature has to make room for the other.

Icons are the theme's: SVG markup in `Nocturne/Icons.js`, drawn by Quilt's
`S.Icon`. Sidebar paths are copied from the concept, and every glyph takes its
colour from the theme.

## Import states

One import list holds files, folders, pasted links and CSV rows together, and
every row in it is in one of six states — `importState`, which the backend
decides and this package only draws. What each is telling you to do is the whole
of the design:

| | | |
|---|---|---|
| ✓ | **in library** | nothing; it is done |
| ⬇ | **to download** | press Import — its audio is fetched |
| ⤓ | **to import** | press Import — your file is filed as it is |
| ⚠ | **tags only** | press Import, and know it arrives without the album, artwork or release date |
| ⌕ | **to identify** | find it in Browse and pair it with your file — it cannot import yet |
| ✕ | **unavailable** | remove it; nothing will ever import it |

Three surfaces say it, at three distances. The **legend** — a column of chips
down the left of the page, under the number of tracks the import brought in —
counts each state and, pressed, selects those rows, which is how you clear every
dead row in one gesture rather than hunting for them. The **badge** on the
artwork catches the two that want attention while you scan down the left edge.
The **status cell** on the right carries the glyph and the button, and explains
itself on hover.

The legend was a bar across the top and is a column because of what a user does
with it: a match run comes back a file at a time and those counts move for a
minute or more, and a bar puts them on the same axis as the list growing beneath
it — six chips wrapping and eliding over rows scrolling past. Held to one side at
a fixed width, nothing moves but the numbers.

**in library** is the chip whose rows may not be on the list at all. Tracks you
already have are hidden by default (Settings → Library), and they are hidden
rather than dropped precisely so this chip can go on counting them — over an
import of forty where you already had thirty-eight, it is the only thing on the
page that can tell you so.

A rule down the gutter separates the two. The rail carries the run's progress
bar, and the bar is the rail's width — so with no boundary a bar that stops a
third of the way across the page reads as a bar that is stuck rather than one
that has finished its own column.

## Waiting for a list

A scan and a match run leave the import list empty for a minute or more, and an
empty panel does not read as *working* — it reads as *finished, and there was
nothing*. So `SkeletonRows` fills it with the shape of the answer: one bar per
row, standing exactly where the row cards will land, drawn from the table's own
`rowHeight` and `sideMargin` so an arriving row lands on the bar that was holding
its place. Any list can ask for them; `TrackTable.loading` is the switch, and
`ImportView` is the only page that throws it today.

They are deliberately not a preview of the *columns*. One bar per row, all alike,
no cover square and no title stub. A skeleton that mimicked the column layout
would promise things it cannot keep — how wide the album column is, whether there
is artwork — and would have to be kept in step with a layout the user can reorder
and resize. "A row goes here" is the one part that is certainly true.

The bars brighten and dim together on one slow sine, because the alternative is a
crowd: one animation drives one number at the component root and every bar reads
it, the same arrangement the arrival flash uses. And nothing in the component
measures itself — the count comes from the height it was handed, never from a
positioner. An item that is not effectively visible does not lay out, and this one
is built hidden every single time, so a version that sized itself by measuring
would answer with whatever its unlaid content happened to be. That is how the
import chips once latched at zero height and stayed there.

Two rules hold it together. **Colour is severity, and never the accent** — the
accent is one of six hues you pick, two of which are a green and an amber, so a
state drawn in it would mean something different per theme. And **faded means
you cannot act**: the two states with no button are the two that dim, along with
rows already in the library, so what is left at full strength is exactly what
the Import button is about.

A seventh fact rides alongside rather than joining them, because it is
independent of all six: the **SOURCE** column says where a row's audio comes
from and what taking it in costs — `Opus`, `FLAC → Opus`, or the name the
plugin that will fetch it gives its source. Non-Opus
files are transcoded on import, and that arrow is the only place you can see it
coming.

## Selection

Selection is keyed on each row's `uid`, never `trackId` — the same track can
appear twice in a queue — and row identity is read through the models'
`uidAt()` / `trackIdAt()` slots, so no Qt role numbers appear anywhere in this
package.

Deselecting is deliberately easy, because what is selected drives the details
panel and there is no other way back to "nothing selected, so show what is
playing". Four gestures do it:

- **Clicking the one row that is selected.** Held back briefly, since clicking a
  selected row and clicking it again is how you play it; a double-click, a
  context menu or anything else that changes the selection calls it off. The
  wait is capped well below the platform's double-click interval, which is a
  generous upper bound rather than a delay worth sitting through — a slower
  double click is not lost, only deselected between its presses and re-selected
  on the second.
- **Pressing anywhere in the list that is not a row** — below the last one, above
  the first, or the strip either side of the cards. A row delegate spans the
  list, but the card it paints does not, and only the card hovers and selects;
  everything around it goes to the list's own catcher, which lives inside the
  ListView's `contentItem` because a Flickable takes for itself any press its
  content did not want.
- **Escape**, handled on the focus scope in `RouteScope.qml` alongside the
  transport keys. A focused `C.TextField` takes Escape first to undo an edit
  it has not committed, and passes it on when there is nothing to undo.
- **Pressing the ambient background.** A catcher behind the whole window picks
  up every press that nothing in front of it claimed. Buttons, scroll bars and
  track rows take their own presses; the title bar, the transport and the
  details panel are chrome rather than background and each swallow their strays
  with a sink at the bottom of their stack.

A press lands on the row even while the list is still moving. A Flickable with
speed on filters the next press away from its children and spends it stopping
itself — the touch gesture for halting a flick, which on a mouse just loses the
click, and after a wheel scroll that is most of them. `pressDelay` makes it hold
the press and replay it to the row instead, and is switched on only while the
list moves: left on, it costs double click, because the replayed press arrives
after its own release and the double click never reaches the row.

Escape and the ambient press are window-level gestures, but the selection lives
in whichever `TrackTable` is on screen. The `TrackSelection` singleton is how
they meet: the table registers itself there while it is `active`, so nothing in
between has to forward a signal it has no other use for.

Queue in a panel puts a second list on screen. Each list keeps its own selection
and both gestures clear all of them. The details panel can describe only one, so
`TrackSelection.table` names the list used last and only that one reports to
`sidebarVM`. Showing a panel does not count as using it. When the list in use
goes away, the page's own list takes over, or the page decides.

### Dragging tracks

The way a drag sets out decides what it does, once and after 10 px: up or down selects
the rows it crosses, sideways picks the track up. A selected track is picked up either
way, with the rest of the selection. Ctrl adds the rows crossed to what is selected, and
Escape puts everything back. The number of a row in the queue or a playlist is not part of
this and keeps its own drag. [ADR 0023](../docs/architecture/decisions/0023-the-way-a-drag-goes-decides.md)
has the reasons.

A sweep is a range that the table draws (`TrackTable.sweep`). The model hears of it when
the hand lets go, because telling it at every step takes longer than a frame from 1,000
rows on. Rows that come or go meanwhile end the sweep with what it has.

What is carried is in the `TrackDrag` singleton. In the list the tracks came from they
move, and in any other list they are added. A playlist open in two panels is one list.
Between windows the desktop has the drag, which begins when the pointer leaves the window
or as soon as Kroma has a second one. The
[component guide](components/README.md#dragging-tracks) says how to make a place take
tracks.

### Scrolling

Scrolling uses native Qt Quick viewports. At startup the app doubles Qt's
platform wheel-line hint for farther mouse-wheel travel, without scaling finger
pixel deltas. `ScrollGesture` observes finger gestures on each viewport: on
Wayland, where libinput supplies no kinetic scrolling, it measures recent
movement and calls Qt's `flick()` after release. Qt owns deceleration and bounds;
platform-supplied momentum is never extended. New input interrupts that release
flick. Mouse pixel deltas alone never identify a finger gesture.
`Kroma.Library.WheelForwarder` routes complete wheel events over fixed column
headers through the same viewport and gesture controller.


Settings → System has local diagnostics (collection toggle, Recent problems,
Copy diagnostic report and confirmed Clear diagnostics). The backup dialog has
the optional listening-history/diagnostics snapshot.

Home is a list of widgets that the listener arranges, in two columns from 720 px.
`HomeGrid` places them: two halves in a row share it, and one by itself fills it. *Edit
Home* swaps each widget's own buttons for Move, Resize and Hide and makes the card
draggable. Alt with the arrow keys moves the one that has the keyboard. The arrangement
is `ViewPrefs.homeWidgets`. `App/FocusReveal` scrolls this page and Statistics to what the
keyboard is at. `HomeSongMenu` is the menu of a song on Home, from its button, a right-click
or the Menu key. Its *Favorite* and *Suggest less* rows are `controls/OpinionMenuRow`, which
`TrackTable` uses too, and the heart in `PlayerBar` is the same opinion (`feedbackVM`).
Statistics (`statsVM`) shows a week,
month, year or all time in charts, and leads to the Listening history page, with
paginated plays and JSON export. Session queue entries retain their origin and
intent across restarts; the weekly recap on Home also reports open and focus time.
