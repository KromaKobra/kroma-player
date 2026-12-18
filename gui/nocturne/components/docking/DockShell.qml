pragma ComponentBehavior: Bound

import QtQuick
import Quilt as Q
import Quilt.Style as S

// Locked row. Sidebar gestures supply preferred extents. Only Quilt sizes
// and positions the panels. The window paints the continuous sidebar
// materials and dividers through the title bar.
Q.DockArea {
    id: dock
    objectName: "nocturneDock"
    S.ThemeScope.spec: QuiltBridge.shell
    allowPopOut: false
    style.hideSingleTabs: true
    style.allowMaximize: false
    style.handleGrabSize: 0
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

    component LockedPanel: Q.DockPanel {
        movable: false
        closable: false
        floatable: false
        background: "transparent"
    }

    LockedPanel {
        id: rail
        panelId: "nav"
        area: Q.Dock.Left
        minimumWidth: dock.railWidth
        maximumWidth: minimumWidth
    }
    LockedPanel {
        id: center
        panelId: "main"
        minimumWidth: 380
    }
    LockedPanel {
        id: details
        panelId: "details"
        area: Q.Dock.Right
        openOnStart: false
        // A window can shrink faster than the sidebar springs settle.
        // Keep the centre usable even on that intermediate frame.
        minimumWidth: Math.min(dock.detailsWidth,
                               Math.max(0, dock.width - dock.railWidth - center.minimumWidth))
        maximumWidth: minimumWidth
    }

    // Park after settling, so a held drag can reverse even at zero.
    onDetailsNeededChanged: {
        if (detailsNeeded) details.open()
        else details.close()
    }
}
