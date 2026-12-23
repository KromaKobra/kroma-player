pragma ComponentBehavior: Bound
import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../controls"
import "../shell"
import "Workspace.js" as Workspace

// A panel's heading: the name of its page, its own Back and Forward, and Close. It is
// also the handle the panel is moved by. The title chooses another page for the panel,
// and the menu behind a right click moves the panel without a drag.
//
// `key` is the page, so what is here goes by the name of what can be seen, and `place`
// is the id of the panel.
Item {
    id: bar
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    required property var shell
    required property var pane
    // Short panels keep their space for the page.
    readonly property bool shortPane: height < 340
    readonly property bool compact: shortPane || width < 420
    readonly property int headingHeight: shortPane ? 40 : compact ? 56 : 72
    readonly property int margin: compact ? theme.metrics.spacing : theme.metrics.spacingHuge
    // The queue's rows start further out than other pages do.
    readonly property int inset: key === "queue" ? theme.metrics.spacing : margin
    readonly property string place: pane.panelId
    readonly property string key: pane.page
    readonly property bool alone: shell.order.length < 2 && !pane.isPoppedOut
    readonly property bool inUse: shell.inUse === place
    anchors.fill: parent
    z: 20

    function highlight() { pulse.restart() }
    Rectangle {
        id: outline
        objectName: "outline-" + bar.key
        // The same shape as DropGuides has, which often shows just before.
        anchors.fill: parent
        anchors.margins: theme.metrics.spacingTiny
        radius: theme.metrics.radius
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

    // A menu is made as it is asked for, about what is on screen then, and goes when it
    // closes. What it does leaves the keyboard with the panel that changed, and visibly
    // so for someone who came by keyboard.
    property bool byKey: false
    function show(kind, at, given, more) {
        if (shell.carried) return
        byKey = given === true
        const menu = kind.createObject(bar, more ?? {})
        menu.closed.connect(() => menu.destroy())
        menu.popup(heading, at.x, at.y)
    }
    function openPages(given) { show(picker, Qt.point(title.x - 8, headingHeight - 4), given) }
    function openMenu(x, y, given) { show(pane.isPoppedOut ? apart : commands, Qt.point(x, y), given) }
    function openHistory(given) {
        shell.pages.keep(place)
        show(trail, Qt.point(controls.x, headingHeight - 4), given)
    }
    function settle(done) {
        const shown = byKey
        if (done) Qt.callLater(() => shell.reveal(shell.inUse, shown))
    }

    Component {
        id: picker
        PagesMenu {
            objectName: "pagesMenu"
            shell: bar.shell
            // The page of a record is under its collection, and choosing that leaves it.
            current: bar.key
            // A window of its own only shows some of them.
            listed: page => !bar.pane.isPoppedOut || page === bar.key
                || Workspace.detachable.includes(page) && !bar.shell.panelOf(page)
            note: page => page !== bar.key && bar.shell.order.includes(bar.shell.panelOf(page)) ? "Swap" : ""
            onChosen: page => bar.settle(bar.shell.pages.putIn(bar.place, Workspace.routeTo(page)))
            Component.onCompleted: refresh()
        }
    }
    component Move: S.MenuItem {
        property string side
        property string next                // the panel there, as the menu opened
        visible: next !== ""
        height: visible ? implicitHeight : 0
        Component.onCompleted: next = bar.shell.neighbor(bar.place, side)
        onTriggered: bar.settle(bar.shell.swap(bar.place, next))
    }
    component Open: PagesMenu {
        property string side
        readonly property var spot: ({ kind: "side", panel: bar.place, side: side })
        shell: bar.shell
        listed: page => !bar.shell.panelOf(page)
        onChosen: page => bar.settle(bar.shell.place({ route: Workspace.routeTo(page) }, spot))
        Component.onCompleted: {
            enabled = !!bar.shell.trial({}, spot)?.fits
            refresh()
        }
    }
    Component {
        id: commands
        S.Menu {
            objectName: "panelMenu"
            Move { text: "Move left"; side: "left" }
            Move { text: "Move right"; side: "right" }
            Move { text: "Move up"; side: "top" }
            Move { text: "Move down"; side: "bottom" }
            Open { title: "Open to the right"; side: "right" }
            Open { title: "Open below"; side: "bottom" }
            S.MenuItem {
                text: "Close panel"
                visible: bar.pane.closable
                height: visible ? implicitHeight : 0
                onTriggered: bar.shell.dismiss(bar.place, bar.byKey)
            }
        }
    }
    Component {
        id: apart
        S.Menu {
            S.MenuItem { text: "Return to the main window"; onTriggered: bar.Window.window.close() }
        }
    }
    // Where the panel has been, the latest first.
    Component {
        id: trail
        S.Menu {
            id: past
            objectName: "historyMenu"
            readonly property var entries: bar.shell.pages.trail(bar.place).entries
            readonly property int cursor: bar.shell.pages.trail(bar.place).cursor
            readonly property Component row: ActionMenuItem {
                property int at
                iconName: at === past.cursor ? "check" : ""
                Accessible.name: text + (at === past.cursor ? ", current" : "")
                onTriggered: bar.settle(at === past.cursor || bar.shell.pages.visit(at, bar.place))
            }
            Component.onCompleted: {
                for (let i = entries.length - 1; i >= 0; --i)
                    addItem(row.createObject(contentItem, { at: i, text: entries[i].label }))
            }
        }
    }
    Keys.onPressed: event => {
        if (event.key !== Qt.Key_Menu && !(event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier))) return
        bar.openMenu(bar.inset, bar.headingHeight, true)
        event.accepted = true
    }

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

    PlaceDrag {
        id: heading
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        activeFocusOnTab: true
        Accessible.role: Accessible.ButtonMenu
        Accessible.name: bar.pane.title + ", choose a page"
        Accessible.focusable: true
        Accessible.onPressAction: bar.openPages(true)
        Keys.onReturnPressed: bar.openPages(true)
        Keys.onEnterPressed: bar.openPages(true)
        Keys.onSpacePressed: bar.openPages(true)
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
            if (!bar.pane.isPoppedOut && !(bar.pane.floatable && bar.pane.closable)) return { panel: bar.place }
            bar.pane.dockArea.startDrag(bar.pane)
            return null
        }
        onTapped: event => {
            if (event.button === Qt.RightButton) bar.openMenu(event.x, event.y)
            else if (event.x >= title.x - 8 && event.x <= title.x + title.width + 8) bar.openPages()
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
        // Which of several panels local shortcuts are for.
        visible: bar.inUse && !bar.alone
        x: 4; y: (bar.headingHeight - height) / 2; width: 2; height: 16; radius: 1
        color: theme.palette.accent
    }
    Row {
        id: title
        objectName: "title-" + bar.key
        x: bar.inset
        y: Math.round((bar.headingHeight - height) / 2)
        spacing: theme.metrics.spacingSmall
        HoverHandler { id: overTitle; margin: 8; cursorShape: Qt.PointingHandCursor }
        C.Label {
            width: Math.max(0, Math.min(implicitWidth, controls.x - title.x - caret.width - 2 * theme.metrics.spacingSmall))
            elide: Text.ElideRight
            text: bar.pane.title
            color: theme.palette.text
            Accessible.role: Accessible.Heading
            Accessible.name: text + (bar.inUse && !bar.alone ? ", in use" : "")
            textStyle: bar.shortPane ? "heading" : bar.compact ? "pageTitle" : "hero"
            font.letterSpacing: bar.compact ? 0 : -0.8
            font.bold: true
        }
        S.Icon {
            id: caret
            theme: S.ThemeScope.instance
            anchors.verticalCenter: parent.verticalCenter
            name: "chevron-down"
            size: 14
            color: overTitle.hovered || heading.activeFocus ? theme.palette.text : theme.palette.textTertiary
        }
    }
    component Step: Action {
        id: step
        property int by
        readonly property bool possible: bar.shell.pages?.reach(by, bar.place) >= 0
        enabled: possible
        iconName: by < 0 ? "chevron-left" : "chevron-right"
        tip: (by < 0 ? "Back in " : "Forward in ") + bar.pane.title
        onClicked: if (enabled) bar.shell.pages.step(by, bar.place)
        Keys.onMenuPressed: bar.openHistory(true)
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: bar.openHistory()
        }
    }
    Row {
        id: controls
        anchors.right: parent.right
        anchors.rightMargin: bar.inset - theme.metrics.spacingSmall
        y: (bar.headingHeight - height) / 2
        spacing: theme.metrics.spacingTiny
        Row {
            id: steps
            // Somewhere to go is worth showing. Nowhere to go in either direction is not.
            visible: back.possible || forward.possible
            Step { id: back; objectName: "back-" + bar.key; by: -1 }
            Step { id: forward; objectName: "forward-" + bar.key; by: 1 }
        }
        Row {
            id: extras
            readonly property bool revealed: overHeading.hovered || children.some(child => child.activeFocus)
            opacity: revealed ? 1 : 0
            Action {
                visible: bar.pane.floatable && !bar.pane.isPoppedOut && bar.pane.closable
                iconName: "external"; tip: "Open in new window"
                onClicked: bar.pane.popOut()
            }
            Action {
                id: closer
                objectName: "close-" + bar.key
                visible: bar.pane.closable
                iconName: "x"; tip: "Close " + bar.pane.title
                onClicked: bar.shell.dismiss(bar.place, closer.byKey)
            }
        }
    }
}
