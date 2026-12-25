# View model reference

Read this if you are changing QML that reads from Python, or a view model that
QML reads.

**Prerequisites:** [Containers](architecture/02-containers.md#the-interface-ships-with-the-application).
[viewmodels](architecture/03-components/viewmodels.md) covers how these objects
are built. This document covers what each one means to the QML that uses it.

Nothing here is a public interface. The QML under `gui/` ships with the Python
it calls, so either side can change as long as both change together, and there is
no version number between them. What stays worth writing down is the meaning:
which values are live, what a slot refuses and why, and which rules belong to
the backend so that no view has to repeat them.

## Contents

1. [What the application provides](#what-the-application-provides)
2. [Track lists](#track-lists)
3. [Object reference](#object-reference)
4. [Working rules](#working-rules)

---

## What the application provides

### Context objects

Every one of these is a global in every QML file loaded into the main window. No
import is needed. `CONTEXT_PROPERTIES` in `app/main.py` is the list.

| Object | Purpose |
|---|---|
| `homeVM` | The Home page: its widgets, how they are arranged and what is in them |
| `statsVM` | The Statistics page: totals, charts and rankings for a week, a month, a year or all time |
| `feedbackVM` | Favorites and *Suggest less*: the current song's heart, and the songs of a menu |
| `activityVM` | Listening history, private sessions and diagnostics |
| `playerVM` | Playback: transport, position, volume, current track |
| `artworkPaletteVM` | Asynchronous cover colours for artwork-following themes |
| `loudnessVM` | How loud the playing song is along its length |
| `levelingVM` | Playing every song at the same loudness |
| `queueVM` | The play queue (list model) |
| `historyVM` | Play history (list model) |
| `searchVM` | Library search (list model) |
| `sourceVM` | The track sources plugins add, and the rows they answer with (list model) |
| `playlistsVM` | All playlists (list model) + playlist mutation |
| `playlistTracksVM` | Tracks of one open playlist (list model) |
| `sidebarVM` | Formatted metadata for the selected or playing track |
| `pinsVM` | Ordered, persistent sidebar shortcuts for library content |
| `lyricVM` | Lyrics for the playing track |
| `lyricTimingVM` | The timings of one track's lyrics, while someone changes them |
| `importVM` | Local file, CSV and plugin-source import (list model) |
| `settingsVM` | Keep anything the interface wants to remember |
| `libraryVM` | The field catalog, and where the vault is |
| `backingVM` | Having a plugin make instrumentals (list model) |
| `editVM` | Editing one track's metadata |
| `artistsVM` | Every artist (list model), and artist lookup |
| `artistVM` | The artist whose page is open: its identity, and repairing it |
| `artistEditVM` | The artist being edited |
| `albumsVM` | Every album (list model), and album lookup |
| `albumVM` | The album whose page is open: its identity, and repairing its artwork |
| `albumEditVM` | The album being edited |
| `albumTracksVM` | One open album's tracks, in its running order (list model) |
| `exportVM` | Copying tracks out of the library to a folder on disk |
| `backupVM` | Replicating the whole vault to a second location, incrementally |
| `pluginsVM` | The plugins: installing, turning on (with their terms), settings, order — and every slot a plugin fills |
| `dependenciesVM` | Whether the external programs Kroma and its plugins need are installed, and whether any is too old |
| `updatesVM` | Whether a newer Kroma Player has been released, and installing it |

And five QML *types*, which a view creates for itself, as many as it likes:

| Type | Purpose |
|---|---|
| `TrackQuery` | A sorted, filtered view of the library |
| `LibraryArtist` | One artist's name and portrait, read-only |
| `LibraryAlbum` | One album's name, sleeve and credits, read-only |
| `AlbumTracks` | The tracks of one album, in its own order |
| `PlaylistTracks` | The tracks of one playlist, in its own order |

Three more in the same module handle input: `WheelForwarder`,
`ScrollGestureController` and `Pointer`, from `app/gui/`.

See [Declaring your own lists](#declaring-your-own-lists) and
[Declaring your own pages](#declaring-your-own-pages).

### Image providers

| URL | Returns |
|---|---|
| `image://cover/<hash>` | Album art from the artwork cache. `<hash>` comes from the `coverHash` role or `playerVM.current_track_cover_hash`. |
| `image://localart/<path>` | Art embedded in a local audio file, for import previews. `<path>` comes from the `coverFilePath` role. |
| `image://plugin/<id>/<file>` | A picture a plugin ships — the `iconUrl` the plugin members hand out. Never build one in QML. |

Always set `sourceSize` on cover images — it selects the cached thumbnail tier
(128 px for rows, 512 px for now-playing) instead of decoding the master. Use
`asynchronous: true` so decoding stays off the UI thread.

```qml
Image {
    source: model.coverHash ? "image://cover/" + model.coverHash : ""
    sourceSize.width: 40
    sourceSize.height: 40
    asynchronous: true
    cache: true
}
```

Online search results have no cached artwork. They expose a remote `coverUrl`
instead; use it as a fallback, and Qt will fetch it into its in-memory cache:

```qml
source: model.coverHash ? "image://cover/" + model.coverHash
                        : (model.coverUrl || "")
```

---

## Track lists

Six objects are `QAbstractListModel`s and can drive any `ListView`,
`TableView`, `GridView`, or `Repeater` directly:

`queueVM` · `historyVM` · `searchVM` · `sourceVM` · `playlistTracksVM` · `importVM` ·
`playlistsVM`

### Roles

All five *track* list models share one role set. Access roles by name in a
delegate; never by number.

| Role | Type | Notes |
|---|---|---|
| `trackId` | int | Library id. Absent/`0` for online results not yet downloaded. |
| `uid` | int | Per-row instance id. **This is the selection key, not `trackId`** — the same track can appear twice in a queue. |
| `isSelected` | bool | Backend-tracked selection state. |
| `title` | string | |
| `artist` | string | |
| `album` | string | |
| `duration` | int | Seconds. |
| `bpm` | | |
| `key` | string | Musical key, e.g. `C`, `Am`, `F#m`. |
| `genres` | string | Comma-separated. |
| `date` | int | Release date as `YYYYMMDD`; `00` fills unknown month/day. |
| `stashedDate` | | When the track entered the library. |
| `isrc` | string | |
| `externalIds` | map | The ids an **enabled** plugin declares, as `{"provider:kind": value}`. An id whose plugin is off is still on the track and absent here. |
| `externalUrl` | string | Where the row's own id points, from the declaring plugin's link template, or `""`. |
| `sourceLabel` | string | What that id's source is called, as the plugin names it — for a SOURCE column. |
| `coverHash` | string | Key for `image://cover/`. |
| `coverUrl` | string | Remote art URL — online search results only. |
| `notFound` | bool | Import only: a plugin was asked to identify this file and found nothing. |
| `coverFilePath` | string | Import only: key for `image://localart/`. |
| `isDownload` | bool | Import only: this row is **fetched** (a CSV row, a pasted link) rather than filed from a file already on the machine. One import list holds both, so this is the row's own answer — never the page's. |
| `importState` | string | Import only: what this row *is*, in one word — see below. The single classification; do not re-derive it. |
| `sourceFormat` | string | Import only: the row's container format, lower-case and dotless (`opus`, `flac`), or `""` for a row with no file. |
| `rowKind` | string | `"track"`, `"artist"`, `"album"` or `"playlist"`. Search only, and only when `kind` asks for them — see below. |
| `artistId` | int | Artist rows only. |
| `artistName` | string | Artist rows only. |
| `artistImageHash` | string | Artist rows only: key for `image://cover/`, same cache as album art. |
| `artistTrackCount` | int | Artist rows only. |
| `albumId` | int | Album rows only. |
| `albumName` | string | Album rows only. |
| `albumCoverHash` | string | Album rows only: key for `image://cover/`. Not `coverHash`, which is read off a `tracks` row an album has not got. |
| `albumTrackCount` | int | Album rows only. |
| `albumIsComplete` | bool | Album rows only: this album holds the whole release — see [`albumsVM`](#albumsvm--every-album). |
| `playlistId` | int | Playlist rows only. |
| `playlistName` | string | Playlist rows only. |
| `playlistCoverHash` | string | Playlist rows only: key for `image://cover/`. |
| `playlistTrackCount` | int | Playlist rows only. |
| `matchHint` | string | Search only: `"similar"` on a row found by correcting the spelling of what was typed, `""` otherwise. |

### Rows that are not tracks

Four kinds of row in a track list are not library tracks, and they are told
apart the same way: their `trackId` is null.

A **web search result** is a track that is not in the library yet. An **artist
row**, an **album row** and a **playlist row** are not tracks at all. All of
them serve their values from the row rather than from the database, which is
why the fields above exist.

Branch on `rowKind`, never on a missing `trackId` — a web result has no track id
either and is emphatically a track. `rowKind` is `"track"` for every row of every
list that is not a search asking for something else, so a delegate can read it
unconditionally.

An artist, album or playlist row also mirrors its name onto `title` and its picture onto
`coverHash`, so a delegate that has never heard of `rowKind` draws something
sensible rather than a blank row. A delegate that has heard of it should draw the
artist's portrait **round** and the album's sleeve **square**: that is the whole
visual difference between a person and a record, and every other list leans on it
too.

**Name rows only appear if you ask for them.** See `searchVM.kind`.

To walk a model imperatively — for range selection, say — use the accessor
slots rather than `data(index, role)`:

```qml
for (let i = 0; i < listVM.rowCount(); i++) {
    let uid = listVM.uidAt(i)        // → int, or undefined
    let tid = listVM.trackIdAt(i)    // → int, or undefined for web rows
}
```

Role numbers are an internal detail. Code that hardcodes `Qt.UserRole + 15`
breaks silently the day a role is inserted.

### `selectionChanged`

Every track list model except `importVM` carries this signal. It fires whenever
the selection moves — including when the view did not move it.

That second case is the one worth designing for. A view that mirrors the
selection locally (worth doing: a JS `Set` of uids repaints faster than a role
does) has to treat the mirror as a cache, because playback edits the real thing
behind its back. Reordering the queue does not fire it; playing a track through,
skipping with Next, stepping back with Previous, deleting a track and re-running
a search all do.

```qml
Connections {
    target: listVM
    ignoreUnknownSignals: true      // importVM has no such signal
    function onSelectionChanged() { mySelectedUids = new Set(listVM.selectedUids()) }
}
```

Re-read on every firing, whether or not the list is on screen — an off-screen
list whose queue advanced is stale the moment it comes back. Guard *reporting*
the selection onward (to `sidebarVM`, say) on visibility instead, so a track
finishing in the background cannot overwrite what the visible list has selected.

Not every value a row holds is a role. A row a plugin source answered with
also carries a master artwork URL and a release date, neither of which the table
above can reach — the first has no field at all, the second is not spelled
`date` on such a row. Both come from
[`sourceVM.sourceRow(uid)`](#sourcerow--the-row-itself), which hands the whole
row over.

### How rows load

A track list holds an ordered vector of track ids. Row *data* is read only
because something tried to paint it.

There is nothing to set up. When a delegate binds `title`, the model notices that row's title
is not loaded, fills a page of rows around it, and repaints. When it binds
`bpm`, the same happens for `bpm`. Fields no delegate ever reads are never read
from the database at all.

Two consequences worth knowing:

- **The first read of a row returns an empty value.** Not an error — the value
  arrives a moment later via `dataChanged`, which the delegate is already
  bound to. Do not treat a blank field on first paint as "no data".
- **Opening a list is cheap regardless of size.** A 50,000-track library
  resolves to a count and a scrollbar in one query. `count` is correct
  immediately.

There is an optional `setVisibleRange(first, last)` slot. Call it whenever the
view scrolls — on every change of scroll position, not on a timer, and without
throttling it to page boundaries.

It is still optional for *correctness*: `data()` drives loading on its own, and
a view that never calls it still fills in. But it does two
things, and the second one matters on a long list.

The first is to warm pages slightly ahead of paint, so columns are
filled rather than blank by the time a row is drawn.

The second is that it tells the model where the viewport actually *is*. Without
that, the model cannot distinguish the rows you have landed on from the
thousands a scrollbar drag went past on the way, so it reads all of them —
every page crossed, on the UI thread, for the length of the gesture. With it,
a fast drag reads once, when it stops. The model also infers from the distance
between two consecutive calls whether the list is being read or swept, and
defers briefly during a sweep; that is why sampling or rounding the values you
report will make ordinary scrolling look like a jump and needlessly delay its
data.

A view that skips this slot forfeits that and nothing else.

### Declaring your own lists

`queueVM` and `historyVM` exist because the queue is application state. Any
*view* of the library is the QML's to define:

```qml
import Kroma.Library 1.0

TrackQuery {
    id: browse
    filters: [{ field: "artist", op: "contains", value: search.text }]
    sortField: "title"
    sortAscending: true
}

ListView { model: browse }
```

Declare three of them for three panes, or one per album, or none. `TrackQuery`
is an ordinary `QAbstractListModel`, so it drives a `ListView`, `TableView`,
`GridView`, `Repeater` — whatever you are building.

| Property | Type | |
|---|---|---|
| `filters` | list | `{field, op, value}` objects, AND-ed together — the same vocabulary as `searchVM.filters` |
| `sortField` | string | A field key, or `""` for insertion order |
| `sortAscending` | bool | |
| `count` | int | Rows matched |

Slot `refresh()` re-runs the query. Field keys come from `libraryVM.fields` —
see below — and the operators each one accepts are in `app/search/search_query.py`. A
filter that is not valid is dropped rather than emptying the list.

The operators are one set for every field — `eq ne gt gte lt lte between
contains notContains startsWith anyOf noneOf known unknown last` — and each
field takes the ones that make sense for it. Three rules worth knowing:

- **A comparison never matches a missing value.** `{field: "bpm", op: "lt",
  value: 100}` does not include tracks with no BPM; ask for those with
  `op: "unknown"`. An exclusion (`noneOf`, `notContains`) is satisfied by
  absence.
- **A date is a span.** `"2024"`, `"2024-06"` and `"2024-06-15"` are a year, a
  month and a day, and a track matches only when it certainly qualifies:
  `{field: "date", op: "gt", value: "2024"}` is 2025 onwards. `between` takes
  `[from, to]`; `last` takes `{n, unit}` with `unit` `days`, `weeks` or
  `months`.
- `anyOf` / `noneOf` take a list. Values inside one OR; filters AND.

Some filter fields are **not** in the column catalog: `artistId`, `albumId`,
`playlistId`, `hasLyrics`, `hasArtwork`.

```qml
TrackQuery {
    filters: [{ field: "artistId", op: "eq", value: artistVM.artistId }]
    sortField: "date"
    sortAscending: false
}
```

It is absent from `libraryVM.fields` on purpose rather than by oversight. A track
credits a *set* of artists, so there is no scalar for a delegate to read or for a
list to sort by — it is a filter and nothing else. Two of them AND-ed means
"credits both of these artists".

This is the whole of what an artist page needs: no artist-specific list model, no
new paging, no new selection. The artist page is this query and a
`TrackTable`.

`trackIds()` hands back every library id the list holds, in display order, which
is what "play all of this" wants:
`playerVM.playCollection(browse.trackIds().map(id => ({id: id})), -1, false)`.
Rows that are not library tracks — a web result, an unstashed import candidate —
are skipped. Every list model has it, not just `TrackQuery`.

### Declaring your own pages

`artistVM`, `albumVM`, `albumTracksVM` and `playlistTracksVM` each hold the one
record that is open. Four types give you the reading half of that for any number
of records at once, for two artists side by side or a page per tab:

```qml
import Kroma.Library 1.0

LibraryArtist { id: artist; artistId: 12 }
TrackQuery { id: songs; filters: [{ field: "artistId", op: "eq", value: artist.artistId }] }

AlbumTracks { id: album; albumId: 7 }        // albumTracksVM, for album 7
PlaylistTracks { id: mix; playlistId: 3 }    // playlistTracksVM, for playlist 3
```

| Type | Set | Read | Signal |
|---|---|---|---|
| `LibraryArtist` | `artistId` | `hasArtist`, `name`, `imageHash`, `needsAttention`, `identifiedLabel`, `identifiedIcon` | `artist_changed` |
| `LibraryAlbum` | `albumId` | `hasAlbum`, `name`, `coverHash`, `isComplete`, `needsAttention`, `identifiedLabel`, `identifiedIcon`, and the slot `contributingArtists()` | `album_changed` |
| `AlbumTracks` | `albumId` | everything [`albumTracksVM`](#albumtracksvm--one-open-album) has | `album_changed` |
| `PlaylistTracks` | `playlistId` | everything [`playlistTracksVM`](#playlisttracksvm--one-open-playlist) has | `playlist_changed` |

The members have the names the single objects use, so one page component can be
given either. Each instance has its own selection. They share the row cache, so
a second list costs its ids and not a second copy of the rows.

**They follow the library.** A change made anywhere reaches every instance. When
the record is deleted, `hasArtist`, `hasAlbum` and `hasPlaylist` become false, a
`PlaylistTracks` also sets `playlistId` to `-1`, and the lists empty. An id that is later given to a new record does
not bring the old page back. A missing id is the same as a deleted one, so you can
restore a saved id without checking it first.

**They do not edit.** There is one editor for each kind of record, `editVM`,
`artistEditVM`, `albumEditVM` and `playlistEditVM`, and two unsaved versions of one
record could overwrite each other. Send the user to that editor. Reordering and removing rows in `AlbumTracks`
and `PlaylistTracks` is the exception, because it is written as it happens.

Declare them inside the component that uses them. They stop listening and give up
their data when QML destroys them, and no call is needed.

### Columns are yours

There is no column system in the backend. Column order, widths, labels,
colours, which cells are draggable — all of that is a decision about how the
interface looks, so it lives in the QML.

What the backend supplies instead is the **field catalog**: what exists,
and what type it is.

```js
libraryVM.fields   // [{ key: "bpm", type: "int", sortable: true, filterable: true }, ...]
```

`key` is the role name to read in a delegate, and the value to pass as
`TrackQuery.sortField` or as a filter's `field`. `type` is one of `string`,
`int`, `bool`, `seconds`, `yyyymmdd` — enough to decide how to render. It does not
say which operators a filter on the field may use; those come from the filter
vocabulary.

Notice what is *not* there: no label, no width, no colour. A field is called
`bpm`; whether the header says "BPM" or "Tempo" is the QML's business.

Draggable, resizable, toggleable columns are entirely QML — see
`gui/components/tracks/TrackColumns.js` and
`gui/components/tracks/TrackColumnLayout.qml`.

---

## Object reference

Properties are read-only unless marked **(writable)**. Slots are callable as
QML methods. Signals are received with `Connections { target: … }`.

Slots whose names begin with `_` are internal worker callbacks. They appear in
Qt's metaobject — never call them from QML.

### `homeVM` — the Home page

What each shelf holds and why is in [Activity](architecture/03-components/activity.md).

| Property | Type |
|---|---|
| `widgets` | list model of the widgets on Home, from the top. See below |
| `reasons` | map from a shelf's name to `{id: sentence}`, for songs and for the album. The ids are strings |
| `played` | map like `reasons`, with `true` for each song played today. Only for `picks`, which keeps them |
| `week` | map — `days`, a list of seven `{label, name, ms, state, day}` ending with today, `ms` for all of them, and `change` against the seven before if `compared` |
| `hours` | list of 168 numbers of milliseconds over the last 4 weeks, from midnight on Monday |
| `explored` | map — `played`, `total` and `unplayed` songs, and `since` |
| `artists` | list of `{title, coverHash, listenedMs, share, available}`, the last 4 weeks |
| `recap` | map — the last complete week, or empty when there is too little to summarise |
| `libraryCount` | int — the songs that can be played |
| `state` | string — `"ready"`, or `"error"` with the reason in `activityVM.status` |
| `trackingSince` | string — a date, or `""` |

| Slot | Effect |
|---|---|
| `tracks(name)` | The list model of a widget with songs |
| `cards(name)` | The list model of a widget with albums, artists and playlists: `id`, `kind`, `title`, `subtitle`, `coverHash`. `album_today` has one row |
| `setActive(bool)` | Whether Home is showing. Widgets are only built while it is |
| `setHeld(bool)` | Whether the pointer or the keyboard is on the page. Until it leaves, new plays change nothing that could move |
| `markSeen(name, id)` | A suggestion has been on screen for long enough to be read. Saying it again does nothing |
| `refresh()` | Rebuild now, and show it at once |
| `playTrack(name, row)` · `playCard(name, index)` · `playRecapTrack(row)` | Play one thing |
| `playShelf(name)` · `playUnplayed()` · `shuffleAll()` | Play all of a shelf, 50 unplayed songs drawn at random, or the whole library shuffled |
| `openCard(name, index)` · `openArtist(index)` | Emits `open_requested` |
| `continueListening()` | Resume the current track |

Signals: `changed`, `open_requested(kind, id)`. The backend does not navigate: the
QML opens the artist, album or playlist.

**`homeVM.widgets`** has a row for each widget, with the roles `name`, `title`, `about`,
`kind`, `size` (`"half"` or `"full"`), `resizable` and `filled`. A widget that is not
filled has nothing to show. One that moves keeps its row, so its delegate and the
keyboard focus in it stay.

| Property | Type |
|---|---|
| `arrangement` | list of `{name, size, filled}`, for working out where each one goes |
| `addable` | list of `{name, title, about}`, the widgets that are not on Home |
| `arrangedByHand` | bool — whether there is anything to reset |
| `saved` | what to keep, or null when Home is as it comes |

| Slot | Effect |
|---|---|
| `restore(saved)` | The arrangement of last time. Call it before `homeVM.setActive(true)` |
| `move(name, to)` · `resize(name)` · `hide(name)` · `add(name)` · `reset()` | Arrange. `add` puts it at the end |

`edited` says when to keep `saved` again. The page keeps it in `ViewPrefs.homeWidgets`.

### `statsVM` — the Statistics page

What each number means is in [Activity](architecture/03-components/activity.md#statistics).
Times are in milliseconds.

**Which days it is about:**

| Property | Type |
|---|---|
| `range` | string — `"week"`, `"month"`, `"year"` or `"all"`. Change it with `setRange()` |
| `title` | string — the days shown, like `"December 2026"` |
| `canGoBack` · `canGoForward` | bool |
| `focus` · `focusTitle` | int, string — the bar everything but the timeline is about, or `-1` and `""` |
| `state` | string — `"loading"`, `"ready"`, `"unavailable"` or `"error"` |
| `message` | string — why there is nothing to show, for the last two |
| `empty` | bool — nothing was played in these days |
| `clearedBefore` | string — a date, if older detail was cleared, or `""` |

| Slot | Effect |
|---|---|
| `setActive(bool)` | Whether the page is showing. It is only read while it is |
| `setRange(kind)` · `step(by)` · `showLastWeek()` · `showDay("YYYY-MM-DD")` | Another period. The last one is a week with that day chosen |
| `selectBar(index)` · `clearFocus()` | One bar on its own. The same bar again goes back to all of them |
| `refresh()` | Read it again now |

**What it shows:**

| Property | Type |
|---|---|
| `totals` | map — `listened_ms`, `plays`, `skipped_early`, `left_partway`, `different`, `once`, `first_plays`, `days` |
| `change` | map — `{ms, range}`, more or less than the same days of the period before, or empty |
| `timeline` · `unit` | list of `{label, name, ms, state}`, and `"day"`, `"month"` or `"year"`. A `state` of `"before"` or `"future"` has nothing to show |
| `starts` · `shuffle` | list of `{key, name, ms, percent}`, and map `{on_ms, known_ms}` |
| `hours` · `dayNames` · `hourNames` · `busiest` | 168 numbers from midnight on Monday, what to call them, and a sentence |
| `years` · `undatedMs` | list of `{name, label, ms}` by release year, and the time with no year |
| `genres` | rows as in `ranking`. Empty while most listening has no genre |
| `explored` | map — `{played, total, since, unplayed}` |
| `suggestions` | list of `{title, seen, played, finished, percent}`, one for each widget that suggests. `finished` is `-1` for the album |

**Most played, and the lists:** `rankedKind` **(writable)** is `"artists"`, `"songs"` or
`"albums"`, and `rankedBy` **(writable)** is `"time"` or `"plays"`. `ranking` holds the
first eight of `rankingCount` as `{title, subtitle, coverHash, listenedMs, plays, share,
kind, available}`. `share` is of the first one. A deleted item stays, with `available`
off.

`showRanking()`, `showYear(index)`, `showGenre(index)` and `showHour(weekday, hour)`
fill `list`, a list model with the fields above as roles, along with `listTitle`,
`listNote` and `listPlayable`. `list_ready` follows, and `list_closed` when what it
showed has been cleared.

`activateRanked(index)` and `activateRow(row)` play a song, or emit `open_requested`
for an artist or album. `playRanking()`, `playList()` and `playUnplayed()` play many.

Signals: `changed`, `list_ready`, `list_closed`, `open_requested(kind, id)`.

### `feedbackVM` — favorites and *Suggest less*

A song has one opinion at most: `"favorite"`, `"less"` or `""`. They are part of the
library, so clearing history leaves them alone.

| Property | Type |
|---|---|
| `currentFavorite` | bool — whether the current song is a favorite |
| `revision` | int — changes with every opinion. Read it in a binding that calls `opinionOf()`, so that it runs again |

| Slot | Effect |
|---|---|
| `toggleCurrentFavorite()` | The heart in the player bar |
| `opinionOf(ids)` | The opinion all of these songs share, or `""` |
| `setOpinion(ids, opinion)` | Give them one. `""` takes it back |

Signals: `current_changed`, `opinions_changed`, `error(message)`.

### `activityVM` — listening history and diagnostics

**What is recorded:**

| Property | Type |
|---|---|
| `enabled` | bool, **writable** — off pauses recording and keeps what is there |
| `privateSession` | bool, **writable** — never saved, so it is off at every launch |
| `retentionDays` | int, **writable** — `0` for ever, `90`, `365`, `730` or `1825`. Anything else is ignored |
| `available` · `status` · `trackingSince` | bool, string, string |
| `busy` · `error` | bool, string — a clear or a change of retention is running, and why the last one failed |
| `explainerDismissed` | bool — `dismissExplainer()` sets it |

`clearHistory(period)` takes `"hour"`, `"today"`, `"week"` or `"everything"` and
cannot be undone, so confirm first. `clear_finished(message)` follows once it is
written.

**The history page:** `historyModel` lists finished plays, newest first, with the
roles `playKey`, `trackId`, `title`, `artist`, `startedAt`, `when`, `localDay`,
`listenedMs`, `outcome`, `contextKind`, `contextTitle`, `intent` and `removed`. A
deleted track stays in the list with `removed` set and cannot be played.
`setHistoryActive(bool)`, `refreshHistory()`, `loadMoreHistory()` and
`playHistoryRow(row)` drive it, and `historyLoading`, `historyHasMore` and
`historyError` say how it stands. `exportHistory(destination)` writes a `.json`
file while `exportBusy` is true, then emits `history_exported(path)`.

**Diagnostics:** `diagnosticsEnabled` **(writable)** is independent of `enabled`.
`recentProblems` is a list of `{at, kind, ok, detail}`, newest first.
`refreshProblems()` re-reads it, `clearDiagnostics()` empties it, and
`copyDiagnosticReport()` puts a report on the clipboard and emits
`diagnostic_report_copied`.

### `artworkPaletteVM` — cover colours

Set the writable string `coverHash` to a cached cover hash (usually
`playerVM.current_track_cover_hash`), or `""` to clear it. The read-only map
`palette` updates asynchronously and contains `a`/`b` accents for dark mode
and two pairs for light mode: `la`/`lb` for fills and `ia`/`ib` for words and
icons. These preserve the dominant artwork hue while adjusting luminance. Use dark
ink on `a`/`b` and `la`/`lb`. `ia`/`ib` are deep enough to read on a light page.

An empty map means no artwork, a pending extraction, or unreadable artwork;
use the theme's own colours. Results are cached by cover hash, and a late
result for an older cover cannot replace the current cover's palette.
Nocturne's Appearance → Follow the artwork preference enables this binding
and leaves its selected accent available as the fallback.

`accentPalette(colour)` gives a map with the same six keys for a colour the
listener picked, written `#rrggbb`, and an empty one for any other text. The colour
stays exactly as picked wherever it can be read, and otherwise gets only as much
lighter or darker as that takes.

The read-only map `panel` holds the colours for a surface that the cover spills
into, such as the player with **Cover colors** on:

| Key | Colour |
|---|---|
| `deep`, `mid`, `hot` | The surface, from its dark side to its bright one. White text is readable on all three |
| `warm` | What is lit on it, such as the played line. Use `deep` for anything drawn on it |
| `light` | A map with the same four for light mode. The surface is pale, and black text is readable on all of it and on `warm`. Its `ink` is for words and icons that are lit |

`panel` has a signal of its own, `panelChanged`. Unlike `palette`, it keeps the last
cover's colours until the next ones are ready, so the panel fades from one to the
other and does not blink. It is empty when there is no artwork or it is unreadable.

### `loudnessVM` — the bars on the seek bar

| Property | Type | |
|---|---|---|
| `wanted` | bool **(writable)** | Set it while something shows the bars. Nothing is measured otherwise |
| `levels` | list | 400 numbers from 0 to 1, from the song's start to its end |
| `available` | bool | False when ffmpeg is missing. It is checked with every song while `wanted` is true, and after `dependenciesVM.refresh()` |

`levels` is empty while nothing is wanted or known yet, and for a song that is
silent, very short or unreadable. Show a plain line then. It follows the version
that is playing: a backing track has levels of its own.

A song is measured once, by ffmpeg on a worker thread, and kept in `loudness.db`
in the vault. A file that changes is measured again.

### `levelingVM` — volume leveling

| Property | Type | |
|---|---|---|
| `enabled` | bool **(writable)** | Bring every song to one loudness. Off by default |
| `targetLufs` | real **(writable)** | That loudness, `-24.0` to `-8.0`. `-14.0` by default |
| `remaining` | int | Songs still to be measured. 0 while it is off |
| `available` | bool | False when ffmpeg is missing. Known while `enabled` is true, and checked again after `dependenciesVM.refresh()` |

Both settings are heard at once on the song that is playing. A song that is measured
while it plays keeps its level until it is played again, so it never jumps.

Each song is measured once, by ffmpeg, and kept in `loudness.db`. While `enabled` is true
the whole library is measured in the background, a few songs at a time, with the next ones
in the queue first. A file that changes is measured again. An instrumental is played at
its mix's level.

A song can only be turned up as far as the output goes: at a `volume` near `1.0` one that
is quieter than the target stays quieter.

### `playerVM` — playback

| Property | Type |
|---|---|
| `current_track_title` | string |
| `current_track_artist` | string |
| `current_track_id` | int (`-1` when nothing is loaded) |
| `currentSourceType` | string — `"artist"`, `"album"`, `"playlist"`, or `""` for direct track playback |
| `currentSourceId` | int — originating collection ID, or `-1` |
| `current_track_cover_hash` | string (`""` when nothing is loaded) |
| `is_playing` | bool |
| `has_current_track` | bool |
| `can_go_next` | bool — `next()` has somewhere to go. Always true with repeat on |
| `shuffle` | bool, **writable** — setting it reorders what is still to come and leaves the playing track alone |
| `repeatMode` | string, **writable** — `"off"`, `"all"` or `"one"` |
| `autoplay` | bool, **writable** — add similar songs when the queue runs low. Waits while repeat is on |
| `adaptive` | bool, **writable** — whether shuffle and Autoplay lean toward music the listener likes. Changes nothing that is in the queue already |
| `can_go_previous` | bool — `previous()` does something (true whenever a track is loaded) |
| `position` | real — seconds |
| `duration` | real — seconds |
| `volume` | real — `0.0`–`1.0`. Restored from the last session. |
| `listenedThresholdSeconds` | real, **writable** — how long a track must play to count |
| `maxHistorySize` | int, **writable** |
| `rememberQueue` | bool, **writable** — whether the queue survives a restart |
| `currentTrackHasBacking` | bool — the playing track has an instrumental |
| `backingTrackEnabled` | bool, **writable** — play instrumentals where they exist |
| `backingMissingBehavior` | string, **writable** — `"mix"` or `"skip"` |
| `backingGainDb` | real, **writable** — `-12.0`–`12.0`, level trim for instrumentals |
| `audioOutputDeviceId` | string, **writable** — pinned output device, `""` = system default |
| `audioOutputDevices` | list of `{ id, name, isDefault, isActive }` |
| `activeAudioOutputName` | string — the device audio is actually coming out of |
| `audioOutputDeviceMissing` | bool — a device is pinned but not currently connected |

| Slot | Effect |
|---|---|
| `play()` | Resume, or start the front of the queue. |
| `pause()` | |
| `toggle_playback()` | |
| `next()` | Advance the queue; stops when it empties, or goes round again with repeat on. |
| `previous()` | Restarts the track if past the threshold, else steps back. |
| `play_queue_rows(rows)` | Play rows *of the queue*; they move to the front in order. |
| `playEntries(entries)` | Play tracks by themselves, such as a search result or a selection. They go to the front of the queue, which is otherwise kept. |
| `playCollection(entries, start, shuffle)` | Play an album, playlist or other list in place of the last one. Tracks added by hand stay queued. |
| `stop_player()` | Stop and clear the loaded track. |
| `seek(seconds)` | |
| `set_volume(v)` | `0.0`–`1.0`. |
| `set_gain_preview(trackId, db)` | Hear a track gain before it is saved. Ignored unless `trackId` is playing. |
| `clear_gain_preview()` | Drop a previewed gain; the playing track goes back to its stored one. |
| `deleteTrack(trackId)` | **Deletes from the library.** Confirm first. |
| `toggleShuffle()` | Turn shuffle on or off. |
| `cycleRepeatMode()` | One press of the repeat button: off, all, one, off again. |
| `toggleBackingTrack()` | Switch between the instrumental and the mix. |

Play slots take lists, so a multi-row selection is one call.

`playCollection` takes all three arguments. `start` is a row of `entries`, not a
track id; `-1` means the top, or anywhere when shuffle is on. `shuffle` is `true` or `false` to set the switch and
`null` to leave it. So a Play button passes `-1, false`, a Shuffle button
`-1, true`, a double-click on a row `row, null`, and *Play* on an album card
`-1, null`. The track at `start` is recorded as chosen (`via` is `"direct"`) and the
others as having come with it (`"context"`). Pass the whole list and let
it do the shuffling: it needs the real order to go back to.

The desktop's media controls read and write `shuffle` and `repeatMode` too, so
either can change without a click in the window.

With `repeatMode` `"one"`, a track that ends plays again and counts as a new play.
`next()` still moves on.

Entry-aware slots accept `{id, sourceType?, sourceId?}`. Source metadata follows
queue entries through reordering, history, Next and Previous. It describes the
loaded track even if its queue row is removed; playing an entry without a source
clears it.
Pausing retains it. The saved queue keeps `sourceType`, and `sourceId` for a
collection, and the Home widget it was started from, and never the text of a search or a filter. Rows are placed in the
order given, which for a selection means display order.

Signals: `current_track_changed`, `can_go_next_changed`, `shuffle_changed`,
`repeat_mode_changed`, `autoplay_changed`, `adaptive_changed`, `is_playing_changed`, `position_changed`,
`duration_changed`, `volume_changed`, `playback_settings_changed`,
`backing_track_changed`, `audio_devices_changed`, `seeked(seconds)`,
`playback_error(trackId, reason)`.

`playback_error` fires once for each load that fails, and only for the track that
was meant to be heard.

`seeked` carries the new position and fires **only** when the playhead jumps —
a `seek()` call, or `previous()` restarting the track. `position_changed` also
fires several times a second as playback advances normally, so it cannot tell
you a jump happened. Use `seeked` to resync anything that interpolates between
position updates, such as a waveform or a synced-lyrics cursor.

`can_go_next` notifies on its own signal, so a queue edit or a change of
`repeatMode` refreshes it without the track changing. `can_go_previous` follows
`current_track_changed`, because a loaded track is all it depends on.

### Output device

Which device playback comes out of is backend state, like the volume — the
interface picks it, it does not own it.

`audioOutputDeviceId` is `""` by default, which means *follow the system
default*: the app tracks the machine's current default output live, so plugging
in headphones or connecting a Bluetooth pair moves the audio to them. Set it to
an `id` from `audioOutputDevices` to pin playback to one device regardless.

* A pin survives the device disappearing. If the headphones are switched off,
  playback falls back to the system default so it does not go silent,
  `audioOutputDeviceMissing` becomes `true`, and the pin is re-applied the moment
  the device comes back — matched by name as well as id, because a Bluetooth id
  carries the profile it connected under and that changes on reconnect.
* `activeAudioOutputName` is therefore not always the pinned device. Show it as
  "what you are hearing"; show `audioOutputDeviceId` as "what you chose".
* `audio_devices_changed` fires whenever the machine's device list changes, so a
  picker left open while someone plugs something in stays correct.
* Do not build the selected state of a picker out of `audioOutputDevices` — a
  pinned device that is currently disconnected is not in that list, and the
  choice is still `audioOutputDeviceId`.

Note that this makes the app authoritative: moving Kroma Player's stream in the
system mixer will not stick, because it is overwritten the next time a track
loads. Pin the device here instead.

### Backing tracks

A track may have an instrumental counterpart stored beside it in the vault.
`backingTrackEnabled` is a **mode**, not a per-track choice: it persists across
queue advances, and switching it mid-playback crossfades to the other version
at the same position over 150 ms rather than restarting anything.

* `currentTrackHasBacking` is what a toggle button should enable itself from.
  It updates on its own when an instrumental is imported or generated, so a
  button bound to it lights up the moment one appears for the playing track.
* Turning the mode on with no instrumental available is harmless — the mix
  keeps playing and the mode stays on for tracks that do have one. A view that
  wants to offer generation at that point should route to `backingVM` itself.
* `backingMissingBehavior` only applies to *automatic* advancement (`next()`
  and end-of-track). Asking for a specific track always plays it, whatever the
  setting says.
* `backingGainDb` levels instrumentals against mixes, in decibels, for the whole
  library at once — separation models tend to return an instrumental quieter
  than the same music was in the mix, and this is the blanket correction for
  that. It is applied at playback and never rewrites the stored file, so it can
  be changed as often as you like. Writes take effect on whatever is playing,
  which is what makes it possible to dial in by ear. Values outside `±12` are
  clamped. A boost is bounded by the output's ceiling: at a master `volume` near
  `1.0` there is no headroom left to raise the instrumental into, so the
  difference between the variants narrows there — worth a note beside the
  setting.

### Queue and history rules

The backend owns these. No view reimplements them, or needs to.

* **The queue is resilient.** A track leaves it only by being played through,
  by being skipped with `next()`, or by being removed by hand. Playing row 8
  leaves rows 1–7 exactly where they are. `playCollection()` drops what is left
  of the last album, but never what was added by hand.
* **A track heard for less than `listenedThresholdSeconds` never enters
  history.** If the user starts something else that soon, it is not discarded
  either — it drops to queue position 1 and plays next.
* **`next()` is the exception**, and so is a track reaching its end: both are a
  deliberate "done with this one", so the play is recorded however short it was.
* **History is the back-stack.** `previous()` pulls history row 0 back into the
  queue, which is the only thing that consumes a history row. Playing a history
  row with `playEntries()` is a *new* play, so that row stays put.
* **`previous()` records nothing.** A rewind shifts every track back one slot:
  whatever was playing lands at queue position 1, however long it played for,
  and does not enter history. It has not been passed over — it is the very next
  thing up — so Next walks straight forward onto it again.

Both lists are restored on the next launch, along with the album or playlist the
queue came from and how far it had got. `rememberQueue` turns that off for the
queue. History, `shuffle`, `repeatMode` and `autoplay` are kept either way.

### `queueVM` — the play queue

List model. Row 0 is the current track. After it come the *up next* rows, then what is
left of the album or playlist being played, and then the similar tracks Autoplay found.

| Property | Meaning |
|---|---|
| `count` | How many rows there are. |
| `current` | List model with only row 0. It has the track after a restart too, before `playerVM` has loaded one. |
| `upNextCount` | How many of them are up next: rows `1` to `upNextCount`. |
| `restCount` | How many follow those from the album or playlist. |
| `similarCount` | How many Autoplay found. They are always the last rows, and stay counted here once they start playing. |
| `partRows` | The first row of up next, of the album or playlist and of the similar tracks, such as `[1, 3, 0]`. 0 means that part needs no heading. |
| `collectionName` | What the following rows are from, such as an album's name. It changes when the album is renamed. Empty if it has no name or was deleted. |
| `similarTo` | What the similar rows are similar to. The same name, or empty if there is nothing to call it. |
| `ending` | What follows the last row: `"stop"`, `"repeat"`, `"reshuffle"` or `"similar"`. |

All but `count` and `current` notify through `parts_changed`. A queue built by hand is one plain
list, so there `upNextCount` and `restCount` are 0 and both names are empty.

`ending` is `"similar"` for as long as Autoplay may still find something. When it has
nothing left, it is `"stop"`.

| Slot | Effect |
|---|---|
| `appendEntries(entries)` | Add after the other *up next* rows. In a queue built by hand, add to the end. |
| `insertNextEntries(entries)` | Insert at position 1, in order — plays after the current track. |
| `insertEntriesAt(entries, to)` | Insert as one block at row `insertRowFor(to)`. Returns how many were added. A track that has left the library is not. |
| `insertRowFor(to)` | The row that entries put down at `to` go to: `to` itself, or the end of *up next* if that is higher up. Changes nothing. |
| `removeSelected()` | |
| `removeAtRows(rows)` | Remove a named set of rows, whatever is selected. |
| `clearAll()` | Empty the queue. One model reset, not a removal per row. |
| `clearUpNext()` | Remove what was added by hand. The current track and the album or playlist stay. |
| `moveRows(rows, to)` | Move a set of rows so they land contiguously at `to`, in their own order. |
| `partRowsAfterMove(rows, to)` | What `partRows` would be after `moveRows(rows, to)`. Changes nothing. |
| `partRowsAfterInsert(count, to)` | What `partRows` would be after `insertEntriesAt` with `count` entries. Changes nothing. |
| `setSelectedExclusive(uid)` · `setSelectedMultiple(uids)` · `clearSelection()` · `selectedUids()` · `selectedRows()` · `selectedTrackIds()` | Selection. |
| `uidAt(row)` · `trackIdAt(row)` | Row identity. |
| `trackIds()` | Every library id in the list, in display order. |
| `setVisibleRange(first, last)` | Drives lazy field population, and tells the model which rows are still worth reading. Call on every scroll. |

`insertNextEntries` takes the whole selection: pass rows 4 and 8 and they land in queue
slots 1 and 2, in that order. Do not loop the single-track form — you will get
them backwards and N model resets.

`removeAtRows` is `removeSelected` with the rows named rather than read off the
selection, and both are the same walk underneath: contiguous runs are grouped, so
three adjacent rows leave as one `rowsRemoved` rather than three. Reach for it
when the gesture and the selection can disagree — Nocturne's drag-off does, since
a grip on an unselected row carries only that row. Rows may arrive unsorted,
duplicated or out of range; the slot sorts, dedupes and discards.

`moveRows`' `to` is an index into the queue **with the moved rows already taken
out**. That is the only phrasing that stays unambiguous when the selection
straddles the drop point: "row 4" means two different things before and after
three rows above it have been lifted, whereas "fourth of what is left" does not
move under you. So `moveRows([2, 5, 6], 3)` puts those three at rows 3, 4 and 5.

A moved row takes on the part it lands in. Dropped exactly on the line between two
parts, a block keeps the part its first row came from. Ask `partRowsAfterMove` with
the same arguments to show where a drag would end up, rather than working the rule
out again in a view.

Rows added with `insertEntriesAt` always join *up next*. Asked for a row further down,
they go to the end of it, as with `appendEntries`. Among the songs of an album they would
be shuffled and repeated with it, and gone when another album plays. A queue built by hand
is one list, so there they go to any row. Ask `insertRowFor` to show where that will be.

`clearUpNext` can move rows as well as remove them. A song of the album can be in
up next because it was skipped or wanted sooner. That one goes back to its place
in the album, so the album never loses a song.

Queue row 0 stays put while `playerVM.has_current_track`. It is the track that is
playing, and taking it out or moving anything on top of it would leave the audio
running while the queue believed something else was current. So both slots leave
it out of the rows they are given, and `moveRows` puts nothing above row 1. A
view should still not offer the gesture on that row, because nothing would
happen. With nothing loaded, row 0 is a row like any other.

Deleting the playing track from the library is the one way it leaves early. The
player then moves on to the next row, playing only if it was playing before, and
stops if there is none.

Clear the queue with `clearAll()`, not by removing row after row. Emptying the
list is one act, and a view is entitled to animate a removed row leaving — a walk
would ask it to animate the whole queue leaving one track at a time. `clearAll()`
arrives as a single reset. It does not stop playback; call
`playerVM.stop_player()` first if that is what you mean.

| Signal | Meaning |
|---|---|
| `advance_removed(uid)` | Queue row 0 is leaving because the player moved on from it. |

`advance_removed` exists because a view cannot otherwise tell the two kinds of
removal apart. A track the user removed and a track that simply ended both reach
a view as the same `rowsRemoved`, but they mean opposite things — one was thrown
out, the other was played — so a view may want to show them leaving differently.
The queue does: every departing row fades, and a row the user removed also flies
off the right-hand edge, while a row named here stays where it is. (A row dragged
off by its grip needs nothing extra from the backend — it is a removal like any
other and leaves through the same animation, just starting from wherever the hand
let go of it.)

The signal carries the uid rather than the row, and is emitted *before* the
removal: afterwards there is no row left to read one off, and an index would name
whatever moved up into the slot. Ignore it and nothing breaks.

It fires on two paths, and they are the same event: a track finishing or being
skipped past with Next, and a track being displaced because the user played a
different queue row over it. Either way it was playing, it is now in history, and
nobody threw it out.

There is no matching signal for arrivals, and there does not need to be: rows
reach the queue through ordinary `rowsInserted`, which already says where. That
includes Previous — `previous()` describes a rewind as a single insert at the
front rather than a reset, precisely so a view can show it. Every rewind is
describable that way, because the track that was playing keeps its uid and is
pushed down a slot rather than replaced.

Playing a row from partway down the queue arrives as `rowsMoved`, again rather
than a reset. Nothing is created or destroyed there except the track that was
playing, and only when it was listened to — the rest is the same rows, keeping
their uids, in a different order. A reset would be true and useless: it says
everything changed, when the one thing worth knowing is that the row now at the
top is the one that was at row 7. Expect the removal first and the moves after,
in the order given, each indexed against the list the step before it left behind.

### `historyVM` — play history

List model, newest first. Property: `count`. Same selection and accessor slots
as `queueVM`. It has no mutation slots: history changes as a consequence of
playback, or when a track leaves the library entirely.

To play a history row, pass its track id to `playerVM.playEntries()`.

The queue and history keep *separate* selections, so selecting in one leaves the
other alone. Rows dropped from either lose their selection on the way out — a
track played through leaves the queue unselected and does **not** arrive in
history selected, and one pulled back by Previous re-enters the queue as a fresh
instance with no selection to inherit.

That last part is why a view must not treat its own copy of the selection as
authoritative: playback changes it without anyone clicking anything. Listen to
`selectionChanged` (below) and re-read.

### `searchVM` — library search

List model. One query — **text, filters, an order, a kind** — asked of the
library, as the text changes. What a search matches and how it orders is
[search](architecture/03-components/search.md); this is the surface. Searching
anything other than the library is [`sourceVM`](#sourcevm--plugin-track-sources).

| Property | Type |
|---|---|
| `query` | string, **writable** — what was typed. Setting it searches at once, synchronously |
| `filters` | list, **writable** — `[{field, op, value, names?}]`, AND-ed. `names` is filled in for a filter that holds ids (the artists, albums or playlists they stand for), and ignored when the list is written back. Values may arrive as strings (`"120"`, `"2024"`, `"3:30"`) |
| `sortField` · `sortAscending` | string · bool — a field key, or `""` for the natural order: relevance with text, newest added first with filters only. Set both at once with `setSort()` |
| `kind` | string, **writable** — `all` (default), `tracks`, `artists`, `albums`, `playlists`. An unknown value is ignored |
| `effectiveKind` | string — the kind in force: `tracks` whenever a filter is set, whatever `kind` says |
| `state` · `error` | string · string — `idle`, `results`, `empty` or `error`; and why, for `error` |
| `summary` | map — `{tracks, libraryTotal, approximateFrom, corrected, excluded, conflicts, broaden}`, see below |
| `kindCounts` | map — `{tracks, artists, albums, playlists}`: how many of each the search matched |
| `topMatches` | list — `[{kind, id, name, art, count, isComplete}]`, `kind` singular (`artist` …): up to six names that answer the text, only under `all` with no filters |
| `recentSearches` | list — `[{text, filters}]`, this session's, newest first |
| `count` · `totalDuration` | int · int |

| Slot | Effect |
|---|---|
| `setSort(key, ascending)` | Order by *key*, or `""` for natural |
| `addFilter(raw)` · `replaceFilter(index, raw)` | → `""`, or the reason *raw* is not a filter, in a sentence for the user |
| `removeFilter(index)` · `clearFilters()` | |
| `previewFilter(raw)` | → `{valid, reason, count, unknown, total}`: what one filter would select on its own, and how many it could not compare. For an editor's live count |
| `filterValues(field, text, limit)` | → `[{value, label, count, art}]`: what a filter on *field* can be set to — the library's own artists, albums, playlists, keys or genres, narrowed by *text* |
| `absorbShortcuts(text, final)` | Turn `bpm>120`-style tokens in *text* into filters; returns what is left. With *final* false the token still being typed is left alone |
| `rememberSearch()` | Record the search on screen in `recentSearches`. Call it at moments that mean it — Enter, a result played, taking the search to a source — never per keystroke |
| `trackIds()` | Every library id in the list, in order — name rows are skipped |

Signals: `query_changed`, `filters_changed`, `sort_changed`, `kind_changed`,
`state_changed`, `summary_changed`, `recent_changed`.

#### `kind` and `topMatches` — what counts as an answer

Under `all` the list is **tracks and only tracks**, and the artists, albums and
playlists whose *name* was typed are in `topMatches` — at most six, never a name
found only inside another word. Draw them beside the list, not in it: a name is
a way in, and must never push the song that was typed off the top.

`artists`, `albums` and `playlists` replace the list with rows of that kind,
drawn by `rowKind`. Setting `kind` re-runs the current query. `kindCounts` says
how many each would show, so a view can offer only the kinds that matched.

**Filters are about tracks.** While any is set, `effectiveKind` is `tracks` and
`topMatches` is empty; `kind` keeps what was chosen for when they go.

A plugin's source (`sourceVM`) takes none of these: it answers in its own order,
with no kinds, filters or sort. Keep those controls on the library's page
rather than greying them out on a source's.

#### `summary` — what the search did beyond the rows

| Key | Meaning |
|---|---|
| `tracks` · `libraryTotal` | Tracks matched; tracks in the library |
| `approximateFrom` · `corrected` | The row from which results answer a corrected spelling, and that spelling — `-1` and `""` when every row matched as typed. The `matchHint` role is `"similar"` on those rows |
| `excluded` | `[{index, unknown, imprecise}]` per filter: tracks it left out because they have no value to compare, or a date too coarse to place ("after 15 June 2024" against a track known only to be from 2024). Say it — a library where most tracks have no BPM otherwise reads as a broken search |
| `conflicts` | `[[i, j]]`: pairs of filters no track can satisfy together |
| `broaden` | `[{index, count}]`, for an empty result: what removing each filter would find |

### `sourceVM` — plugin track sources

List model. A plugin can declare a **track source** — something that takes a
query and answers with rows of recordings the library may or may not hold —
and a page for it. `sourceVM` asks one source at a time, holds what it answered
with, marks the rows the library already has, and fetches a row into the
library when asked. It assumes nothing about what is behind a source: how a
source wants to be asked is in the plugin's manifest, and is handed to you in
`sources`.

Keep it apart from `searchVM` in your interface. The search box should always
search the library; a source is somewhere a search is *taken*, with its own
page — that way there is no mode a user can leave on and then search the wrong
place without knowing.

| Property | Type |
|---|---|
| `sources` | list — the usable sources: `[{key, label, icon, plugin, minQuery, pageSize, maxRows, cacheSeconds, searchAsYouType}]`. The last five are the plugin's asking policy. Empty on a plain install — offer no source then |
| `unavailableSources` | list — sources an installed plugin would offer if it could be used: `[{key, label, plugin, pluginName, reason, enabled, needsConsent}]`. `enabled` false is a plugin its owner turned off; true is one that should be working and is not |
| `source` | string, **writable** — the source on screen, by key, or `""` for none. An unknown key is ignored |
| `label` | string — what the source on screen is called, as its plugin names it |
| `query` | string, **writable** — what to ask. Asks nothing unless the source is `searchAsYouType`; otherwise `runSearch()` does |
| `state` | string — `idle`, `searching`, `results`, `empty`, `error`, `unavailable` (the source's plugin cannot be used) |
| `error` | string — why, for `error` and `unavailable`, in the plugin's or host's own words |
| `isDraft` | bool — `query` holds text the source has not been asked |
| `answeredQuery` | string — the text the rows on screen answer |
| `canLoadMore` · `isLoadingMore` · `loadMoreError` | bool · bool · string — paging. A failed page keeps the rows already there |
| `count` | int |
| `downloadingUid` · `isDownloading` | int · bool — the row downloading right now, `-1` when idle |

| Slot | Effect |
|---|---|
| `setSource(key)` | Show *key*'s rows. With text it has not answered, this asks it — from its cache first, so coming back to a page asks nothing |
| `runSearch()` | Ask the source on screen for `query`, from its first row. Shorter than its `minQuery`, nothing is asked and `state` is `idle` |
| `loadMore()` · `retry()` | The next page; ask again after an error or a failed page |
| `downloadRow(uid)` | Download a row into the library. **One at a time** — see below |
| `sourceRow(uid)` | The whole row behind *uid*, or `null` |
| `trackIds()` | The library ids of rows the library holds, in order |

Signals: `query_changed`, `source_changed`, `sources_changed`, `state_changed`,
`download_completed(uid, trackId)`, `download_failed(uid, error)`,
`download_blocked(uid, reason)`, `download_busy(uid)`, `downloading_changed`. A
search that fails is `state`, not a signal: draw it.

Every field of a row comes from what the source returned — even for a row the
library holds, which still shows what the source said, with its `trackId`
set. A row whose library track is deleted stays, with `trackId` null again.

A plugin turned off while its source is on screen takes the source with it:
`source` becomes `""` and `source_changed` fires.

#### Downloading, and the two refusals

`downloadRow` answers in one of four ways:

| Situation | Answer |
|---|---|
| Nothing downloading, a plugin can fetch the row | Starts. `downloadingUid` becomes this uid. |
| Called again for the row already downloading | Nothing. It is already happening. |
| Nothing enabled can fetch it, or its plugin's terms are not agreed | `download_blocked(uid, reason)` — show the reason, and offer Settings → Plugins. |
| A different track is downloading | `download_busy(uid)` — nothing started. |

Neither refusal is a failure; in both cases no download was attempted, which is
why they are not `download_failed`. The block is answered first, because it is
the one the user can act on.

A download that succeeds also brings its **artists** in identified: their ids,
and a portrait fetched for any of them the library has no picture for. By the
time `download_completed` fires, `artistsVM` has the names, the ids and the
artwork. Nothing ever overwrites an id or a picture that is already there, so a
portrait the user chose stays chosen.

#### `sourceRow` — the row itself

A source's row is not backed by anything the roles can reach in full.
`sourceRow(uid)` hands the whole dict over instead — snake_case keys, as the
source returned them:

```js
{ title, artist, album, duration, release_date,
  external_ids, alternate_ids, artwork_urls, cover_url,
  artist_refs, album_ref, source_path, provider, id }
```

It answers `null` for a uid it does not know, and it reads every source's rows —
changing `source` does not change what it says. What comes back is a copy, so editing it is safe
and changes nothing.

This is what `importVM.importFileAs` wants; see
[`importVM`](#importvm--bringing-music-in).

**Downloads run one at a time.** The limit is enforced in the backend, so a view
cannot start two by calling twice: a download finishes by writing to the
library through a database session shared with everything else, and two doing
that at once can corrupt the write. Show it rather than fight it — bind a row's
spinner to `downloadingUid` and grey every *other* download button while
`isDownloading`. Both properties are read-only, and `downloading_changed` fires
when either moves.

Do not latch a row's spinner from the click instead. These rows live in list
delegates, which do not survive scrolling in any recognisable state: a plain
`ListView` destroys and rebuilds them, so a latched flag comes back cleared,
and one with `reuseItems` hands the same object to a different track, so the
flag comes back set on the wrong row. `downloadingUid` cannot drift either way.

### Library collection selection and playback

`artistsVM`, `albumsVM`, and `playlistsVM` share these additive methods:

| Slot | Returns / effect |
|---|---|
| `uidAt(row)` | Stable entity ID, or `-1` outside the model. |
| `selectedUids()` · `selectedRows()` | Selection in displayed order. |
| `setSelectedExclusive(id)` · `setSelectedMultiple(ids)` · `clearSelection()` | Update selection; emit `selectionChanged`. |
| `entity(id)` | `{id, name, coverHash, trackCount}` for menu/navigation snapshots. |
| `playbackEntries(ids)` | Track entries with originating `sourceType` and `sourceId`, in collection display order. |

Selection survives model resets and sorting; deleted entities are pruned.
Playback resolution preserves album/playlist running order and the artist detail
page's release-date ordering. Overlapping tracks appear once per batch, attributed
to the first selected collection in display order. Empty/missing entities yield
no entries. Resolution does not change any detail-page model.

`queueVM.insertNextEntries(entries)` and `queueVM.appendEntries(entries)` insert
these entries as a block, retaining provenance and the existing queue semantics.

### `playlistsVM` — all playlists

List model of playlist summaries (`playlistId`, `name`, `description`, `coverHash`,
`trackCount`, `totalDuration`). `sortField` supports `name`, `trackCount`,
`dateAdded` (default), and `totalDuration`; `sortAscending` defaults to false.

| Slot | Returns / effect |
|---|---|
| `playlistList()` | List of `{id, name, …}` — for building an "add to playlist" menu. |
| `createPlaylist(name)` | The new playlist's id. |
| `deletePlaylist(id)` | Its name is changed with `playlistEditVM`. |
| `addTracksToPlaylist(playlistId, trackIds)` | How many were added at the end. Tracks that are in it already are skipped. |

Signals: `counts_changed`, `sort_changed`.

### `playlistTracksVM` — one open playlist

List model. Properties: `playlistId` (writable, the same as `load()`),
`playlistName`, `trackCount`, `count`. Signal: `playlist_changed`.

These follow the open playlist without a reload: renaming it anywhere — including
with `playlistEditVM.save()` — updates `playlistName`, and deleting it
resets `playlistId` to `-1` and empties the model. Bind them rather than reading
them once at `load()`.

| Slot | Effect |
|---|---|
| `load(playlistId)` | Open a playlist. |
| `trackIds()` | All ids in order. |
| `removeSelectedFromPlaylist()` | |
| `insertEntriesAt(entries, to)` | Add as one block at row `to`, and save. Returns how many were added. A track that is in the playlist already stays where it is. |
| `removeAtRows(rows)` | Remove a named set of rows, whatever is selected. |
| `moveRows(rows, to)` | Move a set of rows so they land contiguously at `to`, in their own order. |

Plus the standard selection and accessor slots.

The mutating slots are the same shape and the same names as `queueVM`'s,
and mean the same things — `moveRows`' `to` is again an index into the list
**with the moved rows already taken out**. That is deliberate: it is what lets a
view drive both lists with one piece of code, which is how the drag handles
work on either.

They differ from `queueVM`'s in two ways worth knowing. A playlist has no
protected row — nothing here corresponds to the queue's "row 0 is what is
playing", because playing a playlist copies its ids into the queue and the two
are independent afterwards, so a view may offer every row. And the new ordering is
**persisted**, so it survives a restart; `moveRows` writes once at the end of the
move rather than per step.

A track appears at most once in a playlist, so a row's `uid` is simply its track
id and `selectedRows()` and `selectedTrackIds()` identify the same rows.

### `pinsVM` — sidebar shortcuts

`items` is a cached list of `{contentType, contentId, title, subtitle, coverHash}`
objects in pin order. Types are `track`, `album`, `artist`, and `playlist`; IDs
are library integer IDs. Artwork uses the existing cover image provider.

`pin(type, id)` appends an existing library item; `unpin(type, id)` removes its
shortcut. Both return whether storage changed. Duplicate pins are ignored.
`isPinned(type, id)` checks cached state without querying the database. In QML,
read `items` in bindings that call it so the `changed` notification re-evaluates
menu visibility. `refresh()` forces a reload; library events normally coalesce
refreshes automatically. `error(message)` reports a failed read or write.

Pins live in `tracks.db` and follow the vault. Labels, artwork and counts are
queried from their owners; deleting an owner cascades its pin away. The interface
should hide the Pinned section when `items` is empty and offer unpinning on
sidebar entries. Track shortcuts play the track; collection shortcuts open
the corresponding detail page.

### `sidebarVM` — formatted track metadata

Everything here is a preformatted display string, ready to paint. Set
`active` **(writable)** to `false` while the metadata panel is hidden — the
backend then skips all database and file reads.

`mode` · `trackId` · `coverHash` · `title` · `artists` · `album` ·
`releaseDate` · `genres` · `key` · `tempo` · `duration` · `isrc` · `copyright` ·
`externalLinks` · `localIdHex` · `fileSize` · `dateAdded` · `selectionCount` ·
`combinedDuration` · `combinedSize`

`externalLinks` is a list, `[{key, label, value, url}]`: one per recording id an
enabled plugin declares, labelled the way that plugin names its source, with
`url` empty for a kind that has no link. It is empty with every plugin off —
the ids are still on the track, and come back here with the plugin.

`trackId` is the exception to "everything here is a display string" — an int,
or `-1`. It exists because a panel that only has formatted text has no way to
act on the track it is describing; it is what the details pane's **Edit**
button hands to `editVM.load()`.

`setSelection(trackIds)` feeds it. With an empty list it falls back to the
playing track. With several ids it switches to a multi-selection summary —
check `mode` and `selectionCount`. Signals: `info_changed`, `active_changed`.

### `lyricVM` — lyrics

`active` **(writable)**, `has_lyrics`, `is_synced`, `edited_by_hand`, `plain_text`,
`synced_lines`, `synced_timestamps`, `current_line_index`, `is_fetching`. Slots:
`fetchLyrics()`, `beginEdit(trackId)`, `endEdit()`, `checkWords(trackId, text)`,
`saveWordsFor(trackId, text)`, `suggestedExportFile(synced)`,
`exportLyricsFor(trackId, destination, synced)`. Signals:
`lyrics_changed`, `current_line_changed`, `active_changed`, `fetching_changed`,
`fetch_failed(message)`, `edit_failed(message)`, `lyrics_exported(path)`,
`export_failed(message)`.

`synced_lines` is a list of plain strings — one line of lyrics each, with the
timestamps already stripped. `synced_timestamps` runs parallel to it and holds
the moment each line is sung, in seconds. Both are in the order of the song. Lines
can start at the same moment, as words and their translation do, and
`current_line_index` is then the last of them. It is the index of
the line the playhead is on. Pair the lines and the index to highlight the
current line:

```qml
ListView {
    model: lyricVM.synced_lines
    currentIndex: lyricVM.current_line_index
    delegate: Text {
        required property int index
        required property var modelData
        text: modelData
        color: index === lyricVM.current_line_index ? "white" : "grey"
    }
}
```

**`-1` means no line is current, and it is not an edge case** — it is what
every song with an intro reports until its first line is actually sung. Handle
it: `currentIndex: -1` is fine for a `ListView`, but a delegate that decides
"past" with `index < current_line_index` needs to give the right answer when
nothing has been reached yet.

Set `active` to `false` while the lyrics panel is hidden. Lyrics are loaded on
demand and the backend skips that work while inactive. `current_line_index`
stands still too, and setting `active` back to `true` brings both up to date at
once, paused or not. The first time you
set it `true`, the backend also copies any lyrics embedded in the library's audio
files into its database, once per library, in the background. That is a
read-only walk; your files are not touched by it.

`fetchLyrics()` searches the network for the playing track's lyrics and stores
what it finds. Use it for tracks that arrived without any — everything imported
from local files, for instance. It is asynchronous: `is_fetching` is `true`
while it runs (disable your button on it), and it ends in one of two ways —
`has_lyrics` flips and your panel repaints, or `fetch_failed` carries a message.
"No lyrics found for this track" arrives that way too, so show it as an ordinary
notice rather than an error.

A search replaces the lyrics there are. `edited_by_hand` is `true` when someone wrote or
changed them, so ask first. Lyrics written while a search runs are kept, and so are ones
that are being edited when it ends. `fetch_failed` says so.

```qml
Button {
    enabled: !lyricVM.is_fetching && playerVM.has_current_track
    text: lyricVM.is_fetching ? "Searching…" : "Find lyrics"
    onClicked: lyricVM.fetchLyrics()
}

Connections {
    target: lyricVM
    function onFetch_failed(message) { toast.show(message) }
}
```

#### Exporting lyrics

`exportLyricsFor(trackId, destination, synced)` writes a track's lyrics to a file: as
they are stored with `synced`, timecodes included, and only the words without.
`destination` is a path or the `file:` URL a save
dialog returns. It ends in `lyrics_exported(path)` or `export_failed(message)`.

`suggestedExportFile(synced)` is the URL to open the dialog on: `Artist - Title`, ending
in `.lrc` with `synced` and in `.txt` without, in the folder of the last export. Note the
track id when you open the dialog, since another track may be playing by the time
it is accepted.

#### Editing the words

Call `beginEdit(trackId)` when an editor opens, for the words or for the timings, and `endEdit()`
when it closes. Until then a search does not replace those lyrics. `beginEdit` returns every line
without its time, blank lines too, whether they are synced or not. Put that in a text area and keep
the draft there.

`saveWordsFor(trackId, text)` stores the edited text. The lines keep the times they had, as far
as they can be recognized, and new ones get an estimate. A line pasted with a timecode has that
time. An empty page deletes the lyrics.

Call `checkWords(trackId, text)` first. It changes nothing and says what would happen:

| Key | Means |
|---|---|
| `estimated` | How many more lines would get an estimated time. Offer to check them |
| `losesTimings` | These look like another song's words, so the lyrics would no longer be synced. Ask first |
| `deletes` | There are no words left. Ask first |

`trackId` is the track the page was opened on, not whichever is playing when it is saved. If
that track has been deleted, `edit_failed` says so and nothing is written. `saveWordsFor` is a
direct call, so the signal has already arrived by the time it returns.

### `lyricTimingVM` — when each line starts

`is_open`, `track_id`, `playing`, `times`, `lines`, `estimated`, `shown`, `changed`, `complete`,
`can_undo`, `can_redo`, `tapping`, `tap_next`, `tap_index`. Slots: `open(trackId)`, `save()`,
`close()`, `beginDrag()`, `endDrag(keep)`, `move(index, seconds)`, `shift(index, seconds)`,
`retype(index, text)`, `undo()`, `redo()`, `beginTap(index)`, `tap()`, `untap()`, `endTap()`,
`dropTap()`. Signals: `draft_changed`, `failed(message)`.

This holds the draft itself, so an editor keeps no copy. `open(trackId)` starts one from the
stored lyrics, and nothing is stored before `save()`. Both answer whether it worked, and
`failed` says why not.

`times` and `lines` run parallel. A time of `-1` means none. `estimated` and `shown` are indexes
into them: the times nobody has checked yet, and the lines to draw. A blank line without a time
is only spacing and is not in `shown`. `playing` is whether the draft's song is the one in the
player, so whether a playhead has a place in it. `complete` is whether every line has a time.
`save()` refuses until then.

- `move` starts a line at another moment and stops short of its neighbours. `shift` does that
  and takes every later line along. Both take the new time, not a difference. Lines that start
  together are moved together, whichever of them you name. `retype` is for one line.
- Call `beginDrag()` before the first step of a drag and `endDrag(true)` after the last one. The
  whole drag is then one step for `undo()`. `endDrag(false)` puts everything back.
- `retype` takes what was typed, like `"1:23.45"`, `"1:23"` or `"83.4"`. The line goes to where
  that time belongs, and its new index is returned. `-1` means it could not be read.
- While a list shows `times`, give it their number as its model and look the values up. Every
  step of a drag changes the list, and a view would make all of its items again.

#### Tapping along

A pass plays the song, and each tap starts the next line. It is the only practical way to give
lyrics without timings some.

```qml
lyricTimingVM.beginTap(index)  // pauses a little before that line. -1: the first without a time
lyricTimingVM.tap()            // plays, or: "the next line starts now"
lyricTimingVM.untap()          // takes the last one back and rewinds to the line before it
lyricTimingVM.endTap()         // keeps what was tapped, as one step to undo
lyricTimingVM.dropTap()        // puts back what there was
```

`tap_index` is the line to light and `tap_next` the one that the next tap starts, `-1` for none.
**A tap marks a line's start, not its end**, so the line that is lit at a moment while tapping is
the line that is lit at that moment when the song is played.

Seeking back goes on from there: the next tap is for the line that comes next at that moment. Later
lines keep what was tapped until they are tapped again.

Tapping the last line ends the pass. So does another song, or this one starting over. Nocturne taps with the space bar, so
whatever handles that key has to look at `tapping` first, and ignore a key that repeats.

### `importVM` — bringing music in

List model. The flow is a sequence:

```
analyzePaths(paths)      ─→  analysis_ready      (offer the import options)
importPreview(f, x)          — what the scan is made of, for those options
beginImport(f, x)        ─→  search_completed    (results are in the model)
stashTrack(uid) / stashAll()
```

`analyzePaths` takes a list of files **or folders**; folders are walked
recursively and anything that is not a supported audio file is ignored, so a
folder picker can hand it a single directory.

`analyzeCsv(path)` skips the options — a spreadsheet of tracks — and goes
straight to identifying. Its rows are **fetched** rather than stashed, because
nothing but metadata is known about them; offer it only while
`pluginsVM.hasAudioSource`.

`importFromSource(key, text)` hands one of `pluginsVM.importSources` the line of
text the user typed — a link, an id — or the path of the file they picked, for a
source whose `input` is `"file"`. What the input means is the plugin's to know;
the rows it answers with arrive ready to fetch and go straight into the list.

`findAlbumTracks(albumId)` skips the identifying as well. It takes a **library
album id**, reads the release that album is identified as from the plugin that
can list it (`albumVM.canFindTracks`), and lists every track on it. There is
nothing to identify: the release returned each track's title, artists, duration
and album already, so a twelve-track record costs one request rather than
twelve.

**A row is marked as already in the library under any id that names it — its
own, then its alternates — and failing that by the recording itself**: same
title, same length to within two seconds, at least one artist in common. That
second test is not a nicety: a catalogue may give each *release* its own id, so
most of a record is typically owned from the singles and shares no id with the
album at all. Expect `inLibrary` to be right about a track the user downloaded
years ago from somewhere else entirely.

Three things follow from listing a *whole* record rather than a selection:

- **Tracks already in the library arrive marked**, and `clearImported` decides
  whether they are also shown. Either way `inDatabaseCount` and
  `stateCounts["inLibrary"]` count them, so a legend can say "9 in library" over
  a list showing the three that are missing.
- **A track that is unavailable is still listed**, as `unavailable`. Nothing can
  fetch it, but it is part of the record, and a list that dropped it would
  silently claim the album is shorter than it is.
- **Pressing it twice does not relist the tracks.** Every row carrying an id
  collides with the one already there and is counted into `duplicatesSkipped`.

`searchTotal` is **not** known when the run starts here, unlike every other
source: an album does not say how long it is until it has been read. It is `1`
until the release answers, then the real count — so quote it in a completion
toast, not in a "starting…" one.

An album with no id, or no enabled plugin that lists releases, is refused
through `error_occurred` before any work starts.

#### The claim: tracks you own that the record does not hold

A listing does not only find what is missing. It also finds tracks the library
**has** that are not on this album — a song downloaded years ago off a single,
or from another pressing — and the run has just proved they belong to this
record. `album_claim_offered(albumId, albumName, trackIds, titles)` offers to put
them on it, and `claimTracksForAlbum(albumId, trackIds)` accepts, answering with
how many were added.

Accepting appends the album to each of those tracks as a **non-primary** one: the
record a claimed track belongs to is never changed, and its editor still shows
that record as the primary chip with this one behind it. The only exception is a
track with no album at all, which gains this one — a track with albums must have
a primary. The album is then arranged against the release it was read from, so
the claimed tracks land in their real slots rather than in a clump at the end,
and `isComplete` is re-decided from that arrangement.

The offer fires **once per album run**, whatever happens afterwards: the
completeness check runs twice off one fetch, and a question the user has declined
must not be asked again when the import it prompted drains. `titles` is
positional against `trackIds`, so a dialog can name what it is asking about
rather than counting it. Nothing is offered when the browse id names no album in
the library, which is the ordinary case for a link pasted straight into this tab.

The slot lives here rather than on `albumVM` because the reorder needs the
release listing, and this view model is the only object still holding it — the
album page navigated away when the run started. A failure is reported through
`error_occurred`; a claim is not worth taking the import tab down over.

#### The import options

Two things decide which scanned files are searched, and they are asked together
because they are answered together:

| | |
|---|---|
| `useFilenameFallback` | whether a file carrying neither an id nor a title+artist pair is identified **by its file name** rather than skipped. Meaningless — and not worth drawing — unless `pluginsVM.hasIdentity` |
| `excludedFormats` | container names the user has turned off — bare and lower-case, `"mp3"` rather than `".mp3"` |

`importPreview(useFilenameFallback, excludedFormats)` answers what that scan
looks like under those options, and changes nothing — call it as often as a
control moves. Before a scan lands it is `{}`.

```js
{
  total: 412, selected: 408, unreadable: 2,
  withExternalId: 120, withTitleArtist: 260, withoutMetadata: 32,
  formats: [
    { ext: "opus", count: 286, selected: 286, untagged: 4,
      excluded: false, transcoded: false },
    { ext: "mp3",  count:  98, selected:  92, untagged: 6,
      excluded: false, transcoded: true },
  ]
}
```

The three identity buckets and `unreadable` describe what was **found**, so they
do not move when an option does. `selected` — on the whole and per format — is
what the run will take, and it accounts for both options already. **Read it
rather than working it out.** A view summing its own totals would be a second
statement of the selection rule, free to drift from the one `beginImport` runs;
this is the same reason `stashAll()` publishes `importState`.

`formats` lists every container the scan held, excluded ones included — a row
that vanished when it was unticked could not be ticked back on. It is ordered
Opus first, then by descending count. `transcoded` says the container costs an
ffmpeg pass on import, and `untagged` is how many files of it the fallback
decides the fate of.

`beginImport(useFilenameFallback, excludedFormats)` starts the run and is the
**only** commit point: it is also where the two options become remembered, so a
view should not write them as its controls move. An import the user backs out of
must not change the next one's defaults. `filenameFallback` and
`excludedFormats` are read-only properties holding what was last committed, and
are what a dialog should open with; they change through `import_options_changed`.

Nothing here is irreversible, which is why it is remembered at all — an unwanted
row is dropped from the import list, not from the library.

`cancelImport()` is how a dismissed options dialog is backed out of. The scan is
finished and holds a candidate set nothing else on the page can reach, so a
dialog that merely closed would strand it — and the next `analyzePaths` would be
refused with "an import is already running".

**One list holds every kind.** A folder, a CSV and a pasted link gathered one
after another all add to the same list, and each row is saved on its own terms.
What a row does is its `isDownload` role, which is the same flag the backend
saves by — so a status cell, a filter or a badge that reads it cannot disagree
with what pressing the button will do. Nothing about the *list* can be read off
a mode:

| To ask | Read |
|---|---|
| what this row is, and what to do about it | the `importState` role |
| what this row does when saved | the `isDownload` role |
| what it costs to import this row | the `sourceFormat` role |
| what the list is made of | `stateCounts`, `pendingDownloadCount`, `pendingStashCount` |
| what the run in flight is doing | `isDownloadMode` |

#### `importState` — the row in one word

Every import row is in exactly one of six states, and the backend is the only
thing that decides which. They are named for **what the user should do**, which
is the question a marking on a row has to answer:

| value | the row | what to do |
|---|---|---|
| `inLibrary` | already imported | nothing |
| `download` | an id an enabled audio source accepts; its audio is fetched by that plugin | import it |
| `stash` | a local file that matched; filed as it is | import it |
| `tagsOnly` | a local file a plugin was asked about and did not recognise, that names itself | import it, and know it arrives without what a match would have added |
| `needsMetadata` | a local file with no title or artist | pair it with a search result — `importFileAs` accepts it |
| `unavailable` | nothing enabled can fetch it, and there is no file | remove it from the list, or turn on a plugin that can |

**Every row carries `identify` underneath: `"matched"`, `"unmatched"` or
`"skipped"`.** With no identity provider enabled nothing is asked, every local
row is `"skipped"`, and a skipped file with a title and artist is simply `stash`
— never `tagsOnly`. That is what keeps a plain install's list from being a wall
of amber describing a search that never ran. `lastRunIdentified` says whether
the run just finished asked anything at all; quote "matched 3 of 8" only when it
did.

`inLibrary` is the state a view may not see *on screen*. `clearImported` — a user
setting, on by default — keeps the list *showing* only rows that still have work
in them: a match the library already has arrives hidden, and a row that finishes
importing goes off screen as it finishes. Draw the state anyway; it is what the
list shows with the setting off, and it is still what a row reads in the moment
between finishing and going.

The rows themselves are **kept** either way. Hiding is a removal from the model
and nothing more — `result_count`, `inDatabaseCount` and `stateCounts` go on
counting them, and turning the setting off inserts them back at their original
positions. So a legend can say "3 in library" over a list showing none of them,
which is the one moment that number is worth saying.

`stashAll()` queues exactly `download`, `stash` and `tagsOnly`; the other three
it skips. **Read this rather than working it out.** A view that re-derived the
rule from `isDownload` / `notFound` / `title` / `artist` would be a second
statement of it, free to drift — which is what this role replaced. Anything
about a row that a view wants to draw differently should key off this string, and
a value it does not recognise should fall through to something inert rather than
to a button.

`sourceFormat` is the bare container name, not a phrase: the field catalog holds
no presentation, so whether `flac` reads as "FLAC → Opus" or anything else is
the interface's decision. Non-Opus files are transcoded to Opus on import, and this is
the only place a row says so before the user commits.

`isDownloadMode` describes the **run**, not the list — it is there to word a
progress line ("Fetching online") and the completion toast ("matched 3 of 8
tracks" rather than "files"). A run has one kind; the list it adds to need
not. The two pending counts are what a header speaks for a list with: they count
the rows an `stashAll()` would actually queue, so a button labelled off them
cannot promise work the press would skip. Nocturne says "Download all" only
when `pendingStashCount` is 0, and "Import all" otherwise.

`importFileAs(url, metadata)` skips steps 1–4 entirely. The sequence above
exists to work out *which track a file is*; when the user has already answered
that, there is nothing left for it to do. Hand it one local file and one
metadata dict and it appends a finished row to the results, ready to stash:

```qml
// A source row the user right-clicked, plus a file they picked.
importVM.importFileAs(fileDialog.selectedFile, sourceVM.sourceRow(uid))
```

This is what makes an untagged file importable with real metadata. The ordinary
import identifies a file by its own tags, so a file with none matches nothing
and arrives with no album, artwork or release date; here the metadata is
supplied rather than guessed, and the row is marked matched because it is.

* *metadata* is read by the snake_case keys `sourceRow` returns — `title`,
  `artist`, `album`, `duration`, `release_date`, `external_ids`,
  `artwork_urls`, `cover_url`. Anything missing degrades to empty, and so does `null`,
  which is what `sourceRow` answers for a uid it no longer knows; the file is
  the only part that has to be real. The QML may build the dict
  itself.
* **It appends.** Several results can be paired with several files and taken in
  one `stashAll()`. An existing selection and scroll position survive, because
  it is an insert and not a model reset.
* It appends onto downloading rows too. Pairing a file by hand is what you do
  for a file too poorly tagged to match, and that is no reason to lose a CSV
  batch already gathered.
* **It fills in a row rather than duplicating it** when the file is already
  listed as one that matched nothing — a `needsMetadata` or `tagsOnly` row. That
  row's whole instruction to the user is "pair this with a search result", and
  this is that pairing, so it lands on the row that asked for it. The row keeps
  its `uid`, and therefore its place and its selection.
* It refuses a repeat, through `error_occurred`: the same **track** — a row
  already matched to one of those ids, whether fetched or filed — or the same
  **file** on a row that *has* already matched. The first would put one
  recording into the library twice; the second would quietly discard the answer
  the user gave first.
* It raises no `search_completed` — no search happened. Watch `hasResults`,
  which is what a results panel should be bound to anyway.
* It needs no audio source: no audio is fetched, only artwork.
* It refuses while a scan or match run is in flight, through `error_occurred`,
  the same as `analyzePaths` does.

Instrumentals are **not** imported here. Attaching one is a per-track act on a
track the library already has, so it lives on `editVM` — see
`importInstrumental` there. It used to be a mode over a whole matched batch,
which meant every file was matched online purely to work out which library
track it belonged to: a network round trip to answer a question the user could
already answer.

`stashAll(includeUnmatched)` decides what happens to files that matched nothing.
They can still be imported from their own tags, but with no album, artwork or
release date, so Nocturne asks first; read `unmatchedImportableCount` for the
number the question turns on. The no-argument form imports everything.

`abortStash()` stops a run: the queue empties and the row being written stops at
its next safe boundary. Watch `isStashing` to swap the start button for a stop
one, `isAborting` for the gap between asking and stopping, and `stashingUid` for
which row to draw a spinner on — a property rather than a signal, because a list
delegate that scrolls out of view is either destroyed or pooled and handed to
another track, and neither carries state a signal left on it.

Properties: `hasResults`, `isAnalyzing`, `isSearching`, `isDownloadMode`,
`isStashing`, `isAborting`, `stashingUid`, `clearImported`,
`filenameFallback`, `excludedFormats`,
`unmatchedImportableCount`,
`removableSelectedCount`, `pendingDownloadCount`, `pendingStashCount`,
`stateCounts`, `result_count`, `lastRunIdentified`, `inDatabaseCount`,
`lastMatchedCount`, `duplicatesSkipped`, `lastInDatabaseCount`,
`searchProgress`, `searchTotal`.

`inDatabaseCount` counts the whole list — including the rows `clearImported` is
holding off screen, which are in the list like any other. `lastMatchedCount`, `duplicatesSkipped` and
`lastInDatabaseCount` are the run that just finished, for a "matched 8 of 12
files · 3 already listed · 2 already in your library" report — quoting a
cumulative total against the per-run `searchTotal` would compare two different
things.

`result_count` is the size of the **list**; `rowCount` is what is on screen. They
differ by exactly the rows `clearImported` is hiding, and a heading naming the
size of an import wants the first.

The last two are different facts and both are worth saying. `duplicatesSkipped`
is about this **list** — a folder dragged in twice. `lastInDatabaseCount` is about
the **run**, and it is what a completion toast quotes against `searchTotal`;
`inDatabaseCount` is the same question asked of the list, and answers it whether
those rows are on screen or not.

`clearImported` is writable, and it is a *user* setting rather than a view's own
presentation state — it belongs in a settings pane, and there is one value for it. Writing it sweeps the list it is turned on
over, announcing each row through `imported_removed` first — and turned off
again, brings those rows back where they were, as ordinary inserts.

`stateCounts` is a map from every `importState` value to how many rows are in
it, zero included — so a legend deciding which chips to show asks the map rather
than discovering that a state it has never seen is simply missing. Pair it with
`uidsInState(state)` and `setSelectedMultiple` to act on a whole state at once:
selecting every `unavailable` row and using **Remove from list** is how a user
clears what will never import without hunting down the list for it.

Slots: `analyzePaths(paths)`, `analyzeCsv(path)`, `importFromSource(key, text)`,
`findAlbumTracks(albumId)`, `importFileAs(url, metadata)`,
`importPreview(useFilenameFallback, excludedFormats)`,
`beginImport(useFilenameFallback, excludedFormats)`,
`stashTrack(uid)`, `stashAll(includeUnmatched)`, `abortStash()`,
`claimTracksForAlbum(albumId, trackIds)`,
`removeSelected()`, `clearResults()`, `cancelImport()`, `uidsInState(state)`,
plus selection and accessor slots — including `selectedUids()`, and the
`selectionChanged` signal that goes with it, which is what tells a view holding
its own copy of the selection that something other than the list changed it.

Signals: `analysis_ready`, `search_completed`,
`search_progress_changed`, `stash_completed(uid, trackId)`,
`stash_failed(uid, error)`, `stash_finished(uid)`, `error_occurred(message)`,
`download_blocked(uid, reason)`, `rows_appended(firstRow, count)`,
`imported_removed(uid)`,
`album_claim_offered(albumId, albumName, trackIds, titles)`,
`import_options_changed`, and change signals for each property.

`imported_removed` says a row is going off screen because it is in the library —
it finished, or `clearImported` was turned on with it already listed. The row
stays *in* the list; only the model stops exposing it. It is
[`queueVM.advance_removed`](#queuevm--the-play-queue) for the import list and
carries the same obligation: it fires **before** the row goes, because afterwards
there is no model row left to read a uid off, and a view that animates removals
needs the uid to tell this departure from one the user asked for. A row that
finished was sent nowhere, so it should not be thrown anywhere. `stash_completed`
does not answer this — it says a row finished, not that it went.

`rows_appended` says that rows landed at the end of the list, and where. Nothing
else answers that: `search_completed` reports that a run finished, not what it
left behind or at which index, and `importFileAs` raises no `search_completed`
at all. Because the list accumulates and keeps its scroll position when it
grows, an arrival goes below the fold — so a view that wants to point at what
just came in has this and nothing else to ask. It fires for a first batch too,
with `firstRow` 0; whether an arrival onto an empty list is worth pointing out
is a question about presentation, and the answer belongs where the pointing
happens. Nocturne skips it, scrolls the first new row to just below the top,
and washes the new rows in the accent for a moment. Rows filled in rather than
added — `importFileAs` landing on the `needsMetadata` row that asked for it —
raise `dataChanged` instead, because nothing was appended.

`download_blocked(uid, reason)` fires when a fetched row (or the whole batch, as
`-1`) needed a download and nothing can do it — no enabled audio source accepts
its ids, or the plugin that does is waiting on its terms. Show `reason`, and
offer Settings → Plugins. Rows that stash a
local file and backing-track imports never raise it: they work from files
already on the machine. `stashAll()` asks the rows, so one fetched row in an
otherwise local batch refuses the whole press — once, as `-1`, rather than once
per row.

### `settingsVM` — persistence

A scoped key/value store. The backend writes what it is given and never looks
inside, so it takes the accent, column widths, window geometry, which pane
was open, anything.

**Two pairs, because there are two kinds of state.**

| Slot | Lands in | |
|---|---|---|
| `value(key, default)` | `settings.json` | Read a preference |
| `setValue(key, value)` | `settings.json` | Write one; flushed to disk shortly after |
| `remove(key)` | `settings.json` | |
| `sessionValue(key, default)` | `session.json` | Read session state |
| `setSessionValue(key, value)` | `session.json` | Write it |
| `removeSession(key)` | `session.json` | |
| `sync()` | both | Flush now — worth calling before a restart |

The test for which pair to use: **session is where you were; settings is how you
like it.** The accent, the sort order and a column width are preferences. The window's size, which page was open and which pane was
showing are session state.

It matters because the two files have different lifetimes. `session.json` is
disposable — a user who deletes it gets a fresh-looking launch and keeps every
preference. `settings.json` is written atomically and travels in a backup.

Keys are placed under `gui.nocturne` in both files, so nothing written here can
reach the backend's own settings or a plugin's. The name is older than the rule
that there is one interface, and stays because it is in every user's vault. A
vault may hold other subtrees beside it from older versions of Kroma, which are
kept and never read.

```qml
Window {
    width:  settingsVM.sessionValue("window.width", 1200)
    height: settingsVM.sessionValue("window.height", 700)

    onClosing: {
        settingsVM.setSessionValue("window.width", Math.round(width))
        settingsVM.setSessionValue("window.height", Math.round(height))
        settingsVM.sync()
    }
}
```

**From a QML singleton.** `settingsVM` is a root-context property, and a
`pragma Singleton` cannot see the root context — which is exactly the file that
usually holds a theme. The same store is registered as a singleton type for that
case:

```qml
import Kroma.Settings 1.0

QtObject {
    property string accent: SettingsStore.value("accent", "aurora")
    onAccentChanged: SettingsStore.setValue("accent", accent)
}
```

Same store, same scoping, same slots. Note that `value()` is a *method*, not a
notifying property: bind to a real property that you seed from it and write back
on change, as above, or nothing will repaint when the value changes. Guard the
writeback until `Component.onCompleted`, or every default will be written straight
back on a first launch.

This carries the interface's own state and nothing else. The backend saves the
queue and everything else it owns on its own schedule.

### `libraryVM` — the field catalog and the vault

| Property | |
|---|---|
| `fields` | `[{key, type, sortable, filterable}]` — every field a track exposes |
| `vaultPath` | string — the vault folder |

No slots and no signals: neither changes while the app is running.

### `backingVM` — generating instrumentals

List model of generation jobs, run strictly one at a time. Importing an
instrumental does not go through this, and `playerVM`'s toggle switches between
the two either way.

Kroma does not make them itself. An enabled plugin that offers `instrumentals`
does, and the queue knows nothing about how. With no such plugin `available` is
false and `generate()` reports why. Instrumentals already in the library play
either way.

Roles: `trackId`, `title`, `artist`, `state`, `progress`, `message`.
`state` is one of `queued`, `running`, `done`, `failed`, `cancelled`.

| Property | Type |
|---|---|
| `jobCount` · `completedCount` · `succeededCount` · `failedCount` | int — completed means it will not run again, whatever the outcome |
| `isRunning` | bool |
| `activeProgress` | int — `0`–`100` within the running track |
| `activeStage` · `activeTitle` | string |
| `available` | bool — whether an enabled plugin makes them. What a Generate button needs |
| `makerName` | string — that plugin's name, or `""` |
| `status` | string — what the plugin last said about being ready, in its own words |
| `statusReady` | bool |
| `isCheckingStatus` | bool |

| Slot | Effect |
|---|---|
| `enqueue(ids)` | Add tracks to the batch. Does not start it. |
| `generate()` | Work through the queue. |
| `cancel()` | Stop the running job if it can be interrupted, and mark everything still queued as cancelled. |
| `removeJob(trackId)` | Drop one job. The running one can only be cancelled. |
| `clearFinished()` | |
| `checkStatusIfNeeded()` | Ask the plugin whether it is ready, unless that is known. Call it when a page showing the answer opens. |
| `checkStatus()` | Ask again. Async, and it may cost the plugin seconds of work. |

Signals: `queue_changed`, `running_changed`, `availability_changed`,
`status_changed`, `error_occurred(message)`, `batch_finished`.

`status` keeps its last answer when the plugins change, until it is asked again.
An answer that may be out of date is more use on screen than a blank.

`enqueue` skips tracks that already have an instrumental, so it is safe to pass
a whole selection.

### `editVM` — editing one track's metadata

Holds a single track while the user changes it. One track, not a selection:
this is where per-track tools belong, and offering "detect this track's key"
for forty rows at once would mean something else entirely. Give the entry point
that calls `load()` the same rule — Nocturne hides its **Edit** menu item
whenever more than one row is selected.

Edits are staged. `load()` snapshots the track; the writable properties below
change only the working copy; `save()` sends the difference. So `isDirty` is
exact, `revert()` costs nothing, and a save never rewrites — or retags — a field
nobody touched.

The track can change while it is open: its album's page is beside the editor, and a
refresh writes to it. The object reads it again then and keeps what is staged, as the
artist and album editors do. Only `load()` drops that.

| Property | Type |
|---|---|
| `hasTrack` | bool — false when the editor is empty |
| `trackId` | int, or `-1` |
| `storedName` | string — its title in the library, whatever has been typed over it |
| `title` · `artists` · `album` · `releaseDate` · `genres` | string, **writable** |
| `musicalKey` · `bpm` | string, **writable** |
| `isrc` · `copyrightText` | string, **writable** |
| `externalIdFields` | list — the id fields the enabled plugins declare; see below |
| `gainDb` | real, **writable** — `-12.0`–`12.0`, this recording's level trim |
| `coverHash` · `durationSeconds` · `dateAdded` · `localIdHex` | read-only context |
| `isDirty` | bool — the working copy differs from what was loaded |
| `isSaving` | bool |
| `canSave` | bool — dirty, not already saving, and the title is not blank |
| `hasInstrumental` | bool — this track already has one |
| `isImportingInstrumental` | bool — an import *or* a fetch is running |
| `isFetchingInstrumental` | bool — the running job is a fetch |
| `canFetchInstrumental` | bool — an enabled audio source can fetch an instrumental by id |
| `isFetching` | bool — a refresh from the source is in flight |
| `canRefresh` | bool — a plugin can refresh this track, and it has an id that plugin declares |
| `refreshLabel` | string — what that source is called, for "Refresh from …" |
| `albumIds` | list, read-only — every album, in the track's own order, `[0]` primary |
| `primaryAlbumName` | string, read-only — the staged `albumIds[0]`'s name |
| `artworkWillChange` | bool — saving now would replace this track's artwork |

| Slot | Effect |
|---|---|
| `load(trackId)` | Open a track, discarding anything staged before it. |
| `save()` | Write the changed fields. No-op unless `canSave`. |
| `revert()` | Drop the staged changes, keeping the track open. |
| `clear()` | Close the editor. |
| `importInstrumental(path)` | Install a local file as this track's instrumental. |
| `setExternalId(key, text)` | Stage one id field's text. Parsed on save. |
| `fetchInstrumental(text)` | Fetch the instrumental *text* names, through a plugin. |
| `refreshFromSource()` | Replace the metadata and artwork with what the stored id's source says. |
| `setArtistIds(ids)` | Stage the track's artists as artist ids. |
| `setAlbums(entries)` | Stage the track's whole album list, `entries[0]` primary. |

`artistIds` is a read-only list property holding the same artists as the
`artists` string, by id. Prefer `setArtistIds` to assigning `artists` whenever
the user picked an artist rather than typing a name: names are resolved by exact
match, so "daft punk" saved beside an existing "Daft Punk" creates a second
artist and neither has the whole catalogue. An id says which row was meant.

Assigning `artists` abandons any staged id selection — the names are then what
the user means. Use `artistsVM.suggest` and `artistsVM.idForName` to turn typing
into ids; `gui/components/chips/ArtistChips.qml` does it.

#### Albums are a list, and the head of it means something

A track can be on its original release and on three compilations. `albumIds`
holds all of them in the track's own order, and **`[0]` is the album it belongs
to** — the record whose artwork it carries and whose name `album` shows. `album`
itself is unchanged: reading it gives the primary's name, and assigning it sets
the primary *without removing anything*, which is what a tag or a CSV cell can
express and all it can express.

`setAlbums(entries)` is the whole list. Each entry is `{id, name}`, and an `id`
of `0` is a name the user typed that will be created on save. Both halves are
needed, unlike `setArtistIds`:

> Two unrelated records really are both called "Greatest Hits", so an album is
> resolved by name **and lead artist**. An id says which row was meant; a name is
> what a row that does not exist yet has to be made from. `albumsVM.idForName`
> answers with the oldest match and says so — prefer `albumsVM.suggest`, where
> the user can see which record they are picking.

It also **replaces** the list, where assigning `album` adds to it. That is the
difference between a field showing one name and a field showing all of them: what
is not in the list the user is looking at was taken off on purpose.

Assigning `album` abandons a staged `setAlbums` selection, the same way assigning
`artists` abandons staged ids. `gui/components/chips/AlbumChips.qml` does it.

**`artworkWillChange`** is true when saving now would move the track's artwork:
the staged primary is a different album from the one loaded, that album has a
cover, and it is not the one the track already carries. Ask before calling
`save()` when it is set — the write reaches the audio file, and `primaryAlbumName`
is there to name the album in the question. Ignored, the save simply
happens without asking. A brand-new album never sets it, because
an album that does not exist yet has no artwork to adopt.

Refusals stay all-or-nothing here too: if the album's cover cannot be read back
to embed, `save()` emits `error_occurred` and writes **nothing**, rather than
committing the reorder and leaving the track carrying artwork its own album
disagrees with.

Signals: `track_changed`, `dirty_changed`, `saving_changed`, `saved(trackId)`,
`error_occurred(message)`, `instrumental_changed`,
`instrumental_imported(trackId)`, `ids_changed`, `fetching_changed`,
`overwrite_offered(value)`, `refreshed(trackId)`,
`gain_preview_requested(trackId, db)`, `gain_preview_cleared`.

`gainDb` is the one field that is a **number** rather than a string, because the
control behind it is a slider and there is nothing for a user to mistype. It is
also the one field that is **not mirrored into the Opus file** — it lives only
in the library database, so moving it never opens the audio file. Values outside
`±12` are clamped, and `0.0` — "as recorded" — is an ordinary value to save
rather than a request to clear anything.

The two gain signals are wired to `playerVM.set_gain_preview` and
`clear_gain_preview` in the backend, so **the QML does not have to connect them**:
assigning `gainDb` is already audible if that track is playing, and `revert()`,
`clear()` and opening another track already take it back. A level is set by ear,
and a slider you cannot hear until you press Save is a guess. Do not bind the
slider's value to `gainDb` — like every other field here it is pushed on
`track_changed`, so a binding would be overwritten by typing into it.

`importInstrumental` transcodes off the UI thread and needs nothing from the
network: the track is the one already open, so there is nothing to search for.
The file must be **exactly** the mix's length or it is refused through
`error_occurred` — the toggle happens mid-playback. Whatever format it arrives
in it is stored as Opus with every tag stripped, because the metadata belongs to
the track and a second copy in `bt/` could only go stale. It is filed under the
mix's own id, so the two files share a name and nothing else records the pairing.

`fetchInstrumental(text)` reads *text* with the instrumental kind's own parse
rules, so a user can paste a link and press a button without saving first. Offer
it only while `canFetchInstrumental`. It is a fetch like any other — it needs an
enabled audio source whose terms are agreed to, and says so through
`error_occurred` otherwise. Unlike an import it is installed **whatever its
length**: a separate upload is rarely the mix's length to the frame, so the
toggle is only as seamless as the two happen to line up. On success the id is
written to the track and settles in the editor, leaving every other staged field
staged, and `instrumental_imported` fires exactly as it does for an import.
Imports and fetches share one slot — `isImportingInstrumental` covers both.

`artists` and `genres` are comma-separated name lists and replace the track's
existing sets outright; names that are new to the library are created. The
values are all strings — including `bpm` and `releaseDate` — so a half-typed
entry is never fought with. They are parsed on save: a date accepts a year,
`YYYY-MM`, or a full date; a key accepts musical or camelot notation; a Spotify
field, or a plugin's id field, accepts a bare id or a full link.

Two behaviours worth designing around:

- **Bind nothing to the writable properties.** `track_changed` fires on load,
  revert and after a save, and your fields should be refilled from the view
  model then — a two-way binding into a text input that also assigns to itself
  will be destroyed by the first keystroke.
- **Text that cannot be parsed is refused, not discarded.** `save()` emits
  `error_occurred` and writes nothing rather than treating an unrecognised id
  as a request to clear the field. Show the message.
- **A recording id already on another track is refused too.** One id belongs
  to one track — online search shows a checkmark instead of a download button
  for a result the library already has, and that lookup answers with a single
  track id. A save that would create a second holder emits `error_occurred` naming
  the track that has it and writes **nothing at all**, the other edited fields
  included, so Save never half-applies. The staged edits survive; correcting the
  id and saving again is all that is needed.

Saving writes the library database *and* the track's own Opus tags. The
database is the source of truth and commits first; if the file cannot be
rewritten — most often because it is the track currently playing — the save
still succeeds and `error_occurred` carries a warning saying so. Treat that as
a notice, not a failure.

#### Ids a plugin declares

`externalIdFields` is one entry per id kind an **enabled** plugin declares for
tracks: `{key, label, sourceLabel, role, value, saved, url, editable, iconUrl}`.
`role` says where a field belongs — `"recording"` ids name the track,
`"instrumental"` ids name where its instrumental came from. `value` is the staged
text, `saved` what is stored, and `url` where the saved id points. A field with
`editable` false has no parse rules and is shown read-only.

Push `value` into a field when the list arrives and call `setExternalId(key,
text)` as the user types — the same push-don't-bind rule as every other field.
The list is rebuilt on `ids_changed`, which fires on load, revert, save and
whenever a plugin is turned on or off.

**Turning a plugin off never costs an id.** Its fields leave the list, but every
id stays staged underneath and only kinds the user *changed* are sent on save —
so saving a rename with a plugin off cannot clear an id nobody can see. Emptying
a visible field is the one way to clear an id.

#### Refreshing from the source

A save that changes a recording id to a new non-empty value emits
**`overwrite_offered(value)`** once the save itself has landed, when a plugin can
refresh it. Ask the user a yes/no question with it and call `refreshFromSource()`
on yes. `canRefresh` and `refreshLabel` offer the same thing as a button.

The reason it is worth asking is that a wrong id is rarely wrong alone. A track
matched to the wrong recording on import took that recording's title, artist,
album and cover with it, so the id is the one field that, once corrected, can
put all the others right — which is why no other field offers this.

What the refresh replaces: `title`, `artists`, `album`, `releaseDate`, the
embedded lyrics, and the artwork — in the library database, in the cover cache,
and in the track's own Opus tags. **Only fields the source actually supplies**,
and only when non-empty: tempo, key, ISRC, copyright and the Spotify id are never
cleared, because a fetch that knows nothing about a field is not a fetch saying
the field is empty.

What it does not touch: **the audio file**, which is never fetched again, and
**`durationSeconds`**, which describes that file. It needs a metadata provider,
not an audio source, and no agreement to terms — reading what a recording is
called is not obtaining it.

### `artistsVM` — every artist

List model, one row per artist, with its own roles and the shared library
collection selection/playback methods above.

| Role | Type |
|---|---|
| `artistId` | int |
| `name` | string |
| `imageHash` | string — key for `image://cover/`, the same cache album art uses |
| `totalDuration` | real — seconds across all credited tracks |
| `trackCount` | int |
| `externalIds` | map — the artist's ids an enabled plugin declares, `{"provider:kind": value}` |
| `needsAttention` | bool — the name looks like several artists run together |
| `isIdentified` | bool — `externalIds` is not empty |

| Property | |
|---|---|
| `count` | int |
| `sortField` | string, **writable** — `"trackCount"` (default), `"name"`, `"dateAdded"`, or `"totalDuration"` |
| `sortAscending` | bool, **writable** — defaults to `false` |

| Slot | Returns / effect |
|---|---|
| `refresh()` | Re-read the list. |
| `suggest(text[, limit])` | `[{id, name, imageHash, trackCount, externalIds, isIdentified}]`, best match first. |
| `artist(artistId)` | One artist as an object, or `null`. |
| `idForName(name)` | The id of the artist with that name, ignoring case, or `0`. |

Signals: `counts_changed`, `sort_changed`.

The sort pair is named as `TrackQuery`'s is, so a sort control written against
one reads the other unchanged — only the keys differ. `"dateAdded"` orders by the artist row id, because artists carry no
timestamp and the id is the order they were created in. An unrecognised key
falls back to `"trackCount"` rather than raising, so a preference left over from
an older version shows a library instead of an error. Existing sorts happen in SQL;
aggregate duration sorting uses the batched summary. Changing either property resets the model.

Unlike a track list this one is not demand-driven — it loads whole and resets on
change. Artists are bounded by the size of the library rather than by anything a
user types, so paging would cost more than it saved. That also means a plain
`GridView` or `ListView` bound straight to it is enough; there is no `active`
gate to honour and no demand to register. Nocturne's Library page does exactly
that behind its Tracks/Artists toggle.

`idForName` is worth building on. `artists.name` is unique but matched exactly,
so "daft punk" saved beside an existing "Daft Punk" creates a second artist and
splits the catalogue between the two with nothing afterwards able to tell they
were the same. An input that resolves what was typed to an existing id before
committing it is what stops that, and it is why `editVM.setArtistIds` exists.

### `artistVM` — the artist that is open

`artistVM` and `artistEditVM` are two objects with the same members. `artistVM` is
the artist whose page is open. `artistEditVM` is the artist being edited. Load each
one on its own. Staging a name in `artistEditVM` changes nothing in `artistVM`, and
a save reaches it as every other change to the library does.

Each holds one artist, staged the way `editVM` stages a track: `load()` snapshots
it, the writable properties change only the working copy, `save()` sends the
difference. So `isDirty` is exact and `revert()` costs nothing. A change from elsewhere,
or the end of a refresh, keeps what is staged. Stage fields only in
`artistEditVM`. Two objects with unsaved changes to one artist would overwrite each
other.

One artist rather than a selection, for `editVM`'s reason: the per-artist tools
here have no batch meaning.

| Property | Type |
|---|---|
| `hasArtist` | bool |
| `artistId` | int, or `-1` |
| `name` | string, **writable** |
| `storedName` | string — its name in the library, whatever has been typed over it |
| `externalIdFields` | list — the artist id fields the enabled plugins declare, as on `editVM` |
| `identifiedLabel` · `identifiedIcon` | string — where the artist is identified, in its plugin's words, and that plugin's picture; `""` when not |
| `imageHash` · `trackCount` | read-only context |
| `needsAttention` | bool — the stored name looks compound |
| `isDirty` · `isSaving` · `canSave` | bool |
| `isFetching` | bool — one flag for both jobs below |
| `canRefresh` · `canIdentify` | bool — whether an enabled plugin can do each, for this artist |
| `refreshLabel` | string — what the source is called, for "Refresh from …" |

| Slot | Effect |
|---|---|
| `load(artistId)` | Open an artist, discarding anything staged. |
| `revert()` · `clear()` | |
| `save()` | Write the changed fields. No-op unless `canSave`. |
| `setExternalId(key, text)` | Stage one id field's text. |
| `refreshFromSource()` | Replace the name and portrait from the stored id's source. |
| `identifyFromTracks()` | Work out the artist's id from tracks of theirs, and write it and the portrait. |
| `proposedSplit()` | The artists this name is probably hiding, or `[]`. |
| `splitInto(names)` | Re-credit every track to those artists and delete this one. |
| `trackIds()` | Every track credited to the open artist, for "play all". |

Signals: `artist_changed`, `dirty_changed`, `saving_changed`, `saved(artistId)`,
`error_occurred(message)`, `ids_changed`, `fetching_changed`,
`overwrite_offered(value)`, `refreshed(artistId)`, `split_completed(count)`.

`identifyFromTracks` and `refreshFromSource` share `isFetching` rather than
having a flag each. They are the same job reached from different starting
points — both end in an identity and a portrait — and they must never run at
once, because the second would write over what the first just decided.

Bind nothing to the writable properties, for the reason [`editVM`](#editvm--editing-one-tracks-metadata)
gives: `artist_changed` fires on load, revert and after a save, and a two-way
binding into a text input is destroyed by the first keystroke. The id fields
follow `editVM`'s rules exactly, including that a plugin turned off never costs
an id.

#### Identity, and finding it

An artist's id is whatever kind the enabled plugin declares for artists — for
the Fetch Audio Online plugin, a YouTube Music channel, which is what yields a
real portrait and a canonical name. A save that sets a new non-empty id emits
**`overwrite_offered(value)`** once the save has landed. Ask a yes/no question
with it and call `refreshFromSource()` on yes. What the refresh replaces is the
`name` and the portrait, and only what the source actually supplied — a fetch
that could not reach a picture is not a fetch saying the artist has none. It
touches no track.

Nobody knows an artist's id by heart, so **`identifyFromTracks` works it out
from the artist's own music.** It hands the identity provider the artist's name
and a few of their tracks that carry an id of their own, newest first; the
plugin knows who is credited on those recordings, and answers with an id or
with nothing.

It writes the id and the portrait itself, rather than staging them. An id
arrived at this way is not a guess for the user to confirm, and a portrait
cannot be staged in any case: `imageHash` is read-only. The **name is left
alone** — the match was made *by* name, so the catalogue's spelling can only
differ in case or punctuation, and a rename that collided would be refused and
take the id with it. `refreshed(artistId)` is what it answers with.

It refuses, with `error_occurred`, rather than guessing:

- when the artist is already identified — `refreshFromSource` is that job;
- when none of their tracks carries an id, so there is nothing to ask about;
- when the plugin credits none of those tracks to this artist's name;
- when another artist already holds the id it found.

The last three write nothing at all. That matters more here than it looks: no
part of this application ever *overwrites* an artist's id, so an id recorded
wrongly is wrong permanently and every portrait fetched from it afterwards is
wrong too.

Neither needs an audio source or agreement to a plugin's terms: reading what an
artist is called is not obtaining a recording.

#### Splitting: the repair

Tracks arrive with artist strings their source flattened — a tag, a CSV cell or
a fetched file hands over one string, and it is sometimes `person1/person2`. Only commas are split on the way
in, deliberately: `/` would tear `AC/DC` in half every time it was written, and a
wrong split is far more work to undo than a missed one.

So compound rows exist, and `splitInto` is how they stop existing. Every track
the artist has is re-credited to the named artists and the original row is
deleted. `proposedSplit()` suggests names from the separators in the current one
— **a suggestion only**: it flags `AC/DC` exactly as readily as `person1/person2`,
and nothing but a person can tell those apart. Show it, let it be edited, and
confirm before acting; name the number of tracks that will move.

Names that already exist are **reused rather than duplicated**, which quietly
makes this the merge tool as well: splitting `person1/person2` in a library that
already knows `person1` folds into that artist and their catalogue comes out
whole. That is also why renaming an artist to a name another one holds is
refused — split is the operation allowed to combine artists, because it is the
one where the user named the targets.

Naming the artist being split among the targets keeps it: splitting `A & B` into
`A & B` and `B` leaves both, with the tracks credited to each. Only an artist the
user did *not* name goes.

A refusal writes **nothing at all**, the other edited fields included, so a save
never half-applies. The staged edits survive.

Artists that end up crediting no tracks — after a split, or after a track edit
moved their last song away — are deleted automatically. Nothing used to remove an
artist row, so the list accumulated debris from every edit.

### `albumsVM` — every album

The album counterpart of `artistsVM`, and the same shape: a flat list model that
loads whole rather than on demand, because albums are bounded by the size of the
library rather than by anything the user types.

**Roles:** `albumId`, `name`, `coverHash`, `trackCount`, `externalIds`,
`needsAttention`, `isComplete`, `isIdentified`, `totalDuration`, `primaryArtists`,
`releaseDate`. `totalDuration` is seconds; `releaseDate` is the first known
track date in album order, or `0`. `primaryArtists` joins majority contributors
(credited on strictly more than half the tracks), falling back to every contributor
tied for the highest count. `externalIds` and `isIdentified`
follow `artistsVM`'s: only ids an enabled plugin declares.

**Properties:** `count`, `sortField`, `sortAscending`.
`sortField` supports `trackCount`, `name`, `dateAdded`, `totalDuration`,
`primaryArtists`, `releaseDate`, and `isComplete`; unrecognized keys fall back
to the default rather than raising.

**Slots:** `refresh()`, `suggest(query, limit)`, `album(albumId)`,
`idForName(name)`.

`needsAttention` means *this album's own tracks and its sleeve do not all carry
the same picture* — see `albumVM` below for what "its own" excludes and why. The
album's `coverHash` counts: an identified album holds the release's real
artwork, and if no file was ever tagged with it every track
disagrees with the cover shown beside them while the covers among the tracks
agree perfectly. An album with no cover of its own is not in disagreement with
anything. `idForName` can be genuinely
ambiguous here where the artist version cannot: two albums may share a name, so
it answers with the oldest and a view that cares should use `suggest` and let the
user see which record they are picking.

Collection sorting uses stable ID tie-breaking.

`isComplete` means *this album holds every track the release has*, and it is the
one thing here that is **stored rather than worked out**. Everything else about
an album can be recomputed from the library; whether the copy is the whole record
can only be settled against a release listing from a plugin, so it is the
record of a check that happened rather than a cached answer.

Three things set it, all through the same rule: `importVM.findAlbumTracks()` when
the listing comes back and the library already holds all of it,
`albumVM.reorderFromSource()` when every release track matched, and an import
run finishing with nothing left missing. All three require the album to hold
**exactly** the release — a record with a bonus track the release never named is
not marked, because "this is the whole record" would then be describing
something else. A listing that fails or comes back empty is evidence of neither
answer and leaves the flag alone.

**It clears itself on any change to the album's membership** — a track added,
removed, split out, or deleted. Re-ordering does not clear it, and neither does
making a track primary for a different album; neither changes what is on the
record. A view can therefore treat it as live rather than as something it has to
re-verify, and `albumVM.isComplete` is writable for the record the application
cannot check: local rips, a release no plugin's catalogue carries.

### `albumVM` — the album that is open

`albumVM` is the album whose page is open and `albumEditVM` the album being edited.
They have the same members and relate as `artistVM` and `artistEditVM` do. The jobs
that read a release or write files can be started from either. While one of them works
on an album, `isBusy` is true on both. Neither starts another job on that album then,
splits it or takes its cover from a track. They say so through `error_occurred`.

**Properties:** `albumId`, `hasAlbum`, `name`, `storedName`, `externalIdFields`, `coverHash`,
`trackCount`, `needsAttention`, `isComplete`, `isDirty`, `canSave`, `isSaving`,
`isBusy`, `unifyDone`, `unifyTotal`, `isIdentified`,
`identifiedLabel`, `identifiedIcon`, `canRefresh`, `canIdentify`,
`canFindTracks`, `canReorder`, `refreshLabel`.

`isComplete` is **writable and staged**, like `name` and the id fields — toggling
it arms `canSave` and `revert()` takes it back, so an editor saves them all
together rather than having one control that writes on its own.

`isIdentified` reads the row whatever is enabled — it is what the cover rule
below follows — while `identifiedLabel` is empty unless an enabled plugin
declares the id. `canFindTracks` and `canReorder` are true when the album has
an id and an enabled plugin can list its release; show *Find tracks* and
*Reorder from …* only then.

**Slots:** `load(albumId)`, `revert()`, `clear()`, `save()`,
`setExternalId(key, text)`, `refreshFromSource()`, `identifyFromTracks()`,
`reorderFromSource()`,
`coverGroups()`, `useFirstTrackArtwork()`, `splitOut(trackIds)`,
`unify(coverHash, trackIds)`, `trackIds()`,
`visitingTrackIds()`, `contributingArtists()`.

**Signals:** `saved(albumId)`, `error_occurred(message)`,
`ids_changed`, `fetching_changed`, `overwrite_offered(value)`,
`refreshed(albumId)`, `split_completed(albumId)`, `unify_progress(done, total)`,
`unify_completed(count)`, `reorder_completed(matched, moved, unmatchedTitles)`.

Fields are staged, as the track and artist editors stage theirs, and a refusal
writes **nothing at all** while the staged text survives.

#### Identity: the id names a release

An album's id is whatever kind the enabled plugin declares for albums, read
from what the user pastes by that kind's own parse rules — a link is reduced to
its id, and text no rule recognises is refused rather than stored. Nothing in
this application ever overwrites a stored album id with one a plugin returns:
an id recorded wrongly is wrong permanently.

Two albums may not hold the same id. `save()` refuses the collision by
name. Two albums *may* share a `name` — that is not a conflict and is never
refused, because it is exactly what splitting produces.

#### Who is on it: the contributing artists

`contributingArtists()` returns
`[{artistId, name, imageHash, trackCount, isMain}]` — everyone credited on any
of the album's tracks, most-credited first. `imageHash` keys the same
`image://cover/` store an album's sleeve does, so one provider draws a portrait
and a record alike.

Ties go to whoever the record introduces first: earliest in the running order,
and within one track, earliest in that track's credits. Both of those are
orderings a user arranged by hand, which is what makes the head of the list read
as a record's billing rather than as an alphabet — on a split EP the two leads
tie on count and the one who opens the record leads the chips. A view should draw
the list in the order it arrives and never re-sort it; the tie-break is not
visible in any field of the returned rows.

`isMain` marks an artist credited on **strictly more than half** the record —
who made it, as opposed to who visited it. Exactly half is not a majority, so a
split release where two artists take a side each has no main artist rather than
two of them. The denominator is every track on the album, including one nobody
is credited on at all: such a track appears in none of these rows, but it is
still a track the others are not on, and it is counted in the track count a view
prints beside these names.

The main artists are always a **leading run**
of the list — a majority count beats every non-majority count, and the list is
already ordered by count — so a view drawing them larger never has a large chip
turn up behind a small one.

**Every track counts, including one this album is not primary for.** A single
visiting from another record is still on this one, and the `trackCount` beside
these names counts it too. That is the opposite of the rule `needsAttention` and
`coverGroups()` follow, and deliberately so: artwork is a claim about a *file*
that only the file's own album may make, while a credit is a fact about the
recording wherever it happens to be filed.

A slot rather than a property, so nothing signals when the answer changes: it is
a join over every track on the record, and recomputing it on each
`album_changed` would cost one per keystroke in the name field. Read it when the
album opens, when `albumTracksVM`'s `album_changed` fires — that is the set of
tracks moving — and when the album page becomes visible again, because a credit
is edited through [`editVM`](#editvm--editing-one-tracks-metadata), which
touches neither of these view models.

#### What the id is worth: the release's contents, and its order

Four things read the stored id, and they answer four different questions:

| | |
|---|---|
| `refreshFromSource()` | what the record is *called*, and what its sleeve is |
| `importVM.findAlbumTracks(albumId)` | what is *on* it — see [`importVM`](#importvm--bringing-music-in) |
| `importVM.claimTracksForAlbum(albumId, trackIds)` | which tracks you already own *belong* on it — see [the claim](#the-claim-tracks-you-own-that-the-record-does-not-hold) |
| `reorderFromSource()` | what *order* it goes in |

`reorderFromSource()` applies the release's running order to
`track_albums.position` — the same thing a drag writes, arrived at from the
record rather than by hand. It **applies immediately**; there is no preview and
no confirmation, because a running order is one write that a drag can undo and
nothing a preview said would be clearer than the reordered list itself.

A track is placed by its ids — its own, then its alternates — and failing that
by an exact title match against what is left of the release, so a track nobody
identified can still be placed when its title matches. Those that cannot are not
left out of the album — they keep their relative order
**after** everything the release named, and come back in the signal:

| `reorder_completed` | |
|---|---|
| `matched` | how many tracks were on the release |
| `moved` | `false` when the album already read that way. Not a failure — say "already in that order" rather than claiming a change |
| `unmatchedTitles` | the tracks the release did not name, now at the end, in their new order |

Name them rather than counting them. "2 tracks moved to the end" leaves the user
scrolling to work out which two, and the titles are in the signal precisely so it
does not have to.

An album none of whose tracks are on the release is **refused**, through
`error_occurred`, rather than quietly reordering nothing: an id pointing at the
wrong record and an album of local rips both land there, and either is worth
knowing about.

#### Artwork: where an album's cover comes from

In order of preference, and the interface should say which case it is in:

1. If the album is identified (`isIdentified`), its cover comes from the release
   and is authoritative — it is the release's own artwork rather than whatever a
   particular file was tagged with. `useFirstTrackArtwork()` refuses in this case.
2. Otherwise it is seeded from the first of the album's tracks that has one.

#### Artwork: unify and split

An album whose tracks disagree about their cover is flagged, never repaired
automatically — the two repairs answer different questions about the world and
nothing in the data can tell which applies.

**The rule that governs the whole flow:** a track's artwork belongs to the album
it is **primary** for. A track that merely appears on this album — a single
turning up on a compilation — carries its own record's cover, correctly. So:

- `needsAttention` and `coverGroups()` consider **only** the tracks this album is
  primary for. A visiting track can never make an album look broken.
- `visitingTrackIds()` returns the others, so a view can explain why an album
  legitimately shows more than one cover.
- `unify(coverHash, trackIds)` rewrites **exactly** the tracks it is given and
  never widens the set. Which tracks change is the user's judgement; a view must
  offer the choice rather than acting on a whole album.

`unify` always points the album's own `coverHash` at the keeper too, and it does
so **even for an identified album** — unlike `useFirstTrackArtwork()`, which
still refuses one. The difference is who decided: seeding guesses from whatever a
file happened to be tagged with, and a release id is better evidence than that,
while a user who picked a cover out of a dialog looked at both.

**An empty `trackIds` is a valid call**, not a no-op. It is the repair for the
case where every track already agrees and only the album row is out of step:
nothing is embedded, no file is opened, and `unify_completed` reports `0` — which
means "the sleeve moved", not "nothing happened". A view that disables its button
on an empty selection makes that repair unreachable, which is exactly what the
button here once did.

`coverGroups()` returns `[{coverHash, trackIds, titles, isAlbumCover}]`, biggest
group first, and never leads with the empty-hash group — unifying *onto* "no
artwork" would strip the album rather than repair it.

The album's own sleeve is one of the groups, marked `isAlbumCover`, **even when
its `trackIds` is empty**. That is not a group to hide: it is the repair for the
disagreement between an identified album and files that were never tagged with
its artwork, and there is no other way to reach it. For an identified album it
leads the list, because that sleeve came from the release rather
than from whatever a particular file happened to carry — the one case where the
fewest-files default is the wrong answer.

A split dialog should drop the empty groups: dividing an album between two
records is a question about tracks, and a group with none says nothing about it.

Unify rewrites audio files, because the embedded picture in each Opus file is
what survives a rebuilt cache; a database-only change would be undone by the next
rescan. So it runs on a worker, reports `unify_progress`, and can be cancelled
between tracks. A file it could not open — the playing track on Windows, most
likely — is skipped and *not* claimed in the database.

`splitOut(trackIds)` is the other answer: the named tracks move to a **new album
with the same name and a new id**. The new row gets no release id, whatever the
source had, because a release id names one record and at most one of the two can
still be it. Splitting out every track is refused.

Note that this is the opposite operation to `artistVM`'s split despite the shared
word: that one merges rows by name, this one divides one row into two.

### `playlistEditVM` — the playlist being edited

One playlist, staged as the other editors stage theirs. Opening a playlist's page does
not load it here. Its page and its tracks are [`playlistTracksVM`](#playlisttracksvm--one-open-playlist).

| Property | Type |
|---|---|
| `hasPlaylist` | bool |
| `playlistId` | int, or `-1` |
| `name` | string, **writable** |
| `storedName` | string — its name in the library, whatever has been typed over it |
| `coverHash` · `trackCount` | read-only context |
| `isDirty` · `isSaving` · `canSave` | bool |

| Slot | Effect |
|---|---|
| `load(playlistId)` | Open a playlist, discarding anything staged. |
| `revert()` · `clear()` | |
| `save()` | Write the name. No-op unless `canSave`. |

Signals: `playlist_changed`, `dirty_changed`, `saving_changed`, `saved(playlistId)`,
`error_occurred(message)`.

A name that is empty cannot be saved. A name the library refuses reaches
`error_occurred`, and what was typed stays staged. A playlist's cover follows its
tracks, so there is nothing to edit about it.

### `albumTracksVM` — one open album

A track list model, like `playlistTracksVM`, and for the same reason: an album's
running order is stored rather than derived, so it cannot be expressed as a
`TrackQuery` — sorting goes through the field catalog and a running order is not
a field.

**Properties:** `albumId` (writable, the same as `load()`), `trackCount`.
**Slots:** `load(albumId)`, `trackIds()`,
`removeSelectedFromAlbum()`, plus the reorder pair below.

**The reorder contract**, identical to `playlistTracksVM`'s:

| Slot | Meaning |
|---|---|
| `moveRows(rows, to)` | Move the given rows so they land contiguously at `to`, in their own order. `to` is an index into the list **with the moved rows already taken out** — the only phrasing that stays unambiguous when the selection straddles the drop point |
| `removeAtRows(rows)` | Take those rows off the **album**, not out of the library |

A view that implements a drag should call these; `TrackTable` finds them by
name and turns the row-number column into a grip when it does. One database write
lands per gesture, at the end.

**`album_changed` is the signal to listen to, not `rowsMoved`.** Qt's own
`rowsMoved` goes out once per row *while* a drag is being applied, before the new
order has been written — so anything that answers a question about the **album**
rather than about a row reads the order the drag started from if it is woken
there. `album_changed` fires on load, on every bus event that moves the
membership, after a removal, and once after a reorder has been persisted. The
album page's contributing artists hang off it for exactly this reason: their
tie-break is the running order, so they are wrong by one gesture if they are told
too early.

### `exportVM` — copying tracks out of the library

The library keeps every track as Opus under a name derived from its database id.
Export is the way back out: readable filenames, a format the destination device
plays, and tags written from the database rather than from whatever happens to
be inside the file. Nobody should have to open the vault directory to get their
own music.

Files land in a folder named after what was exported, created inside the
destination the user picked. A second export of the same thing gets a
`" (2)"` folder rather than merging into the first, and within a folder a
filename collision is suffixed the same way — nothing is ever overwritten.

One export runs at a time.

| Property | Type |
|---|---|
| `formats` · `formatLabels` | list — `["opus","mp3"]` and `[".opus",".mp3"]`, index for index |
| `format` | string, **writable** — persisted between sessions |
| `destination` | string, **writable** — a plain path; assigning a `file://` URL works |
| `unavailableReason` | string — why the chosen format cannot be produced here, or `""` |
| `canExport` | bool — pressing Export now would do something |
| `isRunning` | bool |
| `stage` | string — the track currently being written |
| `processed` · `total` · `progress` | int — count, count, and 0–100 |

| Slot | Effect |
|---|---|
| `exportPlaylist(playlistId)` | Export a whole playlist, in playlist order. |
| `exportTracks(trackIds[, name])` | Export any selection, in the order given. `name` is the folder the copies land in and defaults to `"Tracks"` — pass the album's name to export a record under its own. |
| `cancel()` | Stop after the track currently being written. |

Signals: `settings_changed`, `running_changed`, `progress_changed`,
`error_occurred(message)`, `export_finished(exported, skipped, destination)`.

Three behaviours worth designing around:

- **`unavailableReason` is where a missing dependency surfaces.** `.mp3` needs
  ffmpeg, which a from-source checkout may not have. Paint the string next to
  the format picker; `canExport` is already false when it is non-empty.
- **A skipped track is not a failed export.** A track whose audio file has gone
  missing is counted into `export_finished`'s `skipped` and the rest of the run
  continues. Report both numbers.
- **Don't bind a segmented control to `format`.** Like `editVM`'s fields, a
  control that assigns to itself will destroy the binding — push the value in on
  `settings_changed` instead.

---

### `backupVM` — replicating the vault

Export copies music *out*. Backup copies the whole vault — audio,
instrumentals, the databases and settings — to a second
location, and does it incrementally: a library of 1000 tracks that gained 50
writes 50 files, not 1050.

The finished backup is itself a valid vault, so recovering from a lost drive is
a matter of opening it in the normal picker. There is no restore direction and
does not need to be one.

**This runs in two passes with the user in between, and a view must not collapse
them.** A vault names every audio file by its track id alone, so two unrelated
libraries have colliding filenames from top to bottom. A sync pointed at
somebody else's backup would overwrite it file for file with neither side
looking wrong. `scan()` therefore writes nothing and produces a plan; only
`confirm()` writes, and it executes that same plan.

| Property | Type |
|---|---|
| `phase` | string — `"idle"`, `"scanning"`, `"review"`, `"applying"`, `"done"` |
| `isRunning` | bool — true during `scanning` and `applying` |
| `destination` | string, **writable** — a plain path; assigning a `file://` URL works |
| `actionLabel` | string — `"Create backup"` or `"Sync backup"` |
| `includeTracks` · `includeBacking` · `includeHistory` | bool, **writable** — persisted. Leaving history out keeps any copy an earlier backup made |
| `canScan` · `canConfirm` | bool |
| `stage` · `processed` · `total` · `progress` | string, int, int, 0–100 |
| `addedCount` · `updatedCount` · `unchangedCount` · `extraCount` | int — the plan |
| `writeMb` · `extraMb` · `backupBeforeMb` · `backupAfterMb` · `freeMb` | real |
| `identityMismatch` · `identityUnverified` | bool |
| `sourceVaultId` · `backupVaultId` · `backupCreatedAt` | string |
| `deleteExtras` | bool, **writable** — deliberately *not* persisted |
| `overrideMismatch` | bool, **writable** |
| `fullVerify` | bool — no usable index, so every file is being hashed |
| `warnings` | list of strings — space, staleness, an interrupted previous run |
| `writtenCount` · `deletedCount` · `resultWarnings` | int, int, list — the finished run |

| Slot | Effect |
|---|---|
| `chooseFolder(url)` | Resolve a picked folder and set `destination`; returns the path. |
| `scan()` | Work out what a sync would do. Writes nothing. |
| `confirm()` | Carry out the plan on screen. |
| `cancel()` | Stop after the file currently being written. |
| `reset()` | Drop the plan and return to `idle`. |

Signals: `settings_changed`, `phase_changed`, `progress_changed`,
`plan_changed`, `error_occurred(message)`,
`backup_finished(written, deleted, destination)`.

Four behaviours worth designing around:

- **`identityMismatch` is a stop, not a warning.** It means the folder is a
  backup of a *different* library. `canConfirm` stays false until
  `overrideMismatch` is set, and that must be its own deliberate control —
  never the confirm button, and never on by default. Show both ids.
- **`identityUnverified` is a caution.** A backup made before vault ids existed
  cannot prove what it belongs to. Confirming adopts it. Say so; do not block.
- **`deleteExtras` starts false every time and is never remembered.** Removing
  files is the one irreversible thing here, so it is a decision made against a
  specific set of numbers. Report `extraCount` and `extraMb` whether or not the
  toggle is on — a backup that quietly grows forever is a surprise too.
- **Use `chooseFolder` rather than assigning `destination` from the picker.** It
  finds a backup inside the chosen folder — by its marker, or simply by a
  `venombackup_` name with any suffix — and prefers the one belonging to *this*
  library when a drive holds several. A backup of a different library is never
  picked for you; a new one is proposed beside it instead. Picking a foreign
  backup directly still works, and still lands on the mismatch panel.
- **`destination` will usually not exist yet, and that is fine.** Creating a
  backup means naming a folder that is only made once the run is confirmed, so
  do not gate the UI on the path existing — `canScan` already accounts for it. After a successful run the folder is renamed to carry today's date
  (only if its name was generated rather than chosen), so `destination` changes
  underneath you; read it again on `backup_finished` rather than caching it.

### `pluginsVM` — plugins, and the slots they fill

Everything online in Kroma Player is a plugin's — see the
[Plugin API](PLUGIN_API.md). A plugin adds capabilities to the backend and
**slots** to the interface: id fields, import sources, menu actions, search sources,
settings. This object is how the interface lists, installs and turns plugins on, and how
it asks what the enabled ones add. With none enabled every list here is empty
and every capability false, and nothing online is drawn at all.

A plugin can also run inside Kroma and change its files and functions. Nothing here is
about how it does that, only about whether it waits for a restart.

| Property | Type |
|---|---|
| `plugins` | list — every plugin known: `{id, name, version, author, description, source, trust, enabled, active, running, error, disabledReason, needsConsent, hasTerms, declares, provides, programs, settings, iconUrl, restart, alsoChanges}`. `source` is `installed`, `dev`, or `missing` (on in this library, not installed on this computer). `trust` is who vouches for an installed one: `made` or `endorsed` by Kroma, or `""`. `version` is `""` when its manifest could not be read. `restart` is a sentence that says what waits for one, such as "Restart Kroma to turn this on.", or `""`. `alsoChanges` is `[{part, plugins}]`: the parts of the interface that other enabled plugins change too, and their names |
| `heldBack` | list of string — names of the plugins left out because the last launch with them never finished. Offer `restart()` and `turnOffHeldBack()` |
| `safeMode` | bool — Kroma was started with plugins off for the session |
| `hasAudioSource` | bool — something can fetch audio: what Download and CSV import need |
| `hasIdentity` | bool — something can identify a local file: what the matching options need |
| `importSources` | list — `[{key, label, input, prompt, filters, plugin, pluginName, iconName, iconUrl}]` for the Import menu |
| `contestedKinds` | list — provider kinds two or more enabled plugins offer, `[{kind, label, plugins: [{id, name}]}]`, in the order they are asked. Usually empty |
| `jobs` | list — long requests in flight, `[{plugin, pluginName, label, stage, percent}]` |
| `pages` | list — the pages of plugins that are on: `[{id, title, icon, section, url}]`. `id` is `<plugin>/<page>` and is what a saved layout keeps, `icon` one of Kroma's own by name, `section` a part of the sidebar, `url` the QML file |
| `hiddenPages` | list of string — Kroma's own pages that a plugin has taken out of the sidebar. They still open |
| `notice` · `noticeDetail` | string — the one-time upgrade notice, or `""` |

| Slot | Effect |
|---|---|
| `refresh()` | Look at the disk again. |
| `inspect(url)` | What a `.kpp` is, without installing it: `{id, name, version, author, description, trust, parts, functions, pages, hides, restart, declares, programs, provides, installedVersion, files, size, hasTerms, error}`. `parts` and `functions` name what it changes of Kroma (`["PlayerBar"]`, `["QueueManager.advance"]`), `pages` and `hides` the pages it adds and hides by title, and `restart` is whether it starts at the next launch. Those five and `trust` are worked out from the package; `declares` is what it says of itself. For one that cannot be installed there is only `error`. Show it before installing. |
| `install(url)` | Install a `.kpp`. Does **not** turn it on. |
| `uninstall(id)` | Remove a plugin's code. Its ids, settings and consent stay with the library. |
| `setEnabled(id, on)` | Turn a plugin on or off. One with terms not yet agreed emits `consent_required` instead. |
| `acceptConsent(id)` | Record agreement to the terms shown, and turn the plugin on. Call **only** after showing them. |
| `setSetting(id, key, value)` | One setting from the plugin's form. |
| `setProviderOrder(kind, ids)` | Which plugin is asked first for one of `contestedKinds`. |
| `actionsFor(context, listVM, uid)` | The plugin actions for one row: `[{id, label, kind, value, iconName, iconUrl}]`, `kind` being `openUrl` or `copy` with `value` already filled in, or `run` with `value` the id in the library, for `runAction`. `context` is `track` (with the row's list and uid), `artist` or `album` (with its id as `uid`). |
| `runAction(actionId, context, itemId)` | Run a plugin's own function for an action of the kind `run`. It does nothing if the plugin is off by now. |
| `pageOpened(pageId)` | **Call it before drawing a plugin's page for the first time.** It loads the page's files, which could otherwise freeze the window, and notes that they are in use, so that an update waits for a restart. |
| `dismissNotice()` | Never show the upgrade notice again for this library. |
| `part(id)` | The object a plugin inside Kroma offers to its own QML, or `null`. For plugins, never for Kroma's interface. |
| `restart()` | Emits `restart_wanted`. The window closes as it would for the user, who may still say no. |
| `restartNow()` | The window has closed: quit and start again. |
| `turnOffHeldBack()` | Turn off everything in `heldBack`. |

Signals: `plugins_changed`, `pages_changed` (`pages` or `hiddenPages`, and only when they
differ), `jobs_changed`, `notice_changed`,
`error_occurred(message)`, `consent_required(id, name, text)`,
`installed(id, version)`, `restart_wanted`,
`plugin_crashed(name, reason, startsAgain)` — `startsAgain` is false for one that stays off.

What the QML is expected to do:

- **Show what a package declares before installing it.** `inspect` reads it
  without writing anything; `declares` and `programs` are the user's last chance
  to say no.
- **Answer `consent_required` with the text, verbatim.** It is the text the
  backend records agreement to, hashed — show `text`, offer cancel and agree, and
  call `acceptConsent` only on agree. Changed terms ask again.
- **Draw slots from these lists, never from knowledge of a plugin.** Nothing in
  the QML names a service.
- **Answer `download_blocked(uid, reason)`** from `sourceVM` and `importVM` with
  the reason and a route to the Plugins tab — not an error toast.
- **Show `notice` once** when it is non-empty, with a way to the Plugins tab,
  and call `dismissNotice()`. It appears for a library from before plugins that
  holds ids no enabled plugin declares, and its job is to say nothing was lost.

Plugin pictures arrive as `image://plugin/…` URLs in `iconUrl`. Draw them as
they are; tint only `iconName`s, which name the theme's own glyphs.

None of this is enforced in QML. The backend refuses at the point it would
otherwise reach a plugin, so a view that skips a check simply produces
refusals with reasons.

### `dependenciesVM` — the external programs

The programs Kroma and its plugins run are not written in Python and are not
shipped with it — the user installs them, so on any given machine any of them
may simply be absent. Kroma needs **ffmpeg** itself; each enabled plugin adds
the programs its manifest lists.

| Property | Type |
|---|---|
| `programs` | list — `[{name, path, available, version, minimumVersion, stale, neededBy, purpose, install}]`, ffmpeg first. `neededBy` names who needs it; `install` is a command worth offering to copy when it is missing |

| Slot | Effect |
|---|---|
| `refresh()` | Look again. Use for a "re-check" button after the user installs one. |

Signals: `changed` — also when a plugin is turned on or off, since that changes
the list.

Without ffmpeg: importing files that are not already Opus, MP3 export, and
generating instrumentals. Playback and browsing are unaffected. Without a
plugin's program: whatever that plugin says it is for, in `purpose`.

**A program can be present and too old.** Some go stale rather than old — a
downloader whose upstream changes every few weeks stops working outright when it
falls behind, with an error that says nothing about versions. `stale` is that
answer up front; pair it with `version` and `minimumVersion` so the warning
names the version wanted. A version string the backend cannot parse is never
reported stale, so `stale` false means "no reason to worry", not "verified
current". Updating is the user's to do.

Two things worth knowing:

- **Results are cached for the life of the process**, so a program installed
  while the app is open stays missing until `refresh()` is called. That is what
  the slot is for — without it the user has to restart to be believed.
- **Do not gate a control on these.** The backend already refuses where it
  matters, with a message naming the missing program (`exportVM` blocks MP3
  this way). Treat `dependenciesVM` as somewhere to *explain* the situation —
  a settings page, a first-run notice — not as a reason to hide a button.

### `updatesVM` — a newer Kroma Player

The application noticing that it is out of date, and replacing itself. Sits
beside `dependenciesVM` for a reason: both answer questions about *this machine*
rather than about the library, and the first thing this one answers is whether
updating is possible at all.

**Start with `eligible`.** Kroma can only replace itself where it owns the
files — a Windows copy installed by the installer, or a Linux AppImage. Running
from source, installed by a package manager (NixOS, a distribution package,
Flatpak), unzipped as a portable folder, or built with `KROMA_NO_UPDATE` set:
each of those is `eligible: false` with a full sentence in `ineligibleReason`
explaining which one it is and what to do instead. **Show the sentence and no
buttons.** A control that cannot work is worse than a clear reason it is absent.

| Property | Type |
|---|---|
| `eligible` | bool — **read-only**. Whether this copy can install an update at all. |
| `ineligibleReason` | string — a complete sentence, or `""` when eligible. |
| `currentVersion` | string — the running build's `APP_VERSION`. |
| `latestVersion` | string — the newest release found, or `""`. |
| `releaseSummary` | string — the highlights of the release notes, as Markdown. |
| `releaseUrl` | string — the release page, or the releases index. |
| `downloadMb` | real — the size of the artifact for this install kind. |
| `updateAvailable` | bool — a newer release exists *and* ships something this copy can install. |
| `willMigrate` | bool — installing it would upgrade the vault's layout **or** its database. Either one is a one-way door, and the database is the one that usually moves. |
| `phase` | string — see the state list below. |
| `isBusy` | bool — a check, a download or an install is running. |
| `progress` | int — 0–100 while downloading. |
| `stage` | string — what the download is doing. |
| `installWhenReady` | bool — the download under way will install and restart by itself, because `updateNow()` asked for it. |
| `lastUpdateFailed` | bool — the last launch started an update and this is still the older build. |
| `failedVersion` | string — the version that did not install, or `""`. |
| `checkOnLaunch` | bool — **read/write**. Whether to look at launch. |
| `lastChecked` | string — local date and time of the last check, or `""`. |

| Slot | Effect |
|---|---|
| `check()` | Ask now. Ignores the once-a-day gate — a click is owed an answer. |
| `checkOnStartup()` | The launch check. Honours `checkOnLaunch` and the 24 h gate, and does nothing if either says so. Call it a few seconds after the window appears. |
| `refresh()` | Re-read `eligible` and `lastChecked`. **Never touches the network** — safe to call whenever the settings page becomes visible. |
| `download()` | Fetch the artifact and verify it against the checksum published with the release. |
| `installAndRestart()` | Install it and restart. The irreversible one. |
| `updateNow()` | Download, verify, install and restart from one click. |
| `cancel()` | Stop a download at the next chunk. |
| `skipThisVersion()` | Stop offering this release. A later one is still offered. |
| `openReleasePage()` | Open the release on GitHub. |
| `revealDownload()` | Open the folder holding the downloaded file. For the `manual` state. |
| `revealInstallLog()` · `dismissUpdateFailure()` | For `lastUpdateFailed`: open the installer's log, or stop reporting it. |

Signals: `phase_changed`, `release_changed`, `progress_changed`,
`settings_changed`, `error_occurred(string)`, `update_available(string)`.

**The phases**, and what to draw in each:

| `phase` | Meaning |
|---|---|
| `idle` | Nothing has been asked yet. |
| `checking` | A check is running. |
| `up_to_date` | This is the newest release — or the newest one was skipped. |
| `available` | There is a newer release. Show it, and a button that downloads. |
| `downloading` | Show `progress`, `stage`, and a Cancel. |
| `ready` | Downloaded and verified. The button now installs and restarts. |
| `applying` | Handed off. The window is about to close. |
| `manual` | Downloaded and verified, but it could not be installed for the user. Say where the file is — `revealDownload()`. |

Two things worth knowing before you draw any of it:

- **`willMigrate` is a one-way door, and it belongs *above* the install
  button.** After the update the library is in a newer form, and every older
  build refuses to open it — with a message telling the user to update, which is
  no help if they were trying to go back. Point at the backup flow rather than
  taking a backup for them.
- **Nothing downloads or installs without a click.** `updateNow()` is one click
  for both, and has to say so. `checkOnStartup()` reads a few kilobytes of JSON
  at most once a day. If you build a flow where `download()` follows a check
  automatically, you have changed what this feature is; see
  [ADR 0014](architecture/decisions/0014-kroma-updates-itself.md).

---

## Working rules

**Fields load because something reads them.** Bind to a role and its value
arrives with an update. Whether it is there yet is not something to test for.

**Never keep a role number.** They are assigned at run time. Use role names, and
`uidAt()` or `trackIdAt()` for a row.

**Backend work happens on other threads.** Downloads, imports, searches and
artwork run on workers and report through signals. Bind to those, and never poll
with a `Timer`.

**Do not block the UI thread.** Every slot here returns promptly, but a long
JavaScript loop in a delegate freezes the window. Call `setVisibleRange()` on
every scroll and let the backend page data in: it is also what stops a fast
scrollbar drag reading every page it crosses.

---

## See also

- [`gui/README.md`](../gui/README.md) — how the QML is organised
- [`app/viewmodels/`](../app/viewmodels) — the Python side of every object here
- [Activity](architecture/03-components/activity.md) — `homeVM`, `statsVM`, `feedbackVM` and `activityVM`
- [`app/library/fields.py`](../app/library/fields.py) — the field catalog every role derives from
- [`app/library/roles.py`](../app/library/roles.py) — the field-to-Qt-role adapter
