import QtQuick
import Nocturne

// Picks a view up by its heading or its sidebar entry and puts it down where the
// dock shows it will go. A press that never travels is a tap. Letting go anywhere
// else, Escape and losing the pointer all leave things as they were.
MouseArea {
    id: root
    // The DockShell, or nothing in the recovery shell.
    property var dock: null
    // What is being picked up, asked for once it moves. See DockShell.place().
    property var action: null
    signal tapped(var event)
    signal placed()

    property point _start
    property bool _moving: false
    property bool _given: false         // up for this press, whatever the pointer does next

    preventStealing: true
    onPressed: event => {
        _start = Qt.point(event.x, event.y)
        _moving = _given = false
    }
    onPositionChanged: event => {
        if (!dock || _given || !(pressedButtons & Qt.LeftButton)) return
        if (!_moving) {
            if (Math.hypot(event.x - _start.x, event.y - _start.y) <= Qt.styleHints.startDragDistance) return
            const what = action ? action() : null
            if (!what) {
                _given = true
                return
            }
            _moving = true
            dock.carry(what)
        }
        dock.preview(mapToItem(dock, event.x, event.y))
    }
    onReleased: event => {
        if (_moving) {
            _moving = false
            if (dock.release()) placed()
        } else if (!_given && containsMouse) tapped(event)
    }
    onCanceled: if (_moving) dock.cancelPlacement()
    Connections {
        target: root.dock || null
        function onDragCancelled() {
            if (!root._moving) return
            root._moving = false
            root._given = true
        }
    }
}
