pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Controls as C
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

// The panels of the window: which there are, what each one shows, and where they are.
//
// A panel is a place. It has an id for as long as it is open, a size and a history, and
// it shows one page. `shows` says which. Going somewhere changes `shows` and leaves
// Quilt's layout alone. Arranging changes the layout and leaves the pages where they
// are. No panel is ever empty, no page is in two of them, and none is the main one.
//
// The rules for where a page opens are in Panels.js, and what a saved layout may hold is
// in Layouts.js. LiveRoutes turns a click into a page and asks here which panel it is for.
Q.DockArea {
    id: dock
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    objectName: "nocturneDock"
    S.ThemeScope.spec: Appearance.page
    readonly property bool windowsEnabled: !!dock.Window.window && dock.Window.window.quiltWindows
    allowPopOut: windowsEnabled
    windowClosePolicy: Q.Dock.ReturnPanels
    windowComponent: Component {
        Q.DockWindow {
            id: detached
            objectName: "detachedMusic"
            // Keep Qt's native frame and logical pixels on every platform.
            minimumWidth: Math.min(Screen.width - 16, Math.max(320, dockArea.minimumWidth))
            minimumHeight: Math.min(Screen.height - 48, Math.max(240, dockArea.minimumHeight))

            function fit() {
                if (!visible || !Qt.application.screens.length) return
                const place = !Qt.platform.pluginName.startsWith("wayland")
                let target = screen
                if (place) {
                    target = Qt.application.screens[0]
                    for (const s of Qt.application.screens) {
                        if (x >= s.virtualX && x < s.virtualX + s.width
                                && y >= s.virtualY && y < s.virtualY + s.height) {
                            target = s
                            break
                        }
                    }
                }
                const w = Math.min(target.width, target.desktopAvailableWidth)
                const h = Math.min(target.height, target.desktopAvailableHeight)
                width = Math.min(width, w - 16)
                height = Math.min(height, h - 48)
                if (place) {
                    x = Math.max(target.virtualX + 8, Math.min(x, target.virtualX + w - width - 8))
                    y = Math.max(target.virtualY + 40, Math.min(y, target.virtualY + h - height - 8))
                }
            }

            onVisibleChanged: if (visible) fit()
            onScreenChanged: Qt.callLater(fit)
            Connections {
                target: Qt.application
                function onScreensChanged() { Qt.callLater(detached.fit) }
            }
            Connections {
                target: detached.screen
                function onDesktopGeometryChanged() { Qt.callLater(detached.fit) }
            }
            onXChanged: dock.schedule()
            onYChanged: dock.schedule()
            onWidthChanged: dock.schedule()
            onHeightChanged: dock.schedule()
            function recoverFocus() {
                if (!visible) return
                const item = activeFocusItem
                if (item && item !== contentItem && item.visible) return
                if (item && !item.visible) item.focus = false
                dockArea.forceActiveFocus()
            }
            onActiveChanged: if (active) Qt.callLater(recoverFocus)
            Connections {
                target: detached.activeFocusItem
                function onVisibleChanged() { Qt.callLater(detached.recoverFocus) }
            }
            dockArea.Keys.forwardTo: dock.commands ? [dock.commands] : []
        }
    }
    style.hideSingleTabs: true
    style.tabHeight: 0
    style.allowMaximize: false
    style.handleGrabSize: 8
    style.animationDuration: 0

    property Item commands
    readonly property var pages: commands?.routes ?? null       // LiveRoutes

    // ------------------------------------------------------------- measurements

    // What Quilt's layout functions need to know.
    readonly property var _limits: ({ minimumWidth: Panels.minimum, minimumHeight: Panels.minimum,
                                      maximumWidth: Infinity, maximumHeight: Infinity })
    function limits() {
        return { gap: style.gap, margin: style.margin, tabHeight: style.tabHeight,
                 hideSingleTabs: style.hideSingleTabs, constraints: () => _limits }
    }
    // The narrowest the canvas can be with every panel at its minimum.
    readonly property real leastWidth: {
        revision
        return root ? LayoutTree.minimumSize(root, limits()).width : 0
    }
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
    // The panels of the main window, in the order of the layout.
    readonly property var order: { revision; return root ? LayoutTree.panelIds(root) : [] }

    function holds(id) { return !!panel(id) }
    function panelOf(page) { return page ? Object.keys(shows).find(id => shows[id] === page) ?? "" : "" }
    // Where a page is drawn. One that is on no panel waits here, as it was left.
    property Item away: Item { parent: dock; visible: false }
    function hostOf(page) { return panel(panelOf(page))?.body ?? away }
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

    // Which panel a page opens in, as {panel, why}. See Panels.target().
    function target(page, from, there) {
        const areas = {}
        for (const id of order) {
            const at = geometry.rects[panel(id)._stackId]
            areas[id] = at ? at.width * at.height : 0
        }
        return Panels.target({ shows, homes, recent, areas, order }, page, from, there)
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
    readonly property Item keyed: Window.activeFocusItem
    onKeyedChanged: {
        let item = keyed
        while (item && item.panelId === undefined) item = item.parent
        if (ready && !quiet && item && panel(item.panelId) === item) use(item.panelId)
    }
    onActivePanelChanged: {
        if (!ready || quiet || !activePanel) return
        use(activePanel.panelId)
        // A press on one panel takes the keyboard from another.
        let item = keyed
        while (item && item !== activePanel) item = item.parent
        if (!item && !activePanel.isPoppedOut) activePanel.takeKeys()
    }
    // For changes that leave the keyboard, and the panel in use, where they are.
    property bool quiet: false
    // Panels are about to be moved or given another size, all at once.
    signal arranging()
    function quietly(change) {
        arranging()
        quiet = true
        try { change() } finally { quiet = false }
    }

    // The panel at a point of the window, or the one in use.
    function under(point) {
        const at = mapFromItem(null, point)
        return order.find(id => {
            const r = geometry.rects[panel(id)._stackId]
            return at.x >= r.x && at.x < r.x + r.width && at.y >= r.y && at.y < r.y + r.height
        }) ?? inUse
    }
    function reveal(id, byKey) {
        const now = panel(id)
        if (!now) return
        openPanel(id)
        use(id)
        if (byKey) now.chrome.takeKeys()
        else now.takeKeys()
    }
    function releaseKeys() {
        if (dock && ready && !dock.Window.activeFocusItem?.visible) takeKeys()
    }
    function takeKeys(byKey) {
        const next = order.includes(inUse) ? inUse : recent.find(id => order.includes(id))
        if (next) return reveal(next, byKey)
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
    function removePlace(id) {
        const one = panel(id)
        closedTrails = Object.assign({}, closedTrails, {
            [id]: { entries: one.history.entries, cursor: one.history.cursor } })
        removePanel(id)
        const left = Object.assign({}, shows)
        delete left[id]
        shows = left
        homes = Panels.forget(homes, id)
        recent = recent.filter(other => other !== id)
        one.destroy()
    }

    function dismiss(id, byKey) {
        if (!panel(id)?.closable || pages.guard(shows[id], () => dismiss(id, byKey))) return
        cancelDrag()
        remember()
        const held = byKey || inUse === id
        const at = order.indexOf(id)
        const next = order[at - 1] ?? order[at + 1]
        quietly(() => removePlace(id))
        // Closing a panel that was not in use leaves the one that was alone.
        if (!held) releaseKeys()
        else if (next) reveal(next, byKey)
        else takeKeys(byKey)
        remember()
    }

    // ------------------------------------------------------------------ arranging
    //
    // `what` is {panel} for one that is here, or {route} for a page from the sidebar.
    // One that is on screen already stands for its panel. `spot` is where it goes:
    //   {kind: "middle", panel}        in place of that one, which takes its place
    //   {kind: "side", panel, side}    beside that one, on "left", "right", "top" or "bottom"
    //   {kind: "edge", side}           beside everything
    //
    // trial() works out what would happen on a copy of the layout, which keeps Quilt's
    // own ids, and place() puts that same copy up. So what the outline shows is what is
    // done, and whatever has not moved is not made again.

    function across(side) { return side === "left" || side === "right" }
    function isBefore(side) { return side === "left" || side === "top" }
    function copyOf(tree) { return JSON.parse(JSON.stringify(tree)) }

    // Whether every panel of a layout has its minimum. A layout that is too big for the
    // window already may stay as big as it is.
    function roomy(tree) {
        const least = LayoutTree.minimumSize(tree, limits()), now = LayoutTree.minimumSize(root, limits())
        return least.width <= Math.max(width, now.width) + 1 && least.height <= Math.max(height, now.height) + 1
    }
    // Beside another panel, which gives up half its space. In a row or column both are
    // in already it only changes places, and every size stays what it was.
    function beside(tree, id, spot) {
        const next = LayoutTree.findStackOf(tree, spot.panel), moving = LayoutTree.findStackOf(tree, id)
        const split = LayoutTree.findParent(tree, next)
        if (!moving || !split || split.type !== (across(spot.side) ? "row" : "column") || !split.children.includes(moving))
            return LayoutTree.splitAt(LayoutTree.removePanel(tree, id), next.id, id, spot.side, .5)
        const others = split.children.filter(one => one !== moving)
        others.splice(others.indexOf(next) + (isBefore(spot.side) ? 0 : 1), 0, moving)
        split.children = others
        return tree
    }
    // Beside everything. It gets as much as each of the others would have if they were
    // equal, and they keep their proportions in what is left.
    function outside(tree, id, side) {
        const type = across(side) ? "row" : "column"
        const moving = LayoutTree.findStackOf(tree, id)
        if (moving && tree.type === type && tree.children.includes(moving)) {
            const others = tree.children.filter(one => one !== moving)
            tree.children = isBefore(side) ? [moving].concat(others) : others.concat(moving)
            return tree
        }
        const rest = LayoutTree.removePanel(tree, id)
        const others = rest.type === type ? rest.children : [Object.assign(rest, { size: 1 })]
        const added = LayoutTree.makeStack([id], id, 1 / (others.length + 1))
        others.forEach(one => one.size *= 1 - added.size)
        return LayoutTree.normalize(LayoutTree.makeSplit(type, isBefore(side) ? [added].concat(others) : others.concat(added), 1))
    }

    // {panel, tree, rect, fits, label}, or null when it would change nothing. `panel` is
    // the one that moves, or "" for a new one, which is called "new" in the tree. There
    // is no `tree` when all that changes is the page of a panel.
    function trial(what, spot) {
        const id = what.panel || (what.route ? pages.holding(what.route) : "")
        if (spot.panel && (spot.panel === id || !order.includes(spot.panel))) return null
        const at = titleOf(shows[spot.panel])
        const here = order.includes(id)
        if (spot.kind === "middle") {
            // One in a window of its own shows only some pages, so it does not swap.
            if (id && !here) return null
            const tree = id ? Panels.swap(root, id, spot.panel) : null
            return { panel: id, tree: tree, rect: geometry.rects[panel(spot.panel)._stackId], fits: true,
                     label: id ? "Swap with " + at : "Show " + (what.route.label || what.route.title || "it") + " here" }
        }
        if (here && order.length < 2) return null
        const name = id || "new"
        const tree = spot.kind === "side" ? beside(copyOf(root), name, spot) : outside(copyOf(root), name, spot.side)
        if (here && String(LayoutTree.panelIds(tree)) === String(order) && sameShape(tree, root)) return null
        const fits = roomy(tree) && (id !== "" || Object.keys(shows).length < Panels.limit)
        const words = { left: "Left of ", right: "Right of ", top: "Above ", bottom: "Below " }
        return { panel: id, tree: tree, fits: fits,
                 rect: LayoutTree.computeLayout(tree, width, height, limits()).rects[LayoutTree.findStackOf(tree, name).id],
                 label: !fits ? "No room" : spot.kind === "side" ? words[spot.side] + at
                     : across(spot.side) ? "Full height" : "Full width" }
    }
    function sameShape(a, b) {
        return a.type === b.type && (a.children?.length === b.children?.length)
            && (a.children ?? []).every((one, i) => sameShape(one, b.children[i]))
    }

    // Does it. False when it changes nothing, or there is no room, or the page has gone.
    function place(what, spot) {
        const found = trial(what, spot)
        if (!found?.fits || busy) return false
        if (!found.tree) return pages.putIn(spot.panel, what.route)
        let id = found.panel
        if (id) {
            // It may come from a window of its own.
            if (!order.includes(id)) closePanel(id)
            arrange(found.tree, [], [])
            put(id, shows[id])
        } else id = arrange(found.tree, [{ name: "new", route: what.route }], [])[0]
        if (id) reveal(id)
        return !!id
    }
    // Puts up a layout, as one thing to undo. `added` are its new panels, as {name, route}
    // with what `tree` calls each, and `gone` are the ones it has no place for. A new
    // panel has its page before Quilt has the panel, so none is ever empty. If one cannot
    // get its page nothing changes. Returns the new panels.
    function arrange(tree, added, gone) {
        cancelDrag()
        remember()
        const made = []
        for (const one of added) {
            const id = addPlace().panelId
            made.push(id)
            Object.assign(LayoutTree.findStackOf(tree, one.name), { panels: [id], current: id })
            if (pages.open(id, one.route, { put: true, silently: true, unasked: true })) continue
            made.forEach(removePlace)
            return []
        }
        quietly(() => {
            mutate(() => tree, false)
            gone.forEach(removePlace)
        })
        remember()
        return made
    }

    function swap(a, b) { return place({ panel: a }, { kind: "middle", panel: b }) }
    // The panel on one side of another: of those that touch it there, the one that does
    // so for the longest stretch. Or "".
    function neighbor(id, side) {
        const rect = one => geometry.rects[panel(one)._stackId]
        const own = rect(id), wide = across(side)
        const start = wide ? "x" : "y", size = wide ? "width" : "height"
        const along = wide ? "y" : "x", length = wide ? "height" : "width"
        const shared = one => Math.min(own[along] + own[length], one[along] + one[length]) - Math.max(own[along], one[along])
        const gap = one => isBefore(side) ? own[start] - one[start] - one[size] : one[start] - own[start] - own[size]
        return order.filter(one => one !== id && Math.abs(gap(rect(one))) <= style.gap + 2 && shared(rect(one)) > 0)
            .reduce((most, one) => !most || shared(rect(one)) > shared(rect(most)) ? one : most, "")
    }

    // Where a new panel goes when nobody says: the right edge, or else the bottom.
    function spare() {
        return ["right", "bottom"].map(side => ({ kind: "edge", side: side })).find(spot => trial({}, spot)?.fits) ?? null
    }
    function roomToAdd() { return !!spare() }
    // A page in a panel of its own. One that is on screen has that already. Returns the
    // panel, or "" with the reason said.
    function add(route) {
        const there = pages.holding(route)
        if (there) {
            pages.navigate(route, { locate: true })
            return there
        }
        const spot = spare()
        if (spot) return place({ route: route }, spot) ? pages.holding(route) : ""
        commands.navigationFailed("There is no room for another panel. Close one or make the window wider.")
        return ""
    }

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
        arrange(tree, added, order.slice(one.count))
        if (!order.includes(inUse)) takeKeys()
        return true
    }
    function fits(id) {
        const one = Panels.shapes.find(one => one.id === id)
        return !!one && roomy(LayoutTree.parse(one.tree(Array.from({ length: one.count }, (_, i) => "new-" + i))))
            && Object.keys(shows).length + one.count - order.length <= Panels.limit
    }

    // Dragging a heading or a sidebar entry, by whoever has the pointer. See PlaceDrag.
    // A window of its own is for Quilt's drag, which PanelChrome starts.
    property var carried: null          // what is being dragged, or null
    property var drop: null             // what letting go would do: a trial() and its `spot`
    signal dragCancelled()
    function carry(what) {
        cancelDrag()
        hint = null
        carried = what
    }
    function cancelDrag() {
        if (!carried) return
        carried = null
        drop = null
        dragCancelled()
    }
    function preview(point) {
        if (!carried) return
        const x = point.x, y = point.y
        if (x < 0 || y < 0 || x > width || y > height) {
            drop = null
            return
        }
        const nearest = (left, right, top, bottom) => {
            const least = Math.min(left, right, top, bottom)
            return least === left ? "left" : least === right ? "right" : least === top ? "top" : "bottom"
        }
        // The outer rim is beside everything, where that is not the same as beside the
        // one panel there is.
        let spot = { kind: "edge", side: nearest(x, width - x, y, height - y) }
        if (order.length < 2 || Math.min(x, width - x, y, height - y) >= 12) {
            const id = order.find(id => {
                const r = geometry.rects[panel(id)._stackId]
                return x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height
            })
            if (!id) return                                 // over a divider: as it was
            const r = geometry.rects[panel(id)._stackId]
            const dx = (x - r.x) / r.width, dy = (y - r.y) / r.height
            spot = Math.min(dx, 1 - dx, dy, 1 - dy) < .25
                ? { kind: "side", panel: id, side: nearest(dx, 1 - dx, dy, 1 - dy) } : { kind: "middle", panel: id }
        }
        // A side without room is not the middle instead: that would replace a page.
        const found = trial(carried, spot)
        drop = found ? Object.assign(found, { spot: spot }) : null
    }
    function release() {
        const what = carried, spot = drop?.fits ? drop.spot : null
        carried = null
        drop = null
        return !!what && !!spot && place(what, spot)
    }
    // Where a page would open, for as long as its sidebar entry is rested on. With one
    // panel there is nothing to say.
    property var hint: null
    function foresee(route) {
        hint = null
        if (!route || carried || order.length < 2) return
        const to = pages.destination(route)
        if (order.includes(to.panel))
            hint = { rect: geometry.rects[panel(to.panel)._stackId],
                     label: (route.label || route.title) + (to.why === "here" ? " is here" : " opens here") }
    }
    onShowsChanged: hint = null
    onOrderChanged: hint = null

    component Marker: Rectangle {
        property var at: null           // {rect, label}
        readonly property alias label: words.text
        parent: dock; z: 100
        visible: !!at
        x: at?.rect.x ?? 0; y: at?.rect.y ?? 0
        width: at?.rect.width ?? 0; height: at?.rect.height ?? 0
        Rectangle {
            // There may be anything under the words, so they have a ground of their own.
            anchors.centerIn: parent
            width: words.width + 2 * theme.metrics.spacing; height: words.height + theme.metrics.spacing
            radius: height / 2
            color: theme.palette.canvas
            border.color: theme.palette.border
        }
        C.Label {
            id: words
            anchors.centerIn: parent
            width: Math.min(implicitWidth, parent.width - 2 * theme.metrics.spacing)
            elide: Text.ElideRight
            text: parent.at?.label ?? ""
            textStyle: "body"
        }
    }
    property Marker dropMarker: Marker {
        objectName: "dropPreview"
        at: dock.drop
        // The accent where something can go, and a faint neutral where it cannot.
        color: theme.alpha(at?.fits ? theme.palette.accent : theme.palette.text, at?.fits ? .25 : .06)
        border.color: at?.fits ? theme.palette.accent : theme.palette.border
    }
    property Marker hintMarker: Marker {
        objectName: "openPreview"
        at: dock.hint
        color: "transparent"
        border.color: theme.palette.accent
    }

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
    // `lost` are panels whose page is not the one they had. See undo().
    function apply(state, lost) {
        arranging()
        const before = Object.keys(shows)
        if (!windowsEnabled) state = Layouts.docked(state)
        last = Math.max(last, Layouts.highest(state))
        for (const what of state.copies) if (!browserAt(what.id)) create(what.id, what)
        state = pages.prepare(state)
        const ids = Layouts.idsOf(state.layout)
        for (const id of ids) if (!panel(id)) addPlace(id)
        workspaceId = workspaces.find(state.preset) ? state.preset : ""
        navigation.expandedWidth = state.rail
        navigation.collapsed = state.collapsed
        // The pages of a panel that is about to go leave it before it does.
        const old = before.filter(id => !ids.includes(id))
        shows = state.shows
        const restored = restoreLayout(state.layout)
        old.forEach(removePlace)
        homes = state.homes
        recent = state.recent
        for (const id of ids) if (!lost?.includes(id)) pages.seed(id)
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
                next = Layouts.seat(pages.plan(next), { shows: shows, copies: before.copies, last: last })
                ready = false
                opened = apply(next)
                if (!opened) apply(before)
            }
        } catch (error) {
            console.warn("Cannot open the workspace:", error)
            if (!ready) apply(before)
        }
        ready = true
        if (opened) remember()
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
        workspaces.load(settings)
        const recovery = leftUnsaved()
        if (recovery && JSON.parse(store.sessionValue(unsavedKey,"")).version !== Layouts.version)
            store.setSessionValue(unsavedKey,JSON.stringify(recovery))
        let opened = false
        try {
            const state = resetLayout ? null : readSession(sessionKey)
            opened = !!state && apply(pages.plan(state))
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
    readonly property bool busy: resizing || !!navigation?.resizing || !!manager?.dragPanel

    function remember() {
        if (!ready || busy) return
        const now = snapshot()
        if (!Layouts.valid(now)) return
        if (previous && !Layouts.unmoved(now, previous)) {
            undoStack = undoStack.slice(1 - undoLimit).concat([previous])
            const known = {}
            for (const state of undoStack)
                for (const id in state.shows) if (closedTrails[id]) known[id] = closedTrails[id]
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
            undone = apply(pages.plan(state), lost)
            if (undone) lost.forEach(id => pages.regain(id))
        } catch (error) { console.warn("Cannot undo:", error) }
        if (!undone) apply(now)
        undoStack = undoStack.slice(0,-1)
        ready = true
        previous = snapshot()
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
        if (ready && !resizing) debounce.restart()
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
        if (ready && !panel(inUse)?.visible) quietly(() => use(recent.find(id => order.includes(id)) ?? ""))
    }
    function shutdown() {
        cancelDrag()
        flush()
        ready = false
    }
}
