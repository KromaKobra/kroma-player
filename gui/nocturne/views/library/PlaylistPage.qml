import QtQuick
import Nocturne
import "../../components/controls"
import "../../components/library"
import "../../components/tracks"

// One playlist, in the order somebody chose. The same banner the artist and
// album pages wear, over a list whose numbers are grab handles.
//
// The Playlists tab shows the one it has open in here, and a browse panel shows
// another. Which it is comes in as `tracks`.
Item {
    id: root

    property bool active: false
    property var columnLayouts: null
    property var tracks: playlistTracksVM
    property int playlistId: tracks.playlistId
    property bool docked: false
    property bool canGoBack: true
    readonly property alias table: table
    // In a panel there is no grid to share a menu with, so the page has its own.
    readonly property var actions: ownActions.item

    signal done()
    signal closeRequested()
    signal openInMainRequested()
    signal menuRequested(int playlistId, string name, int count)
    signal exportRequested(int playlistId, string name, int count)
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)

    DetailHero {
        id: hero
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right

        kicker: "PLAYLIST"
        title: root.tracks.playlistName
        coverHash: root.tracks.coverHash
        trackCount: table.count
        totalDuration: root.tracks.totalDuration
        canPlay: table.count > 0
        canShuffle: table.count > 1
        showExport: true
        canExport: table.count > 0
        compact: root.docked
        showBack: root.canGoBack
        backTooltip: root.docked ? "Back" : "Back to Playlists"

        onBackRequested: root.done()
        onCloseRequested: root.closeRequested()
        onPlayRequested: playerVM.replaceQueueAndPlayEntries(table.entriesFor(root.tracks.trackIds()))
        onShuffleRequested: playerVM.replaceQueueAndPlayEntries(
                                table.entriesFor(hero.shuffled(root.tracks.trackIds())))
        onExportRequested: root.exportRequested(root.playlistId, title, table.count)
        onMenuRequested: root.menuRequested(root.playlistId, title, table.count)
    }

    TrackTable {
        id: table
        anchors.top: hero.bottom
        anchors.topMargin: Theme.gapSm
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        sideMargin: root.docked ? Theme.gap : Theme.gapXl

        mode: "playlist"
        sourceType: "playlist"
        sourceId: root.playlistId
        listVM: root.tracks
        active: root.active
        docked: root.docked
        keepPlace: root.docked
        columnLayout: root.columnLayouts ? root.columnLayouts.playlist : null
        showIndex: true
        // A playlist is an order somebody chose, so its numbers double as
        // grab handles the same way the queue's do — drag to rearrange,
        // drag right to take a track out.
        reorderable: true
        emptyText: "This playlist is empty — add tracks from Browse or the Queue"
        onGenerateBackingRequested: function (ids) { root.generateBackingRequested(ids) }
        onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        onCopied: toast.show("Copied to clipboard", false)
    }

    Loader {
        id: ownActions
        anchors.fill: parent
        active: root.docked
        sourceComponent: PlaylistActions {
            docked: true
            onOpenInMainRequested: root.openInMainRequested()
            onNotify: function (message, isError) { toast.show(message, isError) }
        }
    }

    Toast { id: toast }
}
