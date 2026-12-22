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
    property bool played: false             // today, for a shelf that keeps what was
    property string moreName: ""            // for tests, and of a card that has a menu
    readonly property bool hasMenu: moreName !== ""
    signal activated()
    signal playRequested()
    signal keyed()          // the keyboard came to it
    signal menuRequested(real x, real y)
    // As tall as every other one beside it, whether its reason takes one line or three.
    property bool explained: reason !== ""
    readonly property real words: name.implicitHeight + 7 + about.implicitHeight + (explained ? 7 + 3 * lines.lineSpacing : 0)
    width: 148
    height: 140 + 7 + words + 2 * 4
    horizontalPadding: 4
    verticalPadding: 4
    hoverEnabled: true
    Accessible.name: cardTitle + (subtitle ? ", " + subtitle : "")
    Accessible.description: (played ? "Played today. " : "") + reason
    onClicked: activated()
    onVisualFocusChanged: if (visualFocus) keyed()
    styleName: "tile"
    Keys.onMenuPressed: event => { event.accepted = hasMenu; if (hasMenu) menuRequested(12, 32) }
    HoverHandler { id: over }
    TapHandler {
        enabled: root.hasMenu
        acceptedButtons: Qt.RightButton
        onTapped: point => root.menuRequested(point.position.x, point.position.y)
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
            S.Part {
                name: "artBadge"
                kind: S.Part.Item
                theme: root.theme
                anchors.left: parent.left; anchors.top: parent.top
                anchors.margins: 6
                width: mark.width + 14; height: 24
                visible: root.played
                Row {
                    id: mark
                    anchors.centerIn: parent
                    spacing: 4
                    S.Icon { theme: root.theme; anchors.verticalCenter: parent.verticalCenter; name: "check"; size: 12; color: theme.palette.text }
                    C.Label { text: "Played today"; color: theme.palette.text; textStyle: "fine" }
                }
            }
            // For the mouse. The keyboard has the menu key, and does not stop here.
            S.Part {
                name: "artBadge"
                kind: S.Part.Item
                theme: root.theme
                anchors.right: parent.right; anchors.top: parent.top
                anchors.margins: 6
                width: 26; height: 24
                visible: root.hasMenu && over.hovered
                C.IconButton {
                    id: more
                    objectName: root.moreName
                    anchors.fill: parent
                    iconName: "more"
                    tip: "More for " + root.cardTitle
                    color: theme.palette.text
                    focusPolicy: Qt.NoFocus
                    onClicked: {
                        const at = mapToItem(root, 0, height + 4)
                        root.menuRequested(at.x, at.y)
                    }
                }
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
