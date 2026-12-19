pragma ComponentBehavior: Bound

import QtQuick
import Nocturne
import Quilt as Q
import Quilt.Style as S

import "../playback"
import "Workspace.js" as Workspace

// In the default row, sidebar gestures supply preferred extents. Only Quilt sizes
// and positions the panels. The window paints the continuous sidebar
// materials and dividers through the title bar.
Q.DockArea {
    id: dock
    objectName: "nocturneDock"
    S.ThemeScope.spec: freeLayout ? QuiltBridge.page : QuiltBridge.shell
    readonly property bool windowsEnabled: !!dock.Window.window && dock.Window.window.quiltWindows
    allowPopOut: windowsEnabled && (editing || !ready)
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
            dockArea.Keys.forwardTo: dock.keyTarget ? [dock.keyTarget] : []
        }
    }
    style.hideSingleTabs: !editing
    style.allowMaximize: false
    style.handleGrabSize: freeLayout ? 8 : 0
    style.animationDuration: 0

    property real railWidth: 240
    property real detailsWidth: 0
    property bool detailsNeeded: false
    readonly property alias navHost: rail
    readonly property alias mainHost: center
    readonly property alias detailsHost: details
    readonly property alias queueHost: queue
    readonly property alias lyricsHost: lyrics
    // Where playback and deselect keys go when a music panel leaves them alone.
    property Item keyTarget: null

    // The instantaneous fixed extents can shrink when the window shrinks.
    // Only their expanded minima should constrain a native window resize.
    readonly property real minimumRowWidth: freeLayout ? minimumWidth
        : center.minimumWidth + 200 + 240 + 2 * (style.margin + style.gap)

    component WorkspacePanel: Q.DockPanel {
        movable: dock.editing
        closable: dock.editing && panelId !== "main"
        floatable: false
        background: "transparent"
        onVisibleChanged: if (!visible) Qt.callLater(dock.releaseKeys)
    }
    // Optional, so closed until somebody adds it. Opens beside or among the
    // details, which is where a first-time visitor will look for it.
    component MusicPanel: WorkspacePanel {
        floatable: dock.windowsEnabled && Workspace.detachable.includes(panelId)
        area: Q.Dock.Right
        areaSize: 0.3
        openOnStart: false
        Keys.forwardTo: dock.keyTarget ? [dock.keyTarget] : []
    }

    WorkspacePanel {
        id: rail
        panelId: "nav"
        area: Q.Dock.Left
        title: "Navigation"
        minimumWidth: dock.freeLayout ? 200 : dock.railWidth
        maximumWidth: dock.freeLayout ? Infinity : minimumWidth
    }
    WorkspacePanel {
        id: center
        panelId: "main"
        title: "Main"
        minimumWidth: 380
    }
    WorkspacePanel {
        id: details
        panelId: "details"
        title: "Details"
        area: Q.Dock.Right
        openOnStart: false
        // A window can shrink faster than the sidebar springs settle.
        // Keep the centre usable even on that intermediate frame.
        minimumWidth: dock.freeLayout ? 240 : Math.min(dock.detailsWidth,
                               Math.max(0, dock.width - dock.railWidth - center.minimumWidth))
        maximumWidth: dock.freeLayout ? Infinity : minimumWidth
    }

    MusicPanel {
        id: queue
        panelId: "queue"
        title: "Queue"
        minimumWidth: 320
        minimumHeight: 200
    }
    MusicPanel {
        id: lyrics
        panelId: "lyrics"
        title: "Lyrics"
        minimumWidth: 280
        minimumHeight: 200
    }
    MusicPanel {
        id: artwork
        panelId: "artwork"
        title: "Artwork"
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

    // Park after settling, so a held drag can reverse even at zero.
    onDetailsNeededChanged: {
        if (!ready || freeLayout) return
        if (detailsNeeded) details.open()
        else details.close()
    }

    readonly property string sessionKey: "window.workspace"
    property var store
    property var windowState
    property var navigation
    property bool ready: false
    property bool custom: false
    property var original: null
    property string defaultRow: ""
    readonly property bool editing: original !== null
    readonly property bool freeLayout: editing || custom || browsers.length > 0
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
    readonly property var focusedBrowser: browsers.find(one => one.hasKeys) || null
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

    function browse(kind, entity) {
        if (!ready || !BrowsePanels.kinds.includes(kind) || !(entity > 0)) return null
        sweep()
        const open = browsers.filter(one => one.isOpen)
        if (browsers.length >= Workspace.browseLimit) {
            keyTarget.navigationFailed("Close a panel to make room for another")
            return null
        }
        let number = 1
        while (panel("browse-" + number)) ++number
        const id = "browse-" + number
        ready = false
        const before = freeLayout ? saveLayout() : measured(saveLayout())
        const made = create(id, { kind: kind, entity: entity, scroll: 0, selected: [] })
        restoreLayout(Workspace.place(before, id, open.map(one => one.panelId)))
        ready = true
        openPanel(id)
        made.takeKeys()
        schedule()
        return made
    }

    // Closed panels of this kind are finished with. While the layout is being
    // edited they wait, because Cancel puts them back.
    function sweep() {
        if (!ready || editing) return
        const closed = browsers.filter(one => !one.isOpen)
        if (!closed.length) return
        closed.forEach(discard)
        if (!freeLayout) familiarRow()
        schedule()
    }

    // With the last of them gone an arrangement nobody customized is the plain
    // row again. A rail that was closed meanwhile is a collapsed one there.
    function familiarRow() {
        const open = details.isOpen
        ready = false
        if (!rail.isOpen) navigation.collapsed = true
        windowState.infoOpen = open
        resetLayout()
        if (open) details.open()
        ready = true
    }

    // The plain row gets its sidebar widths from constraints, and its stored
    // shares mean nothing. Once those go the shares are all there is.
    function measured(layout) {
        const row = layout.main.row
        if (!row || !row.every(child => child.tabs)) return layout
        const widths = row.map(child => Math.max(1, panel(child.current).width))
        const sum = widths.reduce((total, width) => total + width, 0)
        row.forEach((child, i) => child.size = widths[i] / sum)
        return layout
    }

    // Keyboard focus goes where the mouse was pressed. Only a browse panel takes
    // it from Main, and only a press elsewhere gives it back.
    property PointHandler presses: PointHandler {
        parent: dock
        acceptedButtons: Qt.AllButtons
        onActiveChanged: {
            if (!active) return
            const at = point.scenePosition
            const pressed = dock.browsers.find(one => one.visible && one.contains(one.mapFromItem(null, at)))
            if (pressed) pressed.takeKeys()
            else if (dock.focusedBrowser) dock.keyTarget.forceActiveFocus()
        }
    }
    // Choosing a tab counts as going there.
    onActivePanelChanged: {
        const chosen = browsers.find(one => one === activePanel)
        if (chosen && ready) Qt.callLater(() => { if (chosen.visible) chosen.takeKeys() })
    }

    Component.onCompleted: BrowsePanels.dock = dock
    Component.onDestruction: if (BrowsePanels.dock === dock) BrowsePanels.dock = null

    // ------------------------------------------------------------ the session

    function snapshot() {
        const state = { version: 1, preset: workspaceId, custom: custom, layout: saveLayout(),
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
        state.layout.closed = state.layout.closed.filter(id => !id.startsWith("browse-"))
        return state
    }

    function apply(state) {
        const wanted = state.panels || []
        const before = browsers
        // One that is still here keeps its page and its place. New ones are made
        // first: if one cannot be, nothing on screen has moved yet.
        wanted.filter(what => !before.some(one => one.panelId === what.id))
            .forEach(what => create(what.id, what))
        const from = state.preset === undefined && !state.custom ? "default" : state.preset
        workspaceId = workspaces.find(from) ? from : ""
        custom = state.custom
        navigation.expandedWidth = state.rail
        navigation.collapsed = state.collapsed
        windowState.infoWidth = state.details
        windowState.infoOpen = !state.layout.closed.includes("details")
        // Quilt only reopens openOnStart panels when a window is unavailable.
        // Keep optional panels reachable even on a launch without the flag.
        if (!windowsEnabled && state.layout.windows.length) {
            const group = Workspace.find(state.layout.main, "main").group
            for (const win of state.layout.windows) group.tabs.push(...Workspace.panelsIn(win.layout))
            state.layout.windows = []
        }
        const restored = restoreLayout(state.layout)
        before.filter(one => !wanted.some(what => what.id === one.panelId)).forEach(discard)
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

    // The plain row with its sidebars at any width is always Default.
    function unsaved() {
        const from = workspaces.find(workspaceId)
        if (!from) return true
        if (workspaceId === "default") return custom || browsers.some(one => one.isOpen)
        try { return !Workspace.matches(snapshot(), from) } catch (_) { return true }
    }

    function settled() {
        if (!ready || editing || resizing) return false
        settleRow()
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
        try { state = JSON.parse(store.sessionValue(unsavedKey, "")) } catch (_) {}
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
        const before = snapshot()
        const keep = unsaved()
        let opened = false
        try {
            if (next) Workspace.seat(next, browsers.map(one => one.describe()))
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
        if (opened && keep) store.setSessionValue(unsavedKey, JSON.stringify(before))
        if (!opened) keyTarget.navigationFailed(name + " could not be opened. Nothing was changed.")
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

    // Qt leaves the keyboard with an item that is hidden, so whoever was typing
    // in a panel would go on typing into a draft behind another tab. A closed
    // panel takes it away altogether, and playback keys with it.
    function releaseKeys() {
        if (!dock || !ready || !keyTarget) return
        const item = dock.Window.activeFocusItem
        if (item && item.visible && item !== dock.parent) return
        if (item && item !== keyTarget) item.focus = false
        takeKeys()
    }
    // Main remembers which of its rows or fields had the keyboard. Behind another
    // tab that is no use: the space bar would press a row nobody can see.
    function takeKeys() {
        if (!dock || !keyTarget) return
        keyTarget.forceActiveFocus()
        // A row first, then the list around it, and so on out to the page.
        let last = null
        for (let item = dock.Window.activeFocusItem;
                item && item !== last && item !== keyTarget && !item.visible;
                last = item, item = dock.Window.activeFocusItem) {
            item.focus = false
            keyTarget.forceActiveFocus()
        }
    }

    // Called by the window after DockArea has registered every panel.
    function initialize(settings, host, nav) {
        store = settings
        windowState = host
        navigation = nav
        workspaces.load(settings)
        const raw = store.sessionValue(sessionKey, "")
        let state = null
        if (typeof raw === "string" && raw) {
            try { state = JSON.parse(raw) } catch (_) {}
        }
        if (Workspace.valid(state) && apply(state)) {
            lastSaved = JSON.stringify(snapshot())
            ready = true
            return
        }
        apply(Workspace.stage(workspaces.find("default"), host.sidebars()))
        ready = true
        schedule()
    }

    function schedule() {
        if (ready && !editing && !resizing) debounce.restart()
    }

    function flush() {
        debounce.stop()
        if (!ready || editing || resizing) return
        if (!custom && details.isOpen !== windowState.infoOpen) return
        // The fixed shell starts from these, and so does Default.
        if (workspaceId === "default" && !freeLayout) windowState.saveSidebars()
        const state = snapshot()
        if (!Workspace.valid(state)) return
        const encoded = JSON.stringify(state)
        if (encoded !== lastSaved) {
            store.setSessionValue(sessionKey, encoded)
            lastSaved = encoded
        }
    }

    onLayoutChanged: {
        if (!ready) return
        if (freeLayout) windowState.infoOpen = details.isOpen
        schedule()
        if (browsers.length) Qt.callLater(sweep)
    }

    // A closing spring can leave details mounted after the toggle commits.
    function settleRow() {
        if (!custom && !windowState.infoOpen && details.isOpen) details.close()
    }

    function customize() {
        if (!ready || editing || resizing) return
        settleRow()
        flush()
        const before = snapshot()
        const layout = freeLayout ? null : measured(saveLayout())
        original = before
        if (layout) restoreLayout(layout)
        defaultRow = custom ? "" : JSON.stringify(saveLayout())
    }

    function cancel() {
        if (!editing) return
        ready = false
        apply(original)
        original = null
        ready = true
        schedule()
    }

    function done() {
        if (!editing) return
        custom = defaultRow !== JSON.stringify(saveLayout())
        original = null
        schedule()
        sweep()
    }

    function reset() {
        if (!editing) return
        resetLayout()
        navigation.expandedWidth = 240
        navigation.collapsed = false
        windowState.infoWidth = 320
        workspaceId = "default"
        defaultRow = JSON.stringify(saveLayout())
    }

    function shutdown() {
        if (editing) cancel()
        settleRow()
        flush()
        ready = false
    }
}
