pragma ComponentBehavior: Bound

import QtQuick
import Nocturne
import App
import Quilt as Q
import Quilt.Style as S
import Quilt.Controls as C
import "../components/docking"
import "../components/shell"

// Development fixture. The real router, player and session stay in main.qml.
Window {
    id: root
    title: "Nocturne · Docking"
    width: 1280
    height: 780
    minimumWidth: 940
    minimumHeight: 600
    visible: true
    color: Theme.bg

    property bool editing: false
    property bool collapsed: false
    property real railWidth: 240
    property real detailsWidth: 320
    property bool showDetails: false
    readonly property bool moving: LiveResize.active

    // Only the original row has Nocturne's outside edges. Once the user
    // rearranges panels, give all splits back to Quilt, even when locked.
    property bool standard: true
    // Closing a tab can leave what looks like the default two-panel row.
    // Keep the custom split widths until the tab returns or the row is reset.
    property bool parkedCustom: false
    function inspectLayout() {
        if (parkedCustom) return
        const row = dock.saveLayout().main?.row
        standard = !!row && row.length === (details.isOpen ? 3 : 2)
            && row.every((group, i) => group.tabs?.length === 1
                         && group.tabs[0] === ["nav", "main", "details"][i])
    }
    function snapshot() { return JSON.stringify(dock.saveLayout()) }
    function toggleDetails() {
        if (standard) {
            showDetails = !showDetails
        } else if (details.isOpen) {
            parkedCustom = true
            showDetails = false
            details.close()
        } else {
            parkedCustom = false
            showDetails = true
            details.open()
        }
    }
    function groupDetails() {
        if (!editing || moving) return
        parkedCustom = false
        dock.restoreLayout({version: 1, main: {row: [
            {tabs: ["nav"], size: 0.25},
            {tabs: ["main", "details"], current: "main", size: 0.75}
        ]}, windows: [], closed: []})
        showDetails = true
    }
    function resetRow() {
        if (!editing || moving) return
        parkedCustom = false
        dock.resetLayout()
        if (showDetails) details.open()
    }

    Binding {
        target: LiveResize
        property: "active"
        value: dock.resizing || leftEdge.dragging || leftEdge.animating
               || rightEdge.dragging || rightEdge.animating
    }
    Shortcut { sequence: "Ctrl+B"; enabled: root.standard; onActivated: root.collapsed = !root.collapsed }
    Shortcut { sequence: "Ctrl+I"; onActivated: root.toggleDetails() }
    Shortcut { sequence: "F6"; enabled: !root.moving; onActivated: root.editing = !root.editing }
    Shortcut {
        sequence: "Escape"
        enabled: leftEdge.dragging || rightEdge.dragging
        onActivated: { leftEdge.finish(true); rightEdge.finish(true) }
    }

    Row {
        x: 16
        y: (Theme.titleBarHeight - height) / 2
        spacing: Theme.gapSm
        C.Button {
            text: root.editing ? "Lock layout" : "Customize Layout"
            primary: !root.editing
            enabled: !root.moving
            onClicked: root.editing = !root.editing
        }
        C.Button {
            text: root.collapsed ? "Expand rail" : "Collapse rail"
            enabled: root.standard
            onClicked: root.collapsed = !root.collapsed
        }
        C.Button { text: root.showDetails ? "Hide details" : "Show details"; onClicked: root.toggleDetails() }
        C.Button { text: "Group tabs"; enabled: root.editing && !root.moving; onClicked: root.groupDetails() }
        C.Button { text: "Reset row"; enabled: root.editing && !root.moving; onClicked: root.resetRow() }
        C.Button {
            text: Appearance.reducedMotion ? "Motion off" : "Motion on"
            onClicked: Appearance.reducedMotion = !Appearance.reducedMotion
        }
    }

    component Sample: Q.DockPanel {
        objectName: panelId
        movable: root.editing
        closable: false
        floatable: false
        background: "transparent"
        clip: true
        Text {
            anchors.centerIn: parent
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzLarge
            text: parent.width < 100 ? parent.title.charAt(0) : parent.title
        }
    }

    Q.DockArea {
        id: dock
        objectName: "dock"
        S.ThemeScope.spec: QuiltBridge.page
        anchors.fill: parent
        anchors.topMargin: Theme.titleBarHeight
        anchors.bottomMargin: Theme.playerHeight
        allowPopOut: false
        style.allowMaximize: false
        style.hideSingleTabs: !root.editing
        // The sidebar handles already animate. Avoid a second interpolation.
        style.animationDuration: 0
        style.handleGrabSize: root.standard ? 0 : 12
        onLayoutChanged: root.inspectLayout()

        Sample {
            id: nav
            panelId: "nav"
            title: "Navigation"
            area: Q.Dock.Left
            S.ThemeScope.spec: QuiltBridge.sidebar
            minimumWidth: root.standard ? leftEdge.displayedWidth : 120
            maximumWidth: root.standard ? minimumWidth : Infinity
        }
        Sample {
            panelId: "main"
            title: "Library"
            minimumWidth: 380
        }
        Sample {
            id: details
            panelId: "details"
            title: "Details"
            area: Q.Dock.Right
            openOnStart: false
            S.ThemeScope.spec: QuiltBridge.sidebar
            minimumWidth: root.standard ? rightEdge.displayedWidth : 120
            maximumWidth: root.standard ? minimumWidth : Infinity
        }
    }

    // The handles supply constraints only. Quilt positions the panels and
    // draws the single shared seam. Keep the closed right grip reachable.
    SidebarResizeHandle {
        id: leftEdge
        objectName: "leftEdge"
        visible: root.standard
        x: nav.width - width / 2
        y: dock.y
        height: dock.height
        expandedWidth: root.railWidth
        collapsed: root.collapsed
        maximumWidth: Math.min(360, dock.width - 380 - (root.showDetails ? 240 : 0))
        reducedMotion: !root.standard || Appearance.reducedMotion
        onResizeCommitted: (preferred, collapse) => {
            root.railWidth = preferred
            root.collapsed = collapse
        }
    }
    SidebarResizeHandle {
        id: rightEdge
        objectName: "rightEdge"
        visible: root.standard
        x: Math.min(dock.width - (details.isOpen ? details.width : 0) - width / 2, dock.width - width)
        y: dock.y
        height: dock.height
        rightSidebar: true
        collapsedWidth: 0
        minimumExpandedWidth: 240
        maximumWidth: Math.min(520, dock.width - leftEdge.displayedWidth - 380)
        expandedWidth: root.detailsWidth
        collapsed: !root.showDetails
        reducedMotion: !root.standard || Appearance.reducedMotion
        // Park only after the closing animation. A held drag can reverse.
        readonly property bool needed: root.showDetails || displayedWidth > 0 || dragging
        onNeededChanged: {
            if (!root.standard) return
            if (needed) details.open()
            else details.close()
        }
        onResizeCommitted: (preferred, collapse) => {
            root.detailsWidth = preferred
            root.showDetails = !collapse
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.height - (Theme.playerHeight + height) / 2
        color: Theme.dim
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fzBody
        text: root.moving ? "Resizing…" : "F6   Layout editing     ·     Ctrl+B   Navigation     ·     Ctrl+I   Details"
    }
}
