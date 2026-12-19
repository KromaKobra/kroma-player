pragma ComponentBehavior: Bound

import QtQuick
import Kroma.Library 1.0
import Nocturne
import Quilt as Q

import "../controls"
import "../shell"
import "../tracks"
import "../../views/library"
import "Workspace.js" as Workspace

// One more artist, album or playlist, with its own model.
//
// The panel owns everything that makes it independent: the record and the list
// it reads, the pages it has been through, the selection, the scroll position
// and how the columns fit. What it shares is what there can only be one of: the
// library, the queue, playback, and the editors, so anything that edits a record
// uses the shared commands. `panelId` names the panel and not what it shows, which
// changes.
//
// The page is built when the panel is first seen and again for each step, so a
// list still loading for a page that was left has nothing to arrive at.
Q.DockPanel {
    id: panel

    required property var shell            // the DockShell that made it
    readonly property Item pages: shell.commands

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
    readonly property NavigationHistory history: NavigationHistory { limit: 20 }
    readonly property bool canGoBack: history.canGoBack

    title: name || _lastName || (kind === "artist" ? "Artist" : kind === "album" ? "Album" : "Playlist")
    onNameChanged: if (name) _lastName = name

    area: Q.Dock.Right
    openOnStart: false
    readonly property alias chrome: chrome
    PanelChrome { id: chrome; shell: panel.shell; pane: panel }
    closable: shell.mainViewId !== panelId
    floatable: false
    background: "transparent"
    minimumWidth: 320
    minimumHeight: 240

    function place() {
        return page ? page.table.place() : _place || { scroll: 0, selected: [] }
    }
    // What it shows as a page in a history, its own or that of a view it takes
    // the place of. LiveRoutes keeps those.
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
    // Somewhere new, from a link on the page, and back.
    function browse(kind_, entity_) {
        invoke(commands => kind_ === "artist" ? commands.openArtist(entity_)
            : kind_ === "album" ? commands.openAlbum(entity_) : commands.openPlaylist(entity_))
    }
    function step(by) { pages.routes.stepIn(panelId, by) }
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

    // What a session keeps of it: what is open and where the list was. Its history
    // is for this run only.
    function describe() {
        const at = place()
        return { id: panelId, kind: kind, entity: exists ? entity : 0,
                 scroll: at.scroll || 0, selected: at.selected || [] }
    }
    function restore(saved) {
        _show({ kind: saved.kind, entity: saved.entity,
                place: { scroll: saved.scroll, selected: saved.selected } })
    }

    // -------------------------------------------------------------------- keys

    readonly property bool hasKeys: scope.activeFocus
    function takeKeys() { if (!scope.activeFocus) scope.forceActiveFocus(Qt.OtherFocusReason) }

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

    // The shared column preferences, fitted to this panel's width.
    component Columns: TrackColumnLayout { profile: "library" }

    function invoke(act) {
        pages.from(panelId, () => act(pages))
    }
    function editTrack(id) { invoke(commands => commands.editTrack(id)) }
    function generateBacking(ids) { invoke(commands => commands.generateBackingFor(ids)) }
    function full(view) { invoke(commands => commands.navigate({ view: view, entityId: entity, full: true })) }

    Component {
        id: artistPage
        ArtistView {
            source: panel.record
            docked: true
            active: panel.visible
            columnLayouts: QtObject {
                readonly property TrackColumnLayout library: Columns { source: panel.pages.columnLayouts.library }
            }
            onOpenFullRequested: panel.full(9)
            onEditArtistRequested: id => panel.invoke(commands => commands.editArtist(id))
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
            columnLayouts: QtObject {
                readonly property TrackColumnLayout album: Columns { source: panel.pages.columnLayouts.album }
            }
            onOpenFullRequested: panel.full(11)
            onOpenArtistRequested: id => panel.browse("artist", id)
            onEditAlbumRequested: id => panel.invoke(commands => commands.editAlbum(id))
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
            columnLayouts: QtObject {
                readonly property TrackColumnLayout playlist: Columns {
                    profile: "playlist"; source: panel.pages.columnLayouts.playlist
                }
            }
            onMenuRequested: (id, name, count) => list.actions.popupForPage(id, name, count)
            onExportRequested: (id, name, count) => list.actions.exportPlaylist(id, name, count)
            onEditTrackRequested: id => panel.editTrack(id)
            onGenerateBackingRequested: ids => panel.generateBacking(ids)
            onOpenFullRequested: panel.full(3)
        }
    }

    FocusScope {
        id: scope
        objectName: "browsePage"
        anchors.topMargin: chrome.headingHeight
        anchors.fill: parent
        focus: true

        // Deselecting stays with the list in use, where elsewhere it clears them all.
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
                visible: panel.canGoBack && panel.closable
                text: "Back"
                iconName: "chevronLeft"
                onClicked: panel.step(-1)
            }
            AppButton {
                anchors.horizontalCenter: parent.horizontalCenter
                text: panel.closable ? "Close panel" : "Back to browsing"
                iconName: panel.closable ? "x" : "chevronLeft"
                onClicked: {
                    if (panel.closable) panel.shell.dismiss(panel.panelId)
                    else panel.pages.routes.giveWay(panel.panelId)
                }
            }
        }
    }
}
