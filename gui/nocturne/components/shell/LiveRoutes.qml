import QtQuick
import Nocturne
import "../docking/Workspace.js" as Workspace

// Navigation for live workspaces, where every page is a panel of its own and
// none of them is the main one. Nothing here is moved about: it says which panel
// shows a route and what that panel's history becomes, and DockShell places it.
//
// A panel has a history, and going somewhere in it stays in it. A page that
// takes another's place carries on its history, so Back undoes the step and not
// the layout. A page opened beside the others starts one.
//
// Most pages exist once, so asking for one that is open shows it where it is.
// Artists, albums and playlists do not: the full page has one, with a model it
// shares with the editor, and BrowsePanel makes as many more as are needed.
// `destinationIn` is where that is decided.
QtObject {
    id: live
    required property var content
    required property var pages
    readonly property var dock: content.workspace
    // The view a command came from, or "" for the window: the sidebar, a
    // shortcut, the player. See RouteScope.from().
    property string origin: ""

    readonly property NavigationHistory nowhere: NavigationHistory { }
    readonly property NavigationHistory history: dock?.panel(dock.inUse)?.history ?? nowhere

    function trail(id) { return dock.panel(id)?.history ?? nowhere }
    function step(by) { visitIn(dock.inUse, history.cursor + by) }
    function visit(index) { visitIn(dock.inUse, index) }
    function remember() { keep(dock.inUse) }
    // A history entry is brought up to date as its page is left.
    function keep(id) {
        const now = describe(id)
        if (now) trail(id).update(now)
    }
    function describe(id) {
        const browser = dock.browserAt(id)
        if (browser) return browser.route()
        const at = Workspace.viewOf(id)
        return at ? content.describe(at.view, at.libraryMode) : null
    }

    // The window's idea of where it is follows the view in use. The recovery
    // shell starts from what is kept here.
    readonly property Connections _following: Connections {
        target: live.dock
        function onInUseChanged() { live.report() }
    }
    property int tab: 13
    function report() {
        const at = dock.ready ? describe(dock.inUse) : null
        if (!at) return
        content.report(at.view)
        const root = Workspace.viewOf(Workspace.collection(dock.browserAt(dock.inUse)?.kind ?? dock.inUse))
        tab = Theme.prefs.navIndex = root.view
        if (root.libraryMode !== undefined) Theme.prefs.libraryMode = root.libraryMode
    }

    // ------------------------------------------------------------ what shows what

    function record(route) {
        return route.entityId > 0 ? Workspace.kindOf(route.view) : ""
    }
    function pageOf(route) {
        return Workspace.destination(route.view, route.libraryMode ?? Theme.prefs.libraryMode)
    }
    function entityIn(id) {
        return dock.browserAt(id)?.entity ?? content.entityOf(Workspace.viewOf(id)?.view ?? -1)
    }
    // The view that is open and has this, or "".
    function showing(route) {
        const id = pageOf(route), kind = record(route)
        if (dock.isOpen(id) && (!kind || entityIn(id) === route.entityId)) return id
        return kind && dock.browsers.find(one => one.isOpen && one.kind === kind
            && one.entity === route.entityId)?.panelId || ""
    }
    // Whether a pinned record is in front of the user somewhere.
    function onScreen(kind, id) {
        return [kind === "playlist" ? "playlists" : kind, Workspace.editors[kind]]
                .some(one => dock.panel(one)?.visible && entityIn(one) === id)
            || dock.browsers.some(one => one.visible && one.kind === kind && one.entity === id)
    }
    // Which panel shows a route in the place of `slot`, or "" for a new one.
    // `full` asks for the page that can also repair and reorder.
    function destinationIn(slot, route) {
        const id = pageOf(route)
        if (!record(route) || route.full) return id
        if (dock.browserAt(slot)) return slot
        if (dock.isOpen(id) && id !== slot) return ""
        const editor = Workspace.editors[id]
        const held = editor && (content.modelOf(route.view).isDirty || (dock.isOpen(editor) && editor !== slot))
        return held && entityIn(id) !== route.entityId ? "" : id
    }

    // ------------------------------------------------------------------- moving

    // Something DockShell can place. `id` is set for a view that is only being
    // moved. Otherwise `open` makes the page ready once its place is settled, so
    // a placement that is given up has touched nothing.
    function action(route, how) {
        const id = pageOf(route)
        const pane = dock.panel(id)
        return {
            id: how?.move ? showing(route) : "",
            title: route.title || Workspace.titles[Workspace.routes.indexOf(id)],
            size: { minimumWidth: pane.minimumWidth, minimumHeight: pane.minimumHeight },
            at: slot => destinationIn(slot, route),
            open: (slot, again) => open(slot, route, how, again),
            done: (at, slot, fresh) => arrive(at, slot, fresh, how)
        }
    }
    function open(slot, route, how, again) {
        keep(slot)
        const id = destinationIn(slot, route)
        const browser = dock.browserAt(id)
        if (browser) {
            browser.show(route)
            return id
        }
        if (!id) return dock.make(record(route), route.entityId, route.place, how?.quiet)?.panelId ?? forget(slot, how)
        if (!claim(id, slot, route, again)) return ""
        return settle(route, how?.quiet) ? id : forget(slot, how)
    }
    // Back to something that has been deleted takes it out of the history.
    function forget(slot, how) {
        if (how?.index >= 0) trail(slot).drop(how.index)
        return ""
    }
    function settle(route, quiet) {
        if (!content.load(route, quiet)) return false
        if (route.view === 3 && route.entityId !== undefined) {
            pages.playlistsPage.stackDirection = 0
            if (route.entityId > 0) pages.playlistsPage.open(route.entityId)
            else pages.playlistsPage.back()
        }
        return true
    }
    function arrive(id, slot, fresh, how) {
        const own = trail(id)
        if (slot && slot !== id) own.follow(trail(slot))
        else if (fresh) own.follow(null)
        if (how?.index >= 0 && how.index < own.entries.length) {
            own.cursor = how.index
            keep(id)
        } else own.push(describe(id))
        if (dock.inUse === id) report()
        if (how?.then) how.then()
    }

    // A page and its editor show one model, so only one record can be in both.
    // An unsaved one is asked about, and a page about something else is handed
    // a model of its own before this one is given to `route`.
    function claim(id, slot, route, again) {
        const model = content.modelOf(route.view)
        if (!model || entityIn(id) === route.entityId) return true
        if (model.isDirty) {
            content.replaceRequested(() => { model.revert(); again() })
            return false
        }
        const page = Object.keys(Workspace.editors).find(one => one === id || Workspace.editors[one] === id)
        if (!page) return true
        const editor = Workspace.editors[page]
        if (id !== editor && editor !== slot && dock.isOpen(editor)) {
            content.navigationFailed("Close the editor to open this page")
            return false
        }
        return page === slot || !dock.isOpen(page) || detach(page)
    }
    function detach(id) {
        const made = dock.make(id, entityIn(id), pages[id + "Page"].table.place())
        if (!made) return false
        keep(id)
        made.history.follow(trail(id))
        made.history.update(made.route())
        dock.swap(id, made.panelId)
        return true
    }

    // `how` may have a `mode` ("right", "tab" and so on, for beside or with
    // another view), a `spot` that was already chosen, and `then`.
    function navigate(route, how) {
        const from = dock.isOpen(origin) ? origin : ""
        const mode = how?.mode ?? "replace"
        if (mode !== "replace" || how?.spot) {
            const moved = action(route, Object.assign({ move: true }, how))
            return how?.spot ? dock.place(moved, how.spot) : dock.request(moved, mode, from)
        }
        const there = from && record(route) && !route.full ? "" : showing(route)
        return there && there !== from ? raise(there, route, how)
            : dock.request(action(route, how), mode, from)
    }
    // Shows a view that is open, at what was asked for. The sidebar only wants
    // to see one that is hidden, and takes one on screen back to its first page.
    function raise(id, route, how) {
        if (!dock.browserAt(id) && !(route.root && !dock.panel(id).visible)) {
            keep(id)
            if (!claim(id, id, route, () => raise(id, route, how)) || !settle(route)) return false
            trail(id).push(describe(id))
        }
        dock.reveal(id)
        report()
        if (how?.then) how.then()
        return true
    }
    function visitIn(id, index, leaving) {
        const to = trail(id).entries[index]
        if (!to) return false
        const there = record(to) ? "" : showing(to)
        if (!there || there === id)
            return dock.place(action(to, { index: index, quiet: leaving }), { kind: "replace", slot: id })
        if (leaving) dock.dismiss(id)
        return raise(there, to)
    }

    // Done with a page. Back to what it was opened from, past anything deleted
    // since. With nothing to go back to, a record gives way to its collection
    // and any other page closes.
    function leave(view) {
        const id = dock.isOpen(origin) ? origin : pageOf({ view: view })
        const own = trail(id)
        // Only a playlist that is being deleted is left this way.
        if (id === "playlists") pages.playlistsPage.back()
        keep(id)
        while (own.cursor > 0) {
            const before = own.entries.length
            if (visitIn(id, own.cursor - 1, true) || own.entries.length === before) return
        }
        const home = Workspace.collection(id)
        if (home === id && id !== "playlists") return dock.dismiss(id)
        const up = Workspace.viewOf(home)
        up.entityId = 0
        const there = showing(up)
        if (there && there !== id) {
            dock.dismiss(id)
            dock.reveal(there)
        } else dock.place(action(up, { index: own.cursor }), { kind: "replace", slot: id })
    }

    // -------------------------------------------------------------- the window's

    function selectTab(view, mode) { rail({ view: view, libraryMode: mode }) }
    // The sidebar, its menus and its shortcuts.
    function rail(route, how) { return navigate(Object.assign({ entityId: 0, root: true }, route), how) }
    function railAction(route) { return action(Object.assign({ entityId: 0 }, route), { move: true }) }

    // Puts the search page up for what is being typed, which must not stop for a
    // question and must not write over anything. It takes the place of a source
    // it is leaving or of the only view there is. Beside several it joins the
    // largest group.
    function search() {
        if (!dock.panel("search").visible) bringSearch()
        dock.quietly(() => dock.use("search"))
    }
    function bringSearch() {
        if (dock.isOpen("search")) return dock.quietly(() => dock.openPanel("search"))
        const only = dock.stackCount === 1 ? dock.currentIn(dock.largest()) : ""
        const slot = dock.panel("source").visible ? "source" : only && !unsaved(only) ? only : ""
        dock.place(action({ view: 2 }), slot ? { kind: "replace", slot: slot }
            : dock.largest() ? { kind: "tab", stackId: dock.largest() } : { kind: "empty" }, true)
    }

    function unsaved(id) {
        return ({ trackEditor: editVM, artistEditor: artistVM, albumEditor: albumVM })[id]?.isDirty ?? false
    }
    // Asks before a view with unsaved edits goes. True when it did.
    function guard(id, proceed) {
        if (!unsaved(id)) return false
        content.confirmDiscard(() => { content.modelOf(Workspace.records[id]).revert(); proceed() })
        return true
    }

    // --------------------------------------------------------------- the session

    // What the single pages are showing, to bring back with the layout.
    function descriptors() {
        const found = {}
        for (const id in Workspace.records)
            if (dock.isOpen(id) && entityIn(id) > 0)
                found[id] = { view: Workspace.records[id], entityId: entityIn(id) }
        if (dock.isOpen("source") && sourceVM.source)
            found.source = { view: 14, source: sourceVM.source, query: sourceVM.query }
        return found
    }

    // Before a saved layout opens. Unsaved edits stay in their editor, whatever
    // the layout had there, and a page about another record than its editor gets
    // a model of its own, or gives way when there is no room for one.
    function plan(state) {
        const ids = Workspace.panelsIn(state.layout.main)
        for (const page in Workspace.editors) {
            const editor = Workspace.editors[page]
            const wanted = state.routes[page]?.entityId
            if (!ids.includes(page) || !wanted) continue
            const held = content.modelOf(Workspace.records[page]).isDirty ? entityIn(page)
                : ids.includes(editor) ? state.routes[editor]?.entityId ?? wanted : wanted
            if (held === wanted) continue
            const panels = state.panels || []
            const room = panels.length < Workspace.browseLimit
            const name = room ? dock.spareId(panels.map(one => one.id)) : Workspace.collection(page)
            if (room) state.panels = panels.concat([{ id: name, kind: page, entity: wanted, scroll: 0, selected: [] }])
            Workspace.substitute(state, { [page]: name })
        }
    }
    // And as it does. A record deleted since gives way to its collection.
    function prepare(state) {
        const gone = {}
        for (const id of Workspace.panelsIn(state.layout.main)) {
            const view = Workspace.records[id]
            const route = state.routes[id]
            if (id === "source") {
                if (route) pages.sourcePage.reopen(route)
                if (!sourceVM.source) gone.source = "search"
            } else if (view === 3) {
                if (route && content.load(route, true)) pages.playlistsPage.open(route.entityId)
                else pages.playlistsPage.back()
            } else if (view !== undefined) {
                const model = content.modelOf(view)
                const loaded = view === 7 ? editVM.hasTrack : view < 11 ? artistVM.hasArtist : albumVM.hasAlbum
                if (!(loaded && (model.isDirty || !route)) && !(route && content.load(route, true)))
                    gone[id] = Workspace.collection(id)
            }
        }
        Workspace.substitute(state, gone)
    }
    // And after. Every view starts a history where it is, or goes on with its own.
    function seed(id, fresh) {
        const now = describe(id)
        if (!now) return
        if (fresh) trail(id).follow(null)
        if (trail(id).cursor < 0) trail(id).push(now)
        else trail(id).update(now)
    }
}
