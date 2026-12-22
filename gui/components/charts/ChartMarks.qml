import QtQuick
import QtQuick.Controls
import Quilt.Style as S

// What the charts share: marks in rows, one of them under the pointer or the
// keyboard, and what that one says. BarChart and HourGrid are built on it.
//
// A chart is one stop for Tab. The arrow keys, Home and End move from mark to
// mark, and Enter or Space picks the one they are at. What a mark says is shown
// beside it, however it was reached.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string title: ""       // what a screen reader calls it
    property int count: 0
    property int columns: count     // in each row
    property int current: -1        // where the keyboard is
    property int hovered: -1
    property color ring: theme.palette.focus    // around the one the keyboard is at
    readonly property bool keyed: activeFocus && !_pointed
    readonly property int shown: hovered >= 0 ? hovered : keyed ? current : -1
    readonly property string reading: current >= 0 && current < count ? readingOf(current) : ""
    signal activated(int index)

    // Each chart has its own of these.
    function markAt(x, y) { return -1 }
    function boxOf(index) { return Qt.rect(0, 0, 0, 0) }
    function readingOf(index) { return "" }
    function canActivate(index) { return true }
    function startAt() { return count - 1 }     // where the keyboard comes in

    property bool _pointed: false   // it has the focus from a click

    function pick(index) { if (index >= 0 && index < count && canActivate(index)) activated(index) }
    function move(by) {
        _pointed = false
        const next = current + by
        if (next < 0 || next >= count || Math.abs(by) === 1 && Math.floor(next / columns) !== Math.floor(current / columns)) return
        current = next
    }
    function go(index) { _pointed = false; current = index }

    activeFocusOnTab: count > 0
    onActiveFocusChanged: {
        if (!activeFocus) _pointed = false
        else if (current < 0) current = startAt()
    }
    onCountChanged: { hovered = -1; if (current >= count) current = count - 1 }
    onVisibleChanged: hovered = -1
    onEnabledChanged: hovered = -1

    Accessible.role: Accessible.Chart
    Accessible.focusable: true
    Accessible.name: title
    Accessible.description: reading
    Accessible.onPressAction: pick(current)

    // With Ctrl they are the player's, for the song before and after.
    Keys.onLeftPressed: event => { if (event.modifiers & Qt.ControlModifier) event.accepted = false; else move(-1) }
    Keys.onRightPressed: event => { if (event.modifiers & Qt.ControlModifier) event.accepted = false; else move(1) }
    Keys.onUpPressed: event => { if (columns < count) move(-columns); else event.accepted = false }
    Keys.onDownPressed: event => { if (columns < count) move(columns); else event.accepted = false }
    Keys.onReturnPressed: pick(current)
    Keys.onEnterPressed: pick(current)
    Keys.onSpacePressed: pick(current)
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Home) go(0)
        else if (event.key === Qt.Key_End) go(count - 1)
        else return
        event.accepted = true
    }

    // Unlike the keyboard, these would go on in a chart that is disabled.
    HoverHandler {
        enabled: root.enabled
        cursorShape: root.hovered >= 0 && root.canActivate(root.hovered) ? Qt.PointingHandCursor : Qt.ArrowCursor
        onPointChanged: root.hovered = hovered ? root.markAt(point.position.x, point.position.y) : -1
        onHoveredChanged: if (!hovered) root.hovered = -1
    }
    TapHandler {
        enabled: root.enabled
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: point => {
            const index = root.markAt(point.position.x, point.position.y)
            if (index < 0) return
            root._pointed = true
            root.forceActiveFocus(Qt.MouseFocusReason)
            root.current = index
            root.pick(index)
        }
    }

    // Over the marks: around the one that is being read.
    Rectangle {
        id: mark
        objectName: "chartMark"
        readonly property rect box: root.shown >= 0 && root.shown < root.count ? root.boxOf(root.shown) : Qt.rect(0, 0, 0, 0)
        x: box.x; y: box.y; width: box.width; height: box.height
        z: 1
        visible: root.shown >= 0
        radius: 4
        color: "transparent"
        border.width: root.keyed && root.hovered < 0 ? root.theme.metrics.focusWidth : 1
        border.color: root.keyed && root.hovered < 0 ? root.ring : root.theme.palette.textTertiary
        S.ToolTip {
            text: root.shown >= 0 && root.shown < root.count ? root.readingOf(root.shown) : ""
            visible: root.visible && root.shown >= 0
            delay: 0
            closePolicy: Popup.NoAutoClose
        }
    }
}
