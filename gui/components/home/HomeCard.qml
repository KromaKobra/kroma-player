import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import "../artwork"
import "../library"

C.Button {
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
    styleName: "tile"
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
        C.Label {
            width: 140
            text: root.cardTitle
            elide: Text.ElideRight
            textStyle: "bodyStrong"
        }
        C.Label {
            width: 140
            text: root.subtitle
            elide: Text.ElideRight
            textStyle: "caption"
        }
        C.Label {
            width: 140
            visible: root.reason !== ""
            text: root.reason
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            elide: Text.ElideRight
            color: theme.palette.textTertiary
            textStyle: "fine"
        }
    }
}
