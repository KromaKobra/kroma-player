import QtQuick
import Quilt.Style as S

// A drag as the desktop has it. Only the desktop can take one into another window. This is
// made as something is picked up, so that the picture for under the pointer is ready by the
// time it is needed, and goes when the drag is over.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Another Kroma has the same word for its own. See PanelDrop.
    readonly property string kind: "application/x-kroma-panel"
    required property Item subject          // what the picture is of
    property url picture
    signal ended()

    // It comes back from this when the drag is over.
    function start() { Drag.active = true }

    Drag.dragType: Drag.Automatic
    Drag.supportedActions: Qt.MoveAction
    Drag.proposedAction: Qt.MoveAction
    Drag.mimeData: ({ [kind]: "" })
    Drag.imageSource: picture
    Drag.hotSpot: Qt.point(16, 16)
    Drag.onDragFinished: Qt.callLater(root.ended)

    // Panels have no ground of their own, so this has one. The guides under it can be seen
    // through it. It is drawn, or there would be no picture of it, but nobody sees it there.
    readonly property real scaling: Math.min(1, 240 / subject.width, 180 / subject.height)
    property var _shots: []                 // Qt drops a picture that nothing holds
    x: -10000
    width: Math.round(subject.width * scaling)
    height: Math.round(subject.height * scaling)
    Item {
        id: card
        anchors.fill: parent
        Rectangle {
            anchors.fill: parent
            opacity: .8
            color: root.theme.palette.canvas
            border.color: root.theme.palette.border
            radius: root.theme.metrics.controlRadius
        }
        Image {
            id: face
            anchors.fill: parent
            opacity: .8
            onStatusChanged: if (status === Image.Ready) card.grabToImage(shot => {
                root._shots.push(shot)
                root.picture = shot.url
            })
        }
    }
    Component.onCompleted: subject.grabToImage(shot => {
        _shots.push(shot)
        face.source = shot.url
    }, Qt.size(width, height))
}
