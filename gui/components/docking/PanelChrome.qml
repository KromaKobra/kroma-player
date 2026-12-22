pragma ComponentBehavior: Bound
import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../controls"
import "../shell"
import "Workspace.js" as Workspace

// A view's heading: its name, its history, the others in its group, and what can
// be done with it. It is also the handle the view is moved by, and over it comes
// the question of where another view should go.
//
Item {
    id: bar
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    required property var shell
    required property var pane
    // Short splits keep their space for content. The heading is also the drag handle.
    readonly property bool shortPane: height < 340
    readonly property bool compact: shortPane || width < 420
    readonly property int headingHeight: shortPane ? 40 : compact ? 56 : 72
    readonly property int margin: compact ? theme.metrics.spacing : theme.metrics.spacingHuge
    // The queue's rows start further out than other pages do.
    readonly property int inset: key === "queue" ? theme.metrics.spacing : margin
    readonly property string key: pane.panelId
    readonly property var siblings: {
        const others = shell.group(key).filter(id => id !== key)
        return others.filter(id => id === shell.mainViewId).concat(others.filter(id => id !== shell.mainViewId))
    }
    readonly property bool isMain: key === shell.mainViewId
    // Icons for the others in the group, or the menu when there is no room. The
    // browsing tab always has one.
    readonly property bool overflow: width < 270 + siblings.length * 30
    readonly property string mainName: "Main browsing tab"
    readonly property bool alone: shell.stackCount < 2
    readonly property bool inUse: shell.inUse === key
    readonly property string choice: shell.pending ? shell.prompt(key) : ""
    anchors.fill: parent
    z: 20

    function highlight() { pulse.restart() }
    Rectangle {
        id: outline
        objectName: "outline-" + bar.key
        anchors.fill: parent
        z: 100
        color: "transparent"
        border.color: theme.palette.accent
        border.width: 2
        opacity: 0
        SequentialAnimation {
            id: pulse
            NumberAnimation { target: outline; property: "opacity"; from: 0; to: 1; duration: 110; easing.type: Easing.OutQuad }
            NumberAnimation { target: outline; property: "opacity"; to: 0; duration: 550; easing.type: Easing.InQuad }
        }
    }

    // Puts the keyboard where it can be seen, after a command given with it.
    function takeKeys() { heading.forceActiveFocus(Qt.TabFocusReason) }
    function ask(last) { (last ? cancel : choose).forceActiveFocus(Qt.TabFocusReason) }
    function nameOf(id) { return shell.panel(id)?.title || id }

    component Action: C.IconButton {
        id: button
        // Given with the keyboard, so the keyboard should show where it went.
        property bool byKey: false
        function press() {
            byKey = true
            clicked()
            byKey = false
        }
        implicitWidth: 30
        implicitHeight: implicitWidth
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: tip
        Accessible.focusable: true
        Accessible.onPressAction: press()
        Keys.onReturnPressed: press()
        Keys.onEnterPressed: press()
        Keys.onSpacePressed: press()
        Rectangle { anchors.fill: parent; radius: 15; color: "transparent"; visible: button.activeFocus; border.color: theme.palette.accent }
    }

    function openMenu(x, y) {
        if (shell.pending || shell.carried) return
        menu = menu || commands.createObject(bar)
        menu.popup(heading, x, y)
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Menu || (event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier))) {
            bar.openMenu(bar.inset, bar.headingHeight)
            event.accepted = true
        }
    }

    PlaceDrag {
        id: heading
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        activeFocusOnTab: !bar.shell.pending
        Accessible.role: Accessible.Button
        Accessible.name: "Switch or move " + bar.pane.title
        Accessible.focusable: true
        Accessible.onPressAction: bar.openMenu(bar.inset, height)
        Keys.onReturnPressed: bar.openMenu(bar.inset, height)
        Keys.onEnterPressed: bar.openMenu(bar.inset, height)
        Keys.onSpacePressed: bar.openMenu(bar.inset, height)
        Rectangle {
            anchors.fill: parent
            visible: heading.activeFocus
            color: "transparent"
            border.color: theme.palette.accent
        }
        objectName: "heading-" + bar.key
        height: bar.headingHeight
        width: parent.width
        cursorShape: containsPress ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        dock: bar.shell
        // Another window can only be reached by Quilt's own drag.
        action: () => {
            if (!bar.pane.floatable && !bar.pane.isPoppedOut) return bar.shell.moving(bar.key)
            bar.pane.dockArea.startDrag(bar.pane)
            return null
        }
        onTapped: event => {
            if (event.button === Qt.RightButton) bar.openMenu(event.x, event.y)
            else bar.pane.takeKeys()
        }
    }
    Item {
        width: parent.width
        height: bar.headingHeight
        z: 1
        HoverHandler { id: overHeading }
    }
    Rectangle {
        // Which of several views local shortcuts are for.
        visible: bar.inUse && !bar.alone
        x: 4; y: (bar.headingHeight - height) / 2; width: 2; height: 16; radius: 1
        color: theme.palette.accent
    }
    component Step: Action {
        property int by
        enabled: !!bar.pane.history && (by < 0 ? bar.pane.history.canGoBack : bar.pane.history.canGoForward)
        iconName: by < 0 ? "chevron-left" : "chevron-right"
        tip: (by < 0 ? "Back in " : "Forward in ") + bar.pane.title
        onClicked: if (enabled) bar.shell.pages.step(by)
    }
    Row {
        id: steps
        visible: bar.isMain
        enabled: !bar.shell.pending
        // Not the page's own inset: these stay put from one page to the next.
        anchors.right: parent.right
        anchors.rightMargin: bar.margin - theme.metrics.spacingSmall
        y: (bar.headingHeight - height) / 2
        Step { objectName: "back-" + bar.key; by: -1 }
        Step { objectName: "forward-" + bar.key; by: 1 }
    }
    C.Label {
        objectName: "title-" + bar.key
        x: bar.inset
        y: Math.round((bar.headingHeight - height) / 2)
        width: Math.max(0, Math.min(implicitWidth, controls.x - x - theme.metrics.spacingSmall))
        elide: Text.ElideRight
        text: bar.pane.title
        color: theme.palette.text
        Accessible.role: Accessible.Heading
        Accessible.name: text + (bar.inUse && !bar.alone ? ", in use" : "")
        textStyle: bar.shortPane ? "heading" : bar.compact ? "pageTitle" : "hero"
        font.letterSpacing: bar.compact ? 0 : -0.8
        font.bold: true
    }
    Row {
        id: controls
        anchors.right: steps.visible ? steps.left : parent.right
        anchors.rightMargin: steps.visible ? theme.metrics.spacingTiny : bar.inset - theme.metrics.spacingSmall
        y: (bar.headingHeight - height) / 2
        enabled: !bar.shell.pending
        readonly property bool revealed: overHeading.hovered || bar.menu?.visible
                                         || bar.siblings.length > 0 || children.some(child => child.activeFocus)
        opacity: !enabled ? .3 : revealed ? 1 : 0
        Repeater {
            model: bar.overflow ? bar.siblings.filter(id => id === bar.shell.mainViewId) : bar.siblings
            Action {
                id: sibling
                required property string modelData
                readonly property bool toMain: modelData === bar.shell.mainViewId
                objectName: "switch-" + bar.key + "-" + modelData
                iconName: toMain ? "main-tab" : Workspace.iconOf(modelData, bar.shell.panel(modelData)?.kind)
                tip: toMain ? bar.mainName + " · " + bar.nameOf(modelData) : "Switch to " + bar.nameOf(modelData)
                Accessible.name: toMain ? bar.mainName : tip
                onClicked: bar.shell.reveal(modelData, sibling.byKey)
            }
        }
        Action {
            visible: bar.pane.floatable && !bar.pane.isPoppedOut
            iconName: "external"; tip: "Open in new window"
            onClicked: bar.pane.popOut()
        }
        Action {
            id: closer
            objectName: "close-" + bar.key
            visible: bar.pane.closable
            iconName: "x"; tip: "Close " + bar.pane.title
            onClicked: bar.shell.dismiss(bar.key, closer.byKey)
        }
    }

    // A view in a group is split from it. One by itself goes beside another.
    component Split: S.MenuItem {
        property string side
        enabled: bar.siblings.length > 0 || !bar.alone
        onTriggered: bar.shell.request(bar.key, side, bar.siblings.length > 0 ? bar.key : "")
    }
    // Where the main area is settles these, so they never ask.
    component Move: S.MenuItem {
        property string side
        property string why
        property bool possible
        enabled: possible && !why
        shortcutText: why
        Accessible.description: why
        onTriggered: bar.shell.moveTo(bar.key, side)
        Connections {
            target: bar.menu
            function onAboutToShow() {
                const to = bar.shell.toward(bar.key, side)
                why = to.why
                possible = !!to.spot
            }
        }
    }
    // Built when it is first asked for. Most headings never are.
    property S.Menu menu: null
    Component {
        id: commands
        S.Menu {
            id: menu
            Instantiator {
                model: bar.siblings
                delegate: S.MenuItem {
                    required property string modelData
                    text: "Switch to " + bar.nameOf(modelData)
                    shortcutText: modelData === bar.shell.mainViewId ? bar.mainName : ""
                    Accessible.description: shortcutText
                    onTriggered: bar.shell.reveal(modelData, true)
                }
                onObjectAdded: (index, item) => menu.insertItem(index,item)
                onObjectRemoved: (index, item) => menu.removeItem(item)
            }
            Move { text: "Move to right"; side: "right" }
            Move { text: "Move to left"; side: "left" }
            Move { text: "Move above"; side: "top" }
            Move { text: "Move below"; side: "bottom" }
            S.MenuItem {
                text: "Move to new tab"
                visible: bar.isMain && bar.key !== "start"
                height: visible ? implicitHeight : 0
                onTriggered: bar.shell.placeByMain(bar.shell.moving(bar.key), "tab")
            }
            S.MenuItem { text: "Move to group"; enabled: !bar.alone; onTriggered: bar.shell.request(bar.key, "tab") }
            Split { text: "Split left"; side: "left" }
            Split { text: "Split above"; side: "top" }
            Split { text: "Split right"; side: "right" }
            Split { text: "Split below"; side: "bottom" }
            S.MenuItem { text: "Move earlier"; enabled: bar.siblings.length > 0; onTriggered: bar.shell.reorder(bar.key,-1) }
            S.MenuItem { text: "Move later"; enabled: bar.siblings.length > 0; onTriggered: bar.shell.reorder(bar.key,1) }
            S.MenuItem { text: "Grow"; enabled: !bar.alone; onTriggered: bar.shell.adjust(bar.key,32,0) }
            S.MenuItem { text: "Shrink"; enabled: !bar.alone; onTriggered: bar.shell.adjust(bar.key,-32,0) }
            S.MenuItem { text: "Half size"; enabled: !bar.alone; onTriggered: bar.shell.adjust(bar.key,0,.5) }
            S.MenuItem {
                text: "Return all to main window"
                visible: bar.pane.isPoppedOut
                height: visible ? implicitHeight : 0
                onTriggered: bar.Window.window.close()
            }
            S.MenuItem {
                text: "Close"
                visible: bar.pane.closable
                height: visible ? implicitHeight : 0
                onTriggered: bar.shell.dismiss(bar.key, true)
            }
        }
    }

    // The heading stays readable above the question, since it says what would go.
    MouseArea {
        anchors.fill: parent
        visible: !!bar.shell.pending && !bar.pane.isPoppedOut
        hoverEnabled: true
        onEntered: if (bar.choice) bar.ask()
        onClicked: bar.shell.choose(bar.key)
        onWheel: event => event.accepted = true
        Rectangle {
            anchors.fill: parent
            anchors.topMargin: bar.headingHeight
            // Dims the panel's content under the question, not its heading.
            color: theme.alpha(theme.palette.canvas, .84)
        }
        Rectangle {
            anchors.fill: parent
            color: "transparent"
            border.color: choose.activeFocus ? theme.palette.accent : theme.palette.border
        }
        Column {
            anchors.centerIn: parent
            spacing: 10
            C.Button {
                id: choose
                anchors.horizontalCenter: parent.horizontalCenter
                visible: bar.choice !== ""
                Accessible.role: Accessible.Button
                Accessible.name: text + ", " + bar.pane.title
                Accessible.focusable: true
                Accessible.onPressAction: clicked()
                primary: true
                activeFocusOnTab: true
                onActiveFocusChanged: if (bar.shell.pending) bar.shell.aim(activeFocus ? bar.key : "")
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
                Keys.onSpacePressed: clicked()
                Keys.onBacktabPressed: bar.shell.askNext(bar.key, -1)
                objectName: "choose-" + bar.key
                text: bar.choice
                onClicked: bar.shell.choose(bar.key)
            }
            C.Button {
                id: cancel
                anchors.horizontalCenter: parent.horizontalCenter
                objectName: "cancel-" + bar.key
                Keys.onTabPressed: bar.shell.askNext(bar.key, 1)
                activeFocusOnTab: true
                Accessible.role: Accessible.Button
                Accessible.name: text
                Accessible.focusable: true
                Accessible.onPressAction: clicked()
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
                Keys.onSpacePressed: clicked()
                text: "Cancel"
                onClicked: bar.shell.cancelPlacement()
            }
        }
    }
}
