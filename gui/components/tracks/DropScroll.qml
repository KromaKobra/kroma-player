import QtQuick
import App

// Scrolls a view while tracks are held near its top or bottom, for places that are further
// up or down. It lies over the view. A TrackTable does this for itself.
Item {
    id: root
    property Flickable view: null

    component End: DropArea {
        required property int way           // -1 is up
        // Under the covers, but not a place for them. See CarriedTracks.
        readonly property bool passing: true
        width: parent.width
        height: Math.min(20, parent.height / 4)     // less than half a pin
        keys: ["application/x-kroma-tracks"]
        // Not where the view ends, or what is there could not be reached.
        enabled: !!TrackDrag.carried && !!root.view && !(way < 0 ? root.view.atYBeginning : root.view.atYEnd)
        onDropped: drop => drop.accepted = false
        Timer {
            interval: 16
            repeat: true
            running: parent.containsDrag && parent.enabled
            onTriggered: {
                const top = root.view.originY, most = top + root.view.contentHeight - root.view.height
                root.view.contentY = Math.max(top, Math.min(most, root.view.contentY + 6 * parent.way))
            }
        }
    }
    End { way: -1 }
    End { way: 1; anchors.bottom: parent.bottom }

    Connections {
        target: root.view
        enabled: !!TrackDrag.carried
        // Once it is known whether that was the end.
        function onContentYChanged() { Qt.callLater(TrackDrag.placesMoved) }
    }
}
