# Kroma Player GUI API

**GUI API version: 18** (the oldest this build accepts: 15)

Nocturne now uses the [host-provided Quilt runtime](quilt/native.md) by default. Other GUI packages can continue without Quilt. Fixed-shell examples are obsolete and need review during the GUI refactor.

Kroma Player's interface is not compiled into the application. It is a
**`.kpi` bundle** — a *Kroma Player Interface* — loaded from your vault at
startup, and it is replaceable. This document is the contract a replacement is
written against.

If you can write QML, you can write a Kroma Player GUI: build a folder, compile
it to a `.kpi`, drop that in `~/Music/venomvault/.data/gui/`, pick it in
Settings, restart.

---

## Contents

1. [How it works](#how-it-works)
2. [Quick start](#quick-start)
3. [The GUI package](#the-gui-package)
4. [Installing and selecting a GUI](#installing-and-selecting-a-gui)
5. [What the application provides](#what-the-application-provides)
6. [Track lists](#track-lists)
7. [Object reference](#object-reference)
8. [Compatibility policy](#compatibility-policy)
9. [Publishing a GUI](#publishing-a-gui)
10. [Caveats](#caveats)

---

## How it works

The application is split in two.

The **backend** owns everything that is not pixels: the SQLite library, audio
playback, importing, artwork, the play queue, and the plugins that add anything
online. It exposes that to
QML as a set of named objects — the *ViewModels* — plus three image providers.

The **GUI** is a QML package that binds to those objects. It decides what the
application looks like and how it is navigated. It holds no database access, no
file access, and no playback logic.

```
┌─────────────────────────────────────────────┐
│  GUI bundle  (compiled QML, loaded at boot) │
│  ~/Music/venomvault/.data/gui/<name>.kpi    │
└───────────────────┬─────────────────────────┘
                    │  context properties + image providers
┌───────────────────┴─────────────────────────┐
│  ViewModels        app/viewmodels/          │
│  Services          app/services/            │
│  Repositories      app/repositories/        │
│  SQLite · plugins · Qt Multimedia · Pillow  │
└─────────────────────────────────────────────┘
```

The GUI that ships with the app, `nocturne`, is an ordinary GUI package with no
special privileges. Its `.kpi` is installed into your gui folder on first run
and loaded exactly the way yours will be — same format, same resolution order,
same checks. Its source is `gui/nocturne/` in the repository, and it is a
complete worked example: nothing in it is unavailable to you.

---

## Quick start

A complete, working GUI in two files. Write them anywhere — this is source, and
it gets compiled into the bundle you install.

**`tiny/gui.json`**

```json
{
  "name": "tiny",
  "title": "Tiny Player",
  "version": "1.0.0",
  "api_version": 1,
  "entry": "main.qml",
  "author": "you",
  "description": "A minimal transport-only interface."
}
```

**`tiny/main.qml`**

```qml
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    width: 480; height: 560
    visible: true
    title: "Tiny Player"
    color: "#141414"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        // Album art comes from the built-in image provider, keyed by the
        // content hash of the artwork.
        Image {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 240
            Layout.preferredHeight: 240
            asynchronous: true
            sourceSize.width: 240
            fillMode: Image.PreserveAspectFit
            source: playerVM.current_track_cover_hash
                    ? "image://cover/" + playerVM.current_track_cover_hash
                    : ""
        }

        Text {
            Layout.fillWidth: true
            text: playerVM.current_track_title
            color: "white"
            font.pixelSize: 18
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
        }

        Text {
            Layout.fillWidth: true
            text: playerVM.current_track_artist
            color: "#999"
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
        }

        Slider {
            Layout.fillWidth: true
            from: 0
            to: Math.max(1, playerVM.duration)
            value: playerVM.position
            onMoved: playerVM.seek(value)
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 16
            Button { text: "◀◀"; onClicked: playerVM.previous() }
            Button {
                text: playerVM.is_playing ? "❚❚" : "▶"
                onClicked: playerVM.toggle_playback()
            }
            Button { text: "▶▶"; onClicked: playerVM.next() }
        }

        // Any QAbstractListModel from the backend can drive a plain ListView.
        // Roles are accessed by name.
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: queueVM
            delegate: ItemDelegate {
                required property int index
                required property string title
                required property string artist

                width: ListView.view.width
                text: title + " — " + artist
                onClicked: playerVM.play_queue_rows([index])
            }
        }
    }
}
```

While you are working on it, point the app straight at the folder — it is
compiled for you on each launch:

```bash
KROMA_GUI_DIR=/path/to/tiny python run.py
```

When you want to install it, compile it and drop the result in your gui folder:

```bash
scripts/build-gui /path/to/tiny       # from a Kroma Player checkout
cp /path/to/tiny.kpi ~/Music/venomvault/.data/gui/
```

Restart the app, open **Settings → Appearance**, click **Tiny Player**, restart
again.

> Fields load because something reads them, so this works without any setup:
> binding `title` is what causes titles to be fetched. See
> [Track lists](#track-lists) for the full picture.

---

## The GUI package

You *write* a folder containing a `gui.json` manifest and whatever QML, images,
fonts, and shaders it needs. The folder is self-contained: nothing may be
referenced outside it.

```
mygui/
├── gui.json          required — the manifest
├── main.qml          the entry point named by the manifest
├── components/       organise the rest however you like
├── views/
└── assets/
    └── icons/
```

You *ship* that folder compiled into a single `mygui.kpi`. The compiler folds
the tree in verbatim and adds one file of its own:

```
mygui.kpi
├── gui.json          your manifest, untouched
├── main.qml          …and everything else, at the same relative paths
├── components/
└── build.json        written by the compiler
```

### The `.kpi` format

A `.kpi` is a binary Qt resource — the output of `rcc --binary` at prefix `/`.
At load it is registered into the QML engine's virtual filesystem at
`/kroma/gui/<name>/<build_id>`, and your entry point is loaded from
`qrc:/kroma/gui/<name>/<build_id>/main.qml`. Your relative paths, your
subfolders and your `qmldir` modules all resolve exactly as they did on disk, so
there is nothing to change in your QML to make it work compiled.

`build.json` is the compiler's record of what it built:

```json
{ "format": 1, "name": "mygui", "version": "1.2.0", "api_version": 2,
  "entry": "main.qml", "build_id": "3f9c1a7e2b4d8065",
  "source_digest": "…", "built_at": "2026-09-05T21:10:00+00:00",
  "built_by": "1.0.1", "qt_version": "6.11", "rcc_options": "zlib:9" }
```

The `build_id` is a digest of every source path and its contents, plus the Qt
minor version and the compression settings. It is what the application compares
to decide whether an installed bundle is out of date — no version string is
consulted, so **a rebuild with no version bump still installs**, which is what
makes developing against it bearable. `format` is the container's own contract
version: a bundle stamped higher than the running build understands is skipped
with an explanation rather than opened.

Two consequences worth knowing:

- **A bundle is read-only.** There is nowhere inside a package for a GUI to
  write, ever. Persist through `settingsVM` — see
  [`settingsVM`](#settingsvm--persistence).
- **A bundle is tied to a Qt minor version.** The Qt version is part of the
  `build_id` because the resource format and the compiled-QML cache both depend
  on it. Rebuild when Kroma Player moves to a new Qt.

### Manifest reference

```json
{
  "name": "mygui",
  "title": "My GUI",
  "version": "1.2.0",
  "api_version": 2,
  "entry": "main.qml",
  "author": "Jane Doe",
  "description": "One line, shown in the Settings picker.",
  "homepage": "https://github.com/janedoe/mygui"
}
```

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | Stable identifier. Match the source folder name — it is what gets saved as the user's selection, and what the bundle is named after. |
| `title` | no | Display name in the picker. Defaults to `name`. |
| `version` | yes | Dotted version, e.g. `1.2.0`. Your release number, shown to users and compared for ordering only. It never decides compatibility, and it is not what triggers an install — see `build_id` above. |
| `api_version` | yes | Integer. The GUI API version this package targets. Moves on its own clock, independently of `version` — see [Compatibility policy](#compatibility-policy). |
| `entry` | yes | Relative path to the QML file to load. Must be inside the package. |
| `author` | no | Shown in the picker. |
| `description` | no | One line, shown in the picker. |
| `homepage` | no | Where to find updates. |

The entry file must create a `Window` (or `ApplicationWindow`) — the engine
loads it as an application root, not as an item to be parented.

### Frameless windows

A GUI that draws its own title bar asks for one the usual way:

```qml
Window {
    flags: Qt.Window | Qt.FramelessWindowHint
}
```

On Windows that hint alone would cost the window its snapping, its taskbar
button's minimise, and `showMaximized()` — Qt imitates maximising for frameless
windows rather than asking the shell for it. So the backend takes the hint back
off the window at startup and removes the frame below Qt instead, leaving a
window the shell manages normally and the GUI still draws every pixel of. There
is nothing to opt into; see `app/gui/native_window.py`.

Two things follow for a GUI:

- Do not read `flags` back expecting `Qt.FramelessWindowHint` to still be
  there. Ask `visibility` for the window's state instead — it is accurate, and
  it updates when the *user* maximises the window by snapping it, not only when
  the GUI calls `showMaximized()`.
- Dragging and resizing are still yours to start: call `startSystemMove()` from
  your title bar and `startSystemResize(edges)` from your grips. The whole
  window hit-tests as client area, so nothing is reserved behind your content.

### Your own QML modules

When installed, the host's native Quilt modules take precedence over modules
with the same name in a GUI bundle. Reserve Quilt, Quilt.Style, Quilt.Controls
and Quilt.Params for the host. Keep native libraries out of the .kpi file.
Existing API 18 packages need no changes. The [native build guide](quilt/native.md)
covers availability and the optional source build. A GUI that imports these
modules needs a host with Quilt installed. The API number alone does not
guarantee their presence.

The package's mount root is added to the QML import path, so a subfolder with a
`qmldir` can be imported by name — including a `pragma Singleton`:

```
mygui/
└── Widgets/
    ├── qmldir           →  module Widgets
    └── Meter.qml           Meter 1.0 Meter.qml
```

```qml
import Widgets
Meter { }
```

Relative directory imports (`import "components"`) work as usual and need no
`qmldir`.

---

## Installing and selecting a GUI

### For users

1. Put the `.kpi` file in `~/Music/venomvault/.data/gui/`.
2. Open **Settings → Appearance** → the **Interface** section lists every GUI
   found.
3. Click one. Restart Kroma Player.

> Paths in this document assume the default vault, `~/Music/venomvault`. GUI
> bundles live inside whichever vault is in use — see **Finding the vault** in
> the README, or use **Open GUI folder** in **Settings → Appearance** to jump
> straight there.

The folder holds one `.kpi` per installed GUI, plus two things the application
maintains and you can delete at any time: `index.json`, which records what is
installed so a launch does not have to open every bundle to find out, and
`.cache/`, which holds compiled QML bytecode keyed by build id.

The **Open GUI folder** button there opens that folder in your file
manager. GUIs that cannot be loaded are still listed, greyed out, with the
reason shown — a wrong `api_version` or a malformed `gui.json` will say so
rather than silently vanishing.

Selecting a GUI writes `"gui": "<name>"` into
`~/Music/venomvault/.data/session.json`. You can also edit that directly.

### For GUI authors

Point the app at a source folder without installing anything. It is compiled on
each launch, so editing QML and restarting is the whole loop:

```bash
KROMA_GUI_DIR=/path/to/mygui python run.py
```

Or select an installed GUI by name for one run:

```bash
KROMA_GUI=mygui python run.py
```

Resolution order, first that loads wins:

1. `KROMA_GUI_DIR` — a source folder, compiled and then loaded
2. `KROMA_GUI` — an installed GUI's name
3. the `selected_gui` key in `session.json`
4. `nocturne`, installed
5. `nocturne`, from inside the application bundle

Every step degrades rather than crashes. A bundle that will not mount, a broken
manifest, a missing entry file, an unreadable build record, an incompatible
`api_version`, or a QML error that prevents a window from being created is
skipped, logged, and the next candidate is tried. The application always starts.
When it falls back, the Settings page says so.

Run from a terminal to see the log line naming what was loaded and why:

```
INFO app.gui.resolver: Loading GUI 'mygui' 1.2.0 from /path/to/mygui.kpi ($KROMA_GUI_DIR)
```

### What happens to the official GUI on upgrade

`nocturne.kpi` is installed into your gui folder on first run and replaced
whenever the `build_id` the application ships stops matching the one recorded in
`index.json`. That is a single atomic file replacement; there is nothing in the
bundle that could have been edited, so there is nothing to preserve and no
backup to make.

If you want to modify the official GUI, start from its source — `gui/nocturne/`
in the repository — give it a different `name`, and install your own `.kpi`
alongside. The application only ever touches `nocturne.kpi`.

> **Upgrading from a build before `.kpi`:** if you have a loose
> `~/Music/venomvault/.data/gui/nocturne/` folder, it is renamed to
> `nocturne.bak/` on the first launch of a newer build and a line in the log
> says where it went. Nothing loads a folder any more, but if you had edits in
> there they are still on disk.

---

## What the application provides

### Context objects

Every one of these is available as a global in any QML file in your package. No
import is needed.

| Object | Purpose |
|---|---|
| `playerVM` | Playback: transport, position, volume, current track |
| `artworkPaletteVM` | Asynchronous cover colours for artwork-following themes |
| `queueVM` | The play queue (list model) |
| `historyVM` | Play history (list model) |
| `searchVM` | Library search (list model) |
| `sourceVM` | The track sources plugins add, and the rows they answer with (list model) |
| `playlistsVM` | All playlists (list model) + playlist mutation |
| `playlistTracksVM` | Tracks of one open playlist (list model) |
| `sidebarVM` | Formatted metadata for the selected or playing track |
| `pinsVM` | Ordered, persistent sidebar shortcuts for library content |
| `lyricVM` | Lyrics for the playing track |
| `databaseVM` | Library statistics |
| `importVM` | Local file, CSV and plugin-source import (list model) |
| `settingsVM` | Persist anything your GUI wants to remember |
| `libraryVM` | The field catalog and filter vocabulary |
| `guiVM` | GUI discovery and switching |
| `backingVM` | Generating instrumentals with a local AI model (list model) |
| `editVM` | Editing one track's metadata |
| `artistsVM` | Every artist (list model), and artist lookup |
| `artistVM` | The artist currently open: its identity, and repairing it |
| `albumsVM` | Every album (list model), and album lookup |
| `albumVM` | The album currently open: its identity, and repairing its artwork |
| `albumTracksVM` | One open album's tracks, in its running order (list model) |
| `exportVM` | Copying tracks out of the library to a folder on disk |
| `backupVM` | Replicating the whole vault to a second location, incrementally |
| `pluginsVM` | The plugins: installing, turning on (with their terms), settings, order — and every slot a plugin fills |
| `dependenciesVM` | Whether the external programs Kroma and its plugins need are installed, and whether any is too old |
| `updatesVM` | Whether a newer Kroma Player has been released, and installing it |

And five QML *types*, which you instantiate yourself, as many as you like:

| Type | Purpose |
|---|---|
| `TrackQuery` | A sorted, filtered view of the library |
| `LibraryArtist` | One artist's name and portrait, read-only |
| `LibraryAlbum` | One album's name, sleeve and credits, read-only |
| `AlbumTracks` | The tracks of one album, in its own order |
| `PlaylistTracks` | The tracks of one playlist, in its own order |

See [Declaring your own lists](#declaring-your-own-lists) and
[Declaring your own pages](#declaring-your-own-pages).

### Image providers

| URL | Returns |
|---|---|
| `image://cover/<hash>` | Album art from the artwork cache. `<hash>` comes from the `coverHash` role or `playerVM.current_track_cover_hash`. |
| `image://localart/<path>` | Art embedded in a local audio file, for import previews. `<path>` comes from the `coverFilePath` role. |
| `image://plugin/<id>/<file>` | A picture a plugin ships — the `iconUrl` the plugin members hand out. Never build one yourself. |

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
| `spotifyId` | string | |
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
visual difference between a person and a record, and the bundled GUI leans on it
in every other list too.

**Name rows only appear if you ask for them.** See `searchVM.kind`.

To walk a model imperatively — for range selection, say — use the accessor
slots rather than `data(index, role)`:

```qml
for (let i = 0; i < listVM.rowCount(); i++) {
    let uid = listVM.uidAt(i)        // → int, or undefined
    let tid = listVM.trackIdAt(i)    // → int, or undefined for web rows
}
```

Role numbers are an internal detail and are **not** part of this API. A GUI that
hardcodes `Qt.UserRole + 15` will break silently the day a role is inserted.

### `selectionChanged`

Every track list model except `importVM` carries this signal. It fires whenever
the selection moves — including when the GUI did not move it.

That second case is the one worth designing for. A GUI that mirrors the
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

You do not have to do anything to make this work, and there is nothing to
configure. When your delegate binds `title`, the model notices that row's title
is not loaded, fills a page of rows around it, and repaints. When it binds
`bpm`, the same happens for `bpm`. Fields no delegate ever reads are never read
from the database at all.

Two consequences worth knowing:

- **The first read of a row returns an empty value.** Not an error — the value
  arrives a moment later via `dataChanged`, which your delegate is already
  bound to. Do not treat a blank field on first paint as "no data".
- **Opening a list is cheap regardless of size.** A 50,000-track library
  resolves to a count and a scrollbar in one query. `count` is correct
  immediately.

There is an optional `setVisibleRange(first, last)` slot. Call it whenever your
view scrolls — on every change of scroll position, not on a timer, and without
throttling it to page boundaries.

It is still optional for *correctness*: `data()` drives loading on its own, and
a GUI that never calls it behaves exactly as it always did. But it does two
things now, and the second one matters on a long list.

The first is the old one: warm pages slightly ahead of paint, so columns are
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

A GUI that skips this slot forfeits that and nothing else.

### Declaring your own lists

`queueVM` and `historyVM` exist because the queue is application state. Any
*view* of the library is yours to define:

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

Slot `refresh()` re-runs the query. Field keys and the operators each one
accepts come from `libraryVM.filterFields` — see below. A filter that is not
valid is dropped rather than emptying the list.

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
new paging, no new selection. The bundled GUI's artist page is this query and a
`TrackTable`.

`trackIds()` hands back every library id the list holds, in display order, which
is what "play all of this" wants: `playerVM.replace_queue_and_play(browse.trackIds())`.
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

**They do not edit.** There is one editor for each kind of record, `artistVM`,
`albumVM` and `editVM`, and two unsaved versions of one record could overwrite each
other. Send the user to that editor. Reordering and removing rows in `AlbumTracks`
and `PlaylistTracks` is the exception, because it is written as it happens.

Declare them inside the component that uses them. They stop listening and give up
their data when QML destroys them, and no call is needed.

### Columns are yours

There is no column system in the backend. Column order, widths, labels,
colours, which cells are draggable — all of that is a decision about how your
interface looks, so it lives in your package.

What the application gives you instead is the **field catalog**: what exists,
and what type it is.

```js
libraryVM.fields   // [{ key: "bpm", type: "int", sortable: true, filterable: true }, ...]
```

`key` is the role name to read in a delegate, and the value to pass as
`TrackQuery.sortField` or as a filter's `field`. `type` is one of `string`,
`int`, `bool`, `seconds`, `yyyymmdd` — enough to decide how to render. Which
operators a filter on it may use is `libraryVM.operatorsFor(key)`, from the
filter vocabulary rather than from `type`.

Notice what is *not* there: no label, no width, no colour. A field is called
`bpm`; whether your header says "BPM" or "Tempo" is your business.

The bundled `nocturne` GUI implements draggable, resizable, toggleable columns
entirely in QML — see `components/TrackColumns.js` and
`components/TrackColumnLayout.qml` if you want a worked example to copy.

---

## Object reference

Properties are read-only unless marked **(writable)**. Slots are callable as
QML methods. Signals are received with `Connections { target: … }`.

Slots whose names begin with `_` are internal worker callbacks. They appear in
Qt's metaobject but are **not** API — never call them.

### `artworkPaletteVM` — cover colours

Set the writable string `coverHash` to a cached cover hash (usually
`playerVM.current_track_cover_hash`), or `""` to clear it. The read-only map
`palette` updates asynchronously and contains `a`/`b` accents for dark mode
and `la`/`lb` for light mode. These preserve the dominant artwork hue while
adjusting luminance for readable text and fills. Use dark ink on the dark-mode
accents and white ink on the light-mode accents.

An empty map means no artwork, a pending extraction, or unreadable artwork;
use your GUI's fallback palette. Results are cached by cover hash, and a late
result for an older cover cannot replace the current cover's palette.
Nocturne's Appearance → Follow the artwork preference enables this binding
and leaves its selected accent preset available as the fallback.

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
| `can_go_next` | bool — `next()` has somewhere to go |
| `can_go_previous` | bool — `previous()` does something (true whenever a track is loaded) |
| `position` | real — seconds |
| `duration` | real — seconds |
| `volume` | real — `0.0`–`1.0`. Restored from the last session. |
| `listenedThresholdSeconds` | real, **writable** — how long a track must play to count |
| `maxHistorySize` | int, **writable** |
| `persistedQueueLimit` | int, **writable** — how much queue survives a restart |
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
| `next()` | Advance the queue; stops when it empties. |
| `previous()` | Restarts the track if past the threshold, else steps back. |
| `play_queue_rows(rows)` | Play rows *of the queue*; they move to the front in order. |
| `play_from_ids(ids)` | Play tracks from anywhere else — library, search, history. |
| `replace_queue_and_play(ids)` | Discard the queue, refill it with `ids`, play the first. |
| `playEntries(entries)` | Play entries with optional collection provenance, retaining the existing queue. |
| `replaceQueueAndPlayEntries(entries)` | Replace the queue and play entries with optional provenance. |
| `load_track(trackId)` | Load without touching queue order. Rarely what you want. |
| `stop_player()` | Stop and clear the loaded track. |
| `seek(seconds)` | |
| `set_volume(v)` | `0.0`–`1.0`. |
| `set_gain_preview(trackId, db)` | Hear a track gain before it is saved. Ignored unless `trackId` is playing. |
| `clear_gain_preview()` | Drop a previewed gain; the playing track goes back to its stored one. |
| `deleteTrack(trackId)` | **Deletes from the library.** Confirm first. |
| `toggleBackingTrack()` | Switch between the instrumental and the mix. |

Play slots take lists, so a multi-row selection is one call.
Entry-aware slots accept `{id, sourceType?, sourceId?}`. Source metadata follows
queue entries through reordering, history, Next and Previous. It describes the
loaded track even if its queue row is removed; direct ID playback clears it.
Pausing retains it. Provenance is session-only: persisted queues contain track
IDs as before. Rows are
placed in the order given, which for a selection means display order.

Signals: `current_track_changed`, `is_playing_changed`, `position_changed`,
`duration_changed`, `volume_changed`, `playback_settings_changed`,
`backing_track_changed`, `audio_devices_changed`, `seeked(seconds)`.

`seeked` carries the new position and fires **only** when the playhead jumps —
a `seek()` call, or `previous()` restarting the track. `position_changed` also
fires several times a second as playback advances normally, so it cannot tell
you a jump happened. Use `seeked` to resync anything that interpolates between
position updates, such as a waveform or a synced-lyrics cursor.

Note that `can_go_next` and `can_go_previous` notify on `current_track_changed`,
so a queue edit that leaves the playing track alone will not refresh them until
the next track change. That is fine for enabling a button and wrong for anything
that must be exact.

### Output device

Which device playback comes out of is backend state, like the volume — a GUI
picks it, it does not own it.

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
  keeps playing and the mode stays on for tracks that do have one. A GUI that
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
  difference between the variants narrows there — worth a note in a GUI that
  exposes the setting.

### Queue and history rules

The backend owns these; a GUI does not get to reimplement them, and does not
need to.

* **The queue is resilient.** A track leaves it only by being played through,
  by being skipped with `next()`, or by being removed by hand. Playing row 8
  leaves rows 1–7 exactly where they are.
* **A track heard for less than `listenedThresholdSeconds` never enters
  history.** If the user starts something else that soon, it is not discarded
  either — it drops to queue position 1 and plays next.
* **`next()` is the exception**, and so is a track reaching its end: both are a
  deliberate "done with this one", so the play is recorded however short it was.
* **History is the back-stack.** `previous()` pulls history row 0 back into the
  queue, which is the only thing that consumes a history row. Playing a history
  row with `play_from_ids()` is a *new* play, so that row stays put.
* **`previous()` records nothing.** A rewind shifts every track back one slot:
  whatever was playing lands at queue position 1, however long it played for,
  and does not enter history. It has not been passed over — it is the very next
  thing up — so Next walks straight forward onto it again.

Both lists are restored on the next launch.

### `queueVM` — the play queue

List model. Property: `count`.

| Slot | Effect |
|---|---|
| `append_track_ids(ids)` | Add to the end of the queue. |
| `insertNext(ids)` | Insert at position 1, in order — plays after the current track. |
| `removeAt(row)` / `removeByUid(uid)` | |
| `removeSelected()` | |
| `removeAtRows(rows)` | Remove a named set of rows, whatever is selected. |
| `clearAll()` | Empty the queue. One model reset, not a removal per row. |
| `moveTrack(from, to)` | Move one row. A no-op or out-of-range call is silently ignored. |
| `moveRows(rows, to)` | Move a set of rows so they land contiguously at `to`, in their own order. |
| `setSelected(uid, bool)` · `setSelectedExclusive(uid)` · `setSelectedMultiple(uids)` · `clearSelection()` · `selectedUids()` · `selectedRows()` · `selectedTrackIds()` | Selection. |
| `uidAt(row)` · `trackIdAt(row)` | Row identity. |
| `trackIds()` | Every library id in the list, in display order. |
| `setVisibleRange(first, last)` | Drives lazy field population, and tells the model which rows are still worth reading. Call on every scroll. |

`insertNext` takes the whole selection: pass rows 4 and 8 and they land in queue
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

Neither slot protects queue row 0. It is the track that is playing, and moving
it — or moving anything on top of it — leaves the audio running while the queue
believes something else is current. A GUI that offers reordering owns that rule:
keep row 0 out of the source rows and clamp `to` to 1 or more while
`playerVM.has_current_track`.

Clear the queue with `clearAll()`, not by walking `removeAt(0)`. Emptying the
list is one act, and a GUI is entitled to animate a removed row leaving — a walk
would ask it to animate the whole queue leaving one track at a time. `clearAll()`
arrives as a single reset. It does not stop playback; call
`playerVM.stop_player()` first if that is what you mean.

| Signal | Meaning |
|---|---|
| `advance_removed(uid)` | Queue row 0 is leaving because the player moved on from it. |

`advance_removed` exists because a GUI cannot otherwise tell the two kinds of
removal apart. A track the user removed and a track that simply ended both reach
a view as the same `rowsRemoved`, but they mean opposite things — one was thrown
out, the other was played — so a GUI may want to show them leaving differently.
Nocturne does: every departing row fades, and a row the user removed also flies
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

To play a history row, pass its track id to `playerVM.play_from_ids()`.

The queue and history keep *separate* selections, so selecting in one leaves the
other alone. Rows dropped from either lose their selection on the way out — a
track played through leaves the queue unselected and does **not** arrive in
history selected, and one pulled back by Previous re-enters the queue as a fresh
instance with no selection to inherit.

That last part is why a GUI must not treat its own copy of the selection as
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
| `count` · `result_count` · `totalDuration` | int · int · int |

| Slot | Effect |
|---|---|
| `runSearch()` | Run the search again, now |
| `setSort(key, ascending)` | Order by *key*, or `""` for natural |
| `addFilter(raw)` · `replaceFilter(index, raw)` | → `""`, or the reason *raw* is not a filter, in a sentence for the user |
| `removeFilter(index)` · `clearFilters()` | |
| `previewFilter(raw)` | → `{valid, reason, count, unknown, total}`: what one filter would select on its own, and how many it could not compare. For an editor's live count |
| `filterValues(field, text, limit)` | → `[{value, label, count, art}]`: what a filter on *field* can be set to — the library's own artists, albums, playlists, keys or genres, narrowed by *text* |
| `absorbShortcuts(text, final)` | Turn `bpm>120`-style tokens in *text* into filters; returns what is left. With *final* false the token still being typed is left alone |
| `rememberSearch()` | Record the search on screen in `recentSearches`. Call it at moments that mean it — Enter, a result played, taking the search to a source — never per keystroke |
| `applyRecent(index)` · `clearRecent()` · `reset()` | Run a remembered search; forget them; back to an empty search |
| `trackIds()` | Every library id in the list, in order — name rows are skipped |

`filterFields` (constant) is the same field list as `libraryVM.filterFields`.

Signals: `query_changed`, `filters_changed`, `sort_changed`, `kind_changed`,
`state_changed`, `summary_changed`, `recent_changed`, `search_results_changed`,
`result_count_changed`.

#### `kind` and `topMatches` — what counts as an answer

Under `all` the list is **tracks and only tracks**, and the artists, albums and
playlists whose *name* was typed are in `topMatches` — at most six, never a name
found only inside another word. Draw them beside the list, not in it: a name is
a way in, and must never push the song that was typed off the top.

`artists`, `albums` and `playlists` replace the list with rows of that kind,
drawn by `rowKind`. Setting `kind` re-runs the current query. `kindCounts` says
how many each would show, so a GUI can offer only the kinds that matched.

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
| `count` · `result_count` | int · int |
| `downloadingUid` · `isDownloading` | int · bool — the row downloading right now, `-1` when idle |

| Slot | Effect |
|---|---|
| `setSource(key)` | Show *key*'s rows. With text it has not answered, this asks it — from its cache first, so coming back to a page asks nothing |
| `runSearch()` | Ask the source on screen for `query`, from its first row. Shorter than its `minQuery`, nothing is asked and `state` is `idle` |
| `loadMore()` · `retry()` · `cancelSearch()` | The next page; ask again after an error or a failed page; stop waiting |
| `downloadRow(uid)` | Download a row into the library. **One at a time** — see below |
| `sourceRow(uid)` | The whole row behind *uid*, or `null` |
| `trackIds()` | The library ids of rows the library holds, in order |

Signals: `query_changed`, `source_changed`, `sources_changed`, `state_changed`,
`result_count_changed`, `download_finished(uid)`,
`download_completed(uid, trackId)`, `download_failed(uid, error)`,
`download_blocked(uid, reason)`, `download_busy(uid)`,
`download_progress(uid, stage, percent)`, `downloading_changed`. Failures are
`state`, not a signal: draw them.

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
the one the user can act on. `download_progress` reports the plugin's own
stages, with `percent` `-1` while it does not know.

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

**Downloads run one at a time.** The limit is enforced in the backend, so a GUI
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
| `deletePlaylist(id)` · `renamePlaylist(id, name)` | |
| `addTrackToPlaylist(playlistId, trackId)` | |
| `addTracksToPlaylist(playlistId, trackIds)` | |

Signals: `counts_changed`, `playlist_created(id)`.

### `playlistTracksVM` — one open playlist

List model. Properties: `playlistId` (writable, the same as `load()`),
`playlistName`, `trackCount`, `count`. Signal: `playlist_changed`.

These follow the open playlist without a reload: renaming it anywhere — including
through `playlistsVM.renamePlaylist()` — updates `playlistName`, and deleting it
resets `playlistId` to `-1` and empties the model. Bind them rather than reading
them once at `load()`.

| Slot | Effect |
|---|---|
| `load(playlistId)` | Open a playlist. |
| `reload()` | |
| `trackIds()` | All ids in order — pair with `playerVM.replace_queue_and_play()`. |
| `removeSelectedFromPlaylist()` | |
| `removeAtRows(rows)` | Remove a named set of rows, whatever is selected. |
| `moveTrack(from, to)` | Move one row. A no-op or out-of-range call is silently ignored. |
| `moveRows(rows, to)` | Move a set of rows so they land contiguously at `to`, in their own order. |

Plus the standard selection and accessor slots.

The three mutating slots are the same shape and the same names as `queueVM`'s,
and mean the same things — `moveRows`' `to` is again an index into the list
**with the moved rows already taken out**. That is deliberate: it is what lets a
GUI drive both lists with one piece of code, which is how Nocturne's drag handles
work on either.

They differ from `queueVM`'s in two ways worth knowing. A playlist has no
protected row — nothing here corresponds to the queue's "row 0 is what is
playing", because playing a playlist copies its ids into the queue and the two
are independent afterwards, so a GUI may offer every row. And the new ordering is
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
queried from their owners; deleting an owner cascades its pin away. The GUI
should hide the Pinned section when `items` is empty and offer unpinning on
sidebar entries. Track shortcuts play the track; collection shortcuts open
the corresponding detail page.

### `sidebarVM` — formatted track metadata

Everything here is a preformatted display string, ready to paint. Set
`active` **(writable)** to `false` while your metadata panel is hidden — the
backend then skips all database and file reads.

`mode` · `trackId` · `coverHash` · `title` · `artists` · `album` ·
`releaseDate` · `genres` · `key` · `tempo` · `duration` · `isrc` · `copyright` ·
`externalLinks` · `spotifyId` · `hasSpotify` · `localIdHex` ·
`fileSize` · `dateAdded` · `selectionCount` · `combinedDuration` ·
`combinedSize`

`externalLinks` is a list, `[{key, label, value, url}]`: one per recording id an
enabled plugin declares, labelled the way that plugin names its source, with
`url` empty for a kind that has no link. It is empty with every plugin off —
the ids are still on the track, and come back here with the plugin.

`trackId` is the exception to "everything here is a display string" — an int,
or `-1`. It exists because a panel that only has formatted text has no way to
act on the track it is describing; it is what `nocturne`'s details-pane **Edit**
button hands to `editVM.load()`.

`setSelection(trackIds)` feeds it. With an empty list it falls back to the
playing track. With several ids it switches to a multi-selection summary —
check `mode` and `selectionCount`. Signals: `info_changed`, `active_changed`.

### `lyricVM` — lyrics

`active` **(writable)**, `has_lyrics`, `is_synced`, `plain_text`,
`synced_lines`, `synced_timestamps`, `current_line_index`, `is_fetching`,
`is_retiming`, `retime_lines`, `retime_times`, `retime_index`,
`can_finish_retime`. Slots: `fetchLyrics()`, `saveLyrics(times, lines)`,
`saveLyricsFor(trackId, times, lines)`,
`insertionTimes(times, index, count)`, `sortedIndex(times, index)`,
`splitPastedLines(text)`, `parseTimes(times)`, `beginRetime()`, `markLine()`, `undoMark()`,
`finishRetime()`, `cancelRetime()`. Signals: `lyrics_changed`, `current_line_changed`,
`active_changed`, `fetching_changed`, `fetch_failed(message)`,
`retime_changed`, `edit_failed(message)`.

`synced_lines` is a list of plain strings — one line of lyrics each, with the
timestamps already stripped. `synced_timestamps` runs parallel to it and holds
the moment each line is sung, in seconds. `current_line_index` is the index of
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

Set `active` to `false` while your lyrics panel is hidden. Lyrics are loaded on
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

#### Editing lyrics

`saveLyrics(times, lines)` stores a whole document at once. `lines` is the
words; `times` is one entry per line, either a number of seconds or the raw text
of a timecode field — `"1:23.45"`, `"1:23"`, `"83.4"`, with or without the
square brackets. An empty string or a negative number means "this line has no
time", and a document where *every* line is untimed is stored as plain text.

**Hand the whole document over in one call. Do not report each keystroke.** A
per-line setter would have to rewrite the list your fields are reading from, and
Qt drops a text field's binding the moment somebody types into it — the same
rule that governs `editVM`. Seed a local `ListModel` from `synced_lines` and
`synced_timestamps` when the editor opens, edit that, and call `saveLyrics` once
when the user is done.

Two outcomes worth handling:

- **A timecode that cannot be read is refused, not discarded.** `edit_failed`
  carries a message naming the line, and nothing is written. Keep the editor
  open on top of the text that was refused. `saveLyrics` is a direct call, so
  the signal has already arrived by the time it returns.
- **A document with nothing in it deletes the lyrics** rather than saving an
  empty one, so clearing the editor does what it looks like it does.

`saveLyrics` writes to whichever track is playing *when it is called*. If your
editor can stay open while the queue moves on, remember
`playerVM.current_track_id` when the draft is opened and call
`saveLyricsFor(trackId, times, lines)` instead. It takes the same arguments and
refuses the same way, also when the track has since been deleted.

#### The editor's rules

Four questions come up while a draft is open, and the answers are published so
that an editor written into a different GUI behaves the same way rather than
inventing its own arithmetic:

```qml
lyricVM.insertionTimes(times, index, count)  // timecodes for new lines
lyricVM.sortedIndex(times, index)            // where a re-timed line belongs
lyricVM.splitPastedLines(text)               // where a pasted block breaks
lyricVM.parseTimes(times)                    // the whole column, as numbers
```

`times` is the draft's whole column of timecodes. Entries may be numbers or the
raw text of a timecode field — the same latitude `saveLyrics` allows — so no GUI
needs its own copy of the timecode parser. `-1` means "no time" throughout, the
same convention `retime_times` uses.

`insertionTimes` places new lines against their nearest *timed* neighbours, not
simply the adjacent ones, and the two ends of a document are deliberately not
interpolated:

| Where the lines land | What they get |
|---|---|
| Between two timed lines | spread evenly across the gap — one line between 0:10 and 0:20 lands at 0:15, three land at 0:12.50 / 0:15 / 0:17.50 |
| Above everything timed | 00:00.00, then spreading up to the line below |
| Below everything timed | one second after the last, then two, then three |
| A document with no timings at all | `-1` — an unsynced document is not quietly synced by editing it |

A line being *moved* would otherwise be its own neighbour, so blank its time
before asking. And call `sortedIndex` on commit — Enter, or the field losing
focus — never per keystroke: `0` on its way to becoming `01:30` would fling the
row out from under the cursor.

A single-line text field will take a multi-line paste and render it as one
unreadable run, so intercept the paste yourself and ask `splitPastedLines` where
it breaks. `nocturne` does this in `LyricsPane.qml`: each row's field takes the paste key
itself when the clipboard holds more than one line.

`parseTimes` is the fourth for editors that *draw* the timings rather than only
listing them — a timeline that lays each line out as tall as it is long needs
the whole column as numbers, live, while the draft still holds it as the raw
text of a field. It is the same parser as the other three, applied to every
entry at once:

```qml
// Parallel to the draft, refreshed wherever the draft changes structurally.
property var draftSeconds: []
function refreshSeconds() { draftSeconds = lyricVM.parseTimes(draftTimes()) }
```

Call it on the same commits as `sortedIndex` — an insert, a remove, a drop, a
paste — and **never on a keystroke**: `0` on its way to becoming `01:30` reads
as "no time", which would collapse a proportional layout under the cursor.

#### Retiming

A retime plays the track through and stamps each line as the listener reaches
it. It is the only practical way to give an unsynced document timings, and the
least painful way to fix a synced one that drifts.

```qml
lyricVM.beginRetime()   // pauses, seeks to 0:00, nothing highlighted yet
lyricVM.markLine()      // "the next line starts now": marks it and lights it.
                        // The first call also starts the track
lyricVM.undoMark()      // un-marks the lit line and rewinds to where the one
                        // before it began
lyricVM.finishRetime()  // stores the result and leaves the mode
lyricVM.cancelRetime()  // leaves the mode, stores nothing
```

**A press marks a line's start, not its end.** That is what makes the session
and the playback agree, and it is worth stating as one sentence: *the line
highlighted at time t during a session is the line highlighted at time t on
playback.* So a press stamps the line it is about to light, rather than the one
already lit — whose time that press would be the *end* of.

Nothing is highlighted until the first press, which starts the track and marks
line one together. `undoMark()` takes that opening press back whole: paused,
returned to 0:00, nothing lit.

Bind whatever key you like to `markLine()` — `nocturne` uses space, which means
the transport binding has to check `is_retiming` first. While a session runs:

- `retime_lines` is the model to draw. It is usually the same as `synced_lines`,
  but for an unsynced document being timed it is the *only* source of the lines,
  because `synced_lines` is empty.
- `retime_times` holds the marks so far, `-1` for a line not yet reached.
- `retime_index` is the line most recently marked — the one to light — or `-1`
  before the first press. `current_line_index` returns it too, so an existing
  highlight binding carries the mode with no change.
- `can_finish_retime` is whether every line has a time, either a new stamp or the
  one it arrived with. That is what lets a synced document be half-retimed and
  finished; an unsynced one has no fallback and must be carried to the last
  line. `finishRetime()` refuses otherwise, through `edit_failed`.

Marking the last line finishes the session by itself. Playing a different track
or closing the window cancels it — a session belongs to one track, and it holds
unsaved work.

### `databaseVM` — library statistics

`total`, `holes`, `trackMb`, `vaultMb`, `vaultPath`. Slot `refresh()`. Signal
`stats_changed`.

Show whichever of these earn their space. `holes` counts gaps in the track-id
sequence, which is a fact about the id allocator rather than about free storage —
`nocturne` reports only `total` and `vaultMb`, with `trackMb` folded in as the
share of the vault that is audio.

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
rather than working it out.** A GUI summing its own totals would be a second
statement of the selection rule, free to drift from the one `beginImport` runs;
this is the same reason `stashAll()` publishes `importState`.

`formats` lists every container the scan held, excluded ones included — a row
that vanished when it was unticked could not be ticked back on. It is ordered
Opus first, then by descending count. `transcoded` says the container costs an
ffmpeg pass on import, and `untagged` is how many files of it the fallback
decides the fate of.

`beginImport(useFilenameFallback, excludedFormats)` starts the run and is the
**only** commit point: it is also where the two options become remembered, so a
GUI should not write them as its controls move. An import the user backs out of
must not change the next one's defaults. `filenameFallback` and
`excludedFormats` are read-only properties holding what was last committed, and
are what a dialog should open with; they change through `import_options_changed`.

Nothing here is irreversible, which is why it is remembered at all — an unwanted
row is dropped from the import list, not from the library.

##### The two menus this replaced

`chooseMetadata(bool)`, `file_type_required(bool)` and `beginSearch(opusOnly)`
asked the same two questions in sequence, the second only when a non-Opus file
was present. **They still work and are not deprecated in the sense of being
scheduled for removal** — they run through the same selection rule and always
will. But they cannot express an exclusion narrower than "not Opus", they ask
for an answer before showing the numbers it turns on, and neither answer is
remembered. A new GUI wants `importPreview` and `beginImport`.

They also do not write the remembered options, deliberately: a GUI still driving
the menus must not silently rewrite the defaults of one that is not.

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

`inLibrary` is the state a GUI may not see *on screen*. `clearImported` — a user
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
it skips. **Read this rather than working it out.** A GUI that re-derived the
rule from `isDownload` / `notFound` / `title` / `artist` would be a second
statement of it, free to drift — which is what this role replaced. Anything
about a row that a GUI wants to draw differently should key off this string, and
a value it does not recognise should fall through to something inert rather than
to a button.

`sourceFormat` is the bare container name, not a phrase: the field catalog holds
no presentation, so whether `flac` reads as "FLAC → Opus" or anything else is
the GUI's decision. Non-Opus files are transcoded to Opus on import, and this is
the only place a row says so before the user commits.

`isDownloadMode` describes the **run**, not the list — it is there to word a
progress line ("Fetching online") and the completion toast ("matched 3 of 8
tracks" rather than "files"). A run has one kind; the list it adds to need
not. The two pending counts are what a header speaks for a list with: they count
the rows an `stashAll()` would actually queue, so a button labelled off them
cannot promise work the press would skip. `nocturne` says "Download all" only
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
  the only part that has to be real. Nothing stops a GUI building the dict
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
release date, so `nocturne` asks first; read `unmatchedImportableCount` for the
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
`stateCounts`,
`result_count`, `totalFiles`, `withExternalId`, `lastRunIdentified`,
`withTitleArtist`, `withoutMetadata`, `candidateCount`, `nonOpusCount`,
`fileTypeSummary`, `foundCount`, `notFoundCount`, `inDatabaseCount`,
`lastMatchedCount`, `duplicatesSkipped`, `lastInDatabaseCount`,
`searchProgress`, `searchTotal`.

`foundCount` / `notFoundCount` / `inDatabaseCount` count the whole list —
including the rows `clearImported` is holding off screen, which are in the list
like any other. `lastMatchedCount`, `duplicatesSkipped` and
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

`clearImported` is writable, and it is a *user* setting rather than a GUI's own
presentation state — it belongs in a settings pane, not in a view's local state,
and every GUI shares one value for it. Writing it sweeps the list it is turned on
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
`chooseMetadata(bool)`, `beginSearch(opusOnly)`,
`stashTrack(uid)`, `stashAll(includeUnmatched)`, `abortStash()`,
`claimTracksForAlbum(albumId, trackIds)`,
`removeSelected()`, `clearResults()`, `cancelImport()`, `uidsInState(state)`,
plus selection and accessor slots — including `selectedUids()`, and the
`selectionChanged` signal that goes with it, which is what tells a GUI holding
its own copy of the selection that something other than the list changed it.

Signals: `analysis_ready`, `file_type_required(bool)`, `search_completed`,
`search_progress_changed`, `stash_started(uid)`, `stash_completed(uid, trackId)`,
`stash_failed(uid, error)`, `stash_finished(uid)`, `error_occurred(message)`,
`bt_mode_changed`, `download_blocked(uid, reason)`, `rows_appended(firstRow, count)`,
`imported_removed(uid)`,
`album_claim_offered(albumId, albumName, trackIds, titles)`,
`import_options_changed`, and change signals for each property.

`imported_removed` says a row is going off screen because it is in the library —
it finished, or `clearImported` was turned on with it already listed. The row
stays *in* the list; only the model stops exposing it. It is
[`queueVM.advance_removed`](#queuevm--the-play-queue) for the import list and
carries the same obligation: it fires **before** the row goes, because afterwards
there is no model row left to read a uid off, and a GUI that animates removals
needs the uid to tell this departure from one the user asked for. A row that
finished was sent nowhere, so it should not be thrown anywhere. `stash_completed`
does not answer this — it says a row finished, not that it went.

`rows_appended` says that rows landed at the end of the list, and where. Nothing
else answers that: `search_completed` reports that a run finished, not what it
left behind or at which index, and `importFileAs` raises no `search_completed`
at all. Because the list accumulates and keeps its scroll position when it
grows, an arrival goes below the fold — so a GUI that wants to point at what
just came in has this and nothing else to ask. It fires for a first batch too,
with `firstRow` 0; whether an arrival onto an empty list is worth pointing out
is a question about presentation, and the answer belongs where the pointing
happens. `nocturne` skips it, scrolls the first new row to just below the top,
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

A scoped key/value store. The application writes what you give it and never looks
inside, so it is yours for the accent, column widths, window geometry, which pane
was open, anything.

**Two pairs, because you have two kinds of state.**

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
like it.** The accent, the sort order and a column width are preferences even
though you own them. The window's size, which page was open and which pane was
showing are session state.

It matters because the two files have different lifetimes. `session.json` is
disposable — a user who deletes it gets a fresh-looking launch and keeps every
preference. `settings.json` is written atomically and travels in a backup.

Keys are placed inside your package's own subtree (`guiPackage`), so two GUIs
installed side by side never tread on each other, and an uninstalled GUI's state
sits inert rather than confusing its successor.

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

Unlike the `sessionVM.save()` it replaces, this carries nothing but your own
state. The queue and the selected GUI are persisted by the application on its own
schedule, so a GUI that never touches `settingsVM` loses only its window size.

### `libraryVM` — the field catalog

| Property | |
|---|---|
| `fields` | `[{key, type, sortable, filterable}]` — every field a track exposes |
| `filterFields` | `[{key, kind, ops, nullable}]` — every field a filter may name, including the filter-only ones (`artistId`, `playlistId`, `hasLyrics` …). `kind` is what a value looks like (`text`, `names`, `ids`, `number`, `seconds`, `date`, `choice`, `flag`); `nullable` fields take `known` / `unknown` |
| `trackCount` | Tracks in the library, as of the last `refresh()` |

Slots: `refresh()`, `operatorsFor(fieldKey)`.

### `guiVM` — GUI discovery and switching

Implement a picker with this, or leave it out — the user can always fall back to
the `KROMA_GUI` environment variable.

| Property | Type |
|---|---|
| `currentName` · `currentTitle` · `currentVersion` | string |
| `currentBundle` | string — the `.kpi` the running GUI was loaded from |
| `currentBuildId` | string — which build of it |
| `apiVersion` | int — the API version this build provides |
| `guiFolder` | string — where bundles are installed |
| `isFallback` | bool — the requested GUI failed and this one stood in |
| `selectedName` | string — what loads next launch |
| `restartRequired` | bool |
| `available` | list of `{name, title, version, author, description, homepage, apiVersion, bundle, buildId, loadable, error, bundled, current}` |

Slots: `select(name)` → bool, `refresh()`, `openGuiFolder()`. Signals:
`available_changed`, `selection_changed`.

### `backingVM` — generating instrumentals

List model of generation jobs, run strictly one at a time. Building UI for this
is optional; if your GUI ignores it, importing instrumentals still works and
`playerVM`'s toggle still switches between them.

Kroma cannot run the model itself — PyTorch publishes no wheels for the Python
it ships on, and the right build depends on the user's accelerator — so
separation runs in an interpreter the user points at in your settings UI. Until
they do, `canGenerate` is false and `deviceError` says why.

Roles: `trackId`, `title`, `artist`, `state`, `progress`, `message`.
`state` is one of `queued`, `running`, `done`, `failed`, `cancelled`.

| Property | Type |
|---|---|
| `jobCount` · `completedCount` · `succeededCount` · `failedCount` | int |
| `isRunning` | bool |
| `activeProgress` | int — `0`–`100` within the running track |
| `activeStage` · `activeTitle` | string |
| `models` | list of `{name, path, config, configName, usable, reason}` |
| `selectedModel` | string, **writable** — file name within the vault's models folder |
| `device` | string, **writable** — `auto`, `cuda`, `rocm` or `cpu` |
| `deviceChoices` | list — every device the UI may offer |
| `availableDevices` | list — what the configured interpreter actually reported |
| `deviceError` | string — why `availableDevices` is empty |
| `isProbing` | bool |
| `pythonPath` | string, **writable** — accepts a `file://` URL |
| `canGenerate` | bool — an interpreter and a usable model are both set |

| Slot | Effect |
|---|---|
| `enqueue(ids)` | Add tracks to the batch. Does not start it. |
| `generate()` | Work through the queue. |
| `cancel()` | Abandon the running job and drop everything still queued. |
| `removeJob(trackId)` · `clearFinished()` · `clearAll()` | |
| `refreshModels()` | Rescan the vault's models folder. |
| `importModel(path)` | Copy a model in. Accepts a `file://` URL. |
| `probeDevices()` | Ask the interpreter what it can run on. Async. |

Signals: `queue_changed`, `running_changed`, `devices_changed`,
`models_changed`, `settings_changed`, `error_occurred(message)`,
`batch_finished`.

A model is only selectable once a `.yaml` config has been paired with the
`.ckpt` — the checkpoint is weights alone and the two are useless apart. The
config does **not** have to share the checkpoint's name: a same-named one wins
if present, otherwise a lone unclaimed config is adopted by a lone unpaired
checkpoint. When the pairing was inferred, `configName` holds the config's file
name so the UI can show which file is actually in play; it is empty when the
names already match. Unusable models are still listed, carrying a `reason` that
names the fix, so one the user clearly meant to install shows as broken rather
than vanishing.

`refreshModels()` matters here: the models folder is an ordinary directory, so
files arrive in it without the application being told. Offer the user a way to
call it.

`enqueue` skips tracks that already have an instrumental, so it is safe to pass
a whole selection.

### `editVM` — editing one track's metadata

Holds a single track while the user changes it. One track, not a selection:
this is where per-track tools belong, and offering "detect this track's key"
for forty rows at once would mean something else entirely. Give the entry point
that calls `load()` the same rule — `nocturne` hides its **Edit** menu item
whenever more than one row is selected.

Edits are staged. `load()` snapshots the track; the writable properties below
change only the working copy; `save()` sends the difference. So `isDirty` is
exact, `revert()` costs nothing, and a save never rewrites — or retags — a field
nobody touched.

| Property | Type |
|---|---|
| `hasTrack` | bool — false when the editor is empty |
| `trackId` | int, or `-1` |
| `title` · `artists` · `album` · `releaseDate` · `genres` | string, **writable** |
| `musicalKey` · `bpm` | string, **writable** |
| `spotifyId` · `isrc` · `copyrightText` | string, **writable** |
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
into ids; `nocturne`'s `components/ArtistChips.qml` is a worked example.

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
`artists` abandons staged ids. `nocturne`'s `components/AlbumChips.qml` is the
worked example.

**`artworkWillChange`** is true when saving now would move the track's artwork:
the staged primary is a different album from the one loaded, that album has a
cover, and it is not the one the track already carries. Ask before calling
`save()` when it is set — the write reaches the audio file, and `primaryAlbumName`
is there to name the album in the question. A GUI that ignores it still works;
the save simply happens without asking. A brand-new album never sets it, because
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
`clear_gain_preview` in the backend, so **a GUI does not have to connect them**:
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
on yes; ignoring the signal entirely is a valid GUI. `canRefresh` and
`refreshLabel` let a GUI offer the same thing as a button.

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
| `needsAttentionCount` | int — what a badge binds to |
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
an older GUI shows a library instead of an error. Existing sorts happen in SQL;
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

One artist, staged the way `editVM` stages a track: `load()` snapshots it, the
writable properties change only the working copy, `save()` sends the difference.
So `isDirty` is exact and `revert()` costs nothing.

One artist rather than a selection, for `editVM`'s reason: the per-artist tools
here have no batch meaning. It backs both a detail page and an editor, because
only one artist is ever open and two objects would have to be kept agreed.

| Property | Type |
|---|---|
| `hasArtist` | bool |
| `artistId` | int, or `-1` |
| `name` | string, **writable** |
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
| `reload()` · `revert()` · `clear()` | |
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
confirm before acting; the bundled GUI names the number of tracks that will move.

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

**Properties:** `count`, `needsAttentionCount`, `sortField`, `sortAscending`.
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
it answers with the oldest and a GUI that cares should use `suggest` and let the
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
record. A GUI can therefore treat it as live rather than as something it has to
re-verify, and `albumVM.isComplete` is writable for the record the application
cannot check: local rips, a release no plugin's catalogue carries.

### `albumVM` — the album that is open

**Properties:** `albumId`, `hasAlbum`, `name`, `externalIdFields`, `coverHash`,
`trackCount`, `needsAttention`, `isComplete`, `isDirty`, `canSave`, `isSaving`,
`isBusy`, `isFetching`, `unifyDone`, `unifyTotal`, `isIdentified`,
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

**Slots:** `load(albumId)`, `reload()`, `revert()`, `clear()`, `save()`,
`setExternalId(key, text)`, `refreshFromSource()`, `identifyFromTracks()`,
`reorderFromSource()`,
`coverGroups()`, `useFirstTrackArtwork()`, `splitOut(trackIds)`,
`unify(coverHash, trackIds)`, `cancelUnify()`, `trackIds()`,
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
tie on count and the one who opens the record leads the chips. A GUI should draw
the list in the order it arrives and never re-sort it; the tie-break is not
visible in any field of the returned rows.

`isMain` marks an artist credited on **strictly more than half** the record —
who made it, as opposed to who visited it. Exactly half is not a majority, so a
split release where two artists take a side each has no main artist rather than
two of them. The denominator is every track on the album, including one nobody
is credited on at all: such a track appears in none of these rows, but it is
still a track the others are not on, and it is counted in the track count a GUI
prints beside these names.

Two consequences worth relying on. The main artists are always a **leading run**
of the list — a majority count beats every non-majority count, and the list is
already ordered by count — so a GUI drawing them larger never has a large chip
turn up behind a small one. And the field arrived after GUI API version 12: it
is a new key on the same rows, so a GUI that has never heard of it reads the
other four and is correct, simply without the distinction.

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
tracks moving — and when your album page becomes visible again, because a credit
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

In order of preference, and the GUI should say which case it is in:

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
- `visitingTrackIds()` returns the others, so a GUI can explain why an album
  legitimately shows more than one cover.
- `unify(coverHash, trackIds)` rewrites **exactly** the tracks it is given and
  never widens the set. Which tracks change is the user's judgement; a GUI must
  offer the choice rather than acting on a whole album.

`unify` always points the album's own `coverHash` at the keeper too, and it does
so **even for an identified album** — unlike `useFirstTrackArtwork()`, which
still refuses one. The difference is who decided: seeding guesses from whatever a
file happened to be tagged with, and a release id is better evidence than that,
while a user who picked a cover out of a dialog looked at both.

**An empty `trackIds` is a valid call**, not a no-op. It is the repair for the
case where every track already agrees and only the album row is out of step:
nothing is embedded, no file is opened, and `unify_completed` reports `0` — which
means "the sleeve moved", not "nothing happened". A GUI that disables its button
on an empty selection makes that repair unreachable, which is exactly what the
bundled one used to do.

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

### `albumTracksVM` — one open album

A track list model, like `playlistTracksVM`, and for the same reason: an album's
running order is stored rather than derived, so it cannot be expressed as a
`TrackQuery` — sorting goes through the field catalog and a running order is not
a field.

**Properties:** `albumId` (writable, the same as `load()`), `albumName`, `trackCount`.
**Slots:** `load(albumId)`, `reload()`, `trackIds()`,
`removeSelectedFromAlbum()`, plus the reorder pair below.

**The reorder contract**, identical to `playlistTracksVM`'s:

| Slot | Meaning |
|---|---|
| `moveRows(rows, to)` | Move the given rows so they land contiguously at `to`, in their own order. `to` is an index into the list **with the moved rows already taken out** — the only phrasing that stays unambiguous when the selection straddles the drop point |
| `removeAtRows(rows)` | Take those rows off the **album**, not out of the library |

A GUI that implements a drag should call these; the bundled table finds them by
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
| `destinationValid` | bool — the folder is still there |
| `unavailableReason` | string — why the chosen format cannot be produced here, or `""` |
| `canExport` | bool — pressing Export now would do something |
| `isRunning` | bool |
| `stage` | string — the track currently being written |
| `processed` · `total` · `progress` | int — count, count, and 0–100 |
| `lastExported` · `lastSkipped` · `lastDestination` | int, int, string — the finished run |

| Slot | Effect |
|---|---|
| `exportPlaylist(playlistId)` | Export a whole playlist, in playlist order. |
| `exportTracks(trackIds[, name])` | Export any selection, in the order given. `name` is the folder the copies land in and defaults to `"Tracks"` — pass the album's name to export a record under its own. **API 8.** |
| `cancel()` | Stop after the track currently being written. |
| `revealDestination()` | Open the last export's folder in the file manager. |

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
instrumentals, both databases, settings and installed interfaces — to a second
location, and does it incrementally: a library of 1000 tracks that gained 50
writes 50 files, not 1050.

The finished backup is itself a valid vault, so recovering from a lost drive is
a matter of opening it in the normal picker. There is no restore direction and
does not need to be one.

**This runs in two passes with the user in between, and a GUI must not collapse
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
| `destinationValid` · `destinationIsBackup` | bool |
| `actionLabel` | string — `"Create backup"` or `"Sync backup"` |
| `includeTracks` · `includeBacking` · `includeGuis` · `includeModels` | bool, **writable** — persisted |
| `canScan` · `canConfirm` | bool |
| `stage` · `processed` · `total` · `progress` | string, int, int, 0–100 |
| `addedCount` · `updatedCount` · `unchangedCount` · `extraCount` | int — the plan |
| `writeMb` · `extraMb` · `backupBeforeMb` · `backupAfterMb` · `freeMb` | real |
| `identity` | string — `"new"`, `"match"`, `"absent"`, `"mismatch"` |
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
| `revealDestination()` | Open the backup folder in the file manager. |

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
  do not gate the UI on the path existing — `destinationValid` already accounts
  for it. After a successful run the folder is renamed to carry today's date
  (only if its name was generated rather than chosen), so `destination` changes
  underneath you; read it again on `backup_finished` rather than caching it.

### `pluginsVM` — plugins, and the slots they fill

Everything online in Kroma Player is a plugin's — see the
[Plugin API](PLUGIN_API.md). A plugin adds capabilities to the backend and
**slots** to the GUI: id fields, import sources, menu actions, search sources,
settings. This object is how a GUI lists, installs and turns plugins on, and how
it asks what the enabled ones add. With none enabled every list here is empty
and every capability false — a GUI should then draw nothing online at all.

| Property | Type |
|---|---|
| `plugins` | list — every plugin known: `{id, name, version, author, description, homepage, source, enabled, active, running, error, disabledReason, needsConsent, hasTerms, declares, provides, programs, settings, iconUrl}`. `source` is `installed`, `dev`, or `missing` (on in this library, not installed on this computer) |
| `safeMode` | bool — Kroma was started with plugins off for the session |
| `hasAudioSource` | bool — something can fetch audio: what Download and CSV import need |
| `hasIdentity` | bool — something can identify a local file: what the matching options need |
| `importSources` | list — `[{key, label, input, prompt, filters, plugin, pluginName, iconName, iconUrl}]` for the Import menu |
| `contestedKinds` | list — provider kinds two or more enabled plugins offer, `[{kind, label, plugins: [{id, name}]}]`, in the order they are asked. Usually empty |
| `jobs` | list — long requests in flight, `[{plugin, pluginName, label, stage, percent}]` |
| `notice` · `noticeDetail` | string — the one-time upgrade notice, or `""` |

| Slot | Effect |
|---|---|
| `refresh()` | Look at the disk again. |
| `inspect(url)` | What a `.kpp` is, without installing it: `{id, name, version, author, description, declares, programs, provides, installedVersion, files, size, hasTerms, compatible, error}`. Show it before installing. |
| `install(url)` | Install a `.kpp`. Does **not** turn it on. |
| `uninstall(id)` | Remove a plugin's code. Its ids, settings and consent stay with the library. |
| `setEnabled(id, on)` | Turn a plugin on or off. One with terms not yet agreed emits `consent_required` instead. |
| `consentText(id)` | The plugin's terms. |
| `acceptConsent(id)` | Record agreement to the terms shown, and turn the plugin on. Call **only** after showing them. |
| `setSetting(id, key, value)` | One setting from the plugin's form. |
| `setProviderOrder(kind, ids)` | Which plugin is asked first for one of `contestedKinds`. |
| `actionsFor(context, listVM, uid)` | The plugin actions for one row: `[{id, label, kind, value, iconName, iconUrl}]`, `kind` being `openUrl` or `copy` with `value` already filled in. `context` is `track` (with the row's list and uid), `artist` or `album` (with its id as `uid`). |
| `idKind(key)` | What an id key is called: `{label, sourceLabel, iconUrl}`. |
| `dismissNotice()` | Never show the upgrade notice again for this library. |

Signals: `plugins_changed`, `jobs_changed`, `notice_changed`,
`error_occurred(message)`, `consent_required(id, name, text)`,
`installed(id, version)`, `plugin_crashed(name, reason)`.

What a GUI is expected to do:

- **Show what a package declares before installing it.** `inspect` reads it
  without writing anything; `declares` and `programs` are the user's last chance
  to say no.
- **Answer `consent_required` with the text, verbatim.** It is the text the
  backend records agreement to, hashed — show `text`, offer cancel and agree, and
  call `acceptConsent` only on agree. Changed terms ask again.
- **Draw slots from these lists, never from knowledge of a plugin.** Nothing in
  a GUI should name a service.
- **Answer `download_blocked(uid, reason)`** from `sourceVM` and `importVM` with
  the reason and a route to your plugins page — not an error toast.
- **Show `notice` once** when it is non-empty, with a way to your plugins page,
  and call `dismissNotice()`. It appears for a library from before plugins that
  holds ids no enabled plugin declares, and its job is to say nothing was lost.

Plugin pictures arrive as `image://plugin/…` URLs in `iconUrl`. Draw them as
they are; tint only `iconName`s, which name your own glyphs.

None of this is enforced in the GUI. The backend refuses at the point it would
otherwise reach a plugin, so a package that skips a check simply produces
refusals with reasons.

### `dependenciesVM` — the external programs

The programs Kroma and its plugins run are not written in Python and are not
shipped with it — the user installs them, so on any given machine any of them
may simply be absent. Kroma needs **ffmpeg** itself; each enabled plugin adds
the programs its manifest lists.

| Property | Type |
|---|---|
| `programs` | list — `[{name, path, available, version, minimumVersion, stale, neededBy, purpose, install}]`, ffmpeg first. `neededBy` names who needs it; `install` is a command worth offering to copy when it is missing |
| `ffmpegAvailable` | bool — **read-only**. |
| `ffmpegPath` | string — where it was found, or `""`. |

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

Two things worth knowing if you surface this:

- **Results are cached for the life of the process**, so a program installed
  while the app is open stays missing until `refresh()` is called. That is what
  the slot is for — without it the user has to restart to be believed.
- **Do not gate your own UI on these.** The backend already refuses where it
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
| `installKind` | string — `"source"`, `"managed"`, `"windows_installer"`, `"appimage"` or `"portable"`. For a diagnostics line. |
| `currentVersion` | string — the running build's `APP_VERSION`. |
| `latestVersion` | string — the newest release found, or `""`. |
| `releaseNotes` | string — the release body. **Markdown**; see below. |
| `releaseUrl` | string — the release page, or the releases index. |
| `publishedAt` | string — ISO-8601, as GitHub returned it. |
| `downloadMb` | real — the size of the artifact for this install kind. |
| `updateAvailable` | bool — a newer release exists *and* ships something this copy can install. |
| `willMigrateVault` | bool — installing it would upgrade the vault's layout. |
| `vaultVersionAfter` | int — the layout it would move to. |
| `phase` | string — see the state list below. |
| `isBusy` | bool — a check, a download or an install is running. |
| `progress` | int — 0–100 while downloading. |
| `stage` | string — what the download is doing. |
| `checkOnLaunch` | bool — **read/write**. Whether to look at launch. |
| `lastChecked` | string — local date and time of the last check, or `""`. |

| Slot | Effect |
|---|---|
| `check()` | Ask now. Ignores the once-a-day gate — a click is owed an answer. |
| `checkOnStartup()` | The launch check. Honours `checkOnLaunch` and the 24 h gate, and does nothing if either says so. Call it a few seconds after your window appears. |
| `refresh()` | Re-read `eligible` and `lastChecked`. **Never touches the network** — safe to call whenever your settings page becomes visible. |
| `download()` | Fetch the artifact and verify it against the checksum published with the release. |
| `installAndRestart()` | Install it and restart. The irreversible one. |
| `cancel()` | Stop a download at the next chunk. |
| `skipThisVersion()` | Stop offering this release. A later one is still offered. |
| `openReleasePage()` | Open the release on GitHub. |
| `revealDownload()` | Open the folder holding the downloaded file. For the `manual` state. |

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

Three things worth knowing before you draw any of it:

- **`releaseNotes` is Markdown, and you should render it as plain text** with a
  link to `releaseUrl` for the real thing. Pulling in a Markdown renderer so a
  settings pane can draw headings is a large dependency for a paragraph nobody
  reads twice.
- **`willMigrateVault` is a one-way door, and it belongs *above* the install
  button.** After the update the vault is at a newer layout, and every older
  build refuses to open it — with a message telling the user to update, which is
  no help if they were trying to go back. Name the layout number, and point at
  the backup flow rather than taking a backup for them.
- **Nothing downloads without a click, and nothing installs without a second
  one.** `checkOnStartup()` reads a few kilobytes of JSON at most once a day. If
  you build a flow where `download()` follows a check automatically, you have
  changed what this feature is; see
  [ADR 0014](architecture/decisions/0014-kroma-updates-itself.md).

---

## Compatibility policy

`api_version` is a single integer, not a range. The app loads any GUI whose
`api_version` falls between its minimum supported version and its current one;
both are reported by `guiVM.apiVersion` and in the log.

**The version is bumped only for breaking changes** — a property or slot
removed or renamed, a signal signature changed, a role name dropped, a
context object removed. Adding a property, slot, signal, role, or context
object is a compatible change and does not bump it.

So a GUI keeps working as the app gains features. It stops loading only when
something it may have depended on is genuinely gone — and then it is refused
with an explanation rather than crashing halfway through startup.

### `version` and `api_version` are on separate clocks

This is the part worth internalising, because the two numbers look alike and
answer different questions.

| | `version` | `api_version` |
|---|---|---|
| Shape | semver string, `"1.2.0"` | integer, `2` |
| Says | which release of *your GUI* this is | the oldest backend contract it needs |
| Moves when | you ship anything | you start using something that did not exist before |
| Compared how | ordered, for display | against the app's supported range |
| Gates loading | never | always |

Ship 1.2.0 → 1.3.0 → 2.0.0 with new views, fixes and a restyle, and
`api_version` stays where it is. Bump `api_version` only when your GUI would be
broken on an older backend — it is you declaring a *floor*, not announcing a
release. In the other direction, Kroma Player raises `GUI_API_VERSION` only when
it removes or renames something, and its minimum only when supporting an old
contract genuinely becomes impossible.

Neither of them is what decides whether an installed bundle gets replaced —
that is `build_id`. See
[`docs/architecture/cross-cutting/versioning.md`](architecture/cross-cutting/versioning.md)
for the same rules applied to every version in the system.

#### What changed in version 18

Additive. GUI APIs 15–17 remain supported. Plugin API remains 14, minimum 13.

- `homeVM.reasons`: a map from shelf key to track-id/string explanations.
  `homeVM.recap`: the last complete week's summary, or an empty map until its
  full-week/30-minute gate is met. `playRecapTrack(row)` plays a live recap track.
- `homeVM.tracks(key)` also accepts rediscover, overlooked, more_from_artists and
  from_playlists. Albums on rotation use `cards("albums_on_rotation")`.
- `homeVM.stats` adds open_ms, foreground_ms and launches for the current week.
- `activityVM.historyModel`: a paginated list of finalized listening instances,
  retaining deleted tracks with disabled playback. Roles include playKey,
  trackId, title, artist, startedAt, when, localDay, listenedMs, outcome,
  contextKind, contextTitle, intent and removed.
- `activityVM.setHistoryActive(bool)`, `refreshHistory()`, `loadMoreHistory()` and
  `playHistoryRow(row)` manage the history view. `historyLoading`,
  `historyHasMore` and `historyError` describe its state.
- `activityVM.exportHistory(destination)` asynchronously writes JSON atomically.
  `exportBusy` describes the operation; `history_exported(path)` announces success.
  Native file URLs are accepted. The destination must be a .json file outside
  managed .data directories. Diagnostic events are excluded.
- Session queue_entries/history_entries persist only id, allowlisted sourceType,
  collection sourceId and via. Legacy bare-id vectors remain available. Search,
  library, queue, history and Home surfaces never carry query/filter text.
- `lyricVM.saveLyricsFor(trackId, times, lines)`: `saveLyrics` for a named track,
  so a draft that outlives its track does not land on the next one.
- `lyricVM.current_line_index` no longer moves while `active` is `false`. It is
  brought up to date when `active` becomes `true`.

- `LibraryArtist`, `LibraryAlbum`, `AlbumTracks` and `PlaylistTracks` join
  `TrackQuery` in `Kroma.Library 1.0`, for showing more than one artist, album or
  playlist at a time. See [Declaring your own pages](#declaring-your-own-pages).
- `albumTracksVM.albumId` and `playlistTracksVM.playlistId` are writable. Setting
  one is the same as calling `load()`.
- A `TrackQuery` filtered by `artistId` or `albumId` follows an edit that moves a
  track in or out. After a change elsewhere in the library, a query whose result
  is the same no longer resets, so a view of it keeps its scroll position.
- `artistVM`, `albumVM` and `editVM` re-read a record that was changed elsewhere
  while it was open, and keep what is staged. A refresh or an identification that
  finishes after you moved on is stored on the record it was started for.
  `albumVM` clears itself when its album is deleted.

#### What changed in version 17

Additive; version-15 and version-16 interfaces remain supported. Plugin API is
unchanged (14, minimum 13).

- `activityVM.diagnosticsEnabled`: writable boolean, independent of listening.
- `activityVM.recentProblems`: list of `{at, kind, ok, detail}` for up to 50
  problems, newest first. Private access omits messages and reasons; copied
  title, artist and name fields are always omitted.
- `activityVM.refreshProblems()`, `copyDiagnosticReport()` and
  `clearDiagnostics()`: asynchronous writer operations. Copy refreshes first;
  clear requires UI confirmation and uses the existing busy/error notifications.
  diagnostic_report_copied fires after the clipboard is updated.
- `backupVM.includeHistory`: writable, persisted boolean (default true).
  Includes a SQLite activity snapshot; off preserves any existing backup copy.
- `playerVM.playback_error(int track_id, str reason)`: active-deck failure,
  deduplicated per load. Existing player lifecycle signals are unchanged.

#### What changed in version 16

Additive: MIN_GUI_API_VERSION remains 15; the plugin API is unchanged.

- `homeVM`: sections (key/title/kind/count), tracks(key) as a shared-cache list
  model, cards(key), stats, trackingSince, state; setActive(bool), refresh(),
  playTrack(key,row), openCard(key,index), playCard(key,index), continueListening().
- `homeVM.open_requested(kind,id)` asks the GUI to open a collection. The GUI
  owns routing. Recently added's See all uses the existing stashedDate/last/30d
  filter, without a new search member.
- `activityVM`: enabled, privateSession, retentionDays (0/90/365/730/1825),
  explainerDismissed, busy, available, trackingSince, status, error;
  dismissExplainer(), clearHistory(period). Period is hour/today/week/everything.
  A GUI confirms destructive clearing before calling it and disables another
  operation while busy. clear_finished(message) follows a successful commit.
- Private sessions reset at launch, discard the active listen, and stop adding
  recent searches. Existing history remains visible. Recording resumes at the
  next track start when collection is re-enabled.
- Home and the private transport indicator are provided by Nocturne; the backend
  remains usable by a version-15 GUI.

#### What changed in version 15

Search was reworked end to end: one query of text, filters, an order and a kind,
matched on Unicode-folded text, with filters that combine with what was typed,
names beside the tracks instead of among them, and online failures that are
states instead of toasts. Members were removed, so both numbers moved:
`GUI_API_VERSION` and `MIN_GUI_API_VERSION` are 15, and a GUI stamped 14 or lower
is refused with the reason. `nocturne` is stamped 15. The plugin API is
unaffected and stays at 13–14.

Searching the library and asking a plugin's track source are now two objects:
`searchVM` is the library and nothing else, and the new `sourceVM` is every
track source a plugin declares — with the plugin, not the core, saying how it
wants to be asked.

Added on `searchVM`: `query`, `filters`, `sortField`, `sortAscending`,
`setSort()`, `kind`, `effectiveKind`, `state`, `error`, `summary`,
`kindCounts`, `topMatches`, `recentSearches`, `filterFields`, `runSearch()`,
`addFilter()`, `replaceFilter()`, `removeFilter()`, `clearFilters()`,
`previewFilter()`, `filterValues()`, `absorbShortcuts()`, `rememberSearch()`,
`applyRecent()`, `clearRecent()`, `reset()`.
Added: the `sourceVM` context object — see
[`sourceVM`](#sourcevm--plugin-track-sources) for its members. Added
elsewhere: the `playlistId`, `playlistName`, `playlistCoverHash`,
`playlistTrackCount` and `matchHint` roles; `"playlist"` as a `rowKind`;
`libraryVM.filterFields`.

Removed or reshaped:

| Was | Is |
|---|---|
| `searchVM` text_search(text) | set `query`; for a plugin's source, `sourceVM.query` then `runSearch()` |
| `searchVM` advanced_search(filters) | set `filters` — they combine with `query` now |
| `searchVM` load_all_tracks() | gone: the whole library is the Library page's. A filter-only search lists everything it matches |
| `searchVM` clear_results() | `reset()` |
| `searchVM` toggle_search_source(), currentSource, setSource(key) | `sourceVM.setSource(key)` — `searchVM` is always the library |
| `searchVM` search_in_database | gone: `searchVM` is always the library |
| `searchVM` sources, unavailableSources, downloadRow(uid), downloadingUid, isDownloading, every download signal | the same names on `sourceVM` |
| `searchVM` webResult(uid) | `sourceVM.sourceRow(uid)` |
| `searchVM` searchMode — `tracks`, `artists`, `best`, `albums` | `kind` — `all`, `tracks`, `artists`, `albums`, `playlists`. `"best"` is gone: names are in `topMatches`, never interleaved |
| `searchVM` isSearching | `sourceVM.state == "searching"`; a library search is synchronous |
| `searchVM` get_result_ids() | `trackIds()` |
| `searchVM` error_occurred(message) for a failed search | `sourceVM.state == "error"` and `sourceVM.error` |
| search_in_database_changed, search_mode_changed, is_searching_changed | `source_changed`, `kind_changed`, `state_changed` |
| filter operators `"Equals"`, `"Contains"`, `"="`, `">"`, `"<"`, `">="`, `"<="`, under the key `operator` | the key `op`, with `eq`, `contains`, `eq`, `gt`, `lt`, `gte`, `lte` — and `ne between notContains startsWith anyOf noneOf known unknown last` |
| a date filter comparing the raw `yyyymmdd` integer — `date > 2024` was always true | dates as spans: `{op: "gt", value: "2024"}` is 2025 onwards |
| `libraryVM` textOperators, numericOperators | `libraryVM.filterFields`, `operatorsFor(key)` |

A `TrackQuery` whose filters still say `operator: "Equals"` does not fail: the
filter is dropped as malformed, and the list shows **every** track. Search a
GUI for `operator:` when moving it to 15.

#### What changed in version 13

Everything online moved out of Kroma Player and into plugins (see
[ADR 0015](architecture/decisions/0015-online-features-are-out-of-process-plugins.md)).
This is the first version that **removes and renames**, so both numbers moved:
`GUI_API_VERSION` and `MIN_GUI_API_VERSION` are both 13, and a GUI stamped 12 or
lower is refused with the reason rather than loaded half-broken. `nocturne` is
stamped 13.

Added: the `pluginsVM` context object; `image://plugin/`; the `externalIds`,
`externalUrl` and `sourceLabel` track roles; `externalIds` and `isIdentified` on
`artistsVM` and `albumsVM`; `sidebarVM.externalLinks`; `searchVM.sources`,
`currentSource`, `setSource()`, `download_progress`; `importVM.importFromSource()`
and `lastRunIdentified`; on all three editors `externalIdFields`,
`setExternalId()`, `isFetching`, `canRefresh`, `refreshLabel` and
`refreshFromSource()`; `canIdentify`, `identifiedLabel` and `identifiedIcon` on
the artist and album editors; `isIdentified`, `canFindTracks` and `canReorder`
on `albumVM`; `editVM.canFetchInstrumental`, `isFetchingInstrumental` and
`fetchInstrumental()`; `dependenciesVM.programs`.

Renamed or reshaped:

| Was | Is |
|---|---|
| the `youtubeId` role | `externalIds`, `externalUrl`, `sourceLabel` |
| `searchVM` download_track(youtubeId), downloadingId | `downloadRow(uid)`, `downloadingUid` — every download signal is keyed by uid, and `download_blocked` carries a reason |
| `importVM` analyzeYoutube(text) | `importFromSource(key, text)`, a plugin's import source |
| `importVM` analyzeAlbum(browseId) | `findAlbumTracks(albumId)`, keyed by the library album |
| `importVM` withYoutubeId | `withExternalId` |
| overwriteFromYoutube on each editor, youtube_overwritten | `refreshFromSource()`, `refreshed` |
| `albumVM` reorderFromYoutube | `reorderFromSource()` |
| `editVM` downloadInstrumental, instrumentalYoutubeId | `fetchInstrumental(text)`, and the instrumental id field in `externalIdFields` |
| youtubeId on the three editors | `externalIdFields` and `setExternalId()` |
| isFetchingYoutube, isDownloadingInstrumental | `isFetching`, `isFetchingInstrumental` |
| `sidebarVM` youtubeId, hasYoutube | `externalLinks` |

Removed: the `downloadsVM` object — consent belongs to each plugin now, through
`pluginsVM` — and the deno and yt-dlp members of `dependenciesVM`, which are a
plugin's programs and arrive in `programs` with it.

A GUI that draws nothing online keeps working once restamped; it simply offers
no plugin features. A GUI that draws online features must draw them from the
slots — nothing a GUI says may name a service.

#### What changed in version 12

An album became able to say who is on it.

Added: `albumVM.contributingArtists()` — everyone credited on the album's
tracks, most-credited first, ties going to whoever the running order meets
first. Additive as ever, and the ceiling moved for the reason it has each time:
`nocturne` now draws those names as chips in the album hero and says so with
`api_version: 12`. `MIN_GUI_API_VERSION` stays at 2.

A version 11 GUI is untouched. Nothing about an album changed — there is still
no artist on the row, and there never will be, because the tracks already carry
the fact and a copy of it would go stale the first time one was re-credited.
What a version 11 GUI lacks is the derivation: to answer "who is on this
record" it has to read the artist column down the whole track list, which is
what every GUI including this one was doing until now.

#### What changed in version 11

Kroma Player gained the ability to notice a newer release of itself and install
it (see [ADR 0014](architecture/decisions/0014-kroma-updates-itself.md), and
[ADR 0013](architecture/decisions/0013-releases-are-installed-not-unzipped.md)
for the packaging that makes it possible).

Added: the `updatesVM` context object. Additive as ever — a GUI stamped 10 never
names it and behaves exactly as before, and simply has no way to tell the user
their build is old. The ceiling moved for the reason it has each time: `nocturne`
now draws the pane and says so with `api_version: 11`. `MIN_GUI_API_VERSION`
stays at 2.

A version 10 GUI is worth thinking about for a moment, because this is the first
addition whose absence a user can *feel*: on Windows, where no package manager is
in the loop, a GUI that never surfaces `updatesVM` leaves its users on whatever
build they first installed until they think to check GitHub. Nothing breaks —
which is exactly the problem.

#### What changed in version 10

yt-dlp stopped being something the app ships and became something the user
installs, like ffmpeg and deno before it (see
[ADR 0012](architecture/decisions/0012-yt-dlp-is-the-users-to-install.md)). All
of this moved into a plugin in version 13.

Added on `dependenciesVM`: `ytDlpAvailable`, `ytDlpStale` and
`ytDlpMinimumVersion` — a downloader that can now be *missing* as well as out of
date, and a floor to compare it against. Additive, and the ceiling moved for the
reason it has each time: `nocturne` draws yt-dlp as a third dependency row with a
staleness warning and says so with `api_version: 10`. `MIN_GUI_API_VERSION` stays
at 2.

**`ytDlpPath` changed meaning without changing name or type.** It was the
directory the Python package had been imported from; it is now the path to the
executable that was resolved. A version 9 GUI keeps working and keeps showing it
— it will simply start displaying a different kind of string. `ytDlpVersion`
likewise now comes from `yt-dlp --version` rather than from
`yt_dlp.version.__version__`, which for the same installed copy prints the same
thing.

A version 9 GUI shows no yt-dlp install command and no staleness warning, so on
a machine without yt-dlp its Dependencies page reports two programs found and a
blank version, and the news arrives at the first failed download instead — the
same place it arrived before any of this existed.

#### What changed in version 9

An album search became able to *give the record back* the tracks it found.

Added: `importVM.album_claim_offered(albumId, albumName, trackIds, titles)` and
`importVM.claimTracksForAlbum(albumId, trackIds)` — the tracks a release names
that the library already holds on some other record, offered to the album the
listing came from. Additive, and the ceiling moved for the reason it has each
time: `nocturne` raises the dialog and says so with `api_version: 9`.
`MIN_GUI_API_VERSION` stays at 2.

A version 8 GUI is untouched. It never connects the signal, so nothing is
offered and nothing is written; *Find tracks* lists the release exactly as it
did, and a claim it does not make cannot change a track's primary album — which
this one never does either.

See [the claim](#the-claim-tracks-you-own-that-the-record-does-not-hold) for what
accepting writes.

#### What changed in version 7

An album became able to say it holds the whole release.

Added: the `isComplete` role on `albumsVM`, the writable and staged
`albumVM.isComplete`, and the `albumIsComplete` row role beside the other four
`album*` ones. Additive, and the ceiling moved for the reason it has each time —
`nocturne` draws a mark beside every album's track count and says so with
`api_version: 7`. `MIN_GUI_API_VERSION` stays at 2.

Nothing a version 6 GUI does changes. It shows the same track counts without the
mark beside them, and the flag is still set and cleared underneath it, so a user
who switches interfaces does not lose the checks they have made.

See [`albumsVM`](#albumsvm--every-album) for what the flag asserts, the three
paths that set it, and the one rule that clears it.

#### What changed in version 6

What an album's browse id is worth, beyond a name and a sleeve.

Added: `importVM` analyzeAlbum — what is *on* the release — and `albumVM`
reorderFromYoutube with its `reorder_completed` signal — what order it goes in.
(Renamed in version 13 to `findAlbumTracks()` and `reorderFromSource()`.) Additive, and the ceiling moved because `nocturne` depends on both
and says so with `api_version: 6`. `MIN_GUI_API_VERSION` stays at 2.

A version 5 GUI is untouched; it simply cannot ask an identified album what it is
missing.

#### What changed in version 5

A record became something you can search **for** rather than only through.

Added: the `"albums"` value of `searchVM.searchMode`, `"album"` as a third
`rowKind`, and the `albumId`, `albumName`, `albumCoverHash` and `albumTrackCount`
roles. Additive, and the ceiling moved for the reason it did at 3 and 4 —
`nocturne` depends on them and says so with `api_version: 5`.
`MIN_GUI_API_VERSION` stays at 2.

`"best"` is unchanged and deliberately so: albums are not interleaved into it.
(`searchMode` was replaced by `searchVM.kind` in version 15.)

Two behaviour changes for every GUI, neither of them a new symbol:

- `albumVM.unify()` accepts an **empty** `trackIds` and treats it as "move the
  album's sleeve to the keeper, rewrite nothing". A GUI that gates its confirm
  button on a non-empty selection leaves that repair unreachable.
- `unify()` now moves the sleeve of an album that has a `youtubeId` too.
  `useFirstTrackArtwork()` still refuses one.

#### What changed in version 4

The track editor's album field became a list. Version 3 made albums entities but
left the editor able to name only one of them — a track could sit on a release
and three compilations, and the only place to arrange that was the album's own
page.

Added on `editVM`: `albumIds`, `setAlbums(entries)`, `primaryAlbumName` and
`artworkWillChange`. Additive again, and for the same reason the version still
moved: `nocturne` now depends on all four and says so with `api_version: 4`.
`MIN_GUI_API_VERSION` stays at 2.

`editVM.album` is untouched — it still reads the primary's name, and assigning it
still sets the primary without removing anything. A version 2 or 3 GUI keeps
working and simply cannot express the compilations.

One behaviour changed for every GUI, `coverGroups()` and `needsAttention`
included: **an album's own sleeve now counts as one of the pictures that has to
agree.** An album whose cover no track carries is flagged where it was not
before, and `coverGroups()` returns that sleeve as a group — marked
`isAlbumCover`, possibly with no `trackIds` — so Unify can reach it. A GUI that
drew group counts should expect a zero; a GUI that splits by group should drop
the empty ones.

#### What changed in version 3

Albums became entities with a page, a cover, an identity and a running order.
Every part of it is an addition — nothing was removed, nothing was renamed, and
no role number moved — so **a version 2 GUI keeps working untouched** and the
backend still accepts one (`MIN_GUI_API_VERSION` stays at 2).

The version moved for the opposite reason: `nocturne` now *depends* on the three
new context objects and says so with `api_version: 3`, and a GUI cannot declare a
floor the backend's ceiling has not reached.

Added: the `albumsVM`, `albumVM` and `albumTracksVM` context objects; `albumId`
as a `TrackQuery` filter; and the `album.*` events.

One thing changed shape without changing its contract, and it is worth knowing
about if you were relying on internals: `album` was a column on `tracks` and is
now the name of the track's **primary** album, read through a join. The role
keeps its name and its number, still sorts and still filters, and a delegate
reading `model.album` sees no difference. What did change is that filtering on
`album` now matches *any* album a track is on rather than only its primary —
which is the right answer for a filter, and the only observable difference.

#### What changed in version 2

The backend stopped knowing about columns, screens, and formatting.

| Gone | Instead |
|---|---|
| `<listVM>.columnLayout` and the whole column API | Build columns in QML; `libraryVM.fields` says what exists |
| `sessionVM` | `settingsVM.value` / `setValue` — and the queue persists itself |
| `settingsVM.theme` | An ordinary `settingsVM` key, if your GUI wants one |
| Fields following the column layout | Fields follow what your delegate reads |

Added: the `TrackQuery` QML type, `libraryVM`, a `count` property on every list
model, and `selectedTrackIds()` alongside `selectedUids()`.

A version 1 GUI is refused rather than loaded half-working. `nocturne` ships as
version 2 and is worth reading if you are porting one.

#### Artists, added in version 2

Artists became entities with a page, a portrait and an identity. Every part of it
is an addition, so **the version did not move** and a GUI that ignores all of it
behaves exactly as it did.

Added: the `artistsVM` and `artistVM` context objects; the `rowKind`, `artistId`,
`artistName`, `artistImageHash` and `artistTrackCount` roles; `searchVM.searchMode`
and its `search_mode_changed` signal; `editVM.artistIds` and `setArtistIds`; and
`artistId` as a `TrackQuery` filter.

**One thing was later removed rather than added**, so the promise above does not
hold for it. `artistVM.lookupOnYoutube(query)`, its `lookup_results(list)` and
`lookup_changed` signals, and its `isLookingUp` property are gone, replaced by
[`identifyFromTracks()`](#identity-and-finding-it) and
the then-existing isFetchingYoutube (`isFetching` since version 13). A GUI still calling any of them fails at
runtime. The old slot searched YouTube Music by *name* and handed back candidates
for a person to choose between — which asks the user to recognise a channel id,
the one thing nobody can do. Working the answer out from a video the artist is
actually on is not a better version of that feature; it is the feature the other
one was standing in for. `api_version` stays 2: the artist API was one release
old and Nocturne was its only consumer.

The one place a default was chosen to protect older GUIs was `searchMode`, which
started at `"tracks"` — the behaviour that existed before artists did. Artist rows
reached a list only when a GUI asked for them. Version 15 replaced it with
`kind`, whose default keeps names out of the list for the same reason.

#### The import options, added in version 2

The local import asked its two questions through `chooseMetadata`,
`file_type_required` and `beginSearch`, one dialog after another. It asks them
together now, over a summary of what the scan held — see
[the import options](#the-import-options).

Added: `importVM.importPreview`, `beginImport`, the read-only `filenameFallback`
and `excludedFormats` properties, and `import_options_changed`.

**Nothing was removed, so the version did not move.** The three older members go
on working and go on meaning what they meant; they are simply a narrower way to
say the same thing, and a GUI that only knows them behaves exactly as it did.

What is *not* covered by this promise:

- Qt role numbers. Use `uidAt`/`trackIdAt` and role names.
- Anything reached through `_`-prefixed names.
- The exact wording of display strings from `sidebarVM`.
- Whether a field is loaded yet. Read it, and bind to the update.
- Internal Python modules. QML has no access to them, by design.

---

## Publishing a GUI

Distribute the `.kpi`. It is one file — users drop it into
`~/Music/venomvault/.data/gui/` and select it in **Settings → Appearance**. No
zip, no folder to unpack, nothing to get half-copied.

Include in your `README`: the `api_version` you target, the Kroma Player version
you tested against, the Qt minor version you built for, and a screenshot. Ship
the source too, if you want people to be able to fork it — the bundle is a build
product, not a readable package.

Please pick a `name` that is not `nocturne`; that one is taken by the official
GUI, and a `nocturne.kpi` of your own would simply be overwritten on the next
app upgrade.

---

## Caveats

**Installing a GUI runs its code.** QML executes JavaScript, reads and writes
files, and makes network requests. A Kroma Player GUI is a plugin, not a theme.
Install ones you have reason to trust, the same way you would a browser
extension.

**Switching requires a restart.** The QML tree cannot be swapped under a live
engine — the objects handling the click are the ones being torn down.
`guiVM.select()` records the choice; the next launch acts on it.

**Backend work happens on other threads.** Downloads, imports, searches, and
artwork backfill run on worker threads and report progress via signals. Bind to
the signals; never poll in a `Timer`.

**Do not block the UI thread.** Every slot listed here returns promptly, but a
long JavaScript loop in a delegate will freeze the window. Use
`setVisibleRange` — on every scroll — and let the backend page data in. It is
also what stops a fast scrollbar drag reading every page it crosses.

**Test your error paths.** A QML error that prevents your window from being
created sends the user back to the bundled GUI with a warning on the Settings
page —
recoverable, but they will not see your interface.

---

## See also

- [`gui/nocturne/`](../gui/nocturne) — the official GUI's source, a complete worked example
- [`app/viewmodels/`](../app/viewmodels) — the Python side of every object here
- [`app/gui/`](../app/gui) — compiling, mounting, installing and resolving a bundle
- [`scripts/build-gui`](../scripts/build-gui) — the compiler's command line
- [`app/library/fields.py`](../app/library/fields.py) — the field catalog every role derives from
- [`app/library/roles.py`](../app/library/roles.py) — the field-to-Qt-role adapter
