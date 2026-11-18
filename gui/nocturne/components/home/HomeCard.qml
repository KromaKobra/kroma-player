import QtQuick
import QtQuick.Controls
import Nocturne
import "../artwork"
import "../library"

Button {
    id: root
    property string cardTitle: ""
    property string subtitle: ""
    property string reason: ""
    property string coverHash: ""
    signal activated()
    signal playRequested()
    width: 148
    height: reason !== "" ? 274 : 210
    padding: 4
    hoverEnabled: true
    Accessible.name: cardTitle + (subtitle ? ", " + subtitle : "")
    onClicked: activated()
    background: Rectangle {
        radius: Theme.radius
        color: root.hovered ? Theme.raised : "transparent"
        border.color: root.visualFocus ? Theme.accent : "transparent"
    }
    contentItem: Column {
        spacing: 7
        CoverArt {
            width: 140; height: 140
            hash: root.coverHash
            placeholderText: root.cardTitle
            tier: 128
            LibraryPlayButton {
                objectName: "homeCardPlay"
                anchors.right: parent.right; anchors.bottom: parent.bottom
                anchors.margins: 8
                displayTitle: root.cardTitle
                onClicked: root.playRequested()
            }
        }
        Text {
            width: 140
            text: root.cardTitle
            elide: Text.ElideRight
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzBody
            font.weight: Font.DemiBold
        }
        Text {
            width: 140
            text: root.subtitle
            elide: Text.ElideRight
            color: Theme.dim
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzSmall
        }
        Text {
            width: 140
            visible: root.reason !== ""
            text: root.reason
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            elide: Text.ElideRight
            color: Theme.faint
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzTiny
        }
    }
}
