import QtQuick
import Nocturne
import "../controls"
import "../tracks"
import "../../views/home"
import "../../views/history"
import "../../views/editing"
import "../../views/importing"
import "../../views/library"
import "../../views/playback"
import "../../views/search"
import "../../views/sources"
import "../../views/settings"

// One focus scope owns the router, history and all pages. Window chrome
// drives the same routes as the pages and handles global dialogs.
FocusScope {
    id: content
    objectName: "contentArea"
    focus: true

    readonly property alias history: navigationHistory
    readonly property alias search: searchPage
    readonly property alias playlistId: playlistsPage.openId
    signal pageRequested()
    signal detailsRequested()
    signal backupRequested(bool thenUpdate)
    signal discardRequested(int view)
    signal replaceRequested(var route, int historyIndex)
    signal navigationFailed(string message)
    signal panelRequested(string panelId)

    // The dock panels showing the queue and the lyrics, or null while those are
    // on their own pages. The views belong to this file either way: a panel
    // borrows the one there is, so its rows, selection and unsaved words are the
    // same ones, and nothing is loaded or listened to twice.
    property Item queueHost: null
    property Item lyricsHost: null

    // With no list on this page in use, the details describe what the page is
    // about, which for everything but the track editor is the playing track.
    Connections {
        target: TrackSelection
        function onTableChanged() {
            if (TrackSelection.table) return
            if (content.viewIndex === 7) trackEditPage.reportSelection()
            else sidebarVM.setSelection([])
        }
    }

    Component.onCompleted: navigationHistory.push(currentRoute())

    function openSettings(tab) {
        go(5)
        settingsView.openTab(tab)
    }

    // Restore the main collection destinations or Home (13). Pages opened
    // inside a tab need a loaded entity, so what is saved is the tab's root —
    // see navigate() — and the work pages need an import session, so they are
    // not reopened from only a saved index.
    property int viewIndex: Theme.prefs.navIndex === 13 ? 13
        : Math.max(0, Math.min(Theme.prefs.navIndex, 5))

    // Where finishing on a workbench returns to. Never a workbench itself.
    property int previousViewIndex: 0
    readonly property var workbenchViews: [6, 8]

    // ---------------------------------------------------------------- tabs
    //
    // Every rail entry is a tab, and a tab can open pages inside itself: Songs
    // the track editor, Artists an artist and then its editor, Albums an album
    // and then its editor, Playlists a playlist. Whatever you open lands in the
    // tab it belongs to, wherever you asked for it from, and the rail lights
    // that tab. The back arrow on such a page goes up one level inside the
    // tab; the title bar's history is how you get back to anything else.
    //
    // The pages keep their own view indices, so each stays alive behind the
    // others with its state and scroll position. This says which tab each one
    // belongs to — a root view, the Library face, and how deep it sits. The
    // playlist sits inside PlaylistsView rather than in the stack, one level
    // into view 3.
    readonly property var tabPages: ({
        7:  { root: 4, mode: 0, depth: 1 },
        9:  { root: 4, mode: 1, depth: 1 },
        10: { root: 4, mode: 1, depth: 2 },
        11: { root: 4, mode: 2, depth: 1 },
        12: { root: 4, mode: 2, depth: 2 },
        // A plugin source's page, taken from the Search tab.
        14: { root: 2, depth: 1 },
        15: { root: 13, depth: 1 }
    })

    function tabRootOf(view) {
        var page = tabPages[view]
        return page ? page.root : view
    }
    // A route's tab. View 4 is three tabs, told apart by the Library face.
    function tabKeyOf(route) {
        var page = tabPages[route.view]
        if (page) return page.mode === undefined ? String(page.root) : page.root + ":" + page.mode
        if (route.view !== 4) return String(route.view)
        return "4:" + (route.libraryMode !== undefined ? route.libraryMode
                                                        : Theme.prefs.libraryMode)
    }
    function depthOf(route) {
        var page = tabPages[route.view]
        if (page) return page.depth
        if (route.view !== 3) return 0
        var playlist = route.entityId !== undefined ? route.entityId : playlistsPage.openId
        return playlist > 0 ? 1 : 0
    }

    // The page each Library tab was last left on, so going back to the tab
    // finds it as you left it — as the Playlists tab always has, by keeping
    // its open playlist. A view index only: the entity is whichever one the
    // tab's shared view model has loaded. Session-only.
    property var tabTops: ({})

    // Which way the navigation in progress goes: +1 deeper into a tab, -1 back
    // up it, 0 to another tab. Set before the page changes — see StackSlide.
    property int navDirection: 0

    function pageLoaded(view) {
        if (view === 7) return editVM.hasTrack
        if (view === 9 || view === 10) return artistVM.hasArtist
        if (view === 11 || view === 12) return albumVM.hasAlbum
        if (view === 14) return sourceVM.source !== ""
        return true
    }

    // What the rail and the tab shortcuts call. Choosing the tab you are on
    // takes you to its root, the way a tab bar does; choosing another returns
    // to the page you left it on, if that page still has something to show.
    function selectTab(view, mode) {
        if (view === 1 && queueHost) {
            panelRequested("queue")
            return
        }
        if (view === 4 && mode === undefined) mode = Theme.prefs.libraryMode
        var root = { view: view, entityId: 0 }
        if (view === 4) root.libraryMode = mode
        var key = tabKeyOf(root)
        if (key === tabKeyOf({ view: viewIndex })) {
            navigate(root)
        } else if (view === 3) {
            go(3)
        } else {
            var top = tabTops[key]
            if (top !== undefined && top !== view && pageLoaded(top)) go(top)
            else navigate(root)
        }
    }

    // The back arrow on a page inside a tab: one level up, in the same tab.
    function goUp(view) {
        if (view === 3) navigate({ view: 3, entityId: 0 })
        else if (view === 14) go(2)
        else if (view === 10 && artistVM.hasArtist) go(9)
        else if (view === 12 && albumVM.hasAlbum) go(11)
        else if (tabPages[view]) goLibrary(tabPages[view].mode)
    }

    // An editor's back arrow, which is leaving its edits behind: with nothing
    // in the tab to come back to, staged changes would be stranded in the
    // view model. Ask first. Moving to another tab, or anywhere through
    // history, keeps them — the tab keeps its editor until you come back.
    function leaveEditor(view) {
        var dirty = view === 7 ? editVM.isDirty
                  : view === 10 ? artistVM.isDirty
                  : view === 12 ? albumVM.isDirty : false
        if (!dirty) {
            goUp(view)
            return
        }
        discardRequested(view)
    }

    // Send the user to the backing-track workbench with a batch loaded.
    function generateBackingFor(ids) {
        if (!ids || ids.length === 0)
            return
        backingVM.enqueue(ids)
        go(6)
    }

    function editTrack(id) { if (id > 0) navigate({view: 7, entityId: id}) }
    function openArtist(id) { if (id > 0) navigate({view: 9, entityId: id}) }
    function editArtist(id) { if (id > 0) navigate({view: 10, entityId: id}) }
    function openAlbum(id) { if (id > 0) navigate({view: 11, entityId: id}) }
    function editAlbum(id) { if (id > 0) navigate({view: 12, entityId: id}) }
    function openPlaylist(id) { if (id > 0) navigate({view: 3, entityId: id}) }

    // Start an import from a source chosen somewhere else — the Library header
    // is the only such place today. The page is put up first and raises its own
    // dialog, so the file chooser is answered against the page that will show
    // the result rather than the one you happened to be standing on.
    function startImport(kind) {
        go(8)
        importPage.chooseSource(kind)
    }

    NavigationHistory { id: navigationHistory; objectName: "navigationHistory" }
    readonly property var viewLabels: ["Now Playing", "Queue", "Search", "Playlists",
        "Library", "Settings", "Backing tracks", "Edit track", "Import", "Artist",
        "Edit artist", "Album", "Edit album", "Home", "Source", "Listening history"]

    // Capture before loading another entity: all profile/editor views reuse a
    // single view model. History owns IDs and labels, never those mutable models.
    function currentRoute() {
        var route = {view: viewIndex, entityId: 0, label: viewLabels[viewIndex]}
        if (viewIndex === 4) {
            route.libraryMode = Theme.prefs.libraryMode
            route.label = ["Songs", "Artists", "Albums"][route.libraryMode]
        } else if (viewIndex === 7) {
            route.entityId = editVM.trackId
            route.label = "Edit track · " + editVM.title
        } else if (viewIndex === 9 || viewIndex === 10) {
            route.entityId = artistVM.artistId
            route.label += " · " + artistVM.name
        } else if (viewIndex === 11 || viewIndex === 12) {
            route.entityId = albumVM.albumId
            route.label += " · " + albumVM.name
        } else if (viewIndex === 3 && playlistsPage.openId > 0) {
            route.entityId = playlistsPage.openId
            route.label = "Playlist · " + playlistTracksVM.playlistName
        } else if (viewIndex === 2) {
            var search = searchPage.route()
            for (var name in search) route[name] = search[name]
            if (route.query.trim()) route.label += " · " + route.query.trim()
        } else if (viewIndex === 14) {
            var taken = sourcePage.route()
            for (var key in taken) route[key] = taken[key]
            route.label = sourceVM.label
            if (route.query.trim()) route.label += " · " + route.query.trim()
        }
        // A source's page is a page of its own in history, so Back from one
        // lands on the library search it was taken from.
        route.key = route.view + ":" + route.entityId + ":"
            + (route.libraryMode === undefined ? "" : route.libraryMode)
            + (route.source ? route.source : "")
        return route
    }

    function go(index) {
        var route = {view: index}
        if (index === 7) route.entityId = editVM.trackId
        if (index === 9 || index === 10) route.entityId = artistVM.artistId
        if (index === 11 || index === 12) route.entityId = albumVM.albumId
        if (index === 3) route.entityId = Math.max(0, playlistsPage.openId)
        navigate(route)
    }
    function goLibrary(mode) { navigate({view: 4, libraryMode: mode}) }

    // Typing in the search box searches the library — from any page, and from
    // a source's page too, which typing leaves. That it is always the library
    // is the point: there is no state of the window in which the same
    // keystrokes search somewhere else.
    function typeSearch(text) {
        go(2)
        searchPage.editQuery(text)
    }
    function visitHistory(index) {
        if (index < 0 || index >= navigationHistory.entries.length) return
        navigate(navigationHistory.entries[index], index)
    }

    function navigate(route, historyIndex, discardApproved) {
        if (!route || route.view < 0 || route.view >= viewLabels.length) return
        pageRequested()
        var entityId = route.entityId || 0
        var trackChange = route.view === 7 && editVM.trackId !== entityId
        var artistChange = (route.view === 9 || route.view === 10)
            && artistVM.artistId !== entityId
        var albumChange = (route.view === 11 || route.view === 12)
            && albumVM.albumId !== entityId
        var oldPlaylistId = Math.max(0, playlistsPage.openId)
        var playlistChange = route.view === 3 && route.entityId !== undefined
            && oldPlaylistId !== entityId
        if (historyIndex === undefined && route.view === viewIndex
            && !trackChange && !artistChange && !albumChange && !playlistChange
            && (route.libraryMode === undefined || route.libraryMode === Theme.prefs.libraryMode)
            && route.query === undefined) return
        if (!discardApproved && ((trackChange && editVM.isDirty)
            || (artistChange && artistVM.isDirty) || (albumChange && albumVM.isDirty))) {
            replaceRequested(route, historyIndex === undefined ? -1 : historyIndex)
            return
        }
        var oldRoute = currentRoute()
        var oldTab = tabKeyOf(oldRoute)
        var oldDepth = depthOf(oldRoute)
        var oldTrackId = editVM.trackId
        var oldArtistId = artistVM.artistId
        var oldAlbumId = albumVM.albumId
        if (trackChange) editVM.load(entityId)
        if (artistChange) artistVM.load(entityId)
        if (albumChange) albumVM.load(entityId)
        if (playlistChange && entityId > 0) playlistTracksVM.load(entityId)
        if ((route.view === 7 && !editVM.hasTrack)
            || ((route.view === 9 || route.view === 10) && !artistVM.hasArtist)
            || ((route.view === 11 || route.view === 12) && !albumVM.hasAlbum)
            || (playlistChange && entityId > 0 && !playlistTracksVM.hasPlaylist)) {
            // A removed history item must not empty the profile we were on.
            if (trackChange && oldTrackId > 0) editVM.load(oldTrackId)
            if (artistChange && oldArtistId > 0) artistVM.load(oldArtistId)
            if (albumChange && oldAlbumId > 0) albumVM.load(oldAlbumId)
            if (playlistChange && entityId > 0 && oldPlaylistId > 0)
                playlistTracksVM.load(oldPlaylistId)
            navigationFailed("This item is no longer in your library")
            return
        }
        if ((route.view === 11 || route.view === 12) && albumTracksVM.albumId !== entityId)
            albumTracksVM.load(entityId)
        if (route.view === 4 && route.libraryMode !== undefined)
            Theme.prefs.libraryMode = route.libraryMode
        if (route.view === 2 && route.query !== undefined)
            searchPage.restore(route)
        if (route.view === 14 && route.source !== undefined)
            sourcePage.restore(route)

        var newTab = tabKeyOf(route)
        var newDepth = depthOf(route)
        navDirection = newTab !== oldTab ? 0
                     : newDepth > oldDepth ? 1 : newDepth < oldDepth ? -1 : 0
        playlistsPage.stackDirection = navDirection
        if (playlistChange) {
            if (entityId > 0) playlistsPage.open(entityId)
            else playlistsPage.back()
        }
        if (route.view !== viewIndex) {
            if (workbenchViews.indexOf(viewIndex) < 0) previousViewIndex = viewIndex
            sidebarVM.setSelection([])
            viewIndex = route.view
            // A page inside a tab is saved as the tab: it needs an entity to
            // show, and only the root can be restored from a number.
            Theme.prefs.navIndex = tabRootOf(viewIndex)
        }
        // After the switch, so the Library behind the page — no longer the
        // one on screen — changes face without refreshing a wall nobody sees.
        var page = tabPages[route.view]
        if (page && page.mode !== undefined) Theme.prefs.libraryMode = page.mode
        if (route.view === 4 || (page && page.root === 4)) tabTops[newTab] = route.view
        navigationHistory.update(oldRoute)
        if (historyIndex !== undefined && historyIndex >= 0) {
            navigationHistory.cursor = historyIndex
            navigationHistory.update(currentRoute())
        } else navigationHistory.push(currentRoute())
    }

    // The track lists' column layouts, instantiated once and handed down, so a
    // layout survives switching tabs and the queue and history keep sharing
    // one. Handed the store rather than reaching for `Kroma.Settings` itself,
    // so a layout can be driven by something else in a test or a fork.
    // The id is deliberately not `columnLayouts`: the views expose a property of
    // that name, and `columnLayouts: columnLayouts` would be ambiguous at best.
    readonly property alias columnLayouts: trackColumns
    ColumnLayouts {
        id: trackColumns
        settings: settingsVM
    }

    // Every view stays alive so each keeps its scroll position and state;
    // only the current one is visible, cross-fading on change. Each is sized
    // by SizeWhileVisible rather than anchored, so a sidebar drag or window
    // resize relays out the page on screen and not every page behind it.
    Item {
        id: stack
        anchors.fill: parent

        HomeView {
            id: homePage
            objectName: "homeView"
            active: content.viewIndex === 13 && content.visible
            visible: active
            onSettingsRequested: content.openSettings("Playback")
            onHistoryRequested: content.navigate({view: 15})
            onRecentlyAddedRequested: content.navigate({view: 2, query: "", kind: "tracks",
                filters: [{field: "stashedDate", op: "last", value: "30d"}], sort: "", sortAscending: false})
            onOpenArtistRequested: function(id) { content.openArtist(id) }
            onOpenAlbumRequested: function(id) { content.openAlbum(id) }
            onOpenPlaylistRequested: function(id) { content.openPlaylist(id) }
        }
        SizeWhileVisible { target: homePage; width: stack.width; height: stack.height }

        ActivityHistoryView {
            id: activityHistoryPage
            objectName: "activityHistoryView"
            active: content.viewIndex === 15 && content.visible
            visible: active
            onBackRequested: content.navigate({view: 13})
        }
        SizeWhileVisible { target: activityHistoryPage; width: stack.width; height: stack.height }

        NowPlayingView {
            id: nowPlayingPage
            active: content.viewIndex === 0
            shown: active && content.visible
            lyricsHost: content.lyricsHost
            opacity: active ? 1 : 0
            visible: opacity > 0
            onDetailsRequested: content.detailsRequested()
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
        SizeWhileVisible { target: nowPlayingPage; width: stack.width; height: stack.height }
        Item {
            id: queuePage
            property bool active: content.viewIndex === 1
            opacity: active ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }

            // History, or a panel opened from this page, can still land here.
            Column {
                objectName: "queueElsewhere"
                anchors.centerIn: parent
                spacing: Theme.gap
                visible: content.queueHost !== null
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "The queue is in its own panel"
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzBody
                }
                AppButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Show queue"
                    iconName: "navQueue"
                    onClicked: content.panelRequested("queue")
                }
            }

            QueueView {
                id: queueView
                objectName: "queueView"
                parent: content.queueHost || queuePage
                docked: content.queueHost !== null
                columnLayouts: trackColumns
                active: docked ? parent.visible : queuePage.active
                onGenerateBackingRequested: function (ids) {
                    content.generateBackingFor(ids)
                }
                onEditTrackRequested: function (id) { content.editTrack(id) }
            }
            SizeWhileVisible {
                target: queueView
                width: queueView.parent.width
                height: queueView.parent.height
            }
        }
        SizeWhileVisible { target: queuePage; width: stack.width; height: stack.height }
        SearchView {
            id: searchPage
            objectName: "searchView"
            columnLayouts: trackColumns
            active: content.viewIndex === 2
            opacity: active ? 1 : 0
            visible: opacity > 0
            onEditTrackRequested: function (id) { content.editTrack(id) }
            onOpenArtistRequested: function (id) { content.openArtist(id) }
            onOpenAlbumRequested: function (id) { content.openAlbum(id) }
            onOpenPlaylistRequested: function (id) { content.openPlaylist(id) }
            onPluginSettingsRequested: content.openSettings("Plugins")
            // Taking a search to a source, running a recent search: each
            // is a step in history, so it is taken here rather than by the
            // page.
            onSearchRequested: function (route) {
                route.view = 2
                content.navigate(route)
            }
            onSourceRequested: function (key, query) {
                content.navigate({view: 14, source: key, query: query})
            }
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
        SizeWhileVisible { target: searchPage; width: stack.width; height: stack.height }
        // A plugin source's page, one level into the Search tab. You get
        // here by taking a search to it, and typing takes you back out.
        SourceView {
            id: sourcePage
            objectName: "sourceView"
            columnLayouts: trackColumns
            active: content.viewIndex === 14
            opacity: active ? 1 : 0
            visible: opacity > 0
            onBackRequested: content.goUp(14)
            onEditTrackRequested: function (id) { content.editTrack(id) }
            // Pairing a row with a local file fills the import list, so
            // that is where the work is finished, and where the user is put.
            onImportPageRequested: content.go(8)
            onPluginSettingsRequested: content.openSettings("Plugins")
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: sourcePage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: sourcePage; width: stack.width; height: stack.height }
        PlaylistsView {
            id: playlistsPage
            objectName: "playlistsView"
            columnLayouts: trackColumns
            active: content.viewIndex === 3
            opacity: active ? 1 : 0
            visible: opacity > 0
            onGenerateBackingRequested: function (ids) {
                content.generateBackingFor(ids)
            }
            onEditTrackRequested: function (id) { content.editTrack(id) }
            onOpenPlaylistRequested: function (id) { content.openPlaylist(id) }
            onDone: content.goUp(3)
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
        SizeWhileVisible { target: playlistsPage; width: stack.width; height: stack.height }
        LibraryView {
            id: libraryPage
            columnLayouts: trackColumns
            active: content.viewIndex === 4
            opacity: active ? 1 : 0
            visible: opacity > 0
            onGenerateBackingRequested: function (ids) {
                content.generateBackingFor(ids)
            }
            onEditTrackRequested: function (id) { content.editTrack(id) }
            onEditArtistRequested: function(id) { content.editArtist(id) }
            onEditAlbumRequested: function(id) { content.editAlbum(id) }
            onOpenArtistRequested: function (id) { content.openArtist(id) }
            onOpenAlbumRequested: function (id) { content.openAlbum(id) }
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: libraryPage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: libraryPage; width: stack.width; height: stack.height }
        SettingsView {
            id: settingsView
            active: content.viewIndex === 5
            opacity: active ? 1 : 0
            visible: opacity > 0
            onBackupRequested: function (thenUpdate) { content.backupRequested(thenUpdate) }
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
        SizeWhileVisible { target: settingsView; width: stack.width; height: stack.height }
        // Not in the rail. You get here by asking for a backing track that
        // does not exist yet — from the transport's mic button or a track's
        // context menu — and not otherwise. It is a workbench for one job,
        // not somewhere to browse to.
        BackingTrackView {
            id: backingPage
            active: content.viewIndex === 6
            opacity: active ? 1 : 0
            visible: opacity > 0
            onDone: content.go(content.previousViewIndex)
            onSettingsRequested: content.openSettings("Plugins")
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
        SizeWhileVisible { target: backingPage; width: stack.width; height: stack.height }
        // The Tools destination also opens when a source is chosen in the
        // Library header, or a web result is paired with a local file.
        ImportView {
            id: importPage
            columnLayouts: trackColumns
            active: content.viewIndex === 8
            opacity: active ? 1 : 0
            visible: opacity > 0
            onDone: content.go(content.previousViewIndex)
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
        SizeWhileVisible { target: importPage; width: stack.width; height: stack.height }
        // Pages opened inside a tab, from here down. Each is declared after
        // the page it opens from, so the deeper page is the one painted on
        // top while the two cross over.
        //
        // The Songs tab's editor. You get here by choosing Edit on a single
        // track, from any list that shows one.
        TrackEditView {
            id: trackEditPage
            objectName: "trackEditView"
            active: content.viewIndex === 7
            opacity: active ? 1 : 0
            visible: opacity > 0
            onDone: content.leaveEditor(7)
            onOpenArtistRequested: function (id) { content.openArtist(id) }
            onOpenAlbumRequested: function (id) { content.openAlbum(id) }
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: trackEditPage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: trackEditPage; width: stack.width; height: stack.height }
        // One artist's catalogue, inside the Artists tab. You arrive from the
        // wall, a search result, a track's artist name, or the details panel
        // — always from something that mentioned the artist.
        ArtistView {
            id: artistPage
            objectName: "artistView"
            columnLayouts: trackColumns
            active: content.viewIndex === 9
            opacity: active ? 1 : 0
            visible: opacity > 0
            onDone: content.goUp(9)
            onEditArtistRequested: function (id) { content.editArtist(id) }
            onEditTrackRequested: function (id) { content.editTrack(id) }
            onGenerateBackingRequested: function (ids) {
                content.generateBackingFor(ids)
            }
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: artistPage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: artistPage; width: stack.width; height: stack.height }
        // One album's running order, inside the Albums tab. Reached from the
        // albums wall, or from anything that named the album.
        AlbumView {
            id: albumPage
            objectName: "albumView"
            columnLayouts: trackColumns
            active: content.viewIndex === 11
            opacity: active ? 1 : 0
            visible: opacity > 0
            onDone: content.goUp(11)
            onOpenArtistRequested: function (id) { content.openArtist(id) }
            onEditAlbumRequested: function (id) { content.editAlbum(id) }
            onEditTrackRequested: function (id) { content.editTrack(id) }
            onGenerateBackingRequested: function (ids) {
                content.generateBackingFor(ids)
            }
            onImportPageRequested: content.go(8)
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: albumPage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: albumPage; width: stack.width; height: stack.height }
        ArtistEditView {
            id: artistEditPage
            objectName: "artistEditView"
            active: content.viewIndex === 10
            opacity: active ? 1 : 0
            visible: opacity > 0
            // Up to the artist's page. A split leaves no artist to go back
            // to, so that lands on the Artists wall instead — see goUp().
            onDone: content.leaveEditor(10)
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: artistEditPage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: artistEditPage; width: stack.width; height: stack.height }
        AlbumEditView {
            id: albumEditPage
            objectName: "albumEditView"
            active: content.viewIndex === 12
            opacity: active ? 1 : 0
            visible: opacity > 0
            // Up to the album's page, or the Albums wall if it is gone.
            onDone: content.leaveEditor(12)
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
            transform: StackSlide { current: albumEditPage.active; direction: content.navDirection }
        }
        SizeWhileVisible { target: albumEditPage; width: stack.width; height: stack.height }
    }

    // Transport keys, and the keyboard half of deselecting. These are on
    // the focus scope, not global shortcuts, so a focused text field
    // consumes them first — which for Escape is the point: it clears the
    // field it is typed in and only reaches the page once that field is
    // already empty.
    //
    // A retime session borrows four of these keys for as long as it runs.
    // It is the one moment in the application where a transport key is not
    // a transport key, and it belongs here rather than in NowPlayingView
    // because a field the user is typing in still has to win first — which
    // is exactly what putting it on the focus scope buys.
    //
    // Only while the lines can be seen. A session outlives being hidden, and a
    // space bar that stamps lines nobody is looking at is just a broken one.
    readonly property bool retiming: typeof lyricVM !== "undefined"
                                     && lyricVM.is_retiming
                                     && nowPlayingPage.lyrics.visible

    Keys.onPressed: function (event) {
        switch (event.key) {
        case Qt.Key_Escape:
            if (content.retiming)
                lyricVM.cancelRetime()
            else
                TrackSelection.clear()
            event.accepted = true; break
        case Qt.Key_Space:
            if (content.retiming)
                lyricVM.markLine()
            else
                playerVM.toggle_playback()
            event.accepted = true; break
        case Qt.Key_Backspace:
            if (content.retiming) {
                lyricVM.undoMark(); event.accepted = true
            }
            break
        case Qt.Key_Return:
        case Qt.Key_Enter:
            if (content.retiming) {
                lyricVM.finishRetime(); event.accepted = true
            }
            break
        case Qt.Key_Right:
            if (event.modifiers & Qt.ControlModifier)
                playerVM.next()
            else
                playerVM.seek(Math.min(playerVM.duration, playerVM.position + 5))
            event.accepted = true; break
        case Qt.Key_Left:
            if (event.modifiers & Qt.ControlModifier)
                playerVM.previous()
            else
                playerVM.seek(Math.max(0, playerVM.position - 5))
            event.accepted = true; break
        case Qt.Key_Up:
            playerVM.set_volume(Math.min(1, playerVM.volume + 0.05))
            event.accepted = true; break
        case Qt.Key_Down:
            playerVM.set_volume(Math.max(0, playerVM.volume - 0.05))
            event.accepted = true; break
        }
    }
}
