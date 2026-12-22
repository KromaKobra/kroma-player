import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../artwork"

// One thing in a ranking: what it is, what it comes to, and a bar as long as its
// share of the first one.
C.Button {
    id: root
    property string title: ""
    property string subtitle: ""
    property string coverHash: ""
    property string value: ""
    property real share: 0
    property bool covers: false
    property bool available: true       // false once it has gone from the library
    property bool interactive: true
    property bool marked: false         // where the keyboard is, in a list that moves it

    styleName: "listRow"
    enabled: available || !interactive
    hoverEnabled: interactive
    focusPolicy: interactive ? Qt.TabFocus : Qt.NoFocus
    implicitHeight: covers ? 48 : 40
    horizontalPadding: interactive ? 8 : 0
    Accessible.role: interactive ? Accessible.Button : Accessible.StaticText
    Accessible.name: [title, available ? subtitle : "no longer in your library", value].filter(part => part).join(", ")
    Keys.onReturnPressed: clicked()
    Keys.onEnterPressed: clicked()

    contentItem: Item {
        CoverArt {
            id: cover
            visible: root.covers
            width: 36; height: 36
            anchors.verticalCenter: parent.verticalCenter
            hash: root.coverHash
            placeholderText: root.title
        }
        Item {
            id: words
            anchors.left: root.covers ? cover.right : parent.left
            anchors.leftMargin: root.covers ? 10 : 0
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: name.height + 6 + 4
            C.Label {
                id: name
                width: Math.min(implicitWidth, (amount.x - 10) * (about.text ? 0.66 : 1))
                text: root.title
                elide: Text.ElideRight
                textStyle: "body"
            }
            C.Label {
                id: about
                anchors.left: name.right; anchors.leftMargin: 8
                anchors.right: amount.left; anchors.rightMargin: 10
                anchors.baseline: name.baseline
                text: root.available ? root.subtitle : "No longer in your library"
                elide: Text.ElideRight
                textStyle: "meta"
            }
            C.Label {
                id: amount
                anchors.right: parent.right
                anchors.baseline: name.baseline
                text: root.value
                textStyle: "caption"
            }
            Rectangle {
                y: name.height + 6
                width: parent.width; height: 4; radius: 2
                color: theme.alpha(theme.palette.text, 0.06)
                Rectangle {
                    width: Math.max(4, parent.width * Math.min(1, root.share)); height: 4; radius: 2
                    visible: root.share > 0
                    color: theme.palette.accent
                }
            }
        }
    }
    Rectangle {
        anchors.fill: parent
        visible: root.marked
        radius: theme.metrics.controlRadius
        color: "transparent"
        border.width: theme.metrics.focusWidth
        border.color: theme.palette.focus
    }
}
