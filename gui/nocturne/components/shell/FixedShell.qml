import QtQuick

// Deprecated recovery layout. Develop new features in DockShell.qml.
Item {
    id: row
    property real railWidth: 240
    readonly property int minimumRowWidth: 940
    readonly property int minimumHeight: 0
    readonly property bool resizing: false
    readonly property alias navHost: rail
    readonly property alias mainHost: center

    Item {
        id: rail
        width: row.railWidth
        height: parent.height
    }
    Item {
        id: center
        anchors.left: rail.right
        anchors.right: parent.right
        height: parent.height
    }
}
