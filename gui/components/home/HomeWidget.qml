import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// One widget of Home: a card with its title and what is in it. HomeGrid places it.
//
// While Home is being arranged the buttons beside the title are the ones to arrange
// it with, the card can be dragged by any part of it, and what is inside only looks
// on. A widget with nothing to show then says what it is for.
Item {
    id: root
    required property string name
    required property string title
    required property string about
    required property string size
    required property bool resizable
    required property bool filled
    property Component content: null
    property bool editing: false
    property bool columns: false            // whether there is more than one width
    property bool lifted: false             // it is what is being dragged
    // What of it is in sight, from its own top, and whether somebody could be looking.
    property bool watched: false
    property real sightTop: 0
    property real sightBottom: 0
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // `keyed` is whether it was asked for with the keyboard.
    signal shiftRequested(int by)
    signal menuRequested(Item from)
    signal resizeRequested(bool keyed)
    signal hideRequested(bool keyed)
    signal grabbed()
    signal carried(point at)                // in the window
    signal dropped()

    function focusHide() { hide.forceActiveFocus(Qt.TabFocusReason) }

    objectName: "homeWidget_" + name
    implicitHeight: head.height + theme.metrics.spacingSmall + inside.implicitHeight + 2 * theme.metrics.spacing
    opacity: lifted ? 0.45 : 1
    Accessible.role: Accessible.Grouping
    Accessible.name: title

    // Alt and an arrow key move it, from any of its buttons. Alt with Left and Right
    // are also the shortcuts for the page before and after, which have to wait.
    function _shift(event) {
        if (!editing || !(event.modifiers & Qt.AltModifier)) return 0
        return event.key === Qt.Key_Up || event.key === Qt.Key_Left ? -1
            : event.key === Qt.Key_Down || event.key === Qt.Key_Right ? 1 : 0
    }
    Keys.onShortcutOverride: event => event.accepted = _shift(event) !== 0
    Keys.onPressed: event => {
        const by = _shift(event)
        event.accepted = by !== 0
        if (by !== 0) shiftRequested(by)
    }

    S.Part {
        anchors.fill: parent
        name: "card"
        kind: S.Part.Panel
        theme: root.theme
    }
    HoverHandler {
        enabled: root.editing
        cursorShape: Qt.OpenHandCursor
    }
    DragHandler {
        enabled: root.editing
        target: null
        grabPermissions: PointerHandler.CanTakeOverFromAnything
        cursorShape: Qt.ClosedHandCursor
        onActiveChanged: if (active) root.grabbed(); else root.dropped()
        onCentroidChanged: if (active) root.carried(centroid.scenePosition)
    }

    Item {
        id: head
        x: theme.metrics.spacing; y: theme.metrics.spacing
        width: root.width - 2 * x
        // Where a title has no room left beside the buttons, they go under it.
        readonly property real beside: width - theme.metrics.spacingSmall - (root.editing ? tools.width : actions.width)
        readonly property bool stacked: beside < Math.min(90, heading.implicitWidth)
        height: stacked ? heading.height + theme.metrics.spacingSmall + theme.metrics.controlHeight : theme.metrics.controlHeight
        C.Label {
            id: heading
            y: head.stacked ? 0 : Math.floor((head.height - height) / 2)
            width: head.stacked ? parent.width : head.beside
            text: root.title
            elide: Text.ElideRight
            textStyle: "subheading"
            Accessible.role: Accessible.Heading
        }
        Loader {
            id: actions
            x: head.stacked ? 0 : parent.width - width
            anchors.bottom: parent.bottom
            visible: !root.editing
            sourceComponent: body.item?.actions ?? null
        }
        Row {
            id: tools
            x: head.stacked ? 0 : parent.width - width
            anchors.bottom: parent.bottom
            visible: root.editing
            spacing: 4
            C.IconButton {
                id: move
                objectName: "homeMove_" + root.name
                iconName: "grip"
                tip: "Move"
                Accessible.name: "Move " + root.title
                Accessible.description: "Opens a menu. Alt with the arrow keys moves it at once."
                onClicked: root.menuRequested(move)
            }
            C.Button {
                objectName: "homeResize_" + root.name
                visible: root.columns && root.resizable
                text: root.size === "half" ? "Full width" : "Half width"
                Accessible.name: "Make " + root.title + (root.size === "half" ? " full width" : " half width")
                onClicked: root.resizeRequested(visualFocus)
            }
            C.Button {
                id: hide
                objectName: "homeHide_" + root.name
                text: "Hide"
                Accessible.name: "Hide " + root.title
                onClicked: root.hideRequested(visualFocus)
            }
        }
    }
    Item {
        id: inside
        x: head.x
        y: head.y + head.height + theme.metrics.spacingSmall
        width: head.width
        implicitHeight: root.filled ? body.implicitHeight : about.implicitHeight
        Loader {
            id: body
            width: parent.width
            active: root.filled
            enabled: !root.editing
            sourceComponent: root.content
            onLoaded: {
                item.widget = root.name
                item.watched = Qt.binding(() => root.watched)
                item.sightTop = Qt.binding(() => root.sightTop - inside.y)
                item.sightBottom = Qt.binding(() => root.sightBottom - inside.y)
            }
        }
        C.Label {
            id: about
            width: parent.width
            visible: !root.filled
            text: root.about + ". There is nothing to show in it yet."
            wrapMode: Text.WordWrap
            textStyle: "caption"
        }
    }
}
