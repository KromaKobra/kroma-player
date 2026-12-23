import QtQuick
import App

// What dragging on the tracks of a TrackTable does. One handler for the whole table: the
// view can scroll any distance during a drag, and a handler in a row would go with its row.
//
// The way the hand goes first decides, once. Up or down sweeps over rows to select them.
// Sideways picks a track up, and a track that is selected is picked up any way, with the
// others that are. So is a tile. A row's number has a drag of its own, and a finger scrolls.
Item {
    id: root
    required property var table
    required property Flickable view        // which this lies over exactly
    readonly property bool tiles: table.gridMode

    // "" | "sweep" | "carry" | "none". The last is a drag that does nothing more until it is
    // let go.
    property string mode: ""
    property real handY: 0
    // The edge the drag began near, -1 above and 1 below, until it has left it or gone
    // further. The first row on screen is no reason to scroll away from it.
    property int startEdge: 0

    property int _pressed: -1               // the row, or the last one from below it
    property bool _onTrack: false
    property real _pressY: 0

    // Escape, and whatever else ends it before the hand does. The button is still down.
    function cancel() {
        if (mode === "carry") TrackDrag.cancel()
        if (mode !== "") mode = "none"
        table.sweep = null
    }
    // The rows are about to change. What was swept is about the tracks that are there now.
    // What is carried is known by more than its row, and stays in the hand.
    function settle() {
        if (mode !== "sweep") return
        table.finishSweep()
        mode = "none"
    }
    onVisibleChanged: if (!visible) cancel()
    Component.onDestruction: if (mode === "carry") TrackDrag.cancel()

    // Only the tracks, and the space below them. Whatever else is in the view keeps its own.
    containmentMask: QtObject {
        function contains(point: point): bool { return root._startsAt(point.x, point.y) >= 0 }
    }
    function _trackAt(x, y) {
        return tiles ? view.indexAt(x + view.contentX, y + view.contentY) : table.rowAt(y)
    }
    function _startsAt(x, y) {
        if (y < 0 || y >= height || y < table.rowsTop && !tiles) return -1
        const row = _trackAt(x, y)
        if (row >= 0 || tiles) return row
        const at = y + view.contentY
        const end = table.startOf(view) + view.count * table.rowHeight + table.gapSpace
        const footer = view.footerItem ? table.footerY - table.gapSpace + view.footerItem.height : end
        return at >= Math.max(end, footer) ? view.count - 1 : -1
    }

    function _press(at) {
        view.cancelFlick()                  // or the row that was pressed is gone by now
        _pressed = _startsAt(at.x, at.y)
        _onTrack = _trackAt(at.x, at.y) >= 0
        _pressY = at.y
        startEdge = at.y < table.rowHeight ? -1 : at.y > height - table.rowHeight ? 1 : 0
    }
    function _begin() {
        const from = hand.centroid.scenePressPosition, to = hand.centroid.scenePosition
        const sideways = Math.abs(to.x - from.x) >= Math.abs(to.y - from.y)
        const adds = hand.centroid.modifiers & Qt.ControlModifier
        const carries = _onTrack && (tiles || sideways || !adds && table.isSelected(_pressed))
        const what = carries ? table.carryFrom(_pressed) : null
        mode = what ? "carry" : tiles || sideways || _pressed < 0 ? "none" : "sweep"
        if (mode === "none") return
        table.takeHold()
        if (mode === "carry") {
            TrackDrag.pickUp(what, from)
        } else {
            table.startSweep(_pressed, adds)
        }
        _follow()
    }
    function _follow() {
        handY = hand.centroid.position.y
        // On its way sideways a hand goes up or down a little too, and that is not further.
        const carries = mode === "carry", above = carries ? 0 : _pressY, below = carries ? height : _pressY
        if (startEdge < 0 && (handY < above || handY >= table.rowHeight)
                || startEdge > 0 && (handY > below || handY <= height - table.rowHeight))
            startEdge = 0
        if (carries) TrackDrag.point = hand.centroid.scenePosition
        _sweep()
    }
    function _sweep() { if (mode === "sweep") table.sweepTo(handY) }

    DragHandler {
        id: hand
        target: null
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        acceptedButtons: Qt.LeftButton
        onActiveChanged: {
            if (active) {
                // It can end early, for another button, and begin again before this one is up.
                if (root.mode === "") root._begin()
            } else if (root.mode === "sweep") {
                root.settle()
            }
        }
        onGrabChanged: (transition, point) => {
            // It is over. Only a hand that lets go puts tracks down.
            if (!active && root.mode === "carry") {
                if (transition === PointerDevice.UngrabExclusive) TrackDrag.letGo()
                else root.cancel()
            }
            if (transition === PointerDevice.GrabPassive)
                root._press(root.mapFromItem(null, point.scenePosition))
            else if (transition === PointerDevice.UngrabPassive && point.state === EventPoint.Released)
                root.mode = ""
        }
        onCanceled: root.cancel()
        onCentroidChanged: if (active) root._follow()
    }
    // The desktop has had them, and is done. It keeps the release to itself.
    Connections {
        target: TrackDrag
        enabled: root.mode === "carry"
        function onAwayChanged() { if (!TrackDrag.away) root.mode = "" }
    }
    Connections {
        target: root.view
        function onContentYChanged() { root._sweep() }
    }
    Shortcut {
        sequence: "Escape"
        enabled: root.mode === "sweep" || root.mode === "carry"
        onActivated: root.cancel()
    }
}
