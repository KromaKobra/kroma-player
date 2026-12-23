import QtQuick

// What dragging on the rows of a TrackTable does. One handler for the whole table: the
// list can scroll any distance during a drag, and a handler in a row would go with its row.
//
// The way the hand goes first decides, once. Up or down sweeps over tracks to select them,
// sideways does not. A row's number has a drag of its own, and a finger scrolls.
Item {
    id: root
    required property var table
    required property ListView list         // which this lies over exactly

    // "" | "sweep" | "none". The last is a drag that does nothing more until it is let go.
    property string mode: ""
    property real handY: 0
    // The edge the drag began near, -1 above and 1 below, until it has left it or gone
    // further. The first row on screen is no reason to scroll away from it.
    property int startEdge: 0

    property int _pressed: -1               // the row, or the last one from below it
    property real _pressY: 0

    // Escape. The button is still down.
    function cancel() {
        if (mode !== "") mode = "none"
        table.sweep = null
    }
    // The rows are about to change. What was swept is about the tracks that are there now.
    function settle() {
        if (mode !== "sweep") return
        table.finishSweep()
        mode = "none"
    }

    // Only the rows, and the space below them. Whatever else is in the list keeps its own.
    containmentMask: QtObject {
        function contains(point: point): bool { return root._startsAt(point.y) >= 0 }
    }
    function _startsAt(y) {
        if (y < 0 || y >= height || y < table.rowsTop) return -1
        const row = table.rowAt(y)
        if (row >= 0) return row
        const at = y + list.contentY
        const end = list.count * table.rowHeight + table.gapSpace
        const footer = list.footerItem ? table.footerY - table.gapSpace + list.footerItem.height : end
        return at >= Math.max(end, footer) ? list.count - 1 : -1
    }

    function _press(y) {
        list.cancelFlick()                  // or the row that was pressed is gone by now
        _pressed = _startsAt(y)
        _pressY = y
        startEdge = y < table.rowHeight ? -1 : y > height - table.rowHeight ? 1 : 0
    }
    function _begin() {
        const from = hand.centroid.scenePressPosition, to = hand.centroid.scenePosition
        const sideways = Math.abs(to.x - from.x) >= Math.abs(to.y - from.y)
        mode = sideways || _pressed < 0 ? "none" : "sweep"
        if (mode !== "sweep") return
        table.startSweep(_pressed, hand.centroid.modifiers & Qt.ControlModifier)
        handY = hand.centroid.position.y
        _follow()
    }
    function _follow() {
        if (mode !== "sweep") return
        if (startEdge < 0 && (handY < _pressY || handY >= table.rowHeight)
                || startEdge > 0 && (handY > _pressY || handY <= height - table.rowHeight))
            startEdge = 0
        table.sweepTo(handY)
    }

    DragHandler {
        id: hand
        target: null
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        acceptedButtons: Qt.LeftButton
        onGrabChanged: (transition, point) => {
            if (transition === PointerDevice.GrabPassive)
                root._press(root.mapFromItem(null, point.scenePosition).y)
        }
        onActiveChanged: {
            if (active) {
                root._begin()
                return
            }
            if (root.mode === "sweep") root.table.finishSweep()
            root.mode = ""
        }
        onCentroidChanged: if (active) {
            root.handY = centroid.position.y
            root._follow()
        }
    }
    Connections {
        target: root.list
        function onContentYChanged() { root._follow() }
    }
    Shortcut {
        sequence: "Escape"
        enabled: root.mode === "sweep"
        onActivated: root.cancel()
    }
}
