pragma ComponentBehavior: Bound

import QtQuick
import App
import Quilt as Q
import Quilt.Style as S
// The layout engine Quilt itself runs, from inside its library: what is worked out
// here has to match what Quilt then does. Quilt ships this script but does not
// export it, so a new Quilt release may change it. It comes after `import Quilt`,
// which loads the library it is in.
import "qrc:/qt/qml/Quilt/LayoutTree.js" as LayoutTree

import "Layouts.js" as Layouts
import "Panels.js" as Panels
import "Workspace.js" as Workspace

// The panels of all windows: which there are, what each one shows, and where they are.
//
// A panel is a place. It has an id for as long as it is open, a size and a history, and
// it shows one page. `shows` says which. Going somewhere changes `shows` and leaves
// Quilt's layout alone. Arranging changes the layout and leaves the pages where they
// are. No panel is ever empty, no page is in two of them, and none is the main one.
//
// Any of them can be in a window of its own, or share one with others. This is Quilt's
// area in the main window, which always has a panel, and it has a PanelSpace for each
// window. A window goes with its last panel.
//
// The rules for where a page opens are in Panels.js, and what a saved layout may hold is
// in Layouts.js. LiveRoutes turns a click into a page and asks here which panel it is for.
Q.DockArea {
    id: dock
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    objectName: "nocturneDock"
    S.ThemeScope.spec: Appearance.page
    windowComponent: Component { PanelWindow { shell: dock } }
    // Closing one closes what is in it, as one step that Back takes back.
    onPopOutClosing: event => {
        if (!ready) return
        event.accepted = false
        closePlaces(event.panelIds, {})
    }
    style.hideSingleTabs: true
    style.tabHeight: 0
    style.allowMaximize: false
    style.handleGrabSize: 8
    // Quilt moves panels at once, but for the ones that close over another.
    style.animationDuration: leaving ? theme.motion.durationLayout : 0
    // Panels pulled past their minimum until they snap shut close as they do anywhere
    // else, so Back opens them again and unsaved edits are asked about.
    style.pullToClose: true
    onPanelsPulledShut: event => {
        event.accepted = false
        closePlaces(event.panelIds, { to: event.side, pulled: true })
    }

    property Item commands
    readonly property var pages: commands?.routes ?? null       // LiveRoutes
    property real playerHeight: 0

    // ----------------------------------------------------------------- the windows
    //
    // Each has a PanelSpace, which knows where its panels are and what fits there.

    readonly property PanelSpace main: PanelSpace { shell: dock; area: dock }
    readonly property var spaces: [main].concat((manager?.windows ?? []).map(win => win.space))
    // The one a panel is in, or null for one that has closed.
    function spaceOf(id) { return spaces.find(one => one.area === panel(id)?.dockArea) ?? null }
    function spaceBy(windowId) { return spaces.find(one => one.windowId === windowId) ?? null }
    function windowOf(id) { return spaceOf(id)?.windowId ?? "" }
    // The window that was used last, and is still there.
    property string front: "main"
    onSpacesChanged: if (!spaceBy(front)) front = "main"
    // A split line of one of them is being dragged, or a panel of one springs back.
    readonly property bool splitting: spaces.some(one => one.area.resizing)
    readonly property bool moving: splitting || !!leaving || spaces.some(one => one.area.settling)
    // The panels of the main window, in the order of the layout.
    readonly property var order: main.order
    // The narrowest the canvas can be with every panel at its minimum.
    readonly property real leastWidth: main.leastWidth
    readonly property real minimumRowWidth: leastWidth + (navigation?.displayedWidth ?? 0)

    readonly property string sessionKey: "window.workspace"
    property var store
    property var windowState
    property var navigation
    property bool ready: false
    property bool protectedSession: false

    // --------------------------------------------------------- what the panels show
    //
    // These three are given a new value for every change, never changed in place, so
    // that whatever is drawn from them follows.

    property var shows: ({})        // {panel: page}, for every panel in any window
    property var homes: ({})        // {page: panel}, where someone last put each page
    property var recent: []         // every panel, the one whose page changed last first

    function holds(id) { return !!panel(id) }
    function panelOf(page) { return page ? Object.keys(shows).find(id => shows[id] === page) ?? "" : "" }
    // Where a page is drawn. One that is on no panel waits here, as it was left.
    property Item away: Item { parent: dock; visible: false }
    function hostOf(page) {
        const id = panelOf(page)
        if (leaving?.page === page && (!id || id === leaving.place)) return leaving.body
        return panel(id)?.body ?? away
    }
    // The same for the buttons it has in the heading. See PanelChrome.pageSlot.
    function headingOf(page) {
        const id = panelOf(page)
        if (leaving?.page === page && (!id || id === leaving.place)) return leaving.heading
        return panel(id)?.chrome?.pageSlot ?? away
    }
    function titleOf(page) {
        return browserAt(page)?.title || commands?.titleOf(page)
            || Workspace.titleOf(page)
    }
    // The sidebar entries that have something on screen, in any window.
    readonly property var lit: {
        const found = {}
        for (const id in shows) found[Workspace.collection(browserAt(shows[id])?.kind || shows[id])] = true
        return found
    }

    // The pages to choose from, in the sections of the sidebar. A new value whenever plugins
    // add or hide one, so whatever asks exists() follows as well.
    property var sections: Workspace.listed()
    function exists(page) { return !!sections && Workspace.exists(page) }
    function takePlugins() {
        Workspace.setPlugins(pluginsVM.pages, pluginsVM.hiddenPages)
        sections = Workspace.listed()
    }
    property Connections _plugins: Connections {
        target: pluginsVM
        function onPages_changed() { dock.takePlugins() }
    }

    // Which panel a page opens in, as {panel, why}. `asked` is the window it was asked for
    // in. See Panels.target().
    function target(page, from, there, asked) {
        const areas = {}
        for (const id of order) {
            const at = main.rectOf(id)
            areas[id] = at ? at.width * at.height : 0
        }
        return Panels.target({ shows, homes, recent, areas, order, here: spaceBy(asked)?.order ?? order }, page, from, there)
    }
    // Changes what one panel shows and nothing else. `silently` is for the same page in
    // other clothes, which is not going anywhere.
    function show(id, page, silently) {
        const there = panelOf(page)
        if (!holds(id) || (there && there !== id)) return false
        if (!there) shows = Object.assign({}, shows, { [id]: page })
        if (!silently) recent = [id].concat(recent.filter(one => one !== id))
        schedule()
        Qt.callLater(sweep)
        return true
    }
    // Someone chose this panel for this page.
    function put(id, page) {
        homes = Panels.put(homes, page, id)
        schedule()
    }

    // The panel that was used last. Local shortcuts and the keyboard are about this one.
    // It never says where a page opens.
    property string inUse: ""
    function use(id) {
        if (inUse === id) return
        inUse = id
        const now = panel(id)
        if (now && manager.activePanel !== now) manager.activePanel = now
    }
    // The keyboard has moved, in one of the windows, or that window has come to the front.
    function follow(space) {
        const holder = ready && !quiet ? space.holder() : null
        if (holder) use(holder.panelId)
    }
    onActivePanelChanged: {
        if (!ready || quiet || !activePanel) return
        use(activePanel.panelId)
        // A press on one panel takes the keyboard from another.
        if (spaceOf(activePanel.panelId)?.holder() !== activePanel) activePanel.takeKeys()
    }
    // For changes that leave the keyboard, and the panel in use, where they are.
    property bool quiet: false
    // Panels are about to be moved or given another size, all at once.
    signal arranging()
    function quietly(change) {
        arranging()
        hush(change)
    }
    function hush(change) {
        const before = quiet
        quiet = true
        try { change() } finally { quiet = before }
    }

    // Shows someone a panel: its window comes to the front and it has the keyboard.
    function reveal(id, byKey) {
        const space = spaceOf(id)
        if (!space) return
        openPanel(id)
        // Quilt has done that for the other windows.
        if (space.isMain && spaces.some(one => one.active && !one.isMain)) raiseWindow()
        hold(id, byKey)
    }
    // Without choosing one of its panels.
    function bringForward(windowId) {
        const space = spaceBy(windowId)
        if (space && !space.active) space.area.raiseWindow()
    }
    function hold(id, byKey) {
        use(id)
        if (byKey) panel(id).chrome.takeKeys()
        else panel(id).takeKeys()
    }
    // What had the keyboard is gone from a window, or out of sight. Something that is there
    // has it then, and the panel in use is another one only if it was in that window.
    function releaseKeys() {
        if (!dock || !ready) return
        const used = spaceOf(inUse) ?? main
        for (const space of spaces.filter(one => one.keyless)) {
            if (space === used) takeKeys(false, space.windowId)
            else hush(() => latest(space) && panel(latest(space)).takeKeys())
        }
    }
    function latest(space) { return recent.find(id => space.order.includes(id)) ?? "" }
    // Gives the keyboard to the panel in use, or to one of a certain window.
    function takeKeys(byKey, windowId) {
        const space = spaceBy(windowId) ?? spaceOf(inUse) ?? main
        const next = space.order.includes(inUse) ? inUse : latest(space)
        if (next) return hold(next, byKey)
        use("")
        forceActiveFocus()
    }

    // ------------------------------------------------------------- making and closing

    // The highest number a panel or an extra page has had. None is used twice, so that
    // history and undo cannot take one for another that is gone.
    property int last: 0
    // How far each closed panel had got, for undo.
    property var closedTrails: ({})
    readonly property Component maker: PagePanel { shell: dock }

    function addPlace(id) {
        const made = maker.createObject(dock, { panelId: id || "panel-" + (++last) })
        if (!made) throw new Error("A panel could not be made")
        addPanel(made, false)
        made.history.follow(closedTrails[made.panelId] ?? null)
        return made
    }
    // `windowId` is the window it was in. It has left the layout by now.
    function removePlace(id, windowId) {
        const one = panel(id)
        closedTrails = Object.assign({}, closedTrails, {
            [id]: { entries: one.history.entries, cursor: one.history.cursor, window: windowId } })
        removePanel(id, "")
        if (pages.editing.panel === id) pages.editing.putAway()
        const left = Object.assign({}, shows)
        delete left[id]
        shows = left
        homes = Panels.forget(homes, id)
        recent = recent.filter(other => other !== id)
        one.destroy()
    }

    // Someone closes a panel, which is a step that Back takes back. True once it has
    // closed, which it has not while there are unsaved edits to ask about.
    function dismiss(id, byKey) { return closePlaces([id], { byKey: byKey, covered: true }) }
    // One panel, or several of one window, in one step. `how` may have
    //   byKey     shows where the keyboard goes
    //   covered   the ones that get its space can be seen to close over it
    //   to        the side their space goes to, or the ones on both sides share it
    //   forward   Back had opened them again, and Forward closes them
    //   pulled    the line beside them was pulled until they shut
    function closePlaces(ids, how) {
        if (!canClose(ids) || pages.guard(ids, () => closePlaces(ids, how))) return false
        cancelDrag()
        remember(how.pulled)
        const space = spaceOf(ids[0]), here = space.order
        const byKey = how.byKey === true, held = byKey || ids.includes(inUse)
        const stays = id => !ids.includes(id), at = Math.max(0, here.indexOf(ids[0]))
        const next = here.slice(0, at).reverse().find(stays) ?? here.find(stays)
        // What it takes to open them again. `state` is what there was before. A window that
        // closes with all it has is a step of the main one, which has it whole, as `apart`.
        const was = { panels: ids, label: titlesOf(ids), state: previous, window: next ? space.windowId : "main" }
        const { places, to, tree } = space.trace(ids, how.to)
        pages.shut(Object.assign(was, next ? { places, to } : { places: [], to: "", apart: windowIn(saveLayout(), space.windowId) }),
                   how.forward)
        quietly(() => {
            if (how.covered && next) cover(places[0])
            if (to) closePanels(ids, to)
            else space.area.mutate(() => tree)
            ids.forEach(id => removePlace(id, was.apart?.id ?? was.window))
        })
        // Closing a panel that was not in use leaves the one that was alone. After a window,
        // the desktop says which one is next.
        if (!held) releaseKeys()
        else if (next) reveal(next, byKey)
        else hush(() => use(latest(main)))
        remember(how.pulled)
        return true
    }
    // Whether they can all close in one step, which leaves the main window a panel.
    function canClose(ids) {
        return ids.every(id => panel(id)?.closable && windowOf(id) === windowOf(ids[0]))
            && order.some(id => !ids.includes(id))
    }
    // The part of a layout that is one of the windows.
    function windowIn(layout, windowId) { return layout.windows.find(one => one.id === windowId) ?? null }

    // The panel that closed last, for as long as the ones beside it take to cover it.
    property ClosingPanel leaving: null
    readonly property Component coverer: ClosingPanel { shell: dock }
    function cover(place) {
        if (!place.beside.length || theme.motion.durationLayout <= 0) return
        const space = spaceOf(place.panel)
        const inRow = space.across(place.beside[0].side), at = space.stackOf(place.panel)
        const start = one => inRow ? one.x : one.y, end = one => start(one) + (inRow ? one.width : one.height)
        // Of a group, the one that touches it.
        const next = before => place.beside.find(one => space.isBefore(one.side) !== before)?.near.map(space.stackOf)
            .reduce((a, b) => (before ? end(b) > end(a) : start(b) < start(a)) ? b : a) ?? null
        leaving = coverer.createObject(space.area, {
            place: place.panel, page: shows[place.panel], editor: pages.editing.panel === place.panel,
            was: Qt.rect(at.x, at.y, at.width, at.height),
            inRow: inRow, before: next(true), after: next(false) })
        // Quilt works out the places in a new layout before it turns its motion on, so that
        // has to be on already.
        space.area.mutate(tree => tree)
    }
    // Whatever moves them next does not wait for it.
    function settleMotion() { leaving?.finish() }
    onArranging: settleMotion()

    // The panels' names, for one line of text.
    function titlesOf(ids) {
        return ids.length > 2 ? ids.length + " panels" : ids.map(id => titleOf(shows[id])).join(" and ")
    }
    // Whether closing them is the last thing that has happened to the panels.
    function isLatest(was) { return undoStack.length > 0 && undoStack[undoStack.length - 1] === was.state }
    // What puts closed panels back, as {space, tree}, or {apart} for a window with all it had.
    // Null when there is no room for them all. It is the layout from before if nothing has
    // moved since. If something has, that stays.
    function returning(was) {
        if (was.panels.some(holds) || Object.keys(shows).length + was.panels.length > Panels.limit) return null
        if (was.apart) return { apart: was.apart }
        // The window they were in may have gone since, and they are the main one's to open then.
        const space = spaceBy(was.window) ?? main
        if (!isLatest(was) || space.windowId !== was.window) {
            const tree = space.returned(was.places)
            return tree && { space, tree }
        }
        const then = was.state.layout
        const tree = LayoutTree.parse(space.isMain ? then.main : windowIn(then, space.windowId).layout)
        return space.roomy(tree) ? { space, tree } : null
    }
    // Opens closed panels again, with their pages, or the ones before if those are on
    // screen by now. True once they are there.
    function reopen(was) {
        if (busy) return false
        cancelDrag()
        remember()
        const ids = was.panels, back = returning(was)
        if (!back) return false
        if (isLatest(was)) undo()
        else {
            const then = was.state.homes, own = {}
            for (const id of ids) {
                addPlace(id)
                pages.regain(id)
            }
            for (const page in then) if (ids.includes(then[page])) own[page] = then[page]
            homes = Object.assign(own, homes)
            quietly(() => batch(() => {
                const area = back.apart ? popOut(ids[0], back.apart) : back.space.area
                area.mutate(() => back.tree ?? LayoutTree.parse(back.apart.layout), false)
            }))
            remember()
        }
        if (!ids.every(holds)) return false
        reveal(ids[0])
        ids.forEach(id => panel(id).chrome.highlight())
        return true
    }
    // Leaves the closed panels of a window nothing to go forward to.
    function branch(windowId) {
        const kept = {}
        for (const id in closedTrails) {
            const one = closedTrails[id]
            kept[id] = one.window !== windowId ? one
                : Object.assign({}, one, { entries: one.entries.slice(0, one.cursor + 1) })
        }
        closedTrails = kept
    }

    // ------------------------------------------------------------------ arranging
    //
    // `what` is {panel} for one that is here, or {route} for a page from the sidebar.
    // One that is on screen already stands for its panel. `spot` is where it goes:
    //   {kind: "middle", panel}        in place of that one, which takes its place
    //   {kind: "side", panel, side}    beside that one, on "left", "right", "top" or "bottom"
    //   {kind: "edge", side}           beside everything
    // or the last two with a `window`, for one that is not the main one. PanelSpace.trial()
    // works out what would happen on a copy of the layout, and place() puts that same copy
    // up. So what the outline shows is what is done.

    function spaceFor(spot) { return spot.panel ? spaceOf(spot.panel) : spaceBy(spot.window ?? "main") }
    function trial(what, spot) { return spaceFor(spot)?.trial(what, spot) ?? null }
    // Whether there can be as many panels as it takes to put this one somewhere: one more
    // for a page that has none (""), or for the place of the main window's only one.
    function hasPlaceFor(id, leaves) {
        return id !== "" && !(leaves && order.length < 2 && order[0] === id)
            || Object.keys(shows).length < Panels.limit
    }

    // Does it. False when it changes nothing, or there is no room, or the page has gone.
    function place(what, spot) {
        const to = spaceFor(spot), found = to?.trial(what, spot)
        if (!found?.fits || busy) return false
        if (!found.tree) return pages.open(spot.panel, what.route, { put: true })
        let id = found.panel
        const from = spaceOf(id), changes = [{ space: to, tree: found.tree }]
        if (from && from !== to) {
            changes.push(spot.kind === "middle" ? { space: from, tree: Panels.swap(from.area.root, id, spot.panel) }
                                                : leave(from, [id]))
        }
        const made = arrange(changes, id ? [] : [{ name: "new", route: what.route }], [])
        if (!made) return false
        if (id) put(id, shows[id])
        else id = made[0]
        reveal(id)
        return true
    }
    // A window without some of its panels, for arrange(). The main one always has another,
    // with the page that was there before.
    function leave(space, ids) {
        places = Object.assign({}, places)
        const { tree, places: were } = space.trace(ids)
        were.forEach(place => places[place.panel] = { window: space.windowId, place: place })
        if (tree || !space.isMain) return { space: space, tree: tree }
        return { space: space, tree: LayoutTree.makeStack(["behind"], "behind", 1),
                 added: { name: "behind", route: pages.behind(ids[ids.length - 1]), unasked: true } }
    }
    // Where each panel was in the window it left last, for going back there.
    property var places: ({})

    // Puts up layouts, as one thing to undo. `changes` has one for each window that gets
    // another, as {space, tree}, or {apart, tree} for a new window, where `apart` says how
    // large it is and where. `added` are the new panels, as {name, route} with what a `tree`
    // calls each, and `gone` are the ones they have no place for. A new panel has its page
    // before Quilt has the panel, so none is ever empty. If one cannot get its page nothing
    // changes. Returns the new panels, or null.
    function arrange(changes, added, gone) {
        cancelDrag()
        remember()
        const made = []
        for (const one of added.concat(changes.map(change => change.added).filter(one => one))) {
            const id = addPlace().panelId, how = { put: !one.unasked, silently: true, unasked: true }
            made.push(id)
            const stack = changes.map(change => change.tree && LayoutTree.findStackOf(change.tree, one.name)).find(found => found)
            Object.assign(stack, { panels: [id], current: id })
            if (pages.open(id, one.route, how)
                    || one.unasked && pages.open(id, Workspace.routeTo(Panels.filler(Object.values(shows))), how)) continue
            made.forEach(id => removePlace(id, "main"))
            return null
        }
        quietly(() => {
            batch(() => changes.forEach(change => {
                const area = change.space?.area ?? popOut(LayoutTree.panelIds(change.tree)[0], change.apart)
                area.mutate(() => change.tree, false)
            }))
            gone.forEach(id => removePlace(id, "main"))
        })
        remember()
        return made
    }

    function swap(a, b) { return place({ panel: a }, { kind: "middle", panel: b }) }
    function neighbor(id, side) { return spaceOf(id)?.neighbor(id, side) ?? "" }

    function spare() { return main.spare() }
    function roomToAdd() { return !!spare() }
    // A page in a panel of its own. One that is on screen has that already. Returns the
    // panel, or "" with the reason said.
    function add(route) { return addTo(route, "main") }
    function addTo(route, windowId) {
        const there = pages.holding(route)
        if (there) {
            pages.navigate(route, { locate: true })
            return there
        }
        const spot = spaceBy(windowId).spare()
        if (spot) return place({ route: route }, Object.assign(spot, { window: windowId })) ? pages.holding(route) : ""
        noRoom()
        return ""
    }
    function noRoom() {
        commands.navigationFailed("There is no room for another panel. Close one or make the window wider.")
    }

    // --------------------------------------------------------- from window to window

    // Gives a panel a window of its own, or a page from the sidebar. `at` is where on the
    // screen, or as it was for one that is given none. Returns the panel, or "" with the
    // reason said.
    function detach(id) { return takeOut({ panel: id }) }
    function addWindow(route) { return takeOut({ route: route }) }
    function takeOut(what, at) {
        const id = what.panel || pages.holding(what.route), from = spaceOf(id)
        if (busy) return ""
        if (from && !from.isMain && from.order.length < 2) {
            reveal(id)
            return id
        }
        if (!hasPlaceFor(id, true)) {
            commands.navigationFailed("There can be " + Panels.limit + " panels at most. Close one first.")
            return ""
        }
        const name = id || "new"
        const changes = [{ apart: sizeFor(id, at), tree: LayoutTree.makeStack([name], name, 1) }]
        if (from) changes.push(leave(from, [id]))
        const made = arrange(changes, id ? [] : [{ name: name, route: what.route }], [])
        if (!made) return ""
        reveal(id || made[0])
        return id || made[0]
    }
    // As large as the panel was, but no smaller than two panels need and no larger than
    // looks like one. The player comes on top of that.
    function sizeFor(id, at) {
        const was = spaceOf(id)?.area.panelGeometry(id) ?? Object.assign({ width: 480, height: 640 }, _corner())
        const between = (least, value, most) => Math.max(least, Math.min(value, most))
        return Object.assign({ x: was.x, y: was.y }, at, { width: between(480, was.width, 960),
            height: between(520, was.height + theme.metrics.titleBarHeight, 760)
                + (Appearance.playerInWindows ? playerHeight : 0) })
    }
    function _corner() {
        const corner = mapToGlobal(48, 48)
        return { x: corner.x, y: corner.y }
    }
    // Moves panels to another window, beside the ones they were next to there, or else
    // where a new one would go. True once they are there. If there is no room none moves.
    function moveTo(ids, windowId) {
        const to = spaceBy(windowId), moving = ids.filter(id => spaceOf(id) && spaceOf(id) !== to)
        if (!to || !moving.length || busy) return false
        const tree = to.welcoming(moving.map(id => places[id]?.window === windowId ? places[id].place
                                                                                  : { panel: id, beside: [], extent: 0 }))
        if (!tree || !hasPlaceFor(moving[0], moving.length === order.length)) {
            noRoom()
            return false
        }
        const changes = [{ space: to, tree: tree }]
        for (const from of spaces) {
            const leaves = moving.filter(id => from.order.includes(id))
            if (leaves.length) changes.push(leave(from, leaves))
        }
        if (!arrange(changes, [], [])) return false
        for (const id of moving) put(id, shows[id])
        reveal(moving[0])
        moving.forEach(id => panel(id).chrome.highlight())
        return true
    }
    // Everything in a window goes back to the main one.
    function sendBack(windowId) { return moveTo(spaceBy(windowId)?.order ?? [], "main") }
    // The other windows a panel could go to, as {windowId, label, fits}.
    function windowsFor(id) {
        return spaces.filter(one => one !== spaceOf(id)).map(one => ({ windowId: one.windowId,
            label: one.isMain ? "Main window" : titlesOf(one.order),
            fits: hasPlaceFor(id, true) && !!one.welcoming([{ panel: id, beside: [], extent: 0 }]) }))
    }

    // ----------------------------------------------------------- choosing a layout

    // One of the layouts to choose from. Panels stay in the order they are in, with
    // their pages. The ones there is no place for close, from the last, and the places
    // nobody has are filled.
    function shape(id) {
        const one = Panels.shapes.find(one => one.id === id)
        if (!one || !fits(id) || busy) return false
        const kept = order.slice(0, one.count), used = Object.values(shows), added = []
        while (kept.length + added.length < one.count) {
            const page = Panels.filler(used)
            used.push(page)
            added.push({ name: "new-" + added.length, route: Workspace.routeTo(page) })
        }
        const tree = LayoutTree.parse(one.tree(kept.concat(added.map(one => one.name))))
        // A panel that stays keeps Quilt's item for it.
        for (const id of kept) LayoutTree.findStackOf(tree, id).id = panel(id)._stackId
        arrange([{ space: main, tree: tree }], added, order.slice(one.count))
        pages.forgetClosed()
        if (!order.includes(inUse)) takeKeys()
        return true
    }
    function fits(id) {
        const one = Panels.shapes.find(one => one.id === id)
        return !!one && main.roomy(LayoutTree.parse(one.tree(Array.from({ length: one.count }, (_, i) => "new-" + i))))
            && Object.keys(shows).length + one.count - order.length <= Panels.limit
    }

    // ------------------------------------------------------------------ dragging
    //
    // A heading or a sidebar entry, by whoever has the pointer. See PlaceDrag.

    property var carried: null          // what is being dragged, or null
    property string over: ""            // the window it is over, or "" for none
    property var drop: null             // what letting go would do: a trial() and its `spot`
    property bool landed: false         // the desktop had it, and one of the windows has taken it
    property real leftAt: 0             // when the desktop last took it out of one of them
    readonly property string carriedId: !carried ? "" : carried.panel || pages.holding(carried.route)
    signal dragCancelled()
    function carry(what, windowId) {
        cancelDrag()
        hint = null
        carried = what
        over = windowId
        landed = false
        leftAt = 0
    }
    function cancelDrag() {
        if (!carried) return
        _putDown()
        dragCancelled()
    }
    function _putDown() {
        carried = null
        drop = null
        over = ""
    }
    // At a point of one of the windows' areas.
    function preview(x, y, windowId) {
        if (!carried) return
        const space = spaceBy(windowId)
        over = space ? windowId : ""
        if (!space || x < 0 || y < 0 || x > space.area.width || y > space.area.height) {
            drop = null
            return
        }
        const spot = space.spotAt(x, y)
        if (!spot) return                                   // over a divider: as it was
        // A side without room is not the middle instead: that would replace a page.
        const found = space.trial(carried, spot)
        drop = found ? Object.assign(found, { spot: Object.assign(spot, { window: windowId }) }) : null
    }
    function leaveWindow() {
        over = ""
        drop = null
    }
    // The desktop is done with it. Let go of over none of the windows, it gets one of its
    // own there. Escape is hard to tell from that. Over one of the windows, the desktop has
    // taken the drag out of it just now. Outside of them only Windows says that the button
    // is still down. Wayland does not, nor X11 for one that has been over a window, so there
    // Escape opens a window, and undo closes it.
    function land() {
        if (!carried || landed) return release()
        const pointer = pages.pointer, at = pointer.position()
        if (over || pointer.held() || Date.now() - leftAt < 30) return cancelDrag()
        const what = carried
        _putDown()
        return takeOut(what, { x: at.x - 80, y: at.y - theme.metrics.titleBarHeight - 20 })
    }
    function release() {
        const what = carried, spot = drop?.fits ? drop.spot : null
        _putDown()
        return !!what && !!spot && place(what, spot)
    }
    // Where a page would open, for as long as its sidebar entry is rested on. With one
    // panel there is nothing to say, unless it is on screen in another window.
    property var hint: null
    function foresee(route) {
        hint = null
        if (!route || carried) return
        const to = pages.destination(route), space = spaceOf(to.panel)
        if (space && !(space.isMain && order.length < 2))
            hint = { window: space.windowId, rect: space.rectOf(to.panel),
                     label: (route.label || route.title) + (to.why === "here" ? " is here" : " opens here") }
    }
    onShowsChanged: hint = null
    onOrderChanged: hint = null

    property DropGuides guides: DropGuides {
        parent: dock
        anchors.fill: parent
        z: 100
        shell: dock
        space: dock.main
    }
    property PanelDrop landing: PanelDrop { shell: dock; space: dock.main }

    property string lastSaved: ""
    property Timer debounce: Timer {
        interval: 300
        onTriggered: dock.flush()
    }

    // ----------------------------------------------------------- extra record pages
    //
    // An artist, album or playlist each, made on request and gone once no panel shows
    // it. See BrowsePage.

    property var browsers: []
    function browserAt(key) { return key ? browsers.find(one => one.key === key) ?? null : null }
    property Component browser: BrowsePage { shell: dock }

    function create(key, what) {
        const made = browser.createObject(away, { key: key })
        if (!made) throw new Error("A page could not be made")
        browsers = browsers.concat([made])
        made.restore(what)
        return made
    }
    function discard(one) {
        browsers = browsers.filter(other => other !== one)
        one.destroy()
    }
    // One that is about to be shown, or null with the reason said.
    function make(kind, entity, place, quiet) {
        sweep()
        if (browsers.length >= Workspace.browseLimit) {
            commands.navigationFailed("Close a panel to make room for another")
            return null
        }
        const made = create("browse-" + (++last), Object.assign({ kind, entity }, place ?? { scroll: 0, selected: [] }))
        if (made.exists) return made
        discard(made)
        if (!quiet) commands.navigationFailed("This item is no longer in your library")
        return null
    }
    function sweep() {
        if (ready) browsers.filter(one => !panelOf(one.key)).forEach(discard)
    }

    Component.onCompleted: BrowsePanels.dock = dock
    Component.onDestruction: if (BrowsePanels.dock === dock) BrowsePanels.dock = null

    // ------------------------------------------------------------ the session

    // No drafts and nothing about playback: where things are, and what they show.
    function snapshot() {
        const layout = saveLayout()
        layout.closed = []
        const copies = browsers.filter(one => panelOf(one.key)).map(one => one.describe())
        // A selection of thousands is not worth saving.
        copies.forEach(one => {
            if (one.selected.length > Workspace.selectionLimit) one.selected = []
        })
        return { version: Layouts.version, preset: workspaceId, rail: navigation.expandedWidth,
                 collapsed: navigation.collapsed, layout: layout, shows: shows, homes: homes, recent: recent,
                 copies: copies, routes: pages.descriptors() }
    }

    // Puts a whole state up. A panel or an extra page that is here already goes on as it
    // is. New ones are made first: if one cannot be, nothing on screen has moved yet.
    // `lost` are panels whose page is not the one they had. See undo(). Windows that are
    // open and in it go on too, and stay where they are with `keep`, which is for undo.
    function apply(state, lost, keep) {
        arranging()
        const before = Object.keys(shows)
        last = Math.max(last, Layouts.highest(state))
        for (const what of state.copies) if (!browserAt(what.id)) create(what.id, what)
        state = pages.prepare(state)
        const ids = Layouts.idsOf(state.layout)
        for (const id of ids) if (!panel(id)) addPlace(id)
        workspaceId = workspaces.find(state.preset) ? state.preset : ""
        navigation.expandedWidth = state.rail
        navigation.collapsed = state.collapsed
        // The pages of a panel that is about to go leave it before it does.
        const old = before.filter(id => !ids.includes(id)), where = {}
        old.forEach(id => where[id] = windowOf(id))
        shows = state.shows
        const restored = restoreLayout(state.layout, { keepGeometry: !!keep })
        old.forEach(id => removePlace(id, where[id]))
        homes = state.homes
        recent = state.recent
        for (const id of ids) if (!lost?.includes(id)) pages.seed(id, !!keep && !before.includes(id))
        Qt.callLater(sweep)
        return restored
    }

    // ------------------------------------------------------------- workspaces
    //
    // Opening a workspace replaces the arrangement and nothing else. Pages,
    // editors, the queue and playback belong to the window and stay as they are.
    // What is on screen is a working copy in the session, so moving things
    // about never changes a workspace that has been saved.

    readonly property WorkspaceStore workspaces: WorkspaceStore { }
    // The one the arrangement came from, or "" when it was never saved as one.
    property string workspaceId: "default"
    readonly property string workspaceName: {
        const from = workspaces.find(workspaceId)
        return from ? from.name : ""
    }
    // The last arrangement that was left without being saved.
    readonly property string unsavedKey: "window.workspace.unsaved"

    function unsaved() {
        const from = workspaces.find(workspaceId)
        if (!from) return true
        try { return !Layouts.matches(snapshot(), from) } catch (_) { return true }
    }

    function settled() {
        if (!ready || busy) return false
        flush()
        return true
    }

    function openWorkspace(id) {
        const chosen = workspaces.find(id)
        if (!chosen || !settled()) return false
        let next = null
        // Default keeps the last navigation width.
        try { next = Layouts.stage(chosen, id === "default" ? windowState.railState() : snapshot()) } catch (_) {}
        return replace(next, "“" + chosen.name + "”")
    }

    function leftUnsaved() {
        try { return readSession(unsavedKey) } catch (_) { return null }
    }
    function reopenUnsaved() {
        const state = leftUnsaved()
        if (!state || !settled()) return false
        const keep = unsaved()
        if (!replace(state, "The unsaved layout")) return false
        // It is on screen now, and nothing unsaved was left to take its place.
        if (!keep) store.removeSession(unsavedKey)
        return true
    }

    // Checks and makes everything the next arrangement needs before the one on
    // screen goes. If any of it fails, that one is put back.
    function replace(next, name) {
        cancelDrag()
        remember()
        const before = snapshot()
        const keep = unsaved()
        let opened = false
        try {
            if (Layouts.valid(next)) {
                next = Layouts.seat(next, { shows: shows, copies: before.copies, last: last,
                                                         windows: spaces.slice(1).map(one => one.windowId) })
                ready = false
                opened = apply(next)
                if (!opened) apply(before, [], true)
            }
        } catch (error) {
            console.warn("Cannot open the workspace:", error)
            if (!ready) apply(before, [], true)
        }
        ready = true
        if (opened) {
            remember()
            pages.forgetClosed()
        }
        if (opened && keep) {
            const prior = store.sessionValue(unsavedKey,"")
            if (prior && !leftUnsaved()) store.setSessionValue(unsavedKey+".unread",prior)
            store.setSessionValue(unsavedKey, JSON.stringify(before))
        }
        if (!opened) commands.navigationFailed(name + " could not be opened. Nothing was changed.")
        schedule()
        Qt.callLater(takeKeys)
        return opened
    }

    // What is on screen, as something to keep.
    function definition() {
        const state = settled() ? snapshot() : null
        return Layouts.valid(state) ? Layouts.define(state) : null
    }
    function saveWorkspace(name) {
        const what = definition()
        const id = what ? workspaces.add(name, what) : ""
        if (id) workspaceId = id
        schedule()
        return id
    }
    function updateWorkspace(id) {
        const what = definition()
        return !!what && workspaces.update(id, what)
    }
    // Deleting the one that is open leaves the window as it is.
    function removeWorkspace(id) {
        if (!workspaces.remove(id)) return false
        if (workspaceId === id) workspaceId = ""
        schedule()
        return true
    }

    // A saved session as one of this version, or null. What an older version wrote is
    // kept beside it, for going back to that version.
    function readSession(key) {
        const raw = store.sessionValue(key,"")
        if (!raw) return null
        const value = JSON.parse(raw)
        const old = key + ".v" + value?.version
        if ([1,2].includes(value?.version) && !store.sessionValue(old,"")) store.setSessionValue(old,raw)
        const index = store.sessionValue("navIndex",13)
        return Layouts.migrate(value, Workspace.destination([0,1,2,3,4,5,13].includes(index)?index:13,Session.libraryMode))
    }
    function initialize(settings,host,nav,resetLayout) {
        store = settings
        windowState = host
        navigation = nav
        takePlugins()
        workspaces.load(settings)
        const recovery = leftUnsaved()
        if (recovery && JSON.parse(store.sessionValue(unsavedKey,"")).version !== Layouts.version)
            store.setSessionValue(unsavedKey,JSON.stringify(recovery))
        let opened = false
        try {
            const state = resetLayout ? null : readSession(sessionKey)
            opened = !!state && apply(state)
        } catch (error) { console.warn("Cannot restore the last layout:", error) }
        if (!opened) {
            // A skipped or unreadable session stays as it is until there is a change to save.
            protectedSession = !!resetLayout || !!store.sessionValue(sessionKey,"")
            apply(Layouts.stage(workspaces.find("default"), resetLayout ? {} : host.railState()))
        }
        ready = true
        previous = snapshot()
        schedule()
        Qt.callLater(takeKeys)
    }

    // ----------------------------------------------------------------- undoing
    //
    // One entry for each thing done to the arrangement, however many steps Quilt
    // took over it, and none for what is done inside a panel.

    readonly property int undoLimit: 20
    property var undoStack: []
    property var previous: null
    readonly property bool busy: splitting || !!navigation?.resizing || !!manager?.dragPanel

    // `pulled` is for a panel that closes at the end of a pull, which still counts as
    // resizing. Quilt has put the sizes from before the pull back by then.
    function remember(pulled) {
        if (!ready || (busy && !pulled)) return
        const now = snapshot()
        if (!Layouts.valid(now)) return
        if (previous && !Layouts.unmoved(now, previous)) {
            undoStack = undoStack.slice(1 - undoLimit).concat([previous])
            const known = {}
            for (const id of [].concat(...undoStack.map(state => Object.keys(state.shows)), ...pages.closed.map(one => one.panels)))
                if (closedTrails[id]) known[id] = closedTrails[id]
            closedTrails = known
            if (protectedSession) {
                const skipped = store.sessionValue(sessionKey, "")
                if (skipped) store.setSessionValue(sessionKey + ".unread", skipped)
                protectedSession = false
            }
        }
        // Kept up to date in between, so a page comes back as it was when its panel
        // closed and not as it was when something last moved.
        previous = now
    }
    // Only the arrangement goes back. A panel that is still here has moved on since and
    // stays at the page it has got to. One that comes back has the page it had, or the
    // one before it if that is on screen by now.
    function undo() {
        cancelDrag()
        remember()
        if (!undoStack.length || busy) return
        const now = snapshot()
        ready = false
        let undone = false
        try {
            const { state, lost } = Layouts.restored(undoStack[undoStack.length - 1], now)
            undone = apply(state, lost, true)
            if (undone) lost.forEach(id => pages.regain(id))
        } catch (error) { console.warn("Cannot undo:", error) }
        if (!undone) apply(now, [], true)
        undoStack = undoStack.slice(0,-1)
        ready = true
        previous = snapshot()
        pages.recount()
        schedule()
        takeKeys()
    }
    // Default as it first was, navigation width included.
    function reset() {
        if (settled()) replace(Layouts.stage(workspaces.find("default"), {}), "The default layout")
    }

    // The rail is part of the arrangement and Quilt says nothing about it.
    function changed() {
        schedule()
        Qt.callLater(remember)
    }
    function schedule() {
        if (ready && !splitting) debounce.restart()
    }
    function flush() {
        debounce.stop()
        if (!ready || busy) return
        remember()
        if (protectedSession) return
        const state = snapshot()
        if (!Layouts.valid(state)) return
        if (workspaceId === "default") windowState.saveRail()
        const encoded = JSON.stringify(state)
        if (encoded !== lastSaved) {
            store.setSessionValue(sessionKey,encoded)
            lastSaved = encoded
        }
    }
    onBusyChanged: if (!busy) changed()
    onLayoutChanged: {
        if (!ready) return
        if (!panel(inUse)?.visible) Qt.callLater(settleUse)
        schedule()
        Qt.callLater(remember)
    }
    // The panel in use went without another being chosen.
    function settleUse() {
        if (ready && !panel(inUse)?.visible) quietly(() => use(latest(main)))
    }
    function shutdown() {
        cancelDrag()
        flush()
        ready = false
    }
}
