pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import Kroma.Library 1.0

import "../tracks"
import "../../views/library"
import "Workspace.js" as Workspace

// One more artist, album or playlist, with its own model.
//
// The page owns everything that makes it independent: the record and the list it
// reads, the selection, the scroll position and how the columns fit. What it shares is
// what there can only be one of: the library, the queue, playback, and the editors, so
// anything that edits a record uses the shared commands. `key` names the page and not
// the record in it, which changes. DockShell keeps one for as long as a panel shows it.
//
// What is inside is built when the page is first seen and again for each step, so a
// list still loading for a record that was left has nothing to arrive at.
FocusScope {
    id: root
    objectName: "browsePage"
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    required property var shell            // the DockShell that made it
    required property string key
    readonly property Item pages: shell.commands

    parent: shell.hostOf(key)
    anchors.fill: parent

    // ------------------------------------------------------------- what it shows

    property string kind: ""
    property int entity: 0
    // Where the list was when the page was last up, for one not built yet.
    property var _place: null
    property string _lastName: ""

    readonly property var record: recordLoader.item
    readonly property string name: !record ? ""
        : kind === "playlist" ? record.playlistName : record.name
    readonly property bool exists: !!record && (kind === "artist" ? record.hasArtist
        : kind === "album" ? record.hasAlbum : record.hasPlaylist)
    readonly property var page: pageLoader.item
    readonly property string title: name || _lastName || (kind === "artist" ? "Artist" : kind === "album" ? "Album" : "Playlist")
    onNameChanged: if (name) _lastName = name

    function place() {
        return page ? page.table.place() : _place || { scroll: 0, selected: [] }
    }
    // What it shows as an entry in the history of the panel it is in.
    function route() {
        const view = Workspace.views[kind]
        const what = kind.charAt(0).toUpperCase() + kind.slice(1)
        return { view: view, entityId: entity, key: view + ":" + entity + ":", label: what + " · " + title, place: place() }
    }
    function show(to) {
        const what = Workspace.kindOf(to.view)
        if (what !== kind || to.entityId !== entity || !exists)
            _show({ kind: what, entity: to.entityId, place: to.place })
    }
    // Somewhere new, from a link on the page.
    function browse(kind_, entity_) {
        invoke(commands => kind_ === "artist" ? commands.openArtist(entity_)
            : kind_ === "album" ? commands.openAlbum(entity_) : commands.openPlaylist(entity_))
    }
    function _show(to) {
        _seen = false
        _build()
        _place = to.place || null
        _lastName = ""
        entity = 0              // so the next record never reads this one's id
        kind = to.kind
        entity = to.entity
        _seen = visible
        _build()
        shell.schedule()
    }

    // Set when it has been on screen since the record last changed.
    property bool _seen: false
    onExistsChanged: _build()
    function _build() {
        const due = _seen && exists
        if (due === (pageLoader.sourceComponent !== null)) return
        // The loader ends a page's bindings at once and the page itself a little
        // later. A list still making rows in between complains about each.
        if (!due && page) page.table.listVM = null
        pageLoader.sourceComponent = !due ? null : kind === "artist" ? artistPage
            : kind === "album" ? albumPage : playlistPage
    }

    // ---------------------------------------------------------------- coming back

    // What a session keeps of it: the record and where the list was.
    function describe() {
        const at = place()
        return { id: key, kind: kind, entity: exists ? entity : 0,
                 scroll: at.scroll || 0, selected: at.selected || [] }
    }
    function restore(saved) {
        _show({ kind: saved.kind, entity: saved.entity,
                place: { scroll: saved.scroll, selected: saved.selected } })
    }

    // -------------------------------------------------------------------- keys

    function takeKeys() { if (!activeFocus) forceActiveFocus(Qt.OtherFocusReason) }
    // Deselecting stays with the list in use, where elsewhere it clears them all.
    // Tapping along with the lyrics borrows this key for as long as it runs.
    Keys.onEscapePressed: event => {
        event.accepted = !pages.tapping
        if (event.accepted && page) page.table.clearSelection()
    }

    onVisibleChanged: if (visible) {
        _seen = true
        _build()
    }

    // -------------------------------------------------------------------- pages

    Component { id: artistRecord; LibraryArtist { artistId: root.entity } }
    Component { id: albumRecord; LibraryAlbum { albumId: root.entity } }
    Component { id: playlistRecord; PlaylistTracks { playlistId: root.entity } }
    Loader {
        id: recordLoader
        sourceComponent: root.kind === "artist" ? artistRecord : root.kind === "album" ? albumRecord
            : root.kind === "playlist" ? playlistRecord : null
    }

    // The shared column preferences, fitted to this page's width.
    component Columns: TrackColumnLayout { profile: "library" }

    function invoke(act) {
        pages.from(key, () => act(pages))
    }
    function editTrack(id) { invoke(commands => commands.editTrack(id)) }
    function generateBacking(ids) { invoke(commands => commands.generateBackingFor(ids)) }
    function full(view) { invoke(commands => commands.navigate({ view: view, entityId: entity, full: true })) }

    Component {
        id: artistPage
        ArtistView {
            source: root.record
            docked: true
            active: root.visible
            columnLayouts: QtObject {
                readonly property TrackColumnLayout library: Columns { source: root.pages.columnLayouts.library }
            }
            onOpenFullRequested: root.full(9)
            onEditArtistRequested: id => root.invoke(commands => commands.editArtist(id))
            onEditTrackRequested: id => root.editTrack(id)
            onGenerateBackingRequested: ids => root.generateBacking(ids)
        }
    }
    Component {
        id: albumPage
        AlbumView {
            source: root.record
            tracks: AlbumTracks { albumId: root.entity }
            docked: true
            active: root.visible
            columnLayouts: QtObject {
                readonly property TrackColumnLayout album: Columns { source: root.pages.columnLayouts.album }
            }
            onOpenFullRequested: root.full(11)
            onOpenArtistRequested: id => root.browse("artist", id)
            onEditAlbumRequested: id => root.invoke(commands => commands.editAlbum(id))
            onEditTrackRequested: id => root.editTrack(id)
            onGenerateBackingRequested: ids => root.generateBacking(ids)
        }
    }
    Component {
        id: playlistPage
        PlaylistPage {
            id: list
            tracks: root.record
            playlistId: root.entity
            docked: true
            active: root.visible
            columnLayouts: QtObject {
                readonly property TrackColumnLayout playlist: Columns {
                    profile: "playlist"; source: root.pages.columnLayouts.playlist
                }
            }
            onMenuRequested: (id, name, count) => list.actions.popupForPage(id, name, count)
            onExportRequested: (id, name, count) => list.actions.exportPlaylist(id, name, count)
            onEditPlaylistRequested: id => root.invoke(commands => commands.editPlaylist(id))
            onEditTrackRequested: id => root.editTrack(id)
            onGenerateBackingRequested: ids => root.generateBacking(ids)
            onOpenFullRequested: root.full(3)
        }
    }

    Loader {
        id: pageLoader
        anchors.fill: parent
        sourceComponent: null
        onLoaded: {
            item.table.returnTo(root._place)
            root._place = null
        }
    }
    Connections {
        target: root.page ? root.page.table : null
        function onPlaceMoved() { root.shell.schedule() }
    }
}
