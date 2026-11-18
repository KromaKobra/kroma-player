import QtQuick
import Nocturne
import "../controls"

Item {
    id: root
    property string title: ""
    property string actionText: ""
    signal actionRequested()
    implicitHeight: 36
    SectionLabel {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: root.title.toUpperCase()
    }
    AppButton {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        text: root.actionText
        visible: text !== ""
        variant: "ghost"
        fontSize: Theme.fzSmall
        onClicked: root.actionRequested()
    }
}
