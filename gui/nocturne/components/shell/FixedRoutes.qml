import QtQuick
import Nocturne

// Navigation for the recovery shell, which has one page on screen at a time.
// This is the whole of the router from before live workspaces. It is here for
// `--fixed-shell` and a failed Quilt import, and goes when FixedShell does.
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
QtObject {
    id: fixed
    required property var content
    required property var pages
    readonly property NavigationHistory history: NavigationHistory { objectName: "navigationHistory" }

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
    // The page each Library tab was last left on, so going back to the tab
    // finds it as you left it — as the Playlists tab always has, by keeping
    // its open playlist. A view index only: the entity is whichever one the
    // tab's shared view model has loaded. Session-only.
    property var tabTops: ({})
    // Where finishing on a workbench returns to. Never a workbench itself.
    property int previousViewIndex: 0
    readonly property var workbenchViews: [6, 8]

    // The sidebar entry that is lit.
    readonly property int tab: tabRootOf(content.viewIndex)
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
        var playlist = route.entityId !== undefined ? route.entityId : pages.playlistsPage.openId
        return playlist > 0 ? 1 : 0
    }
    function pageLoaded(view) {
        if (view === 7) return editVM.hasTrack
        if (view === 9 || view === 10) return artistVM.hasArtist
        if (view === 11 || view === 12) return albumVM.hasAlbum
        if (view === 14) return sourceVM.source !== ""
        return true
    }
    function here() { return content.describe(content.viewIndex, Theme.prefs.libraryMode) }

    // Choosing the tab you are on takes you to its root, the way a tab bar
    // does; choosing another returns to the page you left it on, if that page
    // still has something to show.
    function selectTab(view, mode) {
        if (view === 4 && mode === undefined) mode = Theme.prefs.libraryMode
        var root = { view: view, entityId: 0 }
        if (view === 4) root.libraryMode = mode
        var key = tabKeyOf(root)
        if (key === tabKeyOf({ view: content.viewIndex })) {
            navigate(root)
        } else if (view === 3) {
            content.go(3)
        } else {
            var top = tabTops[key]
            if (top !== undefined && top !== view && pageLoaded(top)) content.go(top)
            else navigate(root)
        }
    }

    // The back arrow on a page inside a tab: one level up, in the same tab.
    // An editor whose record was split or deleted has no page to go up to.
    function leave(view) {
        if (workbenchViews.includes(view)) content.go(previousViewIndex)
        else if (view === 3) navigate({ view: 3, entityId: 0 })
        else if (view === 14) content.go(2)
        else if (view === 15) content.go(13)
        else if (view === 10 && artistVM.hasArtist) content.go(9)
        else if (view === 12 && albumVM.hasAlbum) content.go(11)
        else if (tabPages[view]) content.goLibrary(tabPages[view].mode)
    }
    function step(by) { visit(history.cursor + by) }
    function visit(index) {
        if (index >= 0 && index < history.entries.length) navigate(history.entries[index], { index: index })
    }
    function remember() { history.update(here()) }

    // `index` is the history entry being gone back to, and `approved` says the
    // staged edits in the way may go.
    function navigate(route, how) {
        const index = how?.index ?? -1
        var entityId = route.entityId || 0
        var trackChange = route.view === 7 && editVM.trackId !== entityId
        var artistChange = (route.view === 9 || route.view === 10)
            && artistVM.artistId !== entityId
        var albumChange = (route.view === 11 || route.view === 12)
            && albumVM.albumId !== entityId
        var oldPlaylistId = Math.max(0, pages.playlistsPage.openId)
        var playlistChange = route.view === 3 && route.entityId !== undefined
            && oldPlaylistId !== entityId
        if (index < 0 && route.view === content.viewIndex
            && !trackChange && !artistChange && !albumChange && !playlistChange
            && (route.libraryMode === undefined || route.libraryMode === Theme.prefs.libraryMode)
            && route.query === undefined) return
        if (!how?.approved && ((trackChange && editVM.isDirty)
            || (artistChange && artistVM.isDirty) || (albumChange && albumVM.isDirty))) {
            content.replaceRequested(() => navigate(route, { index: index, approved: true }))
            return
        }
        var oldRoute = here()
        var oldTab = tabKeyOf(oldRoute)
        var oldDepth = depthOf(oldRoute)
        // A removed history item must not empty the profile we were on.
        if (!content.load(route)) return
        if (route.view === 4 && route.libraryMode !== undefined)
            Theme.prefs.libraryMode = route.libraryMode

        var newTab = tabKeyOf(route)
        var newDepth = depthOf(route)
        content.navDirection = newTab !== oldTab ? 0
                     : newDepth > oldDepth ? 1 : newDepth < oldDepth ? -1 : 0
        pages.playlistsPage.stackDirection = content.navDirection
        if (playlistChange) {
            if (entityId > 0) pages.playlistsPage.open(entityId)
            else pages.playlistsPage.back()
        }
        if (route.view !== content.viewIndex) {
            if (workbenchViews.indexOf(content.viewIndex) < 0) previousViewIndex = content.viewIndex
            sidebarVM.setSelection([])
            content.viewIndex = route.view
            // A page inside a tab is saved as the tab: it needs an entity to
            // show, and only the root can be restored from a number.
            Theme.prefs.navIndex = tabRootOf(route.view)
        }
        // After the switch, so the Library behind the page — no longer the
        // one on screen — changes face without refreshing a wall nobody sees.
        var page = tabPages[route.view]
        if (page && page.mode !== undefined) Theme.prefs.libraryMode = page.mode
        if (route.view === 4 || (page && page.root === 4)) tabTops[newTab] = route.view
        history.update(oldRoute)
        if (index >= 0) {
            history.cursor = index
            history.update(here())
        } else history.push(here())
    }
}
