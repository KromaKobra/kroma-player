import QtQuick

// Where a drag that has left its window comes down in this one. All of the window takes it,
// so that one let go of over the title bar or the sidebar is not taken for one let go of on
// the desktop. Where in the window it does something is DockShell's to say, as for a drag
// that never left.
DropArea {
    id: root
    required property var shell             // the DockShell
    required property var space             // the PanelSpace of the window
    parent: space.area.Window.contentItem
    anchors.fill: parent

    function show(at) {
        const point = mapToItem(space.area, at.x, at.y)
        shell.preview(point.x, point.y, space.windowId)
    }
    keys: ["application/x-kroma-panel"]
    // Without one that this Kroma has begun it is another one's.
    onEntered: drag => {
        drag.accepted = !!shell.carried
        if (drag.accepted) show(drag)
    }
    onPositionChanged: drag => show(drag)
    onExited: {
        shell.leaveWindow()
        shell.leftAt = Date.now()
    }
    onDropped: drop => {
        if (!shell.carried) return
        show(drop)
        shell.landed = true
        drop.accept(Qt.MoveAction)
    }
}
