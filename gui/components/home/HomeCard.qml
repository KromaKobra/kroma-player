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
    signal keyed()          // the keyboard came to it
    // As tall as every other one beside it, whether its reason takes one line or three.
    property bool explained: reason !== ""
    readonly property real words: name.implicitHeight + 7 + about.implicitHeight + (explained ? 7 + 3 * lines.lineSpacing : 0)
    width: 148
    height: 140 + 7 + words + 2 * 4
    horizontalPadding: 4
    verticalPadding: 4
    hoverEnabled: true
    Accessible.name: cardTitle + (subtitle ? ", " + subtitle : "")
    onClicked: activated()
    onVisualFocusChanged: if (visualFocus) keyed()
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
            id: name
            width: 140
            text: root.cardTitle
            elide: Text.ElideRight
            textStyle: "bodyStrong"
        }
        C.Label {
            id: about
            width: 140
            text: root.subtitle
            elide: Text.ElideRight
            textStyle: "caption"
        }
        C.Label {
            id: why
            width: 140
            visible: root.reason !== ""
            text: root.reason
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            elide: Text.ElideRight
            color: theme.palette.textTertiary
            textStyle: "fine"
            FontMetrics { id: lines; font: why.font }
        }
    }
}
