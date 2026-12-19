pragma ComponentBehavior: Bound
import QtQuick
import Nocturne
import "../controls"
import "../shell"
import "Workspace.js" as Workspace

// A view's heading: its name, its history, the others in its group, and what can
// be done with it. It is also the handle the view is moved by, and over it comes
// the question of where another view should go.
Item {
    id: bar
    required property var shell
    required property var pane
    readonly property string key: pane.panelId
    readonly property var siblings: shell.group(key).filter(id => id !== key)
    // Icons for the others in the group, or the menu when there is no room.
    readonly property bool overflow: width < 230 + siblings.length * 30
    readonly property bool alone: shell.stackCount < 2
    readonly property bool inUse: shell.inUse === key
    readonly property string choice: shell.pending ? shell.prompt(key) : ""
    anchors.fill: parent
    z: 20

    // Puts the keyboard where it can be seen, after a command given with it.
    function takeKeys() { more.forceActiveFocus(Qt.TabFocusReason) }
    function ask(last) { (last ? cancel : choose).forceActiveFocus(Qt.TabFocusReason) }
    function nameOf(id) { return shell.panel(id)?.title || id }

    component Action: IconButton {
        id: button
        // Given with the keyboard, so the keyboard should show where it went.
        property bool byKey: false
        function press() {
            byKey = true
            clicked()
            byKey = false
        }
        diameter: 30
        iconSize: 16
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: tooltip
        Accessible.focusable: true
        Accessible.onPressAction: press()
        Keys.onReturnPressed: press()
        Keys.onEnterPressed: press()
        Keys.onSpacePressed: press()
        Rectangle { anchors.fill: parent; radius: 15; color: "transparent"; visible: button.activeFocus; border.color: Theme.accent }
    }

    PlaceDrag {
        objectName: "heading-" + bar.key
        height: 40
        width: parent.width
        cursorShape: containsPress ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        dock: bar.shell
        // Another window can only be reached by Quilt's own drag.
        action: () => {
            if (!bar.pane.floatable && !bar.pane.isPoppedOut) return bar.shell.moving(bar.key)
            bar.pane.dockArea.startDrag(bar.pane)
            return null
        }
        onTapped: event => { if (event.button === Qt.LeftButton) bar.pane.takeKeys() }
    }
    Rectangle {
        // Which of several views the shortcuts and the title bar's arrows are for.
        visible: bar.inUse && !bar.alone
        x: 4; y: 12; width: 3; height: 16; radius: 1.5
        color: Theme.accent
    }
    Text {
        objectName: "title-" + bar.key
        x: 14; y: 9
        width: Math.max(0, Math.min(implicitWidth, controls.x - 24))
        elide: Text.ElideRight
        text: bar.pane.title
        color: bar.inUse || bar.alone ? Theme.text : Theme.dim
        Accessible.role: Accessible.Heading
        Accessible.name: text + (bar.inUse && !bar.alone ? ", in use" : "")
        font.family: Theme.displayFamily
        font.pixelSize: Theme.fzMed
        font.bold: true
    }
    Row {
        id: controls
        anchors.right: parent.right; anchors.rightMargin: 6; y: 4
        enabled: !bar.shell.pending
        opacity: enabled ? 1 : .3
        Action {
            objectName: "back-" + bar.key
            visible: !!bar.pane.history?.canGoBack
            icon: "chevronLeft"; tooltip: "Back in " + bar.pane.title
            onClicked: bar.shell.pages.visitIn(bar.key, bar.pane.history.cursor - 1)
        }
        Action {
            objectName: "forward-" + bar.key
            visible: !!bar.pane.history?.canGoForward
            icon: "chevronRight"; tooltip: "Forward in " + bar.pane.title
            onClicked: bar.shell.pages.visitIn(bar.key, bar.pane.history.cursor + 1)
        }
        Repeater {
            model: bar.overflow ? [] : bar.siblings
            Action {
                id: sibling
                required property string modelData
                objectName: "switch-" + bar.key + "-" + modelData
                icon: Workspace.iconOf(modelData, bar.shell.panel(modelData)?.kind)
                tooltip: "Switch to " + bar.nameOf(modelData)
                onClicked: bar.shell.reveal(modelData, sibling.byKey)
            }
        }
        Action {
            visible: bar.pane.floatable && !bar.pane.isPoppedOut
            icon: "external"; tooltip: "Open in new window"
            onClicked: bar.pane.popOut()
        }
        Action {
            id: more
            objectName: "options-" + bar.key
            icon: "more"; tooltip: "Switch or move view"
            onClicked: {
                bar.menu = bar.menu || commands.createObject(bar)
                bar.menu.popup(more, more.width - bar.menu.width, more.height)
            }
        }
        Action {
            id: closer
            objectName: "close-" + bar.key
            icon: "x"; tooltip: "Close " + bar.pane.title
            onClicked: bar.shell.dismiss(bar.key, closer.byKey)
        }
    }

    // A view in a group is split from it. One by itself goes beside another.
    component Split: MenuRow {
        property string side
        enabled: bar.siblings.length > 0 || !bar.alone
        onTriggered: bar.shell.request(bar.key, side, bar.siblings.length > 0 ? bar.key : "")
    }
    // Built when it is first asked for. Most headings never are.
    property NocturneMenu menu: null
    Component {
        id: commands
        NocturneMenu {
            id: menu
            Instantiator {
                model: bar.siblings
                delegate: MenuRow {
                    required property string modelData
                    text: "Switch to " + bar.nameOf(modelData)
                    onTriggered: bar.shell.reveal(modelData, true)
                }
                onObjectAdded: (index, item) => menu.insertItem(index,item)
                onObjectRemoved: (index, item) => menu.removeItem(item)
            }
            MenuRow { text: "Move to group"; enabled: !bar.alone; onTriggered: bar.shell.request(bar.key, "tab") }
            Split { text: "Split left"; side: "left" }
            Split { text: "Split above"; side: "top" }
            Split { text: "Split right"; side: "right" }
            Split { text: "Split below"; side: "bottom" }
            MenuRow { text: "Move earlier"; enabled: bar.siblings.length > 0; onTriggered: bar.shell.reorder(bar.key,-1) }
            MenuRow { text: "Move later"; enabled: bar.siblings.length > 0; onTriggered: bar.shell.reorder(bar.key,1) }
            MenuRow { text: "Grow"; enabled: !bar.alone; onTriggered: bar.shell.adjust(bar.key,32,0) }
            MenuRow { text: "Shrink"; enabled: !bar.alone; onTriggered: bar.shell.adjust(bar.key,-32,0) }
            MenuRow { text: "Half size"; enabled: !bar.alone; onTriggered: bar.shell.adjust(bar.key,0,.5) }
            MenuRow {
                text: "Return all to main window"
                visible: bar.pane.isPoppedOut
                height: visible ? implicitHeight : 0
                onTriggered: bar.Window.window.close()
            }
            MenuRow { text: "Close"; onTriggered: bar.shell.dismiss(bar.key, true) }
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
            anchors.topMargin: 40
            color: Theme.alpha(Theme.bg,.84)
        }
        Rectangle {
            anchors.fill: parent
            color: "transparent"
            border.color: choose.activeFocus ? Theme.accent : Theme.lineHard
        }
        Column {
            anchors.centerIn: parent
            spacing: 10
            AppButton {
                id: choose
                anchors.horizontalCenter: parent.horizontalCenter
                visible: bar.choice !== ""
                Accessible.role: Accessible.Button
                Accessible.name: text + ", " + bar.pane.title
                Accessible.focusable: true
                Accessible.onPressAction: clicked()
                variant: "filled"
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
            AppButton {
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
