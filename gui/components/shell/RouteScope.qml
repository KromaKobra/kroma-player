import QtQuick
import App
import "../docking/Workspace.js" as Workspace
import "../controls"
import "../tracks"

// Window commands and shortcuts. LiveRoutes puts each page in a panel.
FocusScope {
    id: scope
    objectName: "contentArea"
    focus: true

    property var workspace
    readonly property QtObject routes: live
    readonly property alias search: pages.searchPage
    readonly property int playlistId: pages.playlistsPage?.openId ?? -1
    readonly property bool dirty: editVM.isDirty || artistVM.isDirty || albumVM.isDirty || !!pages.lyrics?.editing

    signal backupRequested(bool thenUpdate)
    signal findRequested()                  // the search box
    signal navigationFailed(string message)
    // Each of these asks about unsaved edits, and runs what it was given if they
    // may go: leaving an editor, opening another record in it, closing its panel, which
    // says the window that is in.
    signal discardRequested(var proceed)
    signal replaceRequested(var proceed)
    signal confirmDiscard(var proceed, string windowId)

    LiveRoutes { id: live; content: scope; pages: pages }

    // The page of the panel in use. Setting it goes there.
    property int viewIndex: [13, Workspace.detailsView, Workspace.statisticsView].includes(Session.navIndex) ? Session.navIndex
        : Math.max(0, Math.min(Session.navIndex, 5))
    onViewIndexChanged: if (workspace?.ready && !_reporting) {
        go(viewIndex)
        live.report()
    }
    property bool _reporting: false
    function report(view) {
        _reporting = true
        viewIndex = view
        _reporting = false
    }
    // ------------------------------------------------------------- the pages

    // Where a page is drawn, and whether it is on screen there.
    function host(key) { return workspace?.hostOf(key) ?? null }
    function shows(key) { return host(key)?.visible ?? false }
    // A link opens in the panel it is in, and a page that is done is left there. Both
    // go by the page they came from.
    function from(id, action) {
        const before = live.origin
        live.origin = id
        try { action() } finally { live.origin = before }
    }
    // The same for what is in a window but on no page: a question, or a player.
    function fromWindow(windowId, action) {
        const before = live.windowId
        live.windowId = windowId
        try { action() } finally { live.windowId = before }
    }

    // Let both visibility changes settle before deciding whether Details
    // replaced the source list or a list beside an existing panel closed.
    Connections {
        target: TrackSelection
        function onTableChanged() { Qt.callLater(scope.syncSelection) }
    }
    Connections {
        target: pages.trackEditPage
        function onActiveChanged() {
            if (!pages.trackEditPage.active) Qt.callLater(scope.syncSelection)
        }
    }
    readonly property bool detailsVisible: shows("details")
    property bool detailsWasVisible: false
    onDetailsVisibleChanged: Qt.callLater(syncSelection)
    function syncSelection() {
        const opening = detailsVisible && !detailsWasVisible
        detailsWasVisible = detailsVisible
        if (TrackSelection.table || opening) return
        if (shows("trackEditor")) pages.trackEditPage.reportSelection()
        else sidebarVM.setSelection([])
    }

    // A panel's heading names what is in it.
    function titleOf(page) {
        return page === "artist" ? artistVM.name : page === "album" ? albumVM.name
            : page === "source" ? sourceVM.label
            : page === "playlists" && playlistId > 0 ? playlistTracksVM.playlistName : ""
    }

    // The record pages and editors reuse a view model each. Every artist page
    // and the artist editor show `artistVM`, whatever it has loaded.
    function modelOf(view) {
        return view === 7 ? editVM : view === 9 || view === 10 ? artistVM
            : view === 11 || view === 12 ? albumVM : null
    }
    function entityOf(view) {
        return view === 7 ? editVM.trackId : view === 9 || view === 10 ? artistVM.artistId
            : view === 11 || view === 12 ? albumVM.albumId
            : view === 3 ? Math.max(0, pages.playlistsPage.openId) : 0
    }

    // A page as history keeps it. Captured before another record is loaded,
    // because history owns ids and labels, never those mutable models.
    function describe(view, mode) {
        const route = { view: view, entityId: entityOf(view), label: Workspace.titles[view] ?? "Library" }
        if (view === 4) {
            route.libraryMode = mode
            route.label = ["Songs", "Artists", "Albums"][mode]
        } else if (view === 7) {
            route.label += " · " + editVM.title
        } else if (view === 9 || view === 10) {
            route.label += " · " + artistVM.name
        } else if (view === 11 || view === 12) {
            route.label += " · " + albumVM.name
        } else if (view === 3 && route.entityId > 0) {
            route.label = "Playlist · " + playlistTracksVM.playlistName
        } else if (view === 2) {
            Object.assign(route, pages.searchPage.route())
            if (route.query.trim()) route.label += " · " + route.query.trim()
        } else if (view === 14) {
            Object.assign(route, pages.sourcePage.route())
            route.label = sourceVM.label
            if (route.query.trim()) route.label += " · " + route.query.trim()
        }
        // A source's page is a page of its own in history, so Back from one
        // lands on the library search it was taken from.
        route.key = view + ":" + route.entityId + ":"
            + (route.libraryMode === undefined ? "" : route.libraryMode) + (route.source || "")
        return route
    }

    // Puts what a route is about into the page's model. A record that has gone
    // leaves the page on the one it had, and says so unless `quiet`.
    function load(route, quiet) {
        const view = route.view
        const id = route.entityId || 0
        const model = modelOf(view) || (view === 3 && id > 0 ? playlistTracksVM : null)
        if (model) {
            const old = entityOf(view)
            const there = () => view === 7 ? editVM.hasTrack : view === 3 ? playlistTracksVM.hasPlaylist
                : view < 11 ? artistVM.hasArtist : albumVM.hasAlbum
            if (old !== id || !there()) model.load(id)
            if (!there()) {
                if (old > 0 && old !== id) model.load(old)
                if (!quiet) navigationFailed("This item is no longer in your library")
                return false
            }
            if (view > 10 && albumTracksVM.albumId !== id) albumTracksVM.load(id)
        }
        if (view === 2 && route.query !== undefined) pages.searchPage.restore(route)
        if (view === 14 && route.source !== undefined) pages.sourcePage.restore(route)
        return true
    }

    // ---------------------------------------------------------- going places
    //
    // `then` runs once the page is up, which can be after unsaved edits have been
    // asked about, and not at all if they are kept.

    function go(index, then) {
        const route = { view: index }
        if (index === 3 || modelOf(index)) route.entityId = entityOf(index)
        if (index === 4) route.libraryMode = Session.libraryMode
        routes.navigate(route, { then: then })
    }
    function navigate(route) { routes.navigate(route) }
    function goLibrary(mode) { navigate({ view: 4, libraryMode: mode }) }
    function openDetails() { selectTab(Workspace.detailsView) }
    function selectTab(view, mode) { routes.selectTab(view, mode) }
    function step(by) { routes.step(by) }

    function editTrack(id) { if (id > 0) navigate({ view: 7, entityId: id }) }
    function openArtist(id) { if (id > 0) navigate({ view: 9, entityId: id }) }
    function editArtist(id) { if (id > 0) navigate({ view: 10, entityId: id }) }
    function openAlbum(id) { if (id > 0) navigate({ view: 11, entityId: id }) }
    function editAlbum(id) { if (id > 0) navigate({ view: 12, entityId: id }) }
    function openPlaylist(id) { if (id > 0) navigate({ view: 3, entityId: id }) }

    function openSettings(tab) { go(5, () => pages.settingsView.openTab(tab)) }
    // Send the user to the backing-track workbench with a batch loaded.
    function generateBackingFor(ids) {
        if (ids && ids.length > 0) go(6, () => backingVM.enqueue(ids))
    }

    // Done with a page that was opened from another one.
    function leave(view) { routes.leave(view) }
    // An editor's back arrow, which is leaving its edits behind: staged changes
    // would be stranded in the view model. Ask first.
    function leaveEditor(view) {
        const model = modelOf(view)
        if (!model.isDirty) leave(view)
        else discardRequested(() => { model.revert(); leave(view) })
    }

    // Typing in the search box searches the library — from any page, and from
    // a source's page too, which typing leaves. That it is always the library
    // is the point: there is no state of the window in which the same
    // keystrokes search somewhere else.
    function typeSearch(text) {
        live.search()
        pages.searchPage.editQuery(text)
    }
    function submitSearch(text) {
        // Enter on a source's page, with the text it already answers: nothing
        // was asked, so nothing moves. Only typing leaves it.
        if (shows("source") && !shows("search") && text.trim() === sourceVM.query.trim()) return
        typeSearch(text)
        pages.searchPage.submitQuery(text)
        // The results may be in another window. Typing leaves the keyboard here, and Enter
        // is done with the search box.
        const at = workspace?.panelOf("search")
        if (at && workspace.windowOf(at) !== "main") workspace.reveal(at)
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

    PageCatalog {
        id: pages
        anchors.fill: parent
        content: scope
    }

    // Transport keys, and the keyboard half of deselecting. These are on
    // the focus scope, not global shortcuts, so a focused text field
    // consumes them first — which for Escape is the point: it clears the
    // field it is typed in and only reaches the page once that field is
    // already empty.
    //
    // A retime session borrows four of these keys for as long as it runs.
    // It is the one moment in the application where a transport key is not
    // a transport key, and it belongs here rather than in LyricsPane
    // because a field the user is typing in still has to win first — which
    // is exactly what putting it on the focus scope buys.
    //
    // Only while the lines can be seen. A session outlives being hidden, and a
    // space bar that stamps lines nobody is looking at is just a broken one.
    readonly property bool retiming: lyricVM.is_retiming
                                     && pages.lyrics.visible

    // Ctrl+S means save to anyone who is editing, so shuffle stays off it then.
    function editorOpen() {
        return Workspace.editing.some(shows) || (pages.lyrics.editing && pages.lyrics.visible)
    }

    Keys.onPressed: function (event) {
        if (event.modifiers === Qt.ControlModifier
                && (event.key === Qt.Key_R || event.key === Qt.Key_S && !editorOpen())) {
            // Holding the key down is one press, not a flicker.
            if (!event.isAutoRepeat) {
                if (event.key === Qt.Key_S) playerVM.toggleShuffle()
                else playerVM.cycleRepeatMode()
            }
            event.accepted = true
            return
        }
        switch (event.key) {
        case Qt.Key_Escape:
            if (scope.retiming)
                lyricVM.cancelRetime()
            else
                TrackSelection.clear()
            event.accepted = true; break
        case Qt.Key_Space:
            if (scope.retiming)
                lyricVM.markLine()
            else
                playerVM.toggle_playback()
            event.accepted = true; break
        case Qt.Key_Backspace:
            if (scope.retiming) {
                lyricVM.undoMark(); event.accepted = true
            }
            break
        case Qt.Key_Return:
        case Qt.Key_Enter:
            if (scope.retiming) {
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
