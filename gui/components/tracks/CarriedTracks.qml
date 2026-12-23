import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../artwork"

// The tracks being carried, as covers under the pointer. One in each window, over
// everything but its popups. See TrackDrag.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    readonly property int size: 58          // as high as a row
    readonly property int hold: 14          // how far inside its corner the pointer is

    // Whether the ones being carried were picked up in this window.
    readonly property bool live: !!TrackDrag.carried
                                 && TrackDrag.carried.table.Window.window === Window.window
    property var _shown: null               // what they are, until the covers have gone too
    property point _from                    // where they were picked up
    property bool _taken: false

    parent: Window.contentItem
    anchors.fill: parent
    z: 1000

    // Qt tells the place under the pointer, which is a DropArea.
    function drop() {
        _taken = stack.Drag.drop() !== Qt.IgnoreAction
        return _taken
    }
    function _follow() {
        stack.x = TrackDrag.point.x - hold
        stack.y = TrackDrag.point.y - hold
    }
    onLiveChanged: {
        if (live) {
            leaving.stop()
            stack.scale = 1
            _shown = TrackDrag.carried
            _from = TrackDrag.point
            _taken = false
            _follow()
            TrackDrag.covers = root
        } else {
            leaving.restart()
        }
        // Last, so that it begins where the pointer is.
        stack.Drag.active = live
    }
    Connections {
        target: TrackDrag
        enabled: root.live
        function onPointChanged() { root._follow() }
    }

    // Into the place that took them, or back to where they came from.
    ParallelAnimation {
        id: leaving
        NumberAnimation {
            target: stack; property: "scale"
            to: root._taken ? 0 : 1
            duration: theme.motion.durationFast; easing.type: theme.motion.easing
        }
        NumberAnimation {
            target: stack; property: "x"
            to: root._taken ? stack.x : root._from.x - root.hold
            duration: root._taken ? 0 : theme.motion.duration; easing.type: theme.motion.easing
        }
        NumberAnimation {
            target: stack; property: "y"
            to: root._taken ? stack.y : root._from.y - root.hold
            duration: root._taken ? 0 : theme.motion.duration; easing.type: theme.motion.easing
        }
        onFinished: root._shown = null
    }

    Item {
        id: stack
        objectName: "carriedTracks"
        width: root.size; height: root.size
        visible: !!root._shown
        transformOrigin: Item.TopLeft

        Drag.keys: ["application/x-kroma-tracks"]
        Drag.supportedActions: Qt.CopyAction
        Drag.proposedAction: Qt.CopyAction
        Drag.hotSpot: Qt.point(root.hold, root.hold)

        // A layer, so that they fade as one and are not seen through each other. It cuts off
        // what is outside, and a tilted cover is wider than it is.
        Item {
            id: pile
            objectName: "carriedPile"
            readonly property int margin: 16
            anchors.fill: parent
            anchors.margins: -margin
            anchors.rightMargin: -margin - 10; anchors.bottomMargin: -margin - 10
            layer.enabled: true
            layer.smooth: true
            layer.samples: 4                // tilted edges are jagged without

            // Letting go here would do nothing, and it looks like it.
            opacity: stack.Drag.target || root._taken ? 1 : 0.6
            Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }

            Repeater {
                model: 3
                // The one in the hand is on top, and is the first.
                Item {
                    required property int index
                    readonly property var cover: root._shown?.covers[index]
                    objectName: "carriedCover" + index
                    x: pile.margin + 5 * index; y: x
                    z: -index
                    width: root.size; height: root.size
                    rotation: [6, -4, 1][index]
                    visible: !!cover

                    // A track without artwork has a cover that can be seen through.
                    Rectangle {
                        anchors.fill: parent
                        radius: art.radius
                        antialiasing: true
                        color: theme.palette.raised
                    }
                    CoverArt {
                        id: art
                        anchors.fill: parent
                        radius: 7
                        hash: parent.cover?.hash ?? ""
                        placeholderText: parent.cover?.title ?? ""
                    }
                }
            }
            Rectangle {
                readonly property int count: root._shown?.uids.length ?? 0
                objectName: "carriedNumber"
                visible: count > 1
                x: pile.margin + root.size - width / 2; y: pile.margin - height / 2
                width: Math.max(height, number.implicitWidth + 12); height: 22
                radius: height / 2
                color: theme.palette.accent
                C.Label {
                    id: number
                    anchors.centerIn: parent
                    text: parent.count
                    color: theme.palette.accentInk
                    textStyle: "fine"
                    font.weight: Font.DemiBold; font.features: ({ "tnum": 1 })
                }
            }
        }
    }
}
