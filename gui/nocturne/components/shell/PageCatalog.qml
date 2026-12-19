import QtQuick
import Nocturne
import "../controls"
import "../tracks"
import "../playback"
import "../../views/home"
import "../../views/history"
import "../../views/editing"
import "../../views/importing"
import "../../views/library"
import "../../views/playback"
import "../../views/search"
import "../../views/sources"
import "../../views/settings"

// A single owner for stateful views. Each page has its own visual parent, which
// is a dock panel's body, or this item in the recovery shell.
// SizeWhileVisible avoids reflowing inactive pages during a split resize.
Item {
    id: catalog
    required property var content
    readonly property alias searchPage: searchPage
    readonly property alias playlistsPage: playlistsPage
    readonly property alias sourcePage: sourcePage
    readonly property alias trackEditPage: trackEditPage
    readonly property alias artistPage: artistPage
    readonly property alias albumPage: albumPage
    readonly property alias settingsView: settingsView
    readonly property alias importPage: importPage
    readonly property alias lyrics: lyrics

    HomeView {
        id: homePage
        objectName: "homeView"
        parent: content.host("home")
        active: content.shows("home", 13)
        visible: active
        onSettingsRequested: content.from("home", () => content.openSettings("Playback"))
        onHistoryRequested: content.from("home", () => content.navigate({view: 15}))
        onRecentlyAddedRequested: content.from("home", () => content.navigate({view: 2, query: "", kind: "tracks",
            filters: [{field: "stashedDate", op: "last", value: "30d"}], sort: "", sortAscending: false}))
        onOpenArtistRequested: function(id) { content.from("home", () => content.openArtist(id)) }
        onOpenAlbumRequested: function(id) { content.from("home", () => content.openAlbum(id)) }
        onOpenPlaylistRequested: function(id) { content.from("home", () => content.openPlaylist(id)) }
    }
    SizeWhileVisible { target: homePage; width: homePage.parent?.width ?? 0; height: homePage.parent?.height ?? 0 }

    ActivityHistoryView {
        id: activityHistoryPage
        objectName: "activityHistoryView"
        parent: content.host("history")
        active: content.shows("history", 15)
        visible: active
        onBackRequested: content.from("history", () => content.leave(15))
    }
    SizeWhileVisible { target: activityHistoryPage; width: activityHistoryPage.parent?.width ?? 0; height: activityHistoryPage.parent?.height ?? 0 }

    // Built while it is on screen, which is hardly ever. Only live workspaces have it.
    Loader {
        parent: content.workspace ? content.host("start") : null
        anchors.fill: parent
        active: !!parent && parent.visible
        sourceComponent: StartView {
            objectName: "startView"
            onDestinationRequested: (view, mode) => content.selectTab(view, mode)
        }
    }

    // One editor and one subscription, including when the words move
    // between Now Playing and a native window.
    LyricsPane {
        id: lyrics
        objectName: "lyricsEditor"
        parent: content.lyricsHost || nowPlayingPage.lyricsSlot
        docked: !!content.lyricsHost
        messageHost: docked ? lyrics : nowPlayingPage
    }
    SizeWhileVisible {
        target: lyrics
        width: lyrics.parent?.width ?? 0
        height: lyrics.parent?.height ?? 0
    }
    Binding {
        target: typeof lyricVM !== "undefined" ? lyricVM : null
        property: "active"
        value: content.lyricsHost ? content.lyricsHost.visible : nowPlayingPage.shown
    }
    NowPlayingView {
        id: nowPlayingPage
        parent: content.host("playing")
        active: content.shows("playing", 0)
        shown: active && content.visible
        lyricsPane: lyrics
        visible: active
        onDetailsRequested: content.detailsRequested()
    }
    SizeWhileVisible { target: nowPlayingPage; width: nowPlayingPage.parent?.width ?? 0; height: nowPlayingPage.parent?.height ?? 0 }
    QueueView {
        id: queueView
        objectName: "queueView"
        docked: !!content.workspace
        columnLayouts: content.columnLayouts
        parent: content.host("queue")
        active: content.shows("queue", 1)
        visible: active
        onGenerateBackingRequested: ids => content.from("queue", () => content.generateBackingFor(ids))
        onEditTrackRequested: id => content.from("queue", () => content.editTrack(id))
    }
    SizeWhileVisible { target: queueView; width: queueView.parent?.width ?? 0; height: queueView.parent?.height ?? 0 }
    SearchView {
        id: searchPage
        objectName: "searchView"
        columnLayouts: content.columnLayouts
        parent: content.host("search")
        active: content.shows("search", 2)
        visible: active
        onEditTrackRequested: function (id) { content.from("search", () => content.editTrack(id)) }
        onOpenArtistRequested: function (id) { content.from("search", () => content.openArtist(id)) }
        onOpenAlbumRequested: function (id) { content.from("search", () => content.openAlbum(id)) }
        onOpenPlaylistRequested: function (id) { content.from("search", () => content.openPlaylist(id)) }
        onPluginSettingsRequested: content.from("search", () => content.openSettings("Plugins"))
        // Taking a search to a source, running a recent search: each
        // is a step in history, so it is taken here rather than by the
        // page.
        onSearchRequested: function (route) {
            route.view = 2
            content.from("search", () => content.navigate(route))
        }
        onSourceRequested: function (key, query) {
            content.from("search", () => content.navigate({view: 14, source: key, query: query}))
        }
    }
    SizeWhileVisible { target: searchPage; width: searchPage.parent?.width ?? 0; height: searchPage.parent?.height ?? 0 }
    // A plugin source's page, one level into the Search tab. You get
    // here by taking a search to it, and typing takes you back out.
    SourceView {
        id: sourcePage
        objectName: "sourceView"
        columnLayouts: content.columnLayouts
        parent: content.host("source")
        active: content.shows("source", 14)
        visible: active
        onBackRequested: content.from("source", () => content.leave(14))
        onEditTrackRequested: function (id) { content.from("source", () => content.editTrack(id)) }
        // Pairing a row with a local file fills the import list, so
        // that is where the work is finished, and where the user is put.
        onImportPageRequested: content.from("source", () => content.go(8))
        onPluginSettingsRequested: content.from("source", () => content.openSettings("Plugins"))
    }
    SizeWhileVisible { target: sourcePage; width: sourcePage.parent?.width ?? 0; height: sourcePage.parent?.height ?? 0 }
    PlaylistsView {
        id: playlistsPage
        objectName: "playlistsView"
        columnLayouts: content.columnLayouts
        parent: content.host("playlists")
        active: content.shows("playlists", 3)
        visible: active
        onGenerateBackingRequested: function (ids) {
            content.from("playlists", () => content.generateBackingFor(ids))
        }
        onEditTrackRequested: function (id) { content.from("playlists", () => content.editTrack(id)) }
        onOpenPlaylistRequested: function (id) { content.from("playlists", () => content.openPlaylist(id)) }
        onDone: content.from("playlists", () => content.leave(3))
    }
    SizeWhileVisible { target: playlistsPage; width: playlistsPage.parent?.width ?? 0; height: playlistsPage.parent?.height ?? 0 }
    LibraryView {
        workspace: content.workspace
        id: libraryPage
        columnLayouts: content.columnLayouts
        parent: content.host("songs")
        active: content.shows("songs", 4)
        visible: active
        onGenerateBackingRequested: function (ids) {
            content.from("songs", () => content.generateBackingFor(ids))
        }
        onEditTrackRequested: function (id) { content.from("songs", () => content.editTrack(id)) }
        onEditArtistRequested: function(id) { content.from("artists", () => content.editArtist(id)) }
        onEditAlbumRequested: function(id) { content.from("albums", () => content.editAlbum(id)) }
        onOpenArtistRequested: function (id) { content.from("artists", () => content.openArtist(id)) }
        onOpenAlbumRequested: function (id) { content.from("albums", () => content.openAlbum(id)) }
    }
    SizeWhileVisible { target: libraryPage; width: libraryPage.parent?.width ?? 0; height: libraryPage.parent?.height ?? 0 }
    SettingsView {
        id: settingsView
        parent: content.host("settings")
        active: content.shows("settings", 5)
        visible: active
        onBackupRequested: function (thenUpdate) { content.backupRequested(thenUpdate) }
    }
    SizeWhileVisible { target: settingsView; width: settingsView.parent?.width ?? 0; height: settingsView.parent?.height ?? 0 }
    // Not in the rail. You get here by asking for a backing track that
    // does not exist yet — from the transport's mic button or a track's
    // context menu — and not otherwise. It is a workbench for one job,
    // not somewhere to browse to.
    BackingTrackView {
        id: backingPage
        parent: content.host("backing")
        active: content.shows("backing", 6)
        visible: active
        onDone: content.from("backing", () => content.leave(6))
        onSettingsRequested: content.from("backing", () => content.openSettings("Plugins"))
    }
    SizeWhileVisible { target: backingPage; width: backingPage.parent?.width ?? 0; height: backingPage.parent?.height ?? 0 }
    // The Tools destination also opens when a source is chosen in the
    // Library header, or a web result is paired with a local file.
    ImportView {
        id: importPage
        columnLayouts: content.columnLayouts
        parent: content.host("import")
        active: content.shows("import", 8)
        visible: active
        onDone: content.from("import", () => content.leave(8))
    }
    SizeWhileVisible { target: importPage; width: importPage.parent?.width ?? 0; height: importPage.parent?.height ?? 0 }
    // The Songs tab's editor. You get here by choosing Edit on a single
    // track, from any list that shows one.
    TrackEditView {
        id: trackEditPage
        objectName: "trackEditView"
        parent: content.host("trackEditor")
        active: content.shows("trackEditor", 7)
        visible: active
        onDone: content.from("trackEditor", () => content.leaveEditor(7))
        onOpenArtistRequested: function (id) { content.from("trackEditor", () => content.openArtist(id)) }
        onOpenAlbumRequested: function (id) { content.from("trackEditor", () => content.openAlbum(id)) }
    }
    SizeWhileVisible { target: trackEditPage; width: trackEditPage.parent?.width ?? 0; height: trackEditPage.parent?.height ?? 0 }
    // One artist's catalogue, inside the Artists tab. You arrive from the
    // wall, a search result, a track's artist name, or the details panel
    // — always from something that mentioned the artist.
    ArtistView {
        id: artistPage
        objectName: "artistView"
        columnLayouts: content.columnLayouts
        parent: content.host("artist")
        active: content.shows("artist", 9)
        visible: active
        onDone: content.from("artist", () => content.leave(9))
        onEditArtistRequested: function (id) { content.from("artist", () => content.editArtist(id)) }
        onEditTrackRequested: function (id) { content.from("artist", () => content.editTrack(id)) }
        onGenerateBackingRequested: function (ids) {
            content.from("artist", () => content.generateBackingFor(ids))
        }
    }
    SizeWhileVisible { target: artistPage; width: artistPage.parent?.width ?? 0; height: artistPage.parent?.height ?? 0 }
    // One album's running order, inside the Albums tab. Reached from the
    // albums wall, or from anything that named the album.
    AlbumView {
        id: albumPage
        objectName: "albumView"
        columnLayouts: content.columnLayouts
        parent: content.host("album")
        active: content.shows("album", 11)
        visible: active
        onDone: content.from("album", () => content.leave(11))
        onOpenArtistRequested: function (id) { content.from("album", () => content.openArtist(id)) }
        onEditAlbumRequested: function (id) { content.from("album", () => content.editAlbum(id)) }
        onEditTrackRequested: function (id) { content.from("album", () => content.editTrack(id)) }
        onGenerateBackingRequested: function (ids) {
            content.from("album", () => content.generateBackingFor(ids))
        }
        onImportPageRequested: content.from("album", () => content.go(8))
    }
    SizeWhileVisible { target: albumPage; width: albumPage.parent?.width ?? 0; height: albumPage.parent?.height ?? 0 }
    ArtistEditView {
        id: artistEditPage
        objectName: "artistEditView"
        parent: content.host("artistEditor")
        active: content.shows("artistEditor", 10)
        visible: active
        // Up to the artist's page. A split leaves no artist to go back
        // to, so that lands on the Artists wall instead — see leave().
        onDone: content.from("artistEditor", () => content.leaveEditor(10))
    }
    SizeWhileVisible { target: artistEditPage; width: artistEditPage.parent?.width ?? 0; height: artistEditPage.parent?.height ?? 0 }
    AlbumEditView {
        id: albumEditPage
        objectName: "albumEditView"
        parent: content.host("albumEditor")
        active: content.shows("albumEditor", 12)
        visible: active
        // Up to the album's page, or the Albums wall if it is gone.
        onDone: content.from("albumEditor", () => content.leaveEditor(12))
    }
    SizeWhileVisible { target: albumEditPage; width: albumEditPage.parent?.width ?? 0; height: albumEditPage.parent?.height ?? 0 }
}
