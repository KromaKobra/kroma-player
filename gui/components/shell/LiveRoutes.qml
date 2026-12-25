import QtQuick
import Kroma.Library 1.0
import App
import "../docking/Layouts.js" as Layouts
import "../docking/Panels.js" as Panels
import "../docking/Workspace.js" as Workspace

// Going places. A click, a link, Back and a record that has gone all end in open(),
// which puts a page in a panel. Which panel is DockShell.target()'s to say. Nothing here
// opens, closes or moves one, except that Back and Forward ask it to.
//
// The editor is not a page. An entry of a panel's history says whether it was over the page,
// and open() shows and hides it on the way. Editing knows where it is and what is in it.
//
// Panels are named by their id ("panel-2") and pages by their key ("album"). Most pages
// exist once, so asking for one that is on screen shows it where it is. Artists, albums
// and playlists do not: the full page has one, and BrowsePage makes as many more as are
// needed. `destinationIn` decides between them.
QtObject {
    id: live
    required property var content
    required property var pages
    readonly property var dock: content.workspace
    // The page a command came from, or "" for the window: the sidebar, a
    // shortcut, the player. See RouteScope.from().
    property string origin: ""
    // The window it came from, if that is no page and not in the main one either.
    property string windowId: ""
    readonly property string asked: dock?.windowOf(dock.panelOf(origin)) || windowId || "main"

    readonly property QtObject editing: Editing { routes: live }
    readonly property Pointer pointer: Pointer { }
    readonly property NavigationHistory nowhere: NavigationHistory { }

    function trail(id) { return dock.panel(id)?.history ?? nowhere }
    // What a panel shows, as its history keeps it. `base` is the page's own key, with the
    // editor over it or without.
    function entry(id) {
        const now = describe(dock.shows[id])
        if (!now) return null
        now.base = now.key
        return editing.panel === id ? editing.over(now) : now
    }
    // A history entry is brought up to date as its page is left.
    function keep(id) {
        const now = entry(id)
        if (now) trail(id).update(now)
    }
    function describe(page) {
        const extra = dock.browserAt(page)
        if (extra) return extra.route()
        const at = Workspace.viewOf(page)
        return at ? content.describe(at.view, at.libraryMode) : null
    }

    // The main window's idea of where it is follows the panel in use, if that is there.
    readonly property Connections _following: Connections {
        target: live.dock
        function onInUseChanged() { live.report() }
    }
    property int tab: 13
    function report() {
        const page = dock.shows[dock.inUse]
        const at = dock.ready && dock.order.includes(dock.inUse) ? describe(page) : null
        if (!at) return
        content.report(at.view)
        const root = Workspace.viewOf(Workspace.collection(dock.browserAt(page)?.kind ?? page))
        tab = root.view
        // One of a plugin's has another number the next time.
        if (!Workspace.isPlugins(page)) Session.navIndex = root.view
        if (root.libraryMode !== undefined) Session.libraryMode = root.libraryMode
    }

    // ------------------------------------------------------------ what shows what

    function record(route) {
        return route.entityId > 0 ? Workspace.kindOf(route.view) : ""
    }
    function pageOf(route) {
        return Workspace.destination(route.view, route.libraryMode ?? Session.libraryMode)
    }
    function entityIn(page) {
        return dock.browserAt(page)?.entity ?? content.entityOf(Workspace.viewOf(page)?.view ?? -1)
    }
    // The panel that has a page already, or "". A search is the same page whatever it is
    // for. The list of playlists is not the playlist that is open there.
    function holding(route) {
        const page = pageOf(route), kind = record(route)
        const there = dock.panelOf(page)
        if (!kind) return page === "playlists" && entityIn(page) > 0 ? "" : there
        if (there && entityIn(page) === route.entityId) return there
        return route.full ? "" : dock.panelOf(dock.browsers.find(one => one.kind === kind
            && one.entity === route.entityId)?.key)
    }
    function elsewhere(route, id) {
        const there = holding(route)
        return !!there && there !== id
    }
    // Whether a pinned record is in front of the user somewhere.
    function onScreen(kind, id) {
        const page = kind === "playlist" ? "playlists" : kind
        return !!dock.panelOf(page) && entityIn(page) === id || dock.browsers.some(one => one.kind === kind && one.entity === id && dock.panelOf(one.key))
    }
    // Which page shows a route in a panel that has `slot` now, or "" for a new one.
    // `full` asks for the page that can also repair and reorder.
    function destinationIn(slot, route) {
        const page = pageOf(route)
        if (!record(route) || route.full) return page
        if (dock.browserAt(slot)) return slot
        return dock.panelOf(page) && page !== slot ? "" : page
    }

    // -------------------------------------------------------------------- opening

    // Where a route would open, as {panel, why}.
    function destination(route) {
        return dock.target(pageOf(route), dock.panelOf(origin), holding(route), asked)
    }
    // `how` may have `then`, for once the page is up, and `locate`, to point out a panel
    // that had it already.
    function navigate(route, how) {
        const to = destination(route)
        if (to.why !== "here" || !settledAt(route, to.panel)) return open(to.panel, route, how)
        // For the window's own controls, asking for the page an editor is over closes that.
        // A link from another page only points the page out, if any of it can be seen.
        if (editing.panel === to.panel && (editing.covered || !origin)) return editing.close(how?.then)
        dock.reveal(to.panel)
        if (Object.keys(dock.shows).length > 1) {
            const pane = dock.panel(to.panel)
            if (how?.locate) pointer.centerOn(pane)
            pane.chrome.highlight()
        }
        report()
        if (how?.then) how.then()
        return true
    }
    // Whether the panel that has a page also has what the route asks of it: a search may
    // be for something else.
    function settledAt(route, id) {
        return !!record(route) || (route.query === undefined && entityIn(dock.shows[id]) === (route.entityId ?? 0))
    }

    // Puts a page in a panel, over the one it has. True once it is there. It is not
    // while there are unsaved edits to ask about, and the answer comes back through here.
    // `how` may have
    //   index     the entry of the panel's history this is, for Back and Forward
    //   quiet     says nothing about a record that has gone
    //   unasked   leaves unsaved edits where they are, for coming back to, and goes
    //             without the editor if it is in use elsewhere or its record has gone
    //   silently  leaves the keyboard where it is
    //   gone      the page before this one is not to be remembered
    //   put       someone chose this panel for it
    function open(id, route, how) {
        if (!dock.holds(id)) return false
        let want = route.editing ?? null
        const had = want && { kind: want.kind, id: editing.record(want.kind).id }
        if (how?.unasked) {
            if (want && !(editing.free(id, want) && editing.load(want))) want = null
        } else if (editing.asks(id, want, () => open(id, route, how))) return false
        const slot = dock.shows[id]
        let page = destinationIn(slot, route)
        // With the editor or without, the same page stays as it is.
        const stays = page === slot && !!route.base && route.base === entry(id).base
        const extra = dock.browserAt(page)
        if (!claim(page, slot)) return false
        if (!how?.gone) keep(id)
        // Both the page and what is edited have to be there before either is shown.
        if (want && !how?.unasked && !((stays || exists(route)) && editing.load(want))) {
            if (!how?.quiet) content.navigationFailed("This item is no longer in your library")
            page = ""
        } else if (stays) { }
        else if (extra) extra.show(route)
        else if (!page) page = dock.make(record(route), route.entityId, route.place, how?.quiet)?.key ?? ""
        else if (!settle(route, how?.quiet)) page = ""
        if (!page || !dock.show(id, page, stays)) {
            if (had?.id) editing.load(had)
            // Back to something that has been deleted takes it out of the history.
            if (how?.index >= 0) trail(id).drop(how.index)
            return false
        }
        const left = want && editing.panel !== id ? editing.panel : ""
        if (want) editing.show(id, want.kind)
        else if (editing.panel === id) editing.putAway()
        if (left) part(left)
        const own = trail(id)
        if (how?.index >= 0 && how.index < own.entries.length) {
            own.go(how.index, ++steps)
            keep(id)
        } else {
            own.push(entry(id), ++steps)
            // Somewhere new, so there is no Forward in that window. A new panel has only
            // got its first page, and a deleted record is not a step anyone took.
            if (own.canGoBack && !how?.gone) branch(dock.windowOf(id))
        }
        if (how?.put) dock.put(id, page)
        if (!how?.silently) dock.reveal(id)
        if (dock.inUse === id) report()
        if (how?.then) how.then()
        return true
    }
    // Opens the editor over the page a command came from, or else the one in use.
    function edit(kind, id) {
        const space = dock.spaceBy(asked) ?? dock.main
        const panel = dock.panelOf(origin) || (space.order.includes(dock.inUse) ? dock.inUse : dock.latest(space))
        const ready = () => editing.sheet.takeKeys()
        if (editing.panel === panel && editing.kind === kind) return editing.move(id, undefined, ready)
        return open(panel, Object.assign(entry(panel), { editing: { kind: kind, id: id } }), { then: ready })
    }
    // The editor has gone from a panel, which is not a step that was taken there. Its entry
    // is the page's again.
    function part(id) {
        const own = trail(id)
        if (own.entries[own.cursor - 1]?.key === own.entries[own.cursor].base) own.drop(own.cursor)
        if (!missing(dock.shows[id])) keep(id)
    }

    function settle(route, quiet) {
        if (!dock.exists(pageOf(route)) || !content.load(route, quiet)) return false
        if (route.view === 3 && route.entityId !== undefined) {
            if (route.entityId > 0) pages.playlistsPage.open(route.entityId)
            else pages.playlistsPage.back()
        }
        return true
    }
    // A playlist that is open is handed a page of its own before its page goes to the
    // collection somewhere else.
    function claim(page, slot) {
        return page !== "playlists" || page === slot || !dock.panelOf(page) || entityIn(page) <= 0 || detach(page)
    }
    function detach(page) {
        const id = dock.panelOf(page)
        const made = dock.make(Workspace.kindOf(Workspace.records[page]), entityIn(page), pages[page + "Page"].table.place())
        return !!made && dock.show(id, made.key, true)
    }

    // ----------------------------------------------------------- Back and Forward
    //
    // One of each for every window. Back takes back the last step there, and Forward does
    // the last one taken back again. A step is a page change, in whichever panel it was, or
    // closing a panel. Each panel keeps where it has been and takes that along to another
    // window, the ones that were closed are in a list here, and every step has a number, so
    // the latest is the highest. A panel that is closed is not asked about its pages.
    // Closing a whole window is a step of the main one. Anything else that happens to the
    // panels is for DockShell.undo(). Without a window these are about the main one.

    property int steps: 0

    // What Back (-1) and Forward (1) do next, or null: {panel, index, when, label} for a
    // page, and what DockShell.trace() says with {when, does} for panels.
    readonly property var back: turn(-1)
    readonly property var forward: turn(1)
    function turn(by, windowId) {
        const page = panelsIn(windowId).map(id => way(by, id, 1)[0])
            .reduce((last, one) => one && (!last || one.when > last.when) ? one : last, null)
        const place = places(by, windowId, 1)[0]
        return place && (!page || place.when > page.when) ? place : page
    }
    // Everything that can be gone through that way, the next first.
    function ways(by, windowId) {
        return [].concat(...panelsIn(windowId).map(id => way(by, id)), places(by, windowId)).sort((a, b) => b.when - a.when)
    }
    function panelsIn(windowId) {
        return Object.keys(dock?.shows ?? {}).filter(id => dock.windowOf(id) === (windowId ?? "main"))
    }
    // What a step is, to go after "Back" or "Forward".
    function words(step) {
        return !step ? "" : step.does ? ": " + step.does.toLowerCase() + " " + step.label : " to " + step.label
    }

    // The panels someone closed, for Back to open again, and the ones it has, for Forward
    // to close. Several that closed together are one of them. The latest is last.
    property var closed: []
    property var reopened: []
    // The window whose step one of them is. It is the main one's once its own has gone and
    // Back cannot bring that back.
    function windowFor(one) {
        return dock.spaceBy(one.window) || closed.some(other => other.apart?.id === one.window) ? one.window : "main"
    }
    // The next first. One there is no room for is passed over, and so is one that is open
    // or closed already. `most` is how many to look for.
    function places(by, windowId, most) {
        const found = []
        for (const one of (by < 0 ? closed : reopened).slice().reverse()) {
            if (found.length === most) break
            if (windowFor(one) !== (windowId ?? "main")) continue
            if (by < 0 ? dock.returning(one) : dock.canClose(one.panels))
                found.push(by < 0 ? one : Object.assign({}, one, { label: dock.titlesOf(one.panels) }))
        }
        return found
    }
    // Panels are about to close. Like going somewhere new, unless Forward does it.
    function shut(was, forward) {
        const other = one => !one.panels.some(id => was.panels.includes(id))
        if (!forward) branch(was.window)
        reopened = reopened.filter(other)
        closed = closed.filter(other)
            .concat([Object.assign({}, was, { when: ++steps, does: "Reopen" })]).slice(-20)
    }
    // Leaves nothing to go forward to, in any panel of a window.
    function branch(windowId) {
        panelsIn(windowId).forEach(id => trail(id).branch())
        dock.branch(windowId)
        if (reopened.length) reopened = reopened.filter(one => windowFor(one) !== windowId)
    }
    // Other panels have taken the place of these.
    function forgetClosed() {
        closed = []
        reopened = []
    }
    // Undo has opened or closed panels.
    function recount() {
        const gone = one => !one.panels.some(dock.holds)
        closed = closed.filter(gone).concat(reopened.filter(gone).map(one => Object.assign({}, one, { does: "Reopen" })))
        reopened = reopened.filter(one => one.panels.every(dock.holds))
    }
    // The same in one panel. A page that is on screen somewhere else is passed over, or
    // it would be taken from there. So are one that is gone and the page the panel has already. `most` is how
    // many to look for.
    function way(by, id, most) {
        const own = trail(id), found = []
        let key = own.entries[own.cursor]?.key, when = -1
        for (let at = own.cursor + by; own.entries[at] && found.length !== most; at += by) {
            const one = own.entries[at]
            // The step that led here from there, or that led back from it.
            when = Math.max(when, by < 0 ? own.entries[at + 1].when : one.when)
            if (one.key === key || elsewhere(one, id) || !dock.exists(pageOf(one))) continue
            found.push({ panel: id, index: at, when: when, label: one.label })
            key = one.key
            when = -1
        }
        return found
    }
    // One step. Past anything that has been deleted since. False when there is none, or
    // there are unsaved edits to ask about.
    function step(by, windowId) {
        for (let next = turn(by, windowId); next; next = turn(by, windowId)) {
            if (next.does && by > 0) return dock.closePlaces(next.panels, { to: next.to, forward: true })
            if (next.does) {
                if (dock.busy) return false
                const done = dock.reopen(next)
                closed = closed.filter(one => one.when !== next.when)
                if (!done) continue
                reopened = reopened.concat([Object.assign({}, next, { when: ++steps, does: "Close" })])
                return true
            }
            const own = trail(next.panel), before = own.entries.length
            if (open(next.panel, own.entries[next.index], { index: next.index, quiet: true })) {
                if (dock.spaceOf(next.panel).order.length > 1) dock.panel(next.panel).chrome.highlight()
                return true
            }
            if (own.entries.length === before) return false
        }
        return false
    }
    // As many steps as it takes to get to one of the `ways()`.
    function jump(by, to, windowId) {
        const ahead = () => ways(by, windowId).some(one => to.does ? one.does && one.when === to.when
                                                         : one.panel === to.panel && one.index === to.index)
        while (ahead() && step(by, windowId)) { }
    }

    // ------------------------------------------------------------- done with a page

    // What a panel shows when it has no page to show, as {route, index}: the one before
    // it that is still there, or else the collection the record was in, or else the next
    // page nobody can see. Never nothing.
    function fallback(id) {
        const own = trail(id), page = dock.shows[id], base = own.entries[own.cursor]?.base
        for (let at = own.cursor - 1; at >= 0; --at)
            if (own.entries[at].base !== base && !elsewhere(own.entries[at], id) && exists(own.entries[at])) return { route: own.entries[at], index: at }
        const up = Workspace.collection(dock.browserAt(page)?.kind ?? page)
        const next = up !== page && !dock.panelOf(up) || page === "playlists" ? up
            : Panels.filler(Object.values(dock.shows))
        return { route: Workspace.routeTo(next), index: -1 }
    }
    // What is left in the place of a panel that goes to another window and was the only one
    // here: the page before it that is still there and on no other panel, or else Home.
    function behind(id) {
        const own = trail(id)
        for (let at = own.cursor - 1; at >= 0; --at)
            if (!holding(own.entries[at]) && exists(own.entries[at])) return Object.assign({}, own.entries[at], { editing: null })
        return Workspace.routeTo(dock.panelOf("home") ? Panels.filler(Object.values(dock.shows)) : "home")
    }
    readonly property Component _artist: Component { LibraryArtist { } }
    readonly property Component _album: Component { LibraryAlbum { } }
    function exists(route) {
        const kind = record(route), id = route.entityId
        if (!kind) return dock.exists(pageOf(route))
        if (kind === "playlist") return playlistsVM.playlistList().some(one => one.playlistId === id)
        const one = kind === "artist" ? _artist.createObject(live, { artistId: id }) : _album.createObject(live, { albumId: id })
        const found = kind === "artist" ? one.hasArtist : one.hasAlbum
        one.destroy()
        return found
    }
    // Leaves the page a panel has for the one it falls back to. `gone` is for a record
    // that no longer exists, which is not kept for Forward either.
    function retreat(id, gone) {
        const own = trail(id), base = own.entries[own.cursor]?.base
        if (dock.shows[id] === "playlists") pages.playlistsPage.back()
        for (;;) {
            const next = fallback(id), before = own.entries.length
            const how = { index: next.index, quiet: true, unasked: true, silently: dock.inUse !== id, gone: gone }
            if (open(id, next.route, how)) break
            if (own.entries.length === before) return false
        }
        if (gone) for (let at = own.entries.length - 1; at >= 0; --at)
            if (at !== own.cursor && own.entries[at].base === base) own.drop(at)
        return true
    }
    // A page says it is done. The panel stays, with something else in it.
    function leave(view) {
        const id = dock.panelOf(origin) || dock.panelOf(pageOf({ view: view }))
        if (id && !guard([id], () => retreat(id))) retreat(id)
    }

    // The panels whose record has been deleted, or whose page was a plugin's that is off now.
    // They are looked at once everything that follows from it is done, since a page may have
    // been moved on by then.
    readonly property var bereft: Object.keys(dock?.shows ?? {}).filter(id => missing(dock.shows[id]))
    onBereftChanged: if (bereft.length) Qt.callLater(comfort)
    function missing(page) {
        const extra = dock.browserAt(page)
        if (extra) return !extra.exists
        if (!dock.exists(page)) return true
        return page in Workspace.records && page !== "playlists" ? !content.hasRecord(Workspace.records[page])
            : page === "source" ? !sourceVM.source
            : page === "playlists" ? pages.playlistsPage.openId > 0 && !playlistTracksVM.hasPlaylist : false
    }
    function comfort() {
        if (!dock?.ready) return
        if (editing.orphaned) {
            const id = editing.panel, farewell = editing.farewell
            editing.putAway()
            part(id)
            if (farewell) content.noted(farewell)
            else content.navigationFailed("This item is no longer in your library")
        }
        editing.farewell = ""
        bereft.forEach(id => retreat(id, true))
    }

    // -------------------------------------------------------------- the window's

    function selectTab(view, mode) { navigate({ view: view, libraryMode: mode, entityId: 0 }) }

    // Puts the search page up for what is being typed, which must not stop for a
    // question. An editor that would cover the results is put away with what is in it, and
    // Back returns to it.
    function search() {
        const id = dock.panelOf("search"), how = { unasked: true, silently: true }
        if (!id) open(destination({ view: 2 }).panel, { view: 2 }, how)
        else if (editing.panel === id && editing.covered) open(id, Object.assign(entry(id), { editing: null }), how)
        dock.quietly(() => dock.use(dock.panelOf("search")))
    }

    // Asks before panels go that the editor is in, if there are unsaved edits. True when it did.
    function guard(ids, proceed) {
        if (ids.includes(editing.panel)) editing.commit()
        return editing.dirty && ids.includes(editing.panel) && editing.ask(editing.kind, proceed, dock.windowOf(editing.panel))
    }

    // --------------------------------------------------------------- the session

    // What the single pages are showing, to bring back with the layout.
    function descriptors() {
        const found = {}
        for (const page in Workspace.records)
            if (dock.panelOf(page) && entityIn(page) > 0)
                found[page] = { view: Workspace.records[page], entityId: entityIn(page) }
        if (dock.panelOf("source") && sourceVM.source)
            found.source = { view: 14, source: sourceVM.source, query: sourceVM.query }
        return found
    }

    // As a saved layout opens. What the pages need is loaded, and one whose record has
    // been deleted since gives way to its collection.
    function prepare(state) {
        const gone = {}
        for (const id in state.shows) {
            const page = state.shows[id]
            const view = Workspace.records[page], route = state.routes[page]
            const extra = dock.browserAt(page)
            if (extra) {
                if (!extra.exists) gone[page] = Workspace.collection(extra.kind)
                if (extra.kind === "playlist" && gone[page]) pages.playlistsPage.back()
            } else if (!dock.exists(page)) {
                gone[page] = Panels.filler(Object.values(state.shows))
            } else if (page === "source") {
                if (route) pages.sourcePage.reopen(route)
                if (!sourceVM.source) gone.source = "search"
            } else if (view === 3) {
                if (route && content.load(route, true)) pages.playlistsPage.open(route.entityId)
                else pages.playlistsPage.back()
            } else if (view !== undefined) {
                if (route ? !content.load(route, true) : !content.hasRecord(view)) gone[page] = Workspace.collection(page)
            }
        }
        return Layouts.refill(state, gone)
    }
    // And after. A new panel starts a history where it is, and any other goes on. One that
    // `returns` was closed with the editor in it, maybe, and has it again.
    function seed(id, returns) {
        const own = trail(id), was = own.entries[own.cursor]
        const same = was?.base === describe(dock.shows[id])?.key
        // The editor was over the page that was here.
        if (editing.panel === id && !same) editing.putAway()
        if (returns && same && was.editing && editing.free(id, was.editing) && editing.load(was.editing))
            editing.show(id, was.editing.kind)
        const now = entry(id)
        if (!now) return
        if (own.cursor < 0) own.push(now, steps)
        else own.update(now)
    }
    // Finds a panel that undo or Back has brought back the page it had, or the latest one
    // before that which is not on screen somewhere else by now.
    function regain(id) {
        const own = trail(id)
        for (let at = own.cursor; at >= 0; --at) {
            if (elsewhere(own.entries[at], id)) continue
            if (open(id, own.entries[at], { index: at, quiet: true, unasked: true, silently: true, gone: true })) return
        }
        if (dock.shows[id]) own.push(entry(id), steps)
        else open(id, Workspace.routeTo(Panels.filler(Object.values(dock.shows))), { unasked: true, silently: true, gone: true })
    }
}
