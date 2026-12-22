pragma Singleton

import QtQuick
import Kroma.Settings 1.0

// How the listener likes each collection shown: sort orders, tile sizes, grid
// or list, compact rows, and whether the album page repeats its sleeve.
//
// Kept in settings.json, so it survives a lost session and travels in a
// backup. The keys and defaults are the ones the GUI has always stored, so an
// existing install opens unchanged.
//
// Real properties rather than reads of `SettingsStore.value()` where they are
// used: `value()` is a method, not a notifying property, so a binding to it
// would never repaint. Each is seeded once and written back on change.
QtObject {
    id: root

    // Guards the writeback below. Every `onXChanged` fires while this object is
    // being constructed, so without it a first launch would write the whole set
    // of defaults straight back and materialise a file for settings nobody has
    // touched. `SettingsStore`'s compare-before-store absorbs the case where the
    // value was already on disk, but not the fresh-install one.
    property bool _ready: false
    Component.onCompleted: _ready = true

    // Library track list ordering. `librarySort` is a catalog field key —
    // see libraryVM.fields for which ones are sortable — or "" for no
    // chosen sort, which the column headers show as no arrow at all and
    // LibraryView resolves to newest first: what you just imported is what
    // you are most likely looking for.
    property string librarySort: SettingsStore.value("librarySort", "")
    onLibrarySortChanged: if (root._ready) SettingsStore.setValue("librarySort", librarySort)

    property bool librarySortAsc: SettingsStore.value("librarySortAsc", false)
    onLibrarySortAscChanged: if (root._ready) SettingsStore.setValue("librarySortAsc", librarySortAsc)

    // The artist wall's ordering, kept apart from the track list's because
    // the two faces sort by different things and neither answer is the
    // other's. "trackCount" | "name" | "dateAdded" — see artistsVM.sortField.
    // Biggest catalogue first by default: the artists a library is actually
    // about, rather than whoever happens to come first alphabetically.
    property string artistSort: SettingsStore.value("artistSort", "trackCount")
    onArtistSortChanged: if (root._ready) SettingsStore.setValue("artistSort", artistSort)

    property bool artistSortAsc: SettingsStore.value("artistSortAsc", false)
    onArtistSortAscChanged: if (root._ready) SettingsStore.setValue("artistSortAsc", artistSortAsc)

    // The album wall's ordering, kept apart from both of the above for the
    // same reason they are kept apart from each other. Same three keys —
    // see albumsVM.sortField — and the same default, because the record you
    // have most of is the one you are most likely looking for.
    property string albumSort: SettingsStore.value("albumSort", "trackCount")
    onAlbumSortChanged: if (root._ready) SettingsStore.setValue("albumSort", albumSort)

    property bool albumSortAsc: SettingsStore.value("albumSortAsc", false)
    onAlbumSortAscChanged: if (root._ready) SettingsStore.setValue("albumSortAsc", albumSortAsc)

    property string playlistSort: SettingsStore.value("playlistSort", "recentlyModified")
    onPlaylistSortChanged: if (root._ready) SettingsStore.setValue("playlistSort", playlistSort)

    property bool playlistSortAsc: SettingsStore.value("playlistSortAsc", false)
    onPlaylistSortAscChanged: if (root._ready) SettingsStore.setValue("playlistSortAsc", playlistSortAsc)

    // How wide a tile on the artist wall wants to be. A target rather than
    // a measurement: the wall fills its row, so the size actually drawn is
    // this rounded to whatever column count fits. Stored as a width rather
    // than as the column count the slider actually steps through, because a
    // column count only means something next to the window it was chosen
    // in — a width survives a resize and travels to another machine.
    // Defaults to the 170 the wall was hard-coded to, so an existing
    // install opens unchanged. Kept apart from the album wall's for the
    // same reason `artistSort` and `albumSort` are: two walls of different
    // things, and neither one's answer is the other's.
    property int artistTileSize: SettingsStore.value("artistTileSize", 170)
    onArtistTileSizeChanged: if (root._ready) SettingsStore.setValue("artistTileSize", artistTileSize)

    // The album wall's, defaulting to the 200 it was hard-coded to — a
    // sleeve is worth seeing larger than a portrait, and that gap is
    // preserved rather than flattened onto one shared size.
    property int albumTileSize: SettingsStore.value("albumTileSize", 200)
    onAlbumTileSizeChanged: if (root._ready) SettingsStore.setValue("albumTileSize", albumTileSize)

    // Display preferences belong to each collection, independently of the
    // sidebar destination and sort order. Preserve existing opening layouts.
    property bool songGrid: SettingsStore.value("songGrid", false)
    onSongGridChanged: if (root._ready) SettingsStore.setValue("songGrid", songGrid)
    property bool artistGrid: SettingsStore.value("artistGrid", true)
    onArtistGridChanged: if (root._ready) SettingsStore.setValue("artistGrid", artistGrid)
    property bool albumGrid: SettingsStore.value("albumGrid", true)
    onAlbumGridChanged: if (root._ready) SettingsStore.setValue("albumGrid", albumGrid)
    property bool playlistGrid: SettingsStore.value("playlistGrid", true)
    onPlaylistGridChanged: if (root._ready) SettingsStore.setValue("playlistGrid", playlistGrid)

    property bool songCompact: SettingsStore.value("songCompact", false)
    onSongCompactChanged: if (root._ready) SettingsStore.setValue("songCompact", songCompact)
    property bool artistCompact: SettingsStore.value("artistCompact", false)
    onArtistCompactChanged: if (root._ready) SettingsStore.setValue("artistCompact", artistCompact)
    property bool albumCompact: SettingsStore.value("albumCompact", false)
    onAlbumCompactChanged: if (root._ready) SettingsStore.setValue("albumCompact", albumCompact)
    property bool playlistCompact: SettingsStore.value("playlistCompact", false)
    onPlaylistCompactChanged: if (root._ready) SettingsStore.setValue("playlistCompact", playlistCompact)

    property int songTileSize: SettingsStore.value("songTileSize", 200)
    onSongTileSizeChanged: if (root._ready) SettingsStore.setValue("songTileSize", songTileSize)
    property int playlistTileSize: SettingsStore.value("playlistTileSize", 200)
    onPlaylistTileSizeChanged: if (root._ready) SettingsStore.setValue("playlistTileSize", playlistTileSize)

    // Whether the album page repeats the sleeve down its rows. Off by
    // default: the hero is already showing the cover at 152px, and an album
    // is the one list where every row would carry the same one. The row that
    // would have held it holds a play button instead — see TrackTable's
    // `numberSlot`. Durable rather than session, because it is how you like
    // the page rather than where you happened to be.
    property bool albumArtwork: SettingsStore.value("albumArtwork", false)
    onAlbumArtworkChanged: if (root._ready) SettingsStore.setValue("albumArtwork", albumArtwork)

    // Home's widgets from the top, each with its size, the way `homeVM.widgets`
    // hands them over. Null until the listener arranges them: nothing is stored
    // then, so that Home goes on being whatever this version comes with.
    property var homeWidgets: SettingsStore.value("homeWidgets", null)
    onHomeWidgetsChanged: {
        if (!root._ready) return
        if (homeWidgets) SettingsStore.setValue("homeWidgets", homeWidgets)
        else SettingsStore.remove("homeWidgets")
    }
}
