import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../artwork"

// The tracks being carried, as covers under the pointer. One in each window, over
// everything but its popups. See TrackDrag.
//
// Outside its window the desktop goes on with them, and as soon as there is another window,
// which may be in front of this one. As for a panel: see PlaceDrag.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    readonly property int size: 58          // as high as a row
    readonly property int hold: 14          // how far inside its corner the pointer is

    // Whether the ones being carried were picked up in this window, and are still its own.
    readonly property bool live: !!TrackDrag.carried && !TrackDrag.away
                                 && TrackDrag.carried.table.Window.window === Window.window
    property var _shown: null               // what they are, until the covers have gone too
    property point _from                    // where they were picked up
    property bool _taken: false
    // What the desktop shows. Qt drops a picture that nothing holds.
    property var _shot: null
    property bool _asked: false             // for it
    readonly property url picture: _shot?.url ?? ""
    signal handedOver()

    Component.onCompleted: TrackDrag.windows++
    Component.onDestruction: TrackDrag.windows--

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
            _shot = null
            _asked = false
            _shown = TrackDrag.carried
            _from = TrackDrag.point
            _taken = false
            _follow()
            TrackDrag.covers = root
            _photograph()
        } else if (TrackDrag.away) {
            _shown = null
        } else {
            leaving.restart()
        }
        // Last, so that it begins where the pointer is.
        stack.Drag.active = live
    }
    Connections {
        target: TrackDrag
        enabled: root.live
        function onPointChanged() {
            root._follow()
            root._leave()
        }
        // Qt only looks when they are moved.
        function onPlacesMoved() {
            stack.Drag.active = false
            stack.Drag.active = true
        }
    }

    // One picture is all the desktop gets, so it is taken once the artwork is there. Mostly
    // that is at once, because the rows show the same.
    function _photograph() {
        if (!live || _asked) return
        for (let n = 0; n < cards.count; n++)
            if (cards.itemAt(n).loading) return
        _asked = true
        whole.grabToImage(shot => {
            _shot = shot
            _leave()
        })
    }
    // Gives them to the desktop if it is time, and comes back when that is done with them.
    function _leave() {
        const at = TrackDrag.point
        const within = at.x >= 0 && at.y >= 0 && at.x < width && at.y < height
        if (!live || !_shot || within && TrackDrag.windows < 2) return
        TrackDrag.away = true
        outside.Drag.active = true
    }
    Item {
        id: outside
        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction
        Drag.proposedAction: Qt.CopyAction
        Drag.mimeData: ({ "application/x-kroma-tracks": "" })
        Drag.imageSource: root.picture
        Drag.hotSpot: Qt.point(pile.margin + root.hold, pile.margin + root.hold)
        Drag.onDragStarted: root.handedOver()
        // Not at once: on Wayland the place they are dropped on can hear of it later.
        Drag.onDragFinished: Qt.callLater(root._landed)
    }
    function _landed() {
        TrackDrag.carried = null
        TrackDrag.away = false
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

        Item {
            id: pile
            objectName: "carriedPile"
            readonly property int margin: 16
            anchors.fill: parent
            anchors.margins: -margin
            anchors.rightMargin: -margin - 10; anchors.bottomMargin: -margin - 10

            // Letting go here would do nothing, and it looks like it.
            readonly property bool wanted: !!stack.Drag.target && !stack.Drag.target.passing
            opacity: wanted || root._taken ? 1 : 0.6
            Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }

            // What the picture is of, which does not fade.
            Item {
                id: whole
                anchors.fill: parent
                // A layer, so that they fade as one and are not seen through each other. It cuts
                // off what is outside, and a tilted cover is wider than it is.
                Item {
                    anchors.fill: parent
                    layer.enabled: true
                    layer.smooth: true
                    layer.samples: 4            // tilted edges are jagged without
                    Repeater {
                        id: cards
                        model: 3
                        // The one in the hand is on top, and is the first.
                        Item {
                            required property int index
                            readonly property var cover: root._shown?.covers[index]
                            readonly property alias loading: art.loading
                            onLoadingChanged: if (!loading) root._photograph()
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
                                fades: false        // or the picture is of an empty sleeve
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
    }
}
