import QtQuick
import Quilt.Controls as C
import Quilt.Style as S
import QtQuick.Controls

C.Button {
    id: root
    property string displayTitle: ""
    iconName: "play"
    property bool artworkOverlay: false
    property real artworkRadius: theme.metrics.radius
    property string actionName: "Play "
    implicitWidth: 36
    implicitHeight: 36
    Accessible.name: actionName + displayTitle
    contentItem: Item {
        S.Icon { theme: S.ThemeScope.instance; anchors.centerIn: parent; name: root.iconName; size: 16; color: face.ink }
    }
    background: S.Part {
        id: face
        theme: root.theme
        name: root.artworkOverlay ? "imageScrim" : "playButton"
        kind: S.Part.PrimaryButton
        pressed: root.down
        focused: root.visualFocus
        showFace: false
        Rectangle {
            anchors.fill: parent
            radius: root.artworkOverlay ? root.artworkRadius : height / 2
            color: face.fill
        }
    }
}
