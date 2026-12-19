import QtQuick
import QtQuick.Controls
import Nocturne
import "../../components/controls"
import "../../components/library"
import "../../components/shell"

// The Playlists tab: the collection, and a playlist opened inside it with its
// own hero. Which one is up is the window's call, as it is for every tab, so a
// playlist is a history entry like an artist or an album. This page only asks.
Item {
    id: root

    property bool active: false
    property var columnLayouts: null

    // Forwarded up to the window, which owns navigation.
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)
    signal openPlaylistRequested(int playlistId)
    // The back arrow: up from the playlist to the collection.
    signal done()

    // The open playlist, or -1 for the collection. Set through open() and
    // back(), which the window calls from its navigate().
    property int openId: -1
    // Which way the window's current navigation goes — see StackSlide.
    property int stackDirection: 0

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

    Connections {
        target: playlistsVM
        // Opened when it was made here. One made from Add to playlist,
        // somewhere else, must not change what this tab is showing behind it.
        function onPlaylist_created(playlistId) {
            if (root.active)
                root.openPlaylistRequested(playlistId)
        }
    }

    // ================================================================== grid

    Item {
        id: gridPage
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.openId < 0 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.prefs.reducedMotion ? 0 : Theme.normal } }
        transform: StackSlide { current: root.openId < 0; direction: root.stackDirection }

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
            delegate: PlaylistDelegate { onActivated: root.openPlaylistRequested(Number(playlistId)) }
            emptyIcon: "playlist"
            emptyTitle: "No playlists yet"
            emptyDescription: "Group tracks however you like — by mood, by set, by anything."
            emptyAction: AppButton {
                text: "Create your first playlist"; iconName: "plus"; variant: "filled"
                onClicked: actions.createBlank()
            }
        }
    }


    PlaylistActions {
        id: actions
        objectName: "playlistCommands"
        onOpenRequested: function (id) { root.openPlaylistRequested(id) }
        onAboutToDelete: function (id) { if (root.openId === id) root.done() }
        onNotify: function (message, isError) { toast.show(message, isError) }
    }

    // Deleted from somewhere else, a browse panel for one, while it is open here.
    Connections {
        target: playlistTracksVM
        function onPlaylist_changed() {
            if (root.openId < 0 || playlistTracksVM.playlistId >= 0) return
            if (root.active) root.done()
            else root.openId = -1
        }
    }

    // ================================================================ detail

    Item {
        id: detailPage
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.openId >= 0 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.prefs.reducedMotion ? 0 : Theme.normal } }
        transform: StackSlide { current: root.openId >= 0; direction: root.stackDirection }

        PlaylistPage {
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
