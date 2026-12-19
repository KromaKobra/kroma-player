import QtQuick

// Deprecated recovery layout. Develop new features in DockShell.qml.
Item {
    id: row
    property real railWidth: 240
    property real detailsWidth: 0
    property bool detailsNeeded: false
    readonly property int minimumRowWidth: 940
    readonly property int minimumHeight: 0
    readonly property bool resizing: false
    readonly property alias navHost: rail
    readonly property alias mainHost: center
    readonly property alias detailsHost: details

    Item {
        id: rail
        width: row.railWidth
        height: parent.height
    }
    Item {
        id: center
        anchors.left: rail.right
        anchors.right: details.left
        height: parent.height
    }
    Item {
        id: details
        anchors.right: parent.right
        width: row.detailsWidth
        height: parent.height
    }
}
