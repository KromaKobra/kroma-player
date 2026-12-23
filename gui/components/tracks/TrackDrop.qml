import QtQuick
import Quilt.Style as S
import App

// A place that takes the tracks being carried. It lies over what it stands for, and shows an
// outline while letting go would put them there. See TrackDrag.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool takes: true
    property bool outlined: true            // or whoever it is for shows it in a way of its own
    property real radius: theme.metrics.radius
    // Whether they are above it, and where.
    readonly property bool over: area.containsDrag && area.enabled
    readonly property point at: Qt.point(area.drag.x, area.drag.y)
    signal dropped(var carried)

    DropArea {
        id: area
        anchors.fill: parent
        keys: ["application/x-kroma-tracks"]
        // Another Kroma has the same word for its own, and here nothing is being carried then.
        enabled: root.takes && !!TrackDrag.carried
        onDropped: drop => {
            drop.accept(Qt.CopyAction)
            root.dropped(TrackDrag.carried)
        }
    }
    Rectangle {
        objectName: "dropOutline"
        anchors.fill: parent
        visible: root.over && root.outlined
        radius: root.radius
        color: root.theme.alpha(root.theme.palette.accent, 0.1)
        border { width: 2; color: root.theme.palette.accent }
    }
}
