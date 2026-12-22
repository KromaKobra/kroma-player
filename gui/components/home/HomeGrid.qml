import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// The widgets of Home, in one column or two, and arranging them.
//
// Which widgets there are, in what order and how wide, is `homeVM.widgets`. This
// works out where each one goes: two halves that follow each other share a row and
// are as tall as each other, and a half with no other beside it has the row to
// itself. A widget with nothing to show is only there while Home is being arranged.
//
// A widget that moves is the same item all the while, so it keeps the keyboard.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property bool wide: false               // whether there is room for two columns
    property bool editing: false
    property bool watched: false            // whether somebody could be looking at it
    property var contents: ({})             // a component for each kind of widget
    required property Flickable scroller    // what it is in, to scroll while dragging
    readonly property bool lifting: _lifted !== ""
    readonly property int shown: _rows.length
    signal rearranged()                     // by the keyboard, which may now be out of sight
    signal emptied()                        // by the keyboard, which has nowhere to be now

    readonly property real gap: theme.metrics.spacing
    readonly property var _all: homeVM.widgets.arrangement

    // Which widgets are in each row, from the top.
    readonly property var _rows: {
        const rows = []
        for (const one of _all) {
            if (!editing && !one.filled) continue
            const above = rows[rows.length - 1]
            if (wide && one.size === "half" && above?.length === 1 && above[0].size === "half") above.push(one)
            else rows.push([one])
        }
        return rows
    }
    // How wide, and how far from the left. Not in one with how tall and how far down:
    // that depends on this, because text wraps.
    readonly property real _half: (width - gap) / 2
    readonly property var _across: {
        const across = {}
        for (const row of _rows) row.forEach((one, n) => across[one.name] = {
            x: n * (_half + gap), width: row.length === 2 || wide && editing && one.size === "half" ? _half : width })
        return across
    }
    property var _items: ({})               // each widget by its name
    readonly property var _down: {
        const down = {}
        let y = 0
        for (const row of _rows) {
            const height = Math.max(...row.map(one => _items[one.name]?.implicitHeight ?? 0))
            for (const one of row) down[one.name] = { y: y, height: height }
            y += height + gap
        }
        return down
    }
    readonly property real _bottom: Object.values(_down).reduce((most, one) => Math.max(most, one.y + one.height), 0)
    implicitHeight: _bottom

    // ----------------------------------------------------------------- arranging

    // Whether what moves is seen moving. Only for the mouse: with the keyboard the
    // page has to follow at once.
    property bool _gliding: false

    function _change(keyed, change) {
        _gliding = !keyed
        change()
        _gliding = false
        if (keyed) Qt.callLater(rearranged)
    }
    function _place(name) { return _all.findIndex(one => one.name === name) }
    function _moveTo(name, to, keyed) {
        if (to < 0 || to >= _all.length) return
        _change(keyed, () => homeVM.widgets.move(name, to))
        root.Accessible.announce(_items[name].title + ", " + (to + 1) + " of " + _all.length)
    }
    function _hide(name, keyed) {
        const at = _place(name), next = _all[at + 1] ?? _all[at - 1]
        // Before the button that was pressed is gone, or the keyboard would be nowhere.
        if (keyed && next) _items[next.name].focusHide()
        else root.forceActiveFocus(Qt.OtherFocusReason)
        _change(keyed, () => homeVM.widgets.hide(name))
        if (keyed && !next) emptied()
    }

    Repeater {
        model: homeVM.widgets
        delegate: HomeWidget {
            id: one
            required property string kind
            readonly property var across: root._across[name]
            readonly property var down: root._down[name]
            visible: !!across
            x: across?.x ?? 0
            y: down?.y ?? 0
            width: across?.width ?? root.width
            height: down?.height ?? implicitHeight
            Behavior on x { enabled: root._gliding; NumberAnimation { duration: theme.motion.duration; easing.type: theme.motion.easing } }
            Behavior on y { enabled: root._gliding; NumberAnimation { duration: theme.motion.duration; easing.type: theme.motion.easing } }
            content: root.contents[kind] ?? null
            editing: root.editing
            columns: root.wide
            lifted: root._lifted === name
            watched: root.watched && !root.editing
            sightTop: root.scroller.contentY - root.y - y
            sightBottom: sightTop + root.scroller.height
            onShiftRequested: by => root._moveTo(name, root._place(name) + by, true)
            onMenuRequested: from => moveMenu.openFor(name, from)
            onResizeRequested: keyed => root._change(keyed, () => homeVM.widgets.resize(name))
            onHideRequested: keyed => root._hide(name, keyed)
            onGrabbed: root._lift(name)
            onCarried: at => root._carry(at)
            onDropped: root._drop()
        }
        onItemAdded: (index, item) => root._items = Object.assign({}, root._items, { [item.name]: item })
        onItemRemoved: (index, item) => {
            const items = Object.assign({}, root._items)
            if (items[item.name] === item) delete items[item.name]
            root._items = items
        }
    }

    // The empty place beside a half.
    Repeater {
        model: root.editing && root.wide ? root._rows.filter(row => row.length === 1 && row[0].size === "half").map(row => row[0].name) : []
        Rectangle {
            required property string modelData
            readonly property var beside: root._down[modelData]
            objectName: "homeGap"
            x: root._half + root.gap
            y: beside?.y ?? 0
            width: root._half
            height: beside?.height ?? 0
            radius: theme.metrics.radius
            color: "transparent"
            border.color: theme.palette.border
            C.Label {
                anchors.centerIn: parent
                width: parent.width - 2 * theme.metrics.spacing
                horizontalAlignment: Text.AlignHCenter
                text: "Room for another half"
                elide: Text.ElideRight
                textStyle: "meta"
            }
        }
    }

    S.Menu {
        id: moveMenu
        objectName: "homeMoveMenu"
        property string widget: ""
        readonly property int place: root._place(widget)
        readonly property int last: root._all.length - 1
        function openFor(name, from) {
            widget = name
            popup(from, 0, from.height + 4)
        }
        S.MenuItem {
            objectName: "homeMoveFirst"
            text: "Move to the top"
            enabled: moveMenu.place > 0
            onTriggered: root._moveTo(moveMenu.widget, 0, true)
        }
        S.MenuItem {
            objectName: "homeMoveUp"
            text: "Move up"
            shortcutText: "Alt+Up"
            enabled: moveMenu.place > 0
            onTriggered: root._moveTo(moveMenu.widget, moveMenu.place - 1, true)
        }
        S.MenuItem {
            objectName: "homeMoveDown"
            text: "Move down"
            shortcutText: "Alt+Down"
            enabled: moveMenu.place < moveMenu.last
            onTriggered: root._moveTo(moveMenu.widget, moveMenu.place + 1, true)
        }
        S.MenuItem {
            objectName: "homeMoveLast"
            text: "Move to the bottom"
            enabled: moveMenu.place < moveMenu.last
            onTriggered: root._moveTo(moveMenu.widget, moveMenu.last, true)
        }
    }

    // ------------------------------------------------------------------ dragging

    property string _lifted: ""             // the widget that is being dragged
    property point _pointer                 // in the window
    property int _to: -1                    // where it would go, or -1 for where it is

    function _lift(name) {
        _lifted = name
        _to = -1
        root.forceActiveFocus(Qt.MouseFocusReason)      // for Escape
    }
    function _carry(at) {
        _pointer = at
        _aim()
    }
    function _drop() {
        const name = _lifted, to = _to
        cancelDrag()
        if (editing && name && to >= 0) _moveTo(name, to, false)
    }
    function cancelDrag() {
        _lifted = ""
        _to = -1
    }
    onEditingChanged: if (!editing) cancelDrag()

    // Over a half, a half goes to one side of it. Anything else goes over or under
    // the whole row.
    function _aim() {
        if (!_lifted) return
        const at = mapFromItem(null, _pointer), from = _place(_lifted)
        const row = _rows.find(row => at.y < _down[row[0].name].y + _down[row[0].name].height + gap / 2) ?? _rows[_rows.length - 1]
        const down = _down[row[0].name], beside = wide && _all[from].size === "half" && row[0].size === "half"
        let one, after
        if (beside) {
            one = row[1] && at.x > _half + gap / 2 ? row[1] : row[0]
            after = at.x > _across[one.name].x + _half / 2
            mark.x = Math.round(_across[one.name].x + (after ? _half + gap / 2 : -gap / 2) - mark.thick / 2)
            mark.y = down.y
        } else {
            after = at.y > down.y + down.height / 2
            one = after ? row[row.length - 1] : row[0]
            mark.x = 0
            mark.y = Math.round(down.y + (after ? down.height + gap / 2 : -gap / 2) - mark.thick / 2)
        }
        mark.width = beside ? mark.thick : width
        mark.height = beside ? down.height : mark.thick
        const before = _place(one.name) + (after ? 1 : 0)
        _to = before === from || before === from + 1 ? -1 : before > from ? before - 1 : before
    }
    S.Part {
        id: mark
        objectName: "homeDropMark"
        readonly property real thick: 3
        kind: S.Part.DropIndicator
        theme: root.theme
        visible: root._to >= 0
        z: 1
    }
    S.Part {
        id: chip
        readonly property point at: root.lifting ? root.mapFromItem(null, root._pointer) : Qt.point(0, 0)
        visible: root.lifting
        name: "dialog"
        kind: S.Part.Popup
        theme: root.theme
        x: Math.max(0, Math.min(at.x + 12, root.width - width)); y: at.y + 14
        z: 2
        width: carried.implicitWidth + 2 * theme.metrics.spacing
        height: theme.metrics.controlHeight + 4
        C.Label {
            id: carried
            anchors.centerIn: parent
            text: root._items[root._lifted]?.title ?? ""
            textStyle: "bodyStrong"
        }
    }
    // Near an edge the page comes along, faster the nearer it is.
    FrameAnimation {
        running: root.lifting
        onTriggered: {
            const view = root.scroller, y = view.mapFromItem(null, root._pointer).y, room = 56
            const by = y < room ? y - room : Math.max(0, y - (view.height - room))
            if (by === 0) return
            const most = Math.max(0, view.contentHeight - view.height)
            view.contentY = Math.max(0, Math.min(most, view.contentY + Math.max(-room, Math.min(room, by)) * 14 * frameTime))
            root._aim()
        }
    }
}
