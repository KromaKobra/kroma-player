# Nocturne component directory

Reusable QML lives in folders named for its responsibility. Complete pages live
in `../views/`, grouped by feature. `../main.qml` composes the window, shell,
and destinations. The `../Nocturne/` module is the Quilt theme and nothing
else; see [its guide](../Nocturne/README.md). The `../App/` module owns the listener's choices
(`Appearance`, `ViewPrefs`, `Session`), formatting, selection, clipboard and
input helpers.

| Folder | Contents |
| --- | --- |
| `artwork/` | `CoverArt`, `CornerMask` |
| `charts/` | `BarChart`, `HourGrid` and `RankedBars`, drawn from rectangles. `ChartMarks` is what the first two share: pointing, the keyboard and the tooltip |
| `chips/` | `EntityChips`, artist/album pickers, `ChipStack`, `ContributorChips` |
| `controls/` | `ElasticResizeHandle`, `CheckRow`, `InfoRow`, `EmptyGlyph`, menu items (`ActionMenuItem`, `MenuHeading`, `PanelMenuRow`, `PinMenuRow`), `ViewHeader`, `Toast` |
| `docking/` | The panels: `DockShell` (what each shows, arranging, undo, session), `PagePanel` (one of them), `PanelChrome` and `PagesMenu` (its heading and menus), `DropGuides` (what is drawn during a drag), `ClosingPanel` (one that has closed, while the others close over it), `BrowsePage` (an extra record), `WorkspaceStore` (named workspaces), `Panels.js` (where a page opens), `Layouts.js` (what a saved layout may hold, and the built-in ones) and `Workspace.js` (names, icons and kinds of page) |
| `dialogs/` | Shared prompts and playlist, backup, export, consent, update dialogs, `WorkspacesDialog` |
| `editing/` | `EditRow` (a label beside its field, or above it when narrow) and the rows built on it, external IDs, album split/unify dialogs |
| `home/` | `HomeGrid` (places and drags the widgets), `HomeWidget` (the card around one), `HomeGallery` (the ones to add), and what is inside them, all built on `HomeContent` |
| `importing/` | Import sources, split button, status legend, scan options dialog |
| `library/` | Collection grids/lists, cards/delegates, detail hero, badges, display options, `PlaylistActions` (one playlist's menu and dialogs) |
| `playback/` | Player bar, seek/volume, `LyricsPane` with its reader, its two editors and its menu, `ArtworkPane`, equalizer, focus handle |
| `search/` | `SearchChip`, `FilterPopup`, `TopMatches`, `SearchMessage`, and `Filters.js` (all filter wording) |
| `settings/` | Searchable setting controls, page/tab layout, vault move guide |
| `shell/` | Commands (`RouteScope`), routing (`LiveRoutes`), the pages (`PageCatalog`), title bar tools, navigation/history, sidebars/details, `WorkspaceActions` (the workspace menu and its dialogs) |
| `statistics/` | `StatTile`, `StatsCard` and `StatsListDialog`, for the Statistics page. Home uses `StatsCard` for its notices |
| `tracks/` | Track table/delegates, column layouts/header/catalog, status cell, skeletons |

Keep a component with the feature that owns its behavior. A dialog used only by
metadata editing belongs in `editing/`; a generally reusable confirmation belongs
in `dialogs/`. Shared collection geometry belongs in `library/`, while track
selection, row gestures, and column arithmetic belong in `tracks/`.

Import Quilt under a name: `Quilt.Style as S` for the theme, parts and icons,
and `Quilt.Controls as C` for buttons, fields, labels and the rest. Import `App`
for the app's singletons and helpers. Never import `Nocturne`: a component
takes `readonly property S.ThemeInstance theme: S.ThemeScope.instance`, reads
Quilt's roles (`theme.palette`, `theme.type`, `theme.metrics`, `theme.motion`),
draws a surface with states as an `S.Part` with a `name` and a `kind`, and
writes text as a `C.Label` with a `textStyle`. `tests/test_theme_guards.py`
holds these rules. Types in the same directory resolve
automatically; import other component directories explicitly when using their
types. For example, `tracks/TrackTable.qml` imports `../artwork` for cover art
and `../library` for shared collection layouts. Views import the component groups
they use, and components never import views. There is no umbrella component
import or forwarding wrapper to maintain.

Keep JavaScript helpers beside their consumers: `tracks/TrackColumns.js` defines
the column catalog, and `importing/ImportSources.js` defines offered sources.
Resolve relative assets from the QML file's directory. `shell/NavigationTools.qml` uses
`../../assets/icon.png`; image-provider URLs remain independent of file location.

Packaging collects this whole tree, so a moved file needs no build change. Track
it in git: `scripts/smoke-quilt` compares a packaged build with the tracked files
and fails on one that is missing. Match upper and lower case exactly in imports.
Windows forgives a mismatch and Linux does not.
Moving files does not add visual objects, loaders, or forwarding components;
existing component bodies, delegates, caches, and shared mask ownership remain
the same.

See [the settings guide](settings/README.md) when adding controls or settings pages.

`controls/PanelMenuRow` offers `Open in new panel` for an artist, album or playlist.
It hides itself when `BrowsePanels.available` is false. Any
menu can hold one, because it reaches the dock through that singleton.

`ArtistView`, `AlbumView` and `PlaylistPage` take the record they show as a
property. `docked` marks an extra one, made by `BrowsePage`: the header is compact and
*Open full page* leads to the page that can also repair and reorder. Read the record from that property in these three, and not
from `artistVM`, `albumVM`, `albumTracksVM` or `playlistTracksVM`.

`controls/PinMenuRow` offers `Pin to sidebar` for one unpinned library item.
It reads cached `pinsVM.items` to update visibility without querying on hover.
`pinsVM.pin(type, id)` appends a shortcut, `unpin(type, id)` removes it, and
`isPinned(type, id)` checks membership. Types are `track`, `album`, `artist`,
and `playlist`; IDs are library integers. Items expose `contentType`,
`contentId`, `title`, `subtitle`, and `coverHash` in persistent pin order.
`shell/NavRail` renders these through its `pinModel`, hides the empty section,
and emits `pinActivated(type, id)`. The window plays track shortcuts and opens
collection shortcuts. Sidebar context menus offer `Unpin from sidebar`.
The `sidebar_pins` table keeps only order and exclusive foreign-key references,
so metadata stays live and owner deletion cascades its shortcut away. Reads
are batched by content type; library events coalesce into one refresh per turn.

Library entries share `LibrarySelection` (click/modifier/range selection),
`LibrarySelectionBackground` (empty-space deselection in pooled lists and grids),
`LibraryCard` (list/grid presentation), `LibraryPlayButton` (artwork overlay or
corner control), and `LibraryCollectionMenu` (selection snapshots and actions).
`SongTile` and the collection delegates only map roles and navigation signals.
`LibraryEntityView` owns collection selection, menus and table geometry;
`LibraryCollectionView` owns the single pooled layout and scroll restoration.
Grid artwork uses the shared small spacing token. `LibraryGrid` caches selected
row positions through one batched model call per selection or structural change;
`LibraryCard` joins the fill and squares corners along selected physical neighbors.
Column changes recompute adjacency from the cache, and scrolling performs no
selection queries. Diagonal entries and entries across row boundaries stay separate.
`LibraryReflow` keeps grid layout changes continuous with interruptible, critically
damped translation and scale springs. The grid commits geometry once; animation
does not relayout content or resize artwork masks each frame. Only visible entries
animate, and initialization, pooling and Reduce motion reset presentation in place.
Collection tables reuse the track column header/catalog/layout with separate
`artistCollection`, `albumCollection`, and `playlistCollection` preference keys.
Index, artwork and name remain pinned; data columns can sort, resize, move and hide.

A chart is one stop for Tab. The arrow keys, Home and End move between its marks, Enter
or Space picks one, and what it stands for shows in a tooltip however it was reached. A
new chart built on `ChartMarks` gives it `markAt()`, `boxOf()` and `readingOf()`. Say in
`readingOf()` everything the mark shows, since a screen reader has only that.

`tracks/RowDivider` puts a heading in the gap above one row of a `TrackTable`. Give
it the `table`, the `row`, a `text` and whether it is `shown`. It follows its row when
the list scrolls or the rows move. The table opens the gap: its `gapsFor` is a function
that returns the rows with a heading, in ascending order. It is given a drag that has
not been let go (`{rows, to}`), or null for the list as it is. A click on a gap clears
the selection, like any empty part of the list.

## Dragging tracks

| Part | Job |
| --- | --- |
| `tracks/TrackGestures` | The one drag handler of a `TrackTable`. Decides whether a drag selects or carries |
| `App/TrackDrag` | What is being carried, anywhere in Kroma. `carried` is null when nothing is |
| `tracks/CarriedTracks` | The covers under the pointer, and handing them to the desktop. Every window has one |
| `tracks/TrackDrop` | A place that takes tracks, with an outline |
| `tracks/DropScroll` | Scrolls a view while tracks are held near its top or bottom |

To make **a list** take tracks, set `takesTracks` on its `TrackTable`. Its model needs
`insertEntriesAt(entries, to)`, which returns how many were added, and `moveRows(rows, to)`.
If the list has gaps, set `landsUnderGap` too, a function that says whether tracks put down
at a heading go under it. It is given `{row, rows, to}` for tracks that move within the list
and `{row, count, to}` for others. `tracksSkipped(added, asked)` is emitted when some were
there already.

If tracks from elsewhere cannot go to every row, set `insertRowFor`, a function from the row
they are held at to the one they go to, which may be further up. The table then keeps the line
there and tints the part it closes. `insertHint` is what a label says once that is out of view.
The queue uses both to put them in *Up next*.

To make **anything else** take them, lay a `TrackDrop` over it and add the tracks in
`onDropped`. `TrackDrag.addTo(playlistId, name, carried)` puts them at the end of a playlist
and returns the message to show. In a view that scrolls, put a `DropScroll` over the view. A
control that lights up under the pointer should have `hoverEnabled: !TrackDrag.carried`, so
that only what takes tracks reacts to them.

A new kind of window needs a `CarriedTracks`, or tracks picked up in it cannot be seen and
the others do not know that there is another window to go to.

## Playing from a list

`TrackTable.activationAction` defaults to `"play"`; Songs sets it to `"edit"`.
`playsAsCollection` says that playing a row plays the list from there on. It is off by
default, and on for the Songs, album, artist and playlist pages. It also puts *Play from
here* and *Play only this song* in the right-click menu in place of *Play now*. A
selection of several rows always plays by itself. Only turn it on for a list whose rows
are all tracks in the library.
Collection detail tables supply `sourceType`/`sourceId` so playback entries retain
provenance without tying the playing highlight to a loaded detail page.

The collection models expose stable-ID selection (`uidAt`, `selectedUids`,
`selectedRows`, `setSelectedExclusive`, `setSelectedMultiple`, `clearSelection`)
and `playbackEntries(entityIds)`, returning `{id, sourceType, sourceId}` in display
order with overlapping tracks deduplicated. `playerVM.playEntries` preserves the
queue; `playCollection` replaces the album or list being played and keeps what was
added by hand. `TrackTable.playAll(shuffled)` and `playFrom(row)` call it with the
whole list.
`queueVM.insertNextEntries` and
`appendEntries` preserve source metadata. `currentSourceType`/`currentSourceId`
describe the loaded track, including while paused; the saved queue keeps both.
Album collection roles add `totalDuration`, `primaryArtists`, and `releaseDate`;
artists add `totalDuration`. Durations are seconds. Primary artists are majority
contributors, falling back to everyone tied for the largest share; release date
is temporarily taken from the first track with a known date in album order.
