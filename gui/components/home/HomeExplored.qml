import QtQuick
import Quilt.Controls as C

// How much of the library has been played.
HomeContent {
    id: root
    readonly property var explored: homeVM.explored

    function number(n) { return Number(n ?? 0).toLocaleString(Qt.locale(), "f", 0) }

    C.Label {
        width: parent.width
        text: "You have played " + root.number(root.explored.played) + " of " + root.number(root.explored.total)
            + " songs since " + (root.explored.since ?? "") + "."
        wrapMode: Text.WordWrap
        textStyle: "secondary"
    }
    C.ProgressBar {
        width: parent.width
        height: 8
        value: root.explored.total > 0 ? root.explored.played / root.explored.total : 0
        Accessible.name: "Library explored"
    }
    C.Button {
        objectName: "homePlayUnplayed"
        visible: root.explored.unplayed > 0
        text: root.width < 200 ? "Play unplayed" : "Play something unplayed"
        iconName: "play"
        onClicked: homeVM.playUnplayed()
    }
}
