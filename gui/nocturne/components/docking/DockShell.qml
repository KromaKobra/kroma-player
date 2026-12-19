pragma ComponentBehavior: Bound

import QtQuick
import Nocturne
import Quilt as Q
import Quilt.Style as S

import "../playback"
import "Workspace.js" as Workspace

import "../shell"

Q.DockArea {
    id: dock
    objectName: "nocturneDock"
    S.ThemeScope.spec: QuiltBridge.page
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
    readonly property alias detailsHost: details.body
    readonly property alias lyricsHost: lyrics.body
    property real detailsWidth: 320

    // ------------------------------------------------------------- measurements

    // Details by itself at the right-hand edge is the one panel with a width of
    // its own, which the window's edge handle sets.
    function atEdge(tree) {
        const last = tree?.type === "row" ? tree.children[tree.children.length - 1] : null
        return last?.type === "tabs" && last.panels.length === 1 && last.panels[0] === "details"
    }
    readonly property bool edgeDetails: { revision; return atEdge(root) }
    // What Quilt's layout functions need to know, with some limits replaced.
    function limits(replaced) {
        return { gap: style.gap, margin: style.margin, tabHeight: style.tabHeight,
                 hideSingleTabs: style.hideSingleTabs,
                 constraints: id => Object.assign({ minimumWidth: 0, minimumHeight: 0, maximumWidth: Infinity,
                     maximumHeight: Infinity }, replaced[id] ?? { minimumWidth: panel(id)?.minimumWidth ?? 0,
                                                                  minimumHeight: panel(id)?.minimumHeight ?? 0 }) }
    }
    readonly property var slimDetails: ({ minimumWidth: 240, minimumHeight: 220 })
    // The narrowest the canvas can be with everything in it at its minimum.
    readonly property real leastWidth: {
        revision
        return root ? Q.LayoutTree.minimumSize(root, limits({ details: slimDetails })).width : 0
    }
    readonly property real minimumRowWidth: leastWidth + (navigation?.displayedWidth ?? 0)
    // How wide Details can be at the edge without pushing a view below its own.
    readonly property real detailsRoom: width - leastWidth + (edgeDetails ? 240 : -style.gap)

    component ViewPanel: Q.DockPanel {
        id: view
        readonly property string plainTitle: Workspace.titles[Workspace.routes.indexOf(panelId)] || ""
        title: dock.commands?.titleOf(panelId) || plainTitle
        openOnStart: false
        floatable: dock.windowsEnabled && Workspace.detachable.includes(panelId)
        closable: panelId !== dock.mainViewId
        minimumWidth: 320
        minimumHeight: 220
        background: isPoppedOut ? Theme.bg : "transparent"
        clip: true
        readonly property NavigationHistory history: NavigationHistory {}
        readonly property alias body: body
        Item {
            id: body
            anchors.fill: parent
            anchors.topMargin: view.chrome?.headingHeight ?? 0
            clip: true
        }
        // Built the first time the view opens. Most stay closed all session.
        readonly property PanelChrome chrome: heading.item
        property bool opened: false
        onIsOpenChanged: if (isOpen) opened = true
        Loader {
            id: heading
            anchors.fill: parent
            z: 20
            active: view.opened
            sourceComponent: PanelChrome { pane: view; shell: dock }
        }
        function takeKeys() { forceActiveFocus(Qt.OtherFocusReason) }
        onVisibleChanged: if (!visible) Qt.callLater(dock.releaseKeys)
    }

    ViewPanel { panelId: "home" }
    ViewPanel { panelId: "playing" }
    ViewPanel { panelId: "queue" }
    ViewPanel { panelId: "search" }
    ViewPanel { panelId: "playlists" }
    ViewPanel { panelId: "songs" }
    ViewPanel { panelId: "artists" }
    ViewPanel { panelId: "albums" }
    ViewPanel { panelId: "settings" }
    ViewPanel { panelId: "backing" }
    ViewPanel { panelId: "trackEditor" }
    ViewPanel { panelId: "import" }
    ViewPanel { panelId: "artist" }
    ViewPanel { panelId: "artistEditor" }
    ViewPanel { panelId: "album" }
    ViewPanel { panelId: "albumEditor" }
    ViewPanel { panelId: "source" }
    ViewPanel { panelId: "history" }
    ViewPanel { panelId: "start" }

    ViewPanel {
        id: details
        panelId: "details"
        // Below its minimum only while the edge handle is closing it.
        minimumWidth: dock.edgeDetails ? Math.min(dock.detailsWidth, Math.max(240, dock.detailsRoom)) : 240
        maximumWidth: dock.edgeDetails ? minimumWidth : Infinity
    }
    ViewPanel { id: lyrics; panelId: "lyrics"; minimumWidth: 280 }
    ViewPanel {
        id: artwork
        panelId: "artwork"
        minimumWidth: 280
        minimumHeight: 320

        // Nothing to keep, so it is built the first time it is seen and let go
        // of when the panel closes.
        property bool wanted: false
        onVisibleChanged: if (visible) wanted = true
        onIsOpenChanged: if (!isOpen) wanted = false

        Loader {
            anchors.fill: parent
            anchors.margins: Theme.gap
            anchors.topMargin: artwork.chrome?.headingHeight ?? 0
            active: artwork.wanted
            sourceComponent: Item {
                ArtworkPane {
                    id: sleeve
                    objectName: "artworkPanel"
                    anchors.fill: parent
                    visible: playerVM.has_current_track
                    coverHash: ""
                    onDetailsRequested: dock.windowState.showDetails(true)
                }
                // Behind another tab it keeps the last cover and asks for none.
                Binding {
                    target: sleeve
                    property: "coverHash"
                    value: playerVM.current_track_cover_hash
                    when: sleeve.visible
                    restoreMode: Binding.RestoreNone
                }
                Text {
                    anchors.centerIn: parent
                    visible: !playerVM.has_current_track
                    text: "Nothing playing"
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzBody
                }
            }
        }
    }

    readonly property string sessionKey: "window.workspace"
    property var store
    property var windowState
    property var navigation
    property bool ready: false
    property var tree
    property bool protectedSession: false

    // --------------------------------------------------------------- what is open

    function isOpen(id) { return !!panel(id)?.isOpen }
    function group(id) {
        if (!tree) return []
        for (const node of [tree.main, ...tree.windows.map(w => w.layout)]) {
            const match = Workspace.find(node, id)
            if (match) return match.group.tabs
        }
        return []
    }
    function currentIn(stackId) { return Q.LayoutTree.findStack(root, stackId)?.current ?? "" }

    // What the browsing tab shows. One tab is where the sidebar goes, and it and
    // the group it is in are the main area. The role belongs to the place and not
    // to the view: what navigation puts there has it next, and what is moved away
    // loses it. It is never worked out from focus, size or which tab is in front.
    //
    // Quilt has no part in this. Its `layout.main` is the whole of the main window.
    property string mainViewId: "home"
    readonly property string mainStackId: { revision; return Q.LayoutTree.findStackOf(root, mainViewId)?.id ?? "" }
    // The sidebar entry for it.
    readonly property string browsing: Workspace.collection(browserAt(mainViewId)?.kind || mainViewId)
    // The sidebar entries that have something on screen, in any window.
    readonly property var lit: {
        revision
        const found = {}
        for (const id of Workspace.routes.concat(browsers.map(one => one.panelId))) {
            const one = panel(id)
            if (one?.visible) found[Workspace.collection(one.kind || id)] = true
        }
        return found
    }

    // The view that was used last. Shortcuts, the title bar's history and Open in
    // new panel are about this one. It never says where the sidebar goes.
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
        // A press on one view takes the keyboard from another.
        let item = keyed
        while (item && item !== activePanel) item = item.parent
        if (!item && !activePanel.isPoppedOut) activePanel.takeKeys()
    }
    // For changes that leave the keyboard, and the view in use, where they are.
    property bool quiet: false
    // Views are about to be moved or given another size, all at once.
    signal arranging()
    function quietly(change) {
        arranging()
        quiet = true
        try { change() } finally { quiet = false }
    }

    function reveal(id, byKey) {
        openPanel(id)
        const now = panel(id)
        use(id)
        if (byKey) now.chrome.takeKeys()
        else now.takeKeys()
    }
    function releaseKeys() {
        if (dock && ready && !dock.Window.activeFocusItem?.visible) takeKeys()
    }
    function takeKeys(byKey) {
        const next = panel(inUse)?.visible && !panel(inUse).isPoppedOut ? inUse : currentIn(mainStackId)
        if (next) return reveal(next, byKey)
        use("")
        forceActiveFocus()
    }

    function dismiss(id, byKey) {
        if (!isOpen(id) || id === mainViewId || pages.guard(id, () => dismiss(id, byKey))) return
        cancelPlacement()
        remember()
        const held = byKey || inUse === id
        const tabs = group(id)
        const at = tabs.indexOf(id)
        const next = tabs[at + 1] || tabs[at - 1]
        quietly(() => {
            if (id === "details" && edgeDetails) withdrawDetails()
            else closePanel(id)
            if (next) openPanel(next)
        })
        // Closing a view that was not in use leaves the one that was alone.
        if (!held) releaseKeys()
        else if (next) reveal(next, byKey)
        else takeKeys(byKey)
        remember()
    }
    // Puts one panel where another is, in front or behind as that one was.
    function swap(from, to) {
        const tabs = group(from)
        const shown = currentIn(panel(from)._stackId)
        quietly(() => {
            manager.movePanel(to, dock, { kind: "tab", stackId: panel(from)._stackId, index: tabs.indexOf(from) })
            if (from === mainViewId) mainViewId = to
            closePanel(from)
            if (shown !== from) openPanel(shown)
        })
    }
    function reorder(id, by) {
        const at = group(id).indexOf(id)
        if (at + by < 0 || at + by >= group(id).length) return
        const p = panel(id)
        manager.movePanel(id, p.dockArea, { kind: "tab", stackId: p._stackId, index: by < 0 ? at - 1 : at + 2 })
        reveal(id, true)
        remember()
    }
    // Moves a divider of this view as a mouse drag would. Quilt clamps the
    // distance to both sides' minima and moves linked dividers together.
    function adjust(id, amount, fraction) {
        if (id === "details" && edgeDetails) {
            const wide = fraction ? width * fraction : windowState.infoWidth + amount
            windowState.infoWidth = Math.max(240, Math.min(520, detailsRoom, wide))
            return changed()
        }
        const p = panel(id)
        const area = p.dockArea
        const pos = p.mapToItem(area, 0, 0)
        const x = pos.x + p.width / 2
        const y = pos.y + p.height / 2
        const gap = area.style.gap / 2
        for (const edge of [[pos.x + p.width + gap, y, 1, true], [pos.x - gap, y, -1, true],
                            [x, pos.y + p.height + gap, 1, false], [x, pos.y - gap, -1, false]]) {
            if (!area.beginResize(edge[0], edge[1], false)) continue
            const delta = fraction ? (edge[3] ? area.width * fraction - p.width : area.height * fraction - p.height) : amount
            area.resize(edge[3] ? Qt.point(delta * edge[2], 0) : Qt.point(0, delta * edge[2]), false)
            area.endResize()
            return
        }
    }

    // --------------------------------------------------------------- placing views
    //
    // Everything that puts a view somewhere goes through place(), from a click, a
    // menu or a drag. What to place is an action: the id of a view that is open,
    // or a page to make ready, which is only done once its place is settled. See
    // LiveRoutes.action(). Where is a spot: one of Quilt's drop targets, or
    // { kind: "replace", slot: id } for the place another view has now.
    //
    // A view that is moved out of the browsing tab leaves the page before it
    // there. The same trial() says what that will look like, whether it fits and
    // where everything goes, so a drag, a menu and a shortcut do the same thing.

    property var pending: null      // what is being placed, while the user picks from several spots
    property var carried: null      // or while it is dragged
    property var drop: null         // the spot it would land in, and its rectangle
    property Item _before: null     // what had the keyboard when the question came up
    signal dragCancelled()

    function moving(id) {
        const one = panel(id)
        return { id: id, title: one.title, size: { minimumWidth: one.minimumWidth, minimumHeight: one.minimumHeight } }
    }

    // What would be left in the browsing tab, or null for any other view. Worked
    // out once for as long as it is being moved.
    function leaves(action) {
        if (!action.id || action.id !== mainViewId) return null
        if (action.leaves === undefined) action.leaves = pages.retreat(action.id)
        return action.leaves
    }
    // Tries a spot out on a copy of the layout. Nothing if it changes nothing.
    // `fits` is whether every view keeps its minimum, and the rectangles are the
    // ones Quilt will give it and what it leaves behind.
    function trial(action, spot) {
        const id = action.id || "new"
        const size = { details: slimDetails }
        const tree = JSON.parse(JSON.stringify(root))
        const left = leaves(action)
        if (left) {
            // What stays is in its place before the view goes. It may not have a panel yet.
            const stack = Q.LayoutTree.findStackOf(tree, id)
            stack.panels = stack.panels.map(one => one === id ? "left" : one)
            if (stack.current === id) stack.current = "left"
            size.left = left.size
        } else if (id === mainViewId || action.id && Q.LayoutTree.isNoop(root, [id], spot)) return null
        const next = Q.LayoutTree.applyDrop(tree, [id], spot, () => true, id)
        if (id !== "details") size[id] = action.size
        const least = Q.LayoutTree.minimumSize(next, limits(size))
        if (atEdge(next)) {
            const wide = Math.max(240, Math.min(windowState.infoWidth, width - least.width + 240))
            size.details = { minimumWidth: wide, maximumWidth: wide, minimumHeight: 220 }
        }
        const rects = Q.LayoutTree.computeLayout(next, width, height, limits(size)).rects
        const at = Q.LayoutTree.findStackOf(next, id).id
        const behind = left ? Q.LayoutTree.findStackOf(next, "left").id : at
        return { spot: spot, tree: next, rect: rects[at],
                 fits: least.width <= width + 1 && least.height <= height + 1,
                 left: behind === at ? null : { title: left.title, rect: rects[behind] } }
    }
    // Whether a saved layout would leave every view its minimum, with the sidebar
    // of that state. A session is read before the canvas has its size, so this goes
    // by the window.
    function roomFor(layout, state) {
        const least = Q.LayoutTree.minimumSize(Q.LayoutTree.parse(layout), limits({ details: slimDetails }))
        return least.width <= windowState.width - (state.collapsed ? navigation.collapsedWidth : state.rail)
            && least.height <= windowState.height - Theme.titleBarHeight - Theme.playerHeight
    }
    // The first of these sides of a group with room for it, or else the group.
    function beside(action, stackId, sides) {
        for (const side of sides) {
            const found = trial(action, { kind: "split", stackId: stackId, side: side, fraction: .5 })
            if (found?.fits) return found.spot
        }
        return trial(action, { kind: "tab", stackId: stackId })?.spot ?? null
    }
    // On one side of the browsing tab, or in a new tab with it when that is what
    // was asked for or there is no room.
    function placeByMain(action, mode, silently) {
        const spot = beside(action, mainStackId, mode === "tab" ? [] : [mode])
        if (spot) return place(action, spot, silently)
        // It is a tab there already, and there is no room for more than that.
        reveal(action.id)
        return true
    }
    // Shows a panel, and opens it beside the browsing tab if it is not open there.
    function add(id) {
        if (isOpen(id) && id !== mainViewId) return reveal(id)
        const page = isOpen(id) ? null : Workspace.viewOf(id)
        placeByMain(page ? pages.action(page) : moving(id), "right")
    }

    // Where a view goes on one side of the browsing tab's group. `why` is the
    // reason it cannot, in as few words as fit in a menu.
    function toward(id, side) {
        const shape = node => node.panels ?? [node.type, node.children.map(shape)]
        const found = trial(moving(id), { kind: "split", stackId: mainStackId, side: side, fraction: .5 })
        const there = !!found && JSON.stringify(shape(found.tree)) === JSON.stringify(shape(root))
        return { spot: found?.spot ?? null, why: there ? "Already there" : found && !found.fits ? "No room" : "" }
    }
    function moveTo(id, side) {
        cancelPlacement()
        const to = toward(id, side)
        return !!to.spot && !to.why && place(moving(id), to.spot)
    }

    // Moves a view with one of the groups there are, by the view that is on top of
    // each: into it, or to a side of it. It asks when there are several. `origin`
    // is the view itself when it is being split from its own group, which settles it.
    function spotsFor(action, mode, origin) {
        const found = {}
        for (const stackId of geometry.stackIds) {
            if (!origin && panel(action.id)._stackId === stackId) continue
            const spot = beside(action, stackId, mode === "tab" ? [] : [mode])
            if (spot) found[currentIn(stackId)] = spot
        }
        return found
    }
    function request(id, mode, origin) {
        cancelPlacement()
        const action = moving(id)
        const spots = spotsFor(action, mode, origin)
        const tops = Object.keys(spots)
        const own = origin ? tops.find(id => group(id).includes(origin)) : ""
        if (own || tops.length === 1) return place(action, spots[own || tops[0]])
        if (!tops.length) return false
        _before = Window.activeFocusItem
        pending = { action: action, spots: spots }
        panel(tops[0]).chrome.ask()
        return true
    }
    // The keyboard stays with the question, and goes round the views it is about.
    function askNext(id, by) {
        const tops = Object.keys(pending.spots)
        panel(tops[(tops.indexOf(id) + by + tops.length) % tops.length]).chrome.ask(by < 0)
    }
    // What choosing a view would do, in as few words as fit over it.
    function prompt(id) {
        const spot = pending?.spots[id]
        if (!spot) return ""
        const title = pending.action.title
        const name = title.length > 24 ? title.slice(0, 23).trim() + "…" : title
        return spot.kind === "tab" ? "Stack " + name + " here"
            : "Open " + name + " " + sideNames[spot.side]
    }
    function choose(id) {
        const spot = pending?.spots[id]
        if (!spot) return false
        const action = pending.action
        pending = null
        drop = null
        return place(action, spot)
    }
    // Shows the spot a choice stands for, as a drag over it would.
    function aim(id) {
        const spot = pending?.spots[id]
        drop = spot ? landing(pending.action, spot) : null
    }
    function cancelPlacement() {
        const asked = !!pending
        if (carried) dragCancelled()
        pending = null
        carried = null
        drop = null
        if (asked && _before?.visible) _before.forceActiveFocus(Qt.OtherFocusReason)
        _before = null
    }

    // True once it is there. It is not while there are unsaved edits to ask about,
    // and the answer comes back through here.
    function place(action, spot, silently) {
        const slot = spot.kind === "replace" ? spot.slot : ""
        if (slot && !isOpen(slot)) return false
        if (!slot && action.id && action.id === mainViewId) return extract(action, spot, silently)
        const again = () => place(action, spot, silently)
        const meant = action.id || action.at?.(slot) || ""
        if (slot && slot !== meant && pages.guard(slot, again)) return false
        remember()
        const id = action.id || action.open(slot, again)
        if (!id) return false
        const fresh = !isOpen(id)
        const move = () => {
            if (slot && slot !== id) {
                manager.movePanel(id, dock, { kind: "tab", stackId: panel(slot)._stackId, index: group(slot).indexOf(slot) })
                if (slot === mainViewId) mainViewId = id
                closePanel(slot)
            } else if (slot) openPanel(id)
            else if (id === "details" && spot.kind === "edge") evenly(() => manager.movePanel(id, dock, spot))
            else manager.movePanel(id, dock, spot)
        }
        quietly(move)
        if (action.done) action.done(id, slot, fresh)
        if (!silently) reveal(id)
        remember()
        return true
    }

    // Moves the view in the browsing tab somewhere else, and the page before it
    // back into the tab. That one goes in first, so the tab is never empty and
    // there is always something to split. Both happen or neither does. The view
    // starts a history of its own where it is put, and the one it had stays here.
    function extract(action, spot, silently) {
        const id = action.id
        const found = trial(action, spot)
        if (!found) return false
        if (!found.fits && spot.kind !== "tab") {
            commands.navigationFailed("There is no room for " + action.title + " there. Try a new tab")
            return false
        }
        remember()
        const before = snapshot()
        const history = pages.trail(id)
        const was = { entries: history.entries, cursor: history.cursor }
        const keys = Window.activeFocusItem
        let left = ""
        try {
            left = pages.bring(action.leaves)
            if (left) quietly(() => {
                const stackId = mainStackId
                const shown = currentIn(stackId)
                manager.movePanel(left, dock, { kind: "tab", stackId: stackId, index: group(id).indexOf(id) })
                mainViewId = left
                manager.movePanel(id, dock, spot)
                if (shown !== id) openPanel(shown)
            })
        } catch (error) { console.warn("Cannot move a view:", error) }
        if (!left || !isOpen(left) || !isOpen(id)) {
            ready = false
            apply(before, true)
            ready = true
            previous = snapshot()
            if (keys?.visible) keys.forceActiveFocus(Qt.OtherFocusReason)
            commands.navigationFailed(action.title + " could not be moved. Nothing was changed.")
            return false
        }
        pages.resume(left, action.leaves)
        pages.resume(id, null)
        if (!silently) reveal(id)
        remember({ id: id, was: was })
        return true
    }
    // How far the browsing tab has got.
    function reached() {
        const own = pages.trail(mainViewId)
        return JSON.stringify([mainViewId, own.cursor, own.entries.map(entry => entry.key)])
    }

    // Dragging a heading or a sidebar entry, by whoever has the pointer. A window
    // of its own is for Quilt's drag, which PanelChrome starts where it is allowed.
    function carry(action) {
        cancelPlacement()
        carried = action
    }
    readonly property var sideNames: ({ left: "to the left", right: "to the right", top: "above", bottom: "below" })
    function landing(action, spot) {
        const found = trial(action, spot)
        if (!found) return null
        const side = spot.side || "tab"
        const box = rect => ({ x: rect.x, y: rect.y, w: rect.width, h: rect.height })
        return Object.assign(box(found.rect), {
            spot: spot, side: side, fits: found.fits, left: found.left && Object.assign(box(found.left.rect), { label: found.left.title }),
            label: spot.kind === "tab" ? "Stack here" : spot.kind === "edge" ? "Dock at the " + side : "Split " + ({ top: "above", bottom: "below" }[side] ?? side) })
    }
    function preview(point) {
        if (!carried) return
        const x = point.x, y = point.y
        if (x < 0 || y < 0 || x > width || y > height) {
            drop = null
            return
        }
        const nearest = (dx, dy) => Math.min(dx, 1 - dx) < Math.min(dy, 1 - dy)
            ? dx < .5 ? "left" : "right" : dy < .5 ? "top" : "bottom"
        const tries = []
        // The outer rim is beside everything, where that is not the same as
        // beside the one group there is.
        if (root.type !== "tabs" && Math.min(x, y, width - x, height - y) < 16)
            tries.push({ kind: "edge", side: nearest(x / width, y / height), fraction: .3 })
        const stackId = geometry.stackIds.find(id => {
            const r = geometry.rects[id]
            return x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height
        })
        if (!stackId) return                        // over a divider: as it was
        const r = geometry.rects[stackId]
        const dx = (x - r.x) / r.width, dy = (y - r.y) / r.height
        if (Math.min(dx, dy, 1 - dx, 1 - dy) < .25)
            tries.push({ kind: "split", stackId: stackId, side: nearest(dx, dy), fraction: .5 })
        // The browsing tab put down on itself is as it was. It is split from there,
        // or it is told why not.
        const own = leaves(carried) && stackId === mainStackId
        if (!own) tries.push({ kind: "tab", stackId: stackId })
        const found = tries.map(spot => landing(carried, spot))
        drop = found.find(one => one && (one.fits || one.side === "tab"))
            ?? (own && found.length ? { spot: null, side: "", x: r.x, y: r.y, w: r.width, h: r.height, left: null,
                                        label: "No room " + sideNames[found[found.length - 1].side] } : null)
    }
    function release() {
        const action = carried, spot = drop?.spot
        carried = null
        drop = null
        return !!action && !!spot && place(action, spot)
    }

    // Details opens at the right-hand edge, where the handle is, or with the view
    // that is there when that leaves no room. Nothing is replaced, so there is
    // nothing to ask, and the list it describes keeps the keyboard.
    function openDetails(edgeOnly) {
        if (details.visible) return true
        if (details.isOpen) {
            quietly(() => openPanel("details"))
            return true
        }
        cancelPlacement()
        const action = moving("details")
        const edge = { kind: "edge", side: "right", fraction: Math.min(.5, windowState.infoWidth / Math.max(1, width)) }
        if (trial(action, edge).fits) return place(action, edge, true)
        if (edgeOnly) return false
        const last = geometry.stackIds.reduce((a, b) => geometry.rects[b].x > geometry.rects[a].x ? b : a)
        return place(action, { kind: "tab", stackId: last }, true)
    }

    // And back into the edge, as if it had never been opened.
    function withdrawDetails() { quietly(() => evenly(() => closePanel("details"))) }
    // Quilt takes the room for a column from the largest one and gives it back to
    // the nearest, so showing and hiding Details would keep moving the dividers
    // between the others. Here those keep their shares of what is left.
    function evenly(change) {
        const was = {}
        if (root?.type === "row") root.children.forEach(child => was[child.id] = child.size)
        change()
        if (root?.type !== "row") return
        mutate(tree => {
            const kept = tree.children.filter(child => was[child.id])
            const share = kept.reduce((sum, child) => sum + child.size, 0)
                / kept.reduce((sum, child) => sum + was[child.id], 0)
            kept.forEach(child => child.size = was[child.id] * share)
            return tree
        }, false)
    }

    // Where it would land, and what would be left in the browsing tab.
    component Marker: Rectangle {
        property var spot: null
        property alias label: name.text
        parent: dock; z: 100
        visible: !!spot
        x: spot?.x ?? 0; y: spot?.y ?? 0
        width: spot?.w ?? 0; height: spot?.h ?? 0
        Rectangle {
            // There may be anything under the words.
            visible: name.text !== ""
            anchors.centerIn: parent
            width: name.width + 2 * Theme.gapSm; height: name.height + Theme.gapSm
            radius: height / 2
            color: Theme.alpha(Theme.bg, .8)
        }
        Text {
            id: name
            anchors.centerIn: parent
            width: Math.min(implicitWidth, parent.width - 2 * Theme.gap)
            elide: Text.ElideRight
            text: parent.spot?.label ?? ""
            color: Theme.text
            font.family: Theme.fontFamily; font.pixelSize: Theme.fzBody
        }
    }
    property Marker marker: Marker {
        objectName: "dropPreview"
        spot: dock.drop
        // Over a question the words are on the button.
        label: dock.carried ? spot?.label ?? "" : ""
        color: Theme.alpha(spot?.spot === null ? Theme.text : Theme.accent, spot?.spot === null ? .06 : dock.carried ? .25 : .12)
        border.color: spot?.spot === null ? Theme.lineHard : Theme.accent
    }
    property Marker markerLeft: Marker {
        objectName: "leftPreview"
        spot: dock.drop?.left ?? null
        color: Theme.alpha(Theme.bg, .72)
        border.color: Theme.lineHard
    }
    property string lastSaved: ""
    property Timer debounce: Timer {
        interval: 300
        onTriggered: dock.flush()
    }

    // ------------------------------------------------------- browse panels
    //
    // An artist, album or playlist each, made on request and gone when closed.
    // They are made before a layout naming them is restored, because Quilt
    // leaves out what it does not know. See BrowsePanel.

    property var browsers: []
    function browserAt(id) { return id ? browsers.find(one => one.panelId === id) ?? null : null }
    property Component browser: BrowsePanel { shell: dock }

    function create(id, what) {
        const made = browser.createObject(dock, { panelId: id })
        if (!made) throw new Error("A browse panel could not be made")
        addPanel(made, false)
        browsers = browsers.concat([made])
        made.restore(what)
        return made
    }
    function discard(one) {
        browsers = browsers.filter(other => other !== one)
        removePanel(one.panelId)
        one.destroy()
    }
    // The lowest number nothing has.
    function spareId(taken) {
        let number = 1
        while (panel("browse-" + number) || taken?.includes("browse-" + number)) ++number
        return "browse-" + number
    }
    // One that is about to be placed, or null with the reason said.
    function make(kind, entity, place, quiet) {
        sweep()
        if (browsers.length >= Workspace.browseLimit) {
            commands.navigationFailed("Close a panel to make room for another")
            return null
        }
        const made = create(spareId(), Object.assign({ kind, entity }, place ?? { scroll: 0, selected: [] }))
        if (made.exists) return made
        discard(made)
        if (!quiet) commands.navigationFailed("This item is no longer in your library")
        return null
    }

    // Opens one beside the view it was asked for from, whatever else is there.
    function browse(kind, entity) {
        if (!ready || !BrowsePanels.kinds.includes(kind) || !(entity > 0)) return null
        let made = null
        const action = {
            id: "", title: kind, size: { minimumWidth: 320, minimumHeight: 240 },
            open: () => {
                made = make(kind, entity)
                return made ? made.panelId : ""
            },
            done: () => made.history.push(made.route())
        }
        const by = panel(inUse)
        const near = by?.visible && !by.isPoppedOut && by !== details ? by._stackId : mainStackId
        place(action, beside(action, near, ["right", "bottom"]))
        return made
    }

    function sweep() {
        if (ready) browsers.filter(one => !one.isOpen).forEach(discard)
    }

    Component.onCompleted: BrowsePanels.dock = dock
    Component.onDestruction: if (BrowsePanels.dock === dock) BrowsePanels.dock = null

    // ------------------------------------------------------------ the session

    // No drafts and nothing about playback: where things are, and what they show.
    function snapshot() {
        const state = { version: 2, preset: workspaceId, mainView: mainViewId, routes: pages.descriptors(), layout: saveLayout(),
                        rail: navigation.expandedWidth, collapsed: navigation.collapsed,
                        details: windowState.infoWidth }
        // A closed one is not worth saving, nor is a selection of thousands.
        const open = browsers.filter(one => one.isOpen).map(one => one.describe())
        if (open.length) {
            state.panels = open
            open.forEach(one => {
                if (one.selected.length > Workspace.selectionLimit) one.selected = []
            })
        }
        // Nor is the start page there without a reason, and an earlier version
        // would not know it.
        state.layout.closed = state.layout.closed.filter(id => id !== "start" && !id.startsWith("browse-"))
        return state
    }

    // `keeping` is undo, where a view that comes back goes on with its history.
    function apply(state, keeping) {
        arranging()
        const wanted = state.panels || []
        const before = browsers
        const open = Workspace.routes.filter(isOpen).concat(before.filter(one => one.isOpen).map(one => one.panelId))
        // One that is still here keeps its page and its place. New ones are made
        // first: if one cannot be, nothing on screen has moved yet.
        wanted.filter(what => !before.some(one => one.panelId === what.id))
            .forEach(what => create(what.id, what))
        workspaceId = workspaces.find(state.preset) ? state.preset : ""
        pages.prepare(state)
        mainViewId = state.mainView
        navigation.expandedWidth = state.rail
        navigation.collapsed = state.collapsed
        windowState.infoWidth = state.details
        windowState.infoOpen = !state.layout.closed.includes("details")
        // Quilt only reopens openOnStart panels when a window is unavailable.
        // Keep optional panels reachable even on a launch without the flag.
        if (!windowsEnabled && state.layout.windows.length) {
            const group = Workspace.find(state.layout.main, Workspace.panelsIn(state.layout.main)[0]).group
            for (const win of state.layout.windows) group.tabs.push(...Workspace.panelsIn(win.layout))
            state.layout.windows = []
        }
        const restored = restoreLayout(state.layout)
        tree = saveLayout()
        windowState.infoOpen = details.isOpen
        before.filter(one => !wanted.some(what => what.id === one.panelId)).forEach(discard)
        for (const id of Workspace.routes.concat(browsers.map(one => one.panelId)))
            if (isOpen(id)) pages.seed(id, !keeping && !open.includes(id))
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
        try { return !Workspace.matches(snapshot(), from, roomFor) } catch (_) { return true }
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
        // Default keeps the sidebars it was last left with, as the fixed shell does.
        try { next = Workspace.stage(chosen, id === "default" ? windowState.sidebars() : snapshot()) } catch (_) {}
        return replace(next, "“" + chosen.name + "”")
    }

    function leftUnsaved() {
        let state = null
        try { state = readSession(unsavedKey) } catch (_) {}
        return Workspace.valid(state) ? state : null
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
        cancelPlacement()
        remember()
        const before = snapshot()
        const keep = unsaved()
        let opened = false
        try {
            if (Workspace.valid(next)) {
                Workspace.anchor(next, roomFor)
                pages.plan(next)
                Workspace.seat(next, browsers.map(one => one.describe()))
            }
            if (Workspace.valid(next)) {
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
        return Workspace.valid(state) ? Workspace.define(state) : null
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

    function readSession(key) {
        const raw = store.sessionValue(key,"")
        if (!raw) return null
        const value = JSON.parse(raw)
        if (value?.version === 1 && !store.sessionValue(key+".v1",""))
            store.setSessionValue(key+".v1",raw)
        const index = store.sessionValue("navIndex",13)
        return Workspace.migrate(value, Workspace.destination([0,1,2,3,4,5,13].includes(index)?index:13,Theme.prefs.libraryMode))
    }
    function initialize(settings,host,nav) {
        store = settings
        windowState = host
        navigation = nav
        workspaces.load(settings)
        const recovery = leftUnsaved()
        if (recovery && store.sessionValue(unsavedKey+".v1","") === store.sessionValue(unsavedKey,""))
            store.setSessionValue(unsavedKey,JSON.stringify(recovery))
        let state = null, opened = false
        try {
            state = readSession(sessionKey)
            if (Workspace.valid(state)) pages.plan(Workspace.anchor(state, roomFor))
            opened = Workspace.valid(state) && apply(state)
        } catch (error) { console.warn("Cannot restore the last layout:", error) }
        if (!opened) {
            // What could not be read stays as it is until there is a change to save.
            protectedSession = !!store.sessionValue(sessionKey,"")
            const first = Workspace.stage(workspaces.find("default"),host.sidebars())
            apply(!protectedSession && host.sidebars().open ? Workspace.withDetails(first) : first)
        }
        ready = true
        previous = snapshot()
        schedule()
        Qt.callLater(takeKeys)
    }

    // ----------------------------------------------------------------- undoing
    //
    // One entry for each thing done to the arrangement, however many steps Quilt
    // took over it, and none for what is done inside a view.

    readonly property int undoLimit: 20
    property var undoStack: []
    property var previous: null
    readonly property bool busy: resizing || !!navigation?.resizing || !!windowState?.edgeDragging || !!manager?.dragPanel

    // `moved` is a view that left the browsing tab, and the history it had there.
    function remember(moved) {
        if (!ready || busy) return
        const now = snapshot()
        if (!Workspace.valid(now)) return
        if (previous && !Workspace.unmoved(now, previous)) {
            undoStack = undoStack.slice(1 - undoLimit).concat([Object.assign({}, previous, { moved: moved, after: reached() })])
            if (protectedSession) {
                store.setSessionValue(sessionKey+".unread",store.sessionValue(sessionKey,""))
                protectedSession = false
            }
        }
        // Kept up to date in between, so a view comes back as it was when it went
        // and not as it was when something last moved.
        previous = now
    }
    function undo() {
        cancelPlacement()
        remember()
        if (!undoStack.length || busy) return
        const now = snapshot()
        const next = JSON.parse(JSON.stringify(undoStack[undoStack.length-1]))
        // Only the arrangement goes back. A view that is open now has moved on
        // since, and stays where it has got to. So does the browsing tab, if it has
        // been anywhere. If not, what it had before the change is put back in it.
        const moved = next.after === reached() ? next.moved : null
        if (next.after !== reached()) Workspace.carryOn(next, now)
        delete next.moved
        delete next.after
        next.panels = (next.panels || []).map(one => (now.panels || []).find(live => live.id === one.id) ?? one)
        Object.assign(next.routes, now.routes)
        ready = false
        let undone = false
        try {
            pages.plan(next)
            undone = Workspace.valid(next) && apply(next, true)
        } catch (error) { console.warn("Cannot undo:", error) }
        if (!undone) apply(now, true)
        else if (moved) pages.resume(moved.id, moved.was)
        undoStack = undoStack.slice(0,-1)
        ready = true
        previous = snapshot()
        schedule()
        takeKeys()
    }
    // Default as it first was, sidebars too.
    function reset() {
        if (settled()) replace(Workspace.stage(workspaces.find("default"), {}), "The default layout")
    }

    // The sidebars are part of the arrangement and Quilt says nothing about them.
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
        if (!Workspace.valid(state)) return
        // Default has the sidebars it was last left with, and so does the
        // recovery shell. Another workspace has sizes of its own.
        if (workspaceId === "default") windowState.saveSidebars()
        const encoded = JSON.stringify(state)
        if (encoded !== lastSaved) {
            store.setSessionValue(sessionKey,encoded)
            lastSaved = encoded
        }
    }
    onBusyChanged: if (!busy) changed()
    onLayoutChanged: {
        if (!ready) return
        tree = saveLayout()
        windowState.infoOpen = details.isOpen
        if (!mainStackId) Qt.callLater(settleMain)
        if (!panel(inUse)?.visible) Qt.callLater(settleUse)
        schedule()
        Qt.callLater(sweep)
        Qt.callLater(remember)
    }
    // Nothing in the window closes the browsing tab. This is for a layout that was
    // put up from outside it.
    function settleMain() {
        if (!ready || mainStackId) return
        const state = Workspace.anchor(snapshot(), roomFor)
        ready = false
        if (isOpen(state.mainView)) mainViewId = state.mainView
        else apply(state, true)
        ready = true
    }
    // The view in use went without another being chosen.
    function settleUse() {
        if (ready && !panel(inUse)?.visible) quietly(() => use(currentIn(mainStackId)))
    }
    function shutdown() {
        cancelPlacement()
        flush()
        ready = false
    }
}
