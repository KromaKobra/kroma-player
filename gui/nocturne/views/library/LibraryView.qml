import QtQuick
import Quilt.Style as S
import QtQuick.Controls
import Kroma.Library 1.0
import App
import "../../components/controls"
import "../../components/library"
import "../../components/tracks"
import "../../components/tracks/TrackColumns.js" as Catalog

// The sidebar selects Songs, Artists or Albums over persistent library views.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property var workspace: null
    property bool active: false
    property var columnLayouts: null

    // Forwarded up to the window, which owns navigation.
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)
    // An artist tile was pressed. The window opens the artist inside the
    // Artists tab, exactly as it does for SearchView's artist rows.
    signal openArtistRequested(int artistId)
    signal editArtistRequested(int artistId)
    signal editAlbumRequested(int albumId)

    // An album tile was pressed. The window opens the album inside the Albums
    // tab, exactly as it does for the artist one.
    signal openAlbumRequested(int albumId)

    // ---------------------------------------------------------------- tracks

    // What the list is in when nobody has chosen a sort: newest first. Kept
    // apart from the chosen sort rather than stored as one, so the headers can
    // tell "sorted by date added" (an arrow) from "not sorted" (none).
    readonly property string defaultSort: "stashedDate"
    readonly property bool sortChosen: ViewPrefs.librarySort !== ""
    readonly property string effectiveSort: sortChosen ? ViewPrefs.librarySort : defaultSort
    readonly property bool effectiveAscending: sortChosen && ViewPrefs.librarySortAsc

    function chooseSort(field, ascending) {
        ViewPrefs.librarySortAsc = ascending
        ViewPrefs.librarySort = field
    }

    // The library's own list, declared here rather than borrowed from searchVM:
    // Search owns its results, and the two would otherwise overwrite each other.
    TrackQuery {
        id: libraryTracks
        objectName: "libraryTracks"
        sortField: root.effectiveSort
        sortAscending: root.effectiveAscending
    }

    function shuffled(ids) {
        for (var i = ids.length - 1; i > 0; i--) {
            var j = Math.floor(Math.random() * (i + 1))
            var t = ids[i]; ids[i] = ids[j]; ids[j] = t
        }
        return ids
    }

    // ------------------------------------------------------------------ head

    Item {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: songsHeader.implicitHeight

        SongsHeader {
            id: songsHeader
            objectName: "songsHeader"
            anchors.fill: parent
            songCount: libraryTracks.count
            totalDuration: libraryTracks.totalDuration
            onPlayRequested: playerVM.replaceQueueAndPlayEntries(libraryTable.entriesFor(libraryTracks.trackIds()))
            onShuffleRequested: playerVM.replaceQueueAndPlayEntries(
                                    libraryTable.entriesFor(root.shuffled(libraryTracks.trackIds())))
            showSort: ViewPrefs.songGrid || !libraryTable.columnLayout
            onSortRequested: sortMenu.popup(sortAnchor,
                                            sortAnchor.width - sortMenu.width,
                                            sortAnchor.height + theme.metrics.spacingTiny)
            onOptionsRequested: viewOptions.openFor(optionsAnchor)
        }
    }

    TrackTable {
        id: libraryTable
        objectName: "libraryTable"
        anchors.top: header.bottom
        anchors.left: parent.left
        sideMargin: theme.metrics.spacingHuge

        sourceType: "library"
        mode: "library"
        activationAction: "edit"
        gridAvailable: true
        gridMode: ViewPrefs.songGrid
        tileSize: ViewPrefs.songTileSize
        rowHeight: ViewPrefs.songCompact ? 40 : 58
        listVM: libraryTracks
        showIndex: true
        // The catalog is constant, so this is worked out once.
        sortDirections: Catalog.sortDirections(libraryVM.fields)
        sortField: ViewPrefs.librarySort
        sortAscending: ViewPrefs.librarySortAsc
        onSortRequested: (field, ascending) => root.chooseSort(field, ascending)
        // Not just about painting: TrackTable claims TrackSelection on becoming
        // active, so a table left active behind the grid would keep Escape,
        // Delete and the info panel bound to a list nobody can see.
        active: root.active
        columnLayout: root.columnLayouts ? root.columnLayouts.library : null
        emptyText: "Nothing here yet — import some files to get started"
        onGenerateBackingRequested: function (ids) { root.generateBackingRequested(ids) }
        onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        onCopied: toast.show("Copied to clipboard", false)
    }
    SizeWhileVisible { target: libraryTable; width: root.width; height: root.height - header.height }

    // --------------------------------------------------------------- artists

    // Collection pages remain alive across tab navigation to preserve scrolling.
    // Their internal layout loader only changes when the presentation changes.
    LibraryHeader {
        id: artistHeader
        objectName: "artistHeader"
        title: "Artists"
        parent: root.workspace?.panel("artists")?.body || null
        visible: !!parent
        width: parent?.width ?? 0
        height: implicitHeight
        actionPrefix: "artist"
        collectionName: "Artist"
        showSort: true
        summary: Fmt.count(artistsVM.count,"artist")
        onSortRequested: artistCollection.openSort(sortAnchor)
        onOptionsRequested: artistCollection.openOptions(optionsAnchor)
    }
    LibraryEntityView {
        id: artistCollection
        objectName: "artistCollection"
        parent: root.workspace?.panel("artists")?.body || null
        y: artistHeader.height
        onActiveChanged: if (active) refresh()
        anchors.left: parent.left

        active: !!parent && parent.visible
        columnLayout: root.columnLayouts ? root.columnLayouts.artistCollection : null
        onOpenRequested: function(id, cover) { root.openArtistRequested(id) }
        onEditRequested: function(id) { root.editArtistRequested(id) }
        viewKey: "artist"
        model: artistsVM
        roundArtwork: true
        emptyIcon: "person"
        emptyTitle: "No artists yet"
        emptyDescription: "Import or download some music and everyone who made it turns up here."
        delegate: ArtistDelegate {
            onActivated: root.openArtistRequested(Number(artistId))
        }
    }
    SizeWhileVisible { target: artistCollection; width: artistCollection.parent?.width ?? 0; height: Math.max(0, (artistCollection.parent?.height ?? 0) - artistHeader.height) }

    // ---------------------------------------------------------------- albums

    LibraryHeader {
        id: albumHeader
        objectName: "albumHeader"
        title: "Albums"
        parent: root.workspace?.panel("albums")?.body || null
        visible: !!parent
        width: parent?.width ?? 0
        height: implicitHeight
        actionPrefix: "album"
        collectionName: "Album"
        showSort: true
        summary: Fmt.count(albumsVM.count,"album")
        onSortRequested: albumCollection.openSort(sortAnchor)
        onOptionsRequested: albumCollection.openOptions(optionsAnchor)
    }
    LibraryEntityView {
        id: albumCollection
        objectName: "albumCollection"
        parent: root.workspace?.panel("albums")?.body || null
        y: albumHeader.height
        onActiveChanged: if (active) refresh()
        anchors.left: parent.left

        active: !!parent && parent.visible
        columnLayout: root.columnLayouts ? root.columnLayouts.albumCollection : null
        onOpenRequested: function(id, cover) { root.openAlbumRequested(id) }
        onEditRequested: function(id) { root.editAlbumRequested(id) }
        viewKey: "album"
        model: albumsVM
        emptyIcon: "disc"
        emptyTitle: "No albums yet"
        emptyDescription: "Import or download some music and the records it came from turn up here."
        delegate: AlbumDelegate {
            onActivated: root.openAlbumRequested(Number(albumId))
        }
    }
    SizeWhileVisible { target: albumCollection; width: albumCollection.parent?.width ?? 0; height: Math.max(0, (albumCollection.parent?.height ?? 0) - albumHeader.height) }

    // --------------------------------------------------------------- dialogs

    ViewOptionsMenu {
        id: viewOptions
        objectName: "songsViewOptionsMenu"
        viewKey: "song"
        viewportWidth: libraryTable.width - 2 * libraryTable.sideMargin
        leadingSeparator: false
    }

    // Songs have sortable column headers in list view; tiles use this menu.
    // Keep explicit menu entries so Qt registers them as actions.
    ButtonGroup { id: sortFields }
    ButtonGroup { id: sortDirections }

    S.Menu {
        id: sortMenu
        objectName: "songsSortMenu"
        transformOrigin: Item.TopRight
        S.MenuItem {
            text: "Sort by"; enabled: false
        }
        MenuSeparator {}

        ActionMenuItem {
            text: "Title"
            objectName: "songsSort_title"
            ButtonGroup.group: sortFields
            checkable: true
            checked: root.effectiveSort === "title"
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort("title", root.effectiveAscending)
        }
        ActionMenuItem {
            text: "Artist"
            objectName: "songsSort_artist"
            ButtonGroup.group: sortFields
            checkable: true
            checked: root.effectiveSort === "artist"
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort("artist", root.effectiveAscending)
        }
        ActionMenuItem {
            text: "Album"
            objectName: "songsSort_album"
            ButtonGroup.group: sortFields
            checkable: true
            checked: root.effectiveSort === "album"
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort("album", root.effectiveAscending)
        }
        ActionMenuItem {
            text: "Date added"
            objectName: "songsSort_stashedDate"
            ButtonGroup.group: sortFields
            checkable: true
            checked: root.effectiveSort === "stashedDate"
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort("stashedDate", root.effectiveAscending)
        }
        ActionMenuItem {
            text: "Duration"
            objectName: "songsSort_duration"
            ButtonGroup.group: sortFields
            checkable: true
            checked: root.effectiveSort === "duration"
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort("duration", root.effectiveAscending)
        }
        MenuSeparator {}
        ActionMenuItem {
            objectName: "songsSortAscending"
            ButtonGroup.group: sortDirections
            text: "Ascending"
            checkable: true
            checked: root.effectiveAscending
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort(root.effectiveSort, true)
        }
        ActionMenuItem {
            objectName: "songsSortDescending"
            ButtonGroup.group: sortDirections
            text: "Descending"
            checkable: true
            checked: !root.effectiveAscending
            iconName: checked ? "check" : ""
            onTriggered: root.chooseSort(root.effectiveSort, false)
        }
    }

    Toast { id: toast }
}
