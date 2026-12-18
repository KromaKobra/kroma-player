pragma ComponentBehavior: Bound

import QtQuick
import Quilt as Q
import Quilt.Style as S

import "Workspace.js" as Workspace

// In the default row, sidebar gestures supply preferred extents. Only Quilt sizes
// and positions the panels. The window paints the continuous sidebar
// materials and dividers through the title bar.
Q.DockArea {
    id: dock
    objectName: "nocturneDock"
    S.ThemeScope.spec: freeLayout ? QuiltBridge.page : QuiltBridge.shell
    allowPopOut: false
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

    // The instantaneous fixed extents can shrink when the window shrinks.
    // Only their expanded minima should constrain a native window resize.
    readonly property real minimumRowWidth: center.minimumWidth + 200 + 240
        + 2 * (style.margin + style.gap)

    component WorkspacePanel: Q.DockPanel {
        movable: dock.editing
        closable: dock.editing && panelId !== "main"
        floatable: false
        background: "transparent"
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
    readonly property bool freeLayout: editing || custom
    property string lastSaved: ""
    property Timer debounce: Timer {
        interval: 300
        onTriggered: dock.flush()
    }

    function snapshot() {
        return { version: 1, custom: custom, layout: saveLayout(),
                 rail: navigation.expandedWidth, collapsed: navigation.collapsed,
                 details: windowState.infoWidth }
    }

    function apply(state) {
        custom = state.custom
        navigation.expandedWidth = state.rail
        navigation.collapsed = state.collapsed
        windowState.infoWidth = state.details
        windowState.infoOpen = !state.layout.closed.includes("details")
        return restoreLayout(state.layout)
    }

    // Called by the window after DockArea has registered all three panels.
    function initialize(settings, host, nav) {
        store = settings
        windowState = host
        navigation = nav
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
        // Sanitize legacy preferences too, before promoting them.
        if (!(nav.expandedWidth >= 200 && nav.expandedWidth <= 360)) nav.expandedWidth = 240
        if (!(host.infoWidth >= 240 && host.infoWidth <= 520)) host.infoWidth = 320
        resetLayout()
        if (host.infoOpen) details.open()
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
    }

    // A closing spring can leave details mounted after the toggle commits.
    function settleRow() {
        if (!custom && !windowState.infoOpen && details.isOpen) details.close()
    }

    function customize() {
        if (!ready || editing || resizing) return
        settleRow()
        flush()
        original = snapshot()
        defaultRow = custom ? "" : JSON.stringify(original.layout)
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
    }

    function reset() {
        if (!editing) return
        resetLayout()
        navigation.expandedWidth = 240
        navigation.collapsed = false
        windowState.infoWidth = 320
        defaultRow = JSON.stringify(saveLayout())
    }

    function shutdown() {
        if (editing) cancel()
        settleRow()
        flush()
        ready = false
    }
}
