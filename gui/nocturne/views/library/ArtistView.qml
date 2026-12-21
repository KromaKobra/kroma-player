import QtQuick
import Quilt.Style as S
import Kroma.Library 1.0
import "../../components/controls"
import "../../components/library"
import "../../components/tracks"

// One artist, and everything of theirs in the library.
//
// Not a destination in the rail: you arrive here from something that already
// mentioned this artist — a search result, the artist name on a track row, the
// details panel. So the page opens with the artist already loaded and never has
// an empty state worth designing beyond "nothing is open".
//
// The track list is an ordinary TrackQuery filtered on `artistId`, which means
// it inherits paging, sorting, selection and the context menu from the same
// machinery every other list uses. There is no artist-specific list model.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false
    property var columnLayouts: null

    // Whose page this is: `artistVM`, the one the Artists tab has open, or a
    // LibraryArtist of somebody's own. See BrowsePanel.
    property var source: artistVM
    property bool docked: false
    readonly property alias table: table

    // Forwarded up to the window, which owns navigation.
    signal done()
    signal openFullRequested()
    signal editArtistRequested(int artistId)
    signal editTrackRequested(int trackId)
    signal generateBackingRequested(var trackIds)

    readonly property int artistId: source.artistId

    // ---------------------------------------------------------------- tracks

    // Declared here rather than borrowed: Search owns its results and the
    // Library page owns its own list, and a third view sharing either would
    // fight it for the sort. `value` is bound, so opening a different artist
    // re-runs the query without this page knowing it happened.
    TrackQuery {
        id: artistTracks
        filters: root.artistId > 0
                 ? [{ field: "artistId", op: "eq", value: root.artistId }]
                 : [{ field: "artistId", op: "eq", value: -1 }]
        sortField: "date"
        sortAscending: false
    }

    // What the editor reports, shown on the tab its edits are made in.
    Connections {
        target: root.docked ? null : artistVM
        function onError_occurred(message) { toast.show(message, true) }
        function onRefreshed(id) { toast.show("Updated from " + artistVM.refreshLabel, false) }
    }

    // ------------------------------------------------------------------ hero

    // Pinned, and the same band the playlist and album pages wear. The portrait
    // is a circle, which is the whole visual difference between a person and a
    // record — one number on a component both pages share.
    DetailHero {
        id: hero
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right

        kicker: "ARTIST"
        title: root.source.hasArtist ? root.source.name : "Artist"
        coverHash: root.source.imageHash
        artRadius: 76
        // A face is not artwork: the disc glyph the placeholder falls back to
        // belongs on a sleeve, so an unpictured artist keeps only the initial.
        artGlyph: false
        trackCount: artistTracks.count
        totalDuration: artistTracks.totalDuration
        identifiedLabel: root.source.identifiedLabel
        identifiedIcon: root.source.identifiedIcon
        canPlay: artistTracks.count > 0
        canShuffle: artistTracks.count > 1
        // No export: a playlist and an album are each a set of files somebody
        // would want a copy of, and "everything by this artist" is a search.
        showExport: false
        // A name like "person1/person2" is a mistake the user may not know they
        // have, and this page is where they are most likely to notice it. The
        // fix is in the editor, which is one row down in the menu — so the pip
        // is what points at the menu, and the menu holds the way through.
        menuAlert: root.source.needsAttention
        menuAlertTooltip: "This name looks like more than one artist"

        compact: root.docked
        showBack: true
        backTooltip: root.docked ? "Back" : "Back to Artists"
        onBackRequested: root.done()
        onPlayRequested: playerVM.replaceQueueAndPlayEntries(table.entriesFor(artistTracks.trackIds()))
        onShuffleRequested: playerVM.replaceQueueAndPlayEntries(
                                table.entriesFor(hero.shuffled(artistTracks.trackIds())))
        onMenuRequested: artistMenu.popup()
    }

    // Editing is the only thing an artist page can do to an artist. Renaming
    // happens inside the editor, where the name is a field with a Save behind
    // it, and there is no delete — an artist stops existing when their last
    // track does, and nothing in the backend offers otherwise.
    S.Menu {
        id: artistMenu

        PinMenuRow { contentType: "artist"; contentId: root.artistId }
        PanelMenuRow { contentType: "artist"; contentId: root.artistId }
        ActionMenuItem {
            objectName: "openFullPage"
            text: "Open full page"
            iconName: "nav-artist"
            visible: root.docked
            height: visible ? implicitHeight : 0
            onTriggered: root.openFullRequested()
        }

        ActionMenuItem {
            objectName: "artistEdit"
            text: "Edit artist…"
            iconName: "edit"
            visible: root.source.hasArtist
            height: visible ? implicitHeight : 0
            onTriggered: root.editArtistRequested(root.artistId)
        }
    }

    // --------------------------------------------------------------- tracks

    TrackTable {
        id: table
        sourceType: "artist"
        sourceId: root.artistId
        anchors.top: hero.bottom
        anchors.topMargin: theme.metrics.spacingSmall
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        sideMargin: root.docked ? theme.metrics.spacing : theme.metrics.spacingHuge

        mode: "library"
        listVM: artistTracks
        active: root.active
        docked: root.docked
        keepPlace: root.docked
        columnLayout: root.columnLayouts ? root.columnLayouts.library : null
        emptyText: root.source.hasArtist
                   ? "Nothing by this artist is in the library"
                   : "No artist is open"
        onGenerateBackingRequested: function (ids) { root.generateBackingRequested(ids) }
        onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        onCopied: toast.show("Copied to clipboard", false)
    }

    Toast { id: toast }
}
