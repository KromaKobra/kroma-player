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

    // Qt leaves the keyboard with an item that is hidden, so whoever was typing
    // in a panel would go on typing into a draft behind another tab. A closed
    // panel takes it away altogether, and playback keys with it.
    function releaseKeys() {
        if (!ready || !keyTarget) return
        const item = dock.Window.activeFocusItem
        if (item && item.visible && item !== dock.parent) return
        if (item && item !== keyTarget) item.focus = false
        keyTarget.forceActiveFocus()
    }

    // Called by the window after DockArea has registered every panel.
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
