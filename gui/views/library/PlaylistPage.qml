import QtQuick
import Quilt.Style as S
import App
import "../../components/controls"
import "../../components/library"
import "../../components/tracks"

// One playlist, in the order somebody chose. The same banner the artist and
// album pages wear, over a list whose numbers are grab handles.
//
// The Playlists tab shows the one it has open in here, and an extra page shows
// another. Which it is comes in as `tracks`.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false
    property var columnLayouts: null
    property var tracks: playlistTracksVM
    property int playlistId: tracks.playlistId
    property bool docked: false
    readonly property alias table: table
    // In a panel there is no grid to share a menu with, so the page has its own.
    readonly property var actions: ownActions.item

    signal done()
    signal openFullRequested()
    signal menuRequested(int playlistId, string name, int count)
    signal exportRequested(int playlistId, string name, int count)
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)
    signal editPlaylistRequested(int playlistId)        // from the page's own menu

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
        showBack: true
        backTooltip: root.docked ? "Back" : "Back to Playlists"

        onBackRequested: root.done()
        onPlayRequested: table.playAll(false)
        onShuffleRequested: table.playAll(true)
        onExportRequested: root.exportRequested(root.playlistId, title, table.count)
        onMenuRequested: root.menuRequested(root.playlistId, title, table.count)
    }

    TrackTable {
        id: table
        anchors.top: hero.bottom
        anchors.topMargin: theme.metrics.spacingSmall
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        sideMargin: root.docked || hero.stacked ? theme.metrics.spacing : theme.metrics.spacingHuge

        mode: "playlist"
        playsAsCollection: true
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
        takesTracks: true
        // The list shows the ones that were added, but not why there are not more of them.
        onTracksSkipped: (added, asked) =>
            toast.show(Fmt.tracksAdded(added, asked, root.tracks.playlistName), false)
        emptyText: "This playlist is empty — drag tracks here, or right-click one to add it"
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
            onOpenFullRequested: root.openFullRequested()
            onEditRequested: id => root.editPlaylistRequested(id)
            onNotify: function (message, isError) { toast.show(message, isError) }
        }
    }

    Toast { id: toast }
}
