import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../components/controls"
import "../../components/library"
import "../../components/tracks"

// The Playlists tab: the collection, and a playlist opened inside it with its
// own hero. Which one is up is the window's call, as it is for every tab, so a
// playlist is a history entry like an artist or an album. This page only asks.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false
    property var columnLayouts: null

    // Forwarded up to the window, which owns navigation.
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)
    signal openPlaylistRequested(int playlistId)
    signal editPlaylistRequested(int playlistId)
    // The back arrow: up from the playlist to the collection.
    signal done()

    // The open playlist, or -1 for the collection. Set through open() and
    // back(), which the window calls from its navigate().
    property int openId: -1
    readonly property alias table: page.table

    function open(playlistId) {
        // The window has usually just loaded it, to check it still exists.
        if (playlistTracksVM.playlistId !== playlistId)
            playlistTracksVM.load(playlistId)
        openId = playlistId
    }
    function back() {
        openId = -1
        // Leaving the detail page is leaving its track list, so its selection
        // stops counting — the grid has nothing selected, which puts the
        // playing track back in the details panel. Same rule as switching
        // views; see main.qml's go().
        if (root.active)
            sidebarVM.setSelection([])
    }

    // ================================================================== grid

    Item {
        id: gridPage
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.openId < 0 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

        LibraryHeader {
            id: gridHeader
            objectName: "playlistHeader"
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            height: implicitHeight
            title: "Playlists"
            summary: Fmt.count(grid.count, "playlist")
            actionPrefix: "playlist"
            collectionName: "Playlist"
            optionsObjectName: "playlistViewOptionsButton"
            primaryActionText: "New playlist"
            showSort: true
            onPrimaryActionRequested: actions.createBlank()
            onSortRequested: grid.openSort(sortAnchor)
            onOptionsRequested: grid.openOptions(optionsAnchor)
        }
        LibraryEntityView {
            id: grid
            anchors.top: gridHeader.bottom
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            viewKey: "playlist"
            model: playlistsVM
            active: root.active && root.openId < 0
            columnLayout: root.columnLayouts ? root.columnLayouts.playlistCollection : null
            allowCreate: true
            onCreateRequested: actions.createBlank()
            contextMenu: actions.menu
            onContextRequested: function(entity) {
                actions.arm(entity.id, entity.name, entity.trackCount)
            }
            delegate: PlaylistDelegate {
                onActivated: root.openPlaylistRequested(Number(playlistId))
                onTracksDropped: carried =>
                    toast.show(TrackDrag.addTo(Number(playlistId), displayTitle, carried), false)
            }
            emptyIcon: "playlist"
            emptyTitle: "No playlists yet"
            emptyDescription: "Group tracks however you like — by mood, by set, by anything."
            emptyAction: C.Button {
                text: "Create your first playlist"; iconName: "plus"; primary: true
                onClicked: actions.createBlank()
            }
        }
        DropScroll { anchors.fill: grid; view: grid.activeView }
    }

    PlaylistActions {
        id: actions
        objectName: "playlistCommands"
        onOpenRequested: function (id) { root.openPlaylistRequested(id) }
        onEditRequested: function (id) { root.editPlaylistRequested(id) }
        onNotify: function (message, isError) { toast.show(message, isError) }
    }

    // Deleted while it is open here and no panel shows it. If one does, LiveRoutes
    // puts another page there.
    Connections {
        target: playlistTracksVM
        function onPlaylist_changed() {
            if (!root.active && playlistTracksVM.playlistId < 0) root.openId = -1
        }
    }

    // ================================================================ detail

    Item {
        id: detailPage
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.openId >= 0 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

        PlaylistPage {
            id: page
            anchors.fill: parent
            playlistId: root.openId
            active: root.active && root.openId >= 0
            columnLayouts: root.columnLayouts
            onDone: root.done()
            onMenuRequested: function (id, name, count) { actions.popupForPage(id, name, count) }
            onExportRequested: function (id, name, count) { actions.exportPlaylist(id, name, count) }
            onGenerateBackingRequested: function (ids) { root.generateBackingRequested(ids) }
            onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        }
    }

    Toast { id: toast }
}
