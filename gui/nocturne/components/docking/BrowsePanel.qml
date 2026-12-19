pragma ComponentBehavior: Bound

import QtQuick
import Kroma.Library 1.0
import Nocturne
import Quilt as Q

import "../controls"
import "../shell"
import "../tracks"
import "../../views/library"

// One more artist, album or playlist, beside whatever Main is showing.
//
// The panel owns everything that makes it independent: the record and the list
// it reads, the pages it has been through, the selection, the scroll position
// and how the columns fit. What it shares is what there can only be one of: the
// library, the queue, playback, and the editors, so anything that edits a record
// happens in Main. `panelId` names the panel and not what it shows, which
// changes.
//
// The page is built when the panel is first seen and again for each step, so a
// list still loading for a page that was left has nothing to arrive at.
Q.DockPanel {
    id: panel

    required property var shell            // the DockShell that made it
    readonly property Item pages: shell.keyTarget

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
    readonly property bool canGoBack: steps.canGoBack
    readonly property bool canGoForward: steps.canGoForward

    title: name || _lastName || (kind === "artist" ? "Artist" : kind === "album" ? "Album" : "Playlist")
    onNameChanged: if (name) _lastName = name

    area: Q.Dock.Right
    openOnStart: false
    movable: shell.editing
    floatable: false
    background: "transparent"
    minimumWidth: 320
    minimumHeight: 240

    NavigationHistory { id: steps; limit: 20 }

    function place() {
        return page ? page.table.place() : _place || { scroll: 0, selected: [] }
    }
    function _step() {
        return { key: kind + ":" + entity, kind: kind, entity: entity, place: place() }
    }
    // Somewhere new, from a link on the page.
    function browse(kind_, entity_) {
        steps.update(_step())
        _show({ kind: kind_, entity: entity_, place: null })
        steps.push(_step())
    }
    function step(by) {
        const to = steps.entries[steps.cursor + by]
        if (!to) return
        steps.update(_step())
        steps.cursor += by
        _show(to)
    }
    function _show(to) {
        _seen = false
        _build()
        _place = to.place
        _lastName = ""
        entity = 0              // so the next record never reads this one's id
        kind = to.kind
        entity = to.entity
        _seen = visible
        _build()
        shell.schedule()
    }

    // Set when the panel has been on screen since the page last changed.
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

    // What a session keeps of it: what is open and where the list was. The steps
    // taken to get there are for this run only.
    function describe() {
        const at = place()
        return { id: panelId, kind: kind, entity: exists ? entity : 0,
                 scroll: at.scroll || 0, selected: at.selected || [] }
    }
    function restore(saved) {
        _show({ kind: saved.kind, entity: saved.entity,
                place: { scroll: saved.scroll, selected: saved.selected } })
        steps.push(_step())
    }

    // -------------------------------------------------------------------- keys

    readonly property bool hasKeys: scope.activeFocus
    function takeKeys() { if (!scope.activeFocus) scope.forceActiveFocus(Qt.OtherFocusReason) }

    // What the page leaves alone is playback's, as in every other panel.
    Keys.forwardTo: pages ? [pages] : []

    onVisibleChanged: {
        if (visible) {
            _seen = true
            _build()
        } else Qt.callLater(shell.releaseKeys)
    }

    // -------------------------------------------------------------------- pages

    Component { id: artistRecord; LibraryArtist { artistId: panel.entity } }
    Component { id: albumRecord; LibraryAlbum { albumId: panel.entity } }
    Component { id: playlistRecord; PlaylistTracks { playlistId: panel.entity } }
    Loader {
        id: recordLoader
        sourceComponent: panel.kind === "artist" ? artistRecord : panel.kind === "album" ? albumRecord
            : panel.kind === "playlist" ? playlistRecord : null
    }

    // The columns Main has chosen, fitted to this panel's width.
    component Columns: TrackColumnLayout { profile: "library" }

    function inMain(act) {
        act(pages)
        pages.forceActiveFocus()
    }
    function editTrack(id) { inMain(main => main.editTrack(id)) }
    function generateBacking(ids) { inMain(main => main.generateBackingFor(ids)) }
    function close() { shell.closePanel(panelId) }

    Component {
        id: artistPage
        ArtistView {
            source: panel.record
            docked: true
            active: panel.visible
            canGoBack: panel.canGoBack
            columnLayouts: QtObject {
                readonly property TrackColumnLayout library: Columns { source: panel.pages.columnLayouts.library }
            }
            onDone: panel.step(-1)
            onCloseRequested: panel.close()
            onOpenInMainRequested: panel.inMain(main => main.openArtist(panel.entity))
            onEditArtistRequested: id => panel.inMain(main => main.editArtist(id))
            onEditTrackRequested: id => panel.editTrack(id)
            onGenerateBackingRequested: ids => panel.generateBacking(ids)
        }
    }
    Component {
        id: albumPage
        AlbumView {
            source: panel.record
            tracks: AlbumTracks { albumId: panel.entity }
            docked: true
            active: panel.visible
            canGoBack: panel.canGoBack
            columnLayouts: QtObject {
                readonly property TrackColumnLayout album: Columns { source: panel.pages.columnLayouts.album }
            }
            onDone: panel.step(-1)
            onCloseRequested: panel.close()
            onOpenInMainRequested: panel.inMain(main => main.openAlbum(panel.entity))
            onOpenArtistRequested: id => panel.browse("artist", id)
            onEditAlbumRequested: id => panel.inMain(main => main.editAlbum(id))
            onEditTrackRequested: id => panel.editTrack(id)
            onGenerateBackingRequested: ids => panel.generateBacking(ids)
        }
    }
    Component {
        id: playlistPage
        PlaylistPage {
            id: list
            tracks: panel.record
            playlistId: panel.entity
            docked: true
            active: panel.visible
            canGoBack: panel.canGoBack
            columnLayouts: QtObject {
                readonly property TrackColumnLayout playlist: Columns {
                    profile: "playlist"; source: panel.pages.columnLayouts.playlist
                }
            }
            onDone: panel.step(-1)
            onCloseRequested: panel.close()
            onMenuRequested: (id, name, count) => list.actions.popupForPage(id, name, count)
            onExportRequested: (id, name, count) => list.actions.exportPlaylist(id, name, count)
            onEditTrackRequested: id => panel.editTrack(id)
            onGenerateBackingRequested: ids => panel.generateBacking(ids)
            onOpenInMainRequested: panel.inMain(main => main.openPlaylist(panel.entity))
        }
    }

    FocusScope {
        id: scope
        objectName: "browsePage"
        anchors.fill: parent
        focus: true

        // Deselecting stays with the list in use, where Main's deselects them all.
        // A retime session borrows this key for as long as it runs.
        Keys.onEscapePressed: event => {
            event.accepted = !panel.pages.retiming
            if (event.accepted && panel.page) panel.page.table.clearSelection()
        }

        Loader {
            id: pageLoader
            anchors.fill: parent
            sourceComponent: null
            onLoaded: {
                item.table.returnTo(panel._place)
                panel._place = null
            }
        }
        Connections {
            target: panel.page ? panel.page.table : null
            function onPlaceMoved() { panel.shell.schedule() }
        }

        Column {
            objectName: "browseMissing"
            anchors.centerIn: parent
            width: parent.width - 2 * Theme.gap
            spacing: Theme.gap
            visible: !!panel.record && !panel.exists
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: "This " + panel.kind + " is no longer in your library"
                color: Theme.faint
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzBody
            }
            AppButton {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: panel.canGoBack
                text: "Back"
                iconName: "chevronLeft"
                onClicked: panel.step(-1)
            }
            AppButton {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Close panel"
                iconName: "x"
                onClicked: panel.close()
            }
        }
    }
}
