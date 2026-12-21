import QtQuick
import Nocturne
import App
import "../artwork"

// The few artists, albums and playlists whose *name* is what was typed
// (`searchVM.topMatches`), as a strip of cards above the songs.
//
// Beside the songs rather than among them. A name is a way in to a page, not
// something to play, and a bounded strip is what lets one be offered without
// ever pushing a song off the top of the list — or making "Play all" mean
// something other than the rows underneath it.
Item {
    id: root

    property var matches: []
    // Where the cards' outer edges sit, to line up with the rows below.
    property int sideMargin: Theme.gapLg

    signal opened(string kind, int id)

    readonly property real _room: width - 2 * sideMargin
    readonly property int _columns: Math.max(1, Math.min(
        matches.length, Math.max(2, Math.floor((_room + Theme.gapSm) / 236))))
    readonly property real _cardWidth:
        Math.floor((_room - (_columns - 1) * Theme.gapSm) / _columns)

    implicitHeight: matches.length > 0 ? flow.height + Theme.gap : 0

    Flow {
        id: flow
        x: root.sideMargin
        width: root._room
        spacing: Theme.gapSm

        Repeater {
            model: root.matches

            delegate: Item {
                id: card
                required property var modelData
                readonly property string kind: String(modelData.kind || "")
                readonly property string kindLabel:
                    ({ artist: "Artist", album: "Album", playlist: "Playlist" })[kind] || ""

                objectName: "topMatch_" + kind + "_" + modelData.id
                width: root._cardWidth
                height: 58

                activeFocusOnTab: true
                Accessible.role: Accessible.Button
                Accessible.name: kindLabel + ": " + modelData.name
                Accessible.onPressAction: card.open()
                Keys.onReturnPressed: card.open()
                Keys.onEnterPressed: card.open()
                Keys.onSpacePressed: card.open()

                function open() { root.opened(card.kind, Number(card.modelData.id)) }

                Rectangle {
                    anchors.fill: parent
                    radius: Theme.radius
                    color: hover.containsMouse ? Theme.raised : Theme.alpha(Theme.text, 0.045)
                    border.width: card.activeFocus ? 1 : 0
                    border.color: Theme.accent
                    Behavior on color { ColorAnimation { duration: Theme.fast } }
                }

                CoverArt {
                    id: art
                    anchors.left: parent.left
                    anchors.leftMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    width: 42
                    height: 42
                    // A person is round and a record is square, as everywhere
                    // else in this interface.
                    radius: card.kind === "artist" ? width / 2 : 7
                    tier: 128
                    hash: String(card.modelData.art || "")
                    placeholderText: card.kind === "artist" ? String(card.modelData.name) : ""
                    showPlaceholderGlyph: card.kind !== "artist"
                }

                Column {
                    anchors.left: art.right
                    anchors.leftMargin: Theme.gap
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.gap
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2

                    Text {
                        width: parent.width
                        text: card.modelData.name
                        elide: Text.ElideRight
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fzBody
                        font.weight: Font.DemiBold
                    }
                    Text {
                        width: parent.width
                        text: card.kindLabel + " · " + Fmt.count(card.modelData.count, "song")
                        elide: Text.ElideRight
                        color: Theme.faint
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fzSmall
                    }
                }

                MouseArea {
                    id: hover
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: card.open()
                }
            }
        }
    }
}
