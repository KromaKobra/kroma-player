pragma ComponentBehavior: Bound
import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../controls"
import "../shell"
import "Workspace.js" as Workspace

// A panel's heading: the name of its page, and Close. It is also the handle the panel is
// moved by, and the menu behind a right click moves the panel without a drag. A page is
// changed by dropping another on the panel, or from the sidebar.
//
// `key` is the page, so what is here goes by the name of what can be seen, and `place`
// is the id of the panel.
//
// A page can put buttons of its own in the corner, in `pageSlot`. What it puts there may
// have a `title`, shown in place of the page's, and be `busy`: then Open in new window
// and Close, which show on hover beside it, do not. They are still in the menu.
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
    // The PanelSpace of the window it is in. One that has closed is in none. See ClosingPanel.
    readonly property var space: shell.spaceOf(place)
    readonly property bool alone: space?.order.length === 1
    // Whether a window of its own would be another one than this.
    readonly property bool canLeave: !!space && !(alone && !space.isMain)
    readonly property bool inUse: shell.inUse === place
    readonly property alias pageSlot: pageSlot
    readonly property Item pageItem: pageSlot.visibleChildren[0] ?? null
    readonly property bool busy: pageItem?.busy ?? false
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
    function openMenu(x, y, given) {
        if (shell.carried) return
        byKey = given === true
        const menu = commands.createObject(bar)
        menu.closed.connect(() => menu.destroy())
        menu.popup(heading, x, y)
    }
    function openMenuByKey() { openMenu(inset, headingHeight, true) }
    function settle(done) {
        const shown = byKey
        if (done) Qt.callLater(() => shell.reveal(shell.inUse, shown))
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
            id: panelMenu
            objectName: "panelMenu"
            Move { text: "Move left"; side: "left" }
            Move { text: "Move right"; side: "right" }
            Move { text: "Move up"; side: "top" }
            Move { text: "Move down"; side: "bottom" }
            Open { title: "Open to the right"; side: "right" }
            Open { title: "Open below"; side: "bottom" }
            S.MenuItem {
                text: "Open in new window"
                visible: bar.canLeave
                height: visible ? implicitHeight : 0
                onTriggered: bar.settle(bar.shell.detach(bar.place))
            }
            S.Menu {
                id: mover
                objectName: "moveToMenu"
                title: "Move to"
                Component.onCompleted: {
                    const others = bar.shell.windowsFor(bar.place)
                    for (const one of others) addItem(other.createObject(contentItem, { win: one }))
                    if (!others.length) panelMenu.removeMenu(mover)
                }
            }
            S.MenuItem {
                text: "Close panel"
                visible: bar.pane.closable
                height: visible ? implicitHeight : 0
                onTriggered: bar.shell.dismiss(bar.place, bar.byKey)
            }
        }
    }
    // Another window, by what it shows.
    Component {
        id: other
        S.MenuItem {
            required property var win       // see DockShell.windowsFor()
            text: win.label
            enabled: win.fits
            onTriggered: bar.settle(bar.shell.moveTo([bar.place], win.windowId))
        }
    }
    Keys.onPressed: event => {
        if (event.key !== Qt.Key_Menu && !(event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier))) return
        bar.openMenuByKey()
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
        subject: bar.pane
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        activeFocusOnTab: true
        Accessible.role: Accessible.ButtonMenu
        Accessible.name: bar.pane.title + ", panel menu"
        Accessible.focusable: true
        Accessible.onPressAction: bar.openMenuByKey()
        Keys.onReturnPressed: bar.openMenuByKey()
        Keys.onEnterPressed: bar.openMenuByKey()
        Keys.onSpacePressed: bar.openMenuByKey()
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
        space: bar.space
        action: () => ({ panel: bar.place })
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
        // Which of several panels local shortcuts are for.
        visible: bar.inUse && !bar.alone
        x: 4; y: (bar.headingHeight - height) / 2; width: 2; height: 16; radius: 1
        color: theme.palette.accent
    }
    C.Label {
        id: title
        objectName: "title-" + bar.key
        x: bar.inset
        y: Math.round((bar.headingHeight - height) / 2)
        width: Math.max(0, Math.min(implicitWidth, (bar.busy ? pageSlot.x : controls.x) - x - theme.metrics.spacingSmall))
        elide: Text.ElideRight
        text: bar.pageItem?.title || bar.pane.title
        // What a page is doing is a few words and all of them count. A name can be any length.
        fontSizeMode: bar.pageItem?.title ? Text.HorizontalFit : Text.FixedSize
        minimumPixelSize: 15
        color: theme.palette.text
        Accessible.role: Accessible.Heading
        Accessible.name: text + (bar.inUse && !bar.alone ? ", in use" : "")
        textStyle: bar.shortPane ? "heading" : bar.compact ? "pageTitle" : "hero"
        font.letterSpacing: bar.compact ? 0 : -0.8
        font.bold: true
    }
    Row {
        id: controls
        readonly property bool revealed: overHeading.hovered || children.some(child => child.activeFocus)
        anchors.right: pageSlot.left
        visible: !bar.busy
        y: (bar.headingHeight - height) / 2
        opacity: revealed ? 1 : 0
        Action {
            objectName: "detach-" + bar.key
            visible: bar.canLeave
            iconName: "external"; tip: "Open in new window"
            onClicked: bar.shell.detach(bar.place)
        }
        Action {
            id: closer
            objectName: "close-" + bar.key
            visible: bar.pane.closable
            iconName: "x"; tip: "Close " + bar.pane.title
            onClicked: bar.shell.dismiss(bar.place, closer.byKey)
        }
    }
    Item {
        id: pageSlot
        anchors.right: parent.right
        anchors.rightMargin: bar.inset - theme.metrics.spacingSmall
        width: bar.pageItem?.width ?? 0
        height: bar.headingHeight
    }
}
