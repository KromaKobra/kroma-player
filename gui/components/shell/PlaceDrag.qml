import QtQuick

// Picks a panel up by its heading, or a page by its sidebar entry, and puts it down
// where the dock shows it will go. A press that never travels is a tap. Letting go
// anywhere else in the window, Escape and losing the pointer all leave things as they
// were. Outside the window the desktop goes on with it, and as soon as there is another
// window, which may be in front of this one. See WindowDrag.
MouseArea {
    id: root
    // The DockShell, or null in standalone previews.
    property var dock: null
    // The PanelSpace of the window it is in. The sidebar is in the main one.
    property var space: dock?.main ?? null
    // What is being picked up, asked for once it moves. See DockShell.place().
    property var action: null
    property Item subject: parent       // what the desktop shows a picture of
    signal tapped(var event)
    signal handedOver()
    readonly property url picture: _outside?.picture ?? ""

    property point _start
    property bool _moving: false
    property bool _given: false         // up for this press, whatever the pointer does next
    property WindowDrag _outside: null
    readonly property Component _maker: Component {
        WindowDrag {
            subject: root.subject
            Drag.onDragStarted: root.handedOver()
            onEnded: {
                root._clear()
                root.dock.land()        // which may take the window with this in it away
            }
        }
    }
    function _clear() {
        _outside?.destroy()
        _outside = null
    }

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
            dock.carry(what, space.windowId)
            _outside = _maker.createObject(root)
        }
        const at = mapToItem(space.area, event.x, event.y)
        dock.preview(at.x, at.y, space.windowId)
        const point = mapToItem(null, event.x, event.y)
        const within = point.x >= 0 && point.y >= 0 && point.x < Window.width && point.y < Window.height
        if (within && !(dock.spaces.length > 1 && String(picture))) return
        _moving = false
        _given = true
        dock.leaveWindow()
        _outside.start()
    }
    onReleased: event => {
        if (_moving) {
            _moving = false
            dock.release()
            _clear()
        } else if (!_given && containsMouse) tapped(event)
    }
    onCanceled: if (_moving) dock.cancelDrag()
    Connections {
        target: root.dock || null
        function onDragCancelled() {
            if (!root._moving) return
            root._moving = false
            root._given = true
            root._clear()
        }
    }
}
