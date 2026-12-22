import QtQuick
import Quilt.Controls as C
import "../artwork"

// One album, and why. There is another one tomorrow.
HomeContent {
    id: root
    Repeater {
        model: root.widget === "" ? null : homeVM.cards(root.widget)
        Item {
            id: album
            required property var model
            width: root.width
            height: Math.max(cover.height, words.height)
            CoverArt {
                id: cover
                width: Math.min(168, Math.round(root.width * 0.42)); height: width
                hash: album.model.coverHash
                placeholderText: album.model.title
                tier: 512
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: homeVM.openCard(root.widget, 0)
                }
            }
            Column {
                id: words
                x: cover.width + theme.metrics.spacing
                width: parent.width - x
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                C.Label {
                    width: parent.width
                    text: album.model.title
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    textStyle: "heading"
                }
                C.Label { width: parent.width; text: album.model.subtitle; elide: Text.ElideRight; textStyle: "secondary" }
                C.Label {
                    width: parent.width
                    text: homeVM.reasons[root.widget]?.[String(album.model.id)] ?? ""
                    wrapMode: Text.WordWrap
                    textStyle: "caption"
                }
                Item { width: 1; height: 4 }
                Flow {
                    width: parent.width
                    spacing: theme.metrics.spacingSmall
                    C.Button {
                        objectName: "homeAlbumPlay"
                        text: "Play album"
                        iconName: "play"
                        Accessible.name: "Play " + album.model.title
                        onClicked: homeVM.playCard(root.widget, 0)
                    }
                    C.Button {
                        objectName: "homeAlbumOpen"
                        text: "Open"
                        flat: true
                        Accessible.name: "Open " + album.model.title
                        onClicked: homeVM.openCard(root.widget, 0)
                    }
                }
            }
            HomeSeen {
                widget: root.widget
                suggested: album.model.id
                running: root.inSight(album.y + album.height / 2)
            }
        }
    }
}
