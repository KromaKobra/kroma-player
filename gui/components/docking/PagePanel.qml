pragma ComponentBehavior: Bound

import QtQuick
import Quilt as Q
import Quilt.Style as S

import "../shell"
import "Panels.js" as Panels

// One panel: a place in one of the windows that shows a page.
//
// Its id, its history and its size belong to the place and stay when the page changes.
// Which page that is, is DockShell's to say. The pages themselves are drawn by
// PageCatalog and BrowsePage, in `body`. The editor is in `side`, beside its page or over
// all of it. DockShell makes one of these for each place
// and destroys it when the place closes.
Q.DockPanel {
    id: pane
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    required property var shell            // the DockShell that made it
    // One that has closed still has it for a moment. See ClosingPanel.
    readonly property string page: shell.shows[panelId] ?? (shell.leaving?.place === panelId ? shell.leaving.page : "")
    readonly property NavigationHistory history: NavigationHistory { }
    readonly property alias body: body
    readonly property alias side: side
    readonly property alias chrome: chrome

    title: shell.titleOf(page)
    openOnStart: false
    tabbable: false
    // The last one of the main window stays. Any other can go, and a window with it.
    closable: isPoppedOut || shell.order.length > 1
    // Any page fits any panel, so this does not depend on the page.
    minimumWidth: Panels.minimum
    minimumHeight: Panels.minimum
    background: "transparent"
    clip: true

    // Whether the editor is over this page, how it stands there, and whether that leaves
    // nothing of the page in sight. A page that is covered is not hidden: it would let go
    // of its selection.
    property bool edited: shell.pages?.editing.panel === panelId
    readonly property var sheet: Panels.sheet(room.width)
    readonly property bool covered: edited && !sheet.beside
    // How far the editor has come in. The page has its new width at once, so it is laid out
    // only once.
    property real shown: 0
    property bool slides: true
    onEditedChanged: {
        slide.stop()
        shown = edited && (!slides || slide.duration <= 0) ? 1 : 0
        if (edited && !shown) slide.start()
    }
    NumberAnimation {
        id: slide
        target: pane
        property: "shown"
        to: 1
        duration: theme.motion.durationLayout
        easing.type: theme.motion.easing
    }
    // What had the keyboard on the page cannot be seen any more.
    onCoveredChanged: if (covered) Qt.callLater(keepKeys)
    function keepKeys() { if (covered && activeFocus) takeKeys() }

    Item {
        id: room
        anchors.fill: parent
        anchors.topMargin: chrome.headingHeight
        clip: true
        Item {
            id: body
            width: room.width - (pane.edited && !pane.covered ? pane.sheet.width : 0)
            height: room.height
            clip: true
            enabled: !pane.covered
            opacity: pane.covered ? 1 - pane.shown : 1
        }
        // A press on the page takes the keyboard out of the editor beside it, also where
        // nothing on the page would. This is in front to see it, and only looks.
        Item {
            anchors.fill: body
            visible: pane.edited && !pane.covered
            PointHandler {
                acceptedButtons: Qt.AllButtons
                onActiveChanged: if (active && pane.shell.pages.editing.sheet.activeFocus) body.forceActiveFocus(Qt.MouseFocusReason)
            }
        }
        Item {
            id: side
            x: room.width - width * pane.shown
            width: pane.sheet.width
            height: room.height
            visible: pane.edited
        }
        // Between them, as between two panels.
        S.Part {
            kind: S.Part.PanelDivider
            theme: pane.theme
            visible: pane.edited && !pane.covered
            x: side.x
            width: 1
            height: room.height
        }
    }
    PanelChrome {
        id: chrome
        pane: pane
        shell: pane.shell
    }

    function takeKeys() {
        if (covered) return shell.pages.editing.sheet.takeKeys()
        const inner = shell.browserAt(page) ?? shell.commands?.keeperOf(page)
        if (inner) inner.takeKeys()
        else forceActiveFocus(Qt.OtherFocusReason)
    }
    onVisibleChanged: if (!visible) Qt.callLater(shell.releaseKeys)
}
