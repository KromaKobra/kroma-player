import QtQuick
import Quilt.Controls as C
import "../controls"

Item {
    id: root
    property string title: ""
    property string actionText: ""
    signal actionRequested()
    implicitHeight: 36
    C.Label {
        textStyle: "title"
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: root.title.toUpperCase()
    }
    C.Button {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        text: root.actionText
        visible: text !== ""
        flat: true
        onClicked: root.actionRequested()
    }
}
