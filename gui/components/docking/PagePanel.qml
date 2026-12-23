pragma ComponentBehavior: Bound

import QtQuick
import Quilt as Q
import Quilt.Style as S

import "../shell"
import "Panels.js" as Panels
import "Workspace.js" as Workspace

// One panel: a place in the window that shows a page.
//
// Its id, its history and its size belong to the place and stay when the page changes.
// Which page that is, is DockShell's to say. The pages themselves are drawn by
// PageCatalog and BrowsePage, in `body`. DockShell makes one of these for each place
// and destroys it when the place closes.
Q.DockPanel {
    id: pane
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    required property var shell            // the DockShell that made it
    // One that has closed still has it for a moment. See ClosingPanel.
    readonly property string page: shell.shows[panelId] ?? (shell.leaving?.place === panelId ? shell.leaving.page : "")
    readonly property NavigationHistory history: NavigationHistory { }
    readonly property alias body: body
    readonly property alias chrome: chrome

    title: shell.titleOf(page)
    openOnStart: false
    tabbable: false
    floatable: shell.windowsEnabled && Workspace.detachable.includes(page)
    closable: isPoppedOut || shell.order.length > 1
    // Any page fits any panel, so this does not depend on the page.
    minimumWidth: Panels.minimum
    minimumHeight: Panels.minimum
    background: isPoppedOut ? theme.palette.canvas : "transparent"
    clip: true

    Item {
        id: body
        anchors.fill: parent
        anchors.topMargin: chrome.headingHeight
        clip: true
    }
    PanelChrome {
        id: chrome
        pane: pane
        shell: pane.shell
    }

    function takeKeys() {
        const inner = shell.browserAt(page)
        if (inner) inner.takeKeys()
        else forceActiveFocus(Qt.OtherFocusReason)
    }
    onVisibleChanged: if (!visible) Qt.callLater(shell.releaseKeys)
}
