import QtQuick
import QtQuick.Controls
import Quilt.Controls as C

import App
// A slim edge marker with a wider, stable mouse target along the thumb only.
// Expanding it never changes the viewport or moves the content underneath it.
C.ScrollBar {
    id: root
    policy: ScrollBar.AsNeeded
    readonly property bool needed: policy !== ScrollBar.AlwaysOff && size > 0 && size < 1
        && (orientation === Qt.Vertical ? height > 0 : width > 0)
    visible: needed
    padding: 0
    implicitWidth: 12
    implicitHeight: 32
    z: 10

    Component.onCompleted: ScrollBarPriority.registerBar(root)
    Component.onDestruction: ScrollBarPriority.unregisterBar(root)

    function thumbContains(point) {
        var p = contentItem.mapFromItem(root, point.x, point.y)
        return p.x >= 0 && p.y >= 0 && p.x < contentItem.width && p.y < contentItem.height
    }

    // The empty track passes through to the pane divider or content below.
    // A drag started on the thumb keeps its grab when the pointer leaves it.
    containmentMask: QtObject {
        function contains(point: point): bool { return root.pressed || root.thumbContains(point) }
    }
}
