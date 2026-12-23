import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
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
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property var matches: []
    // Where the cards' outer edges sit, to line up with the rows below.
    property int sideMargin: theme.metrics.spacingLarge

    signal opened(string kind, int id)

    readonly property real _room: width - 2 * sideMargin
    readonly property int _columns: Math.max(1, Math.min(
        matches.length, Math.max(_room < 280 ? 1 : 2, Math.floor((_room + theme.metrics.spacingSmall) / 236))))
    readonly property real _cardWidth:
        Math.floor((_room - (_columns - 1) * theme.metrics.spacingSmall) / _columns)

    implicitHeight: matches.length > 0 ? flow.height + theme.metrics.spacing : 0

    Flow {
        id: flow
        x: root.sideMargin
        width: root._room
        spacing: theme.metrics.spacingSmall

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

                S.Part {
                    anchors.fill: parent
                    name: "matchCard"
                    kind: S.Part.Button
                    theme: S.ThemeScope.instance
                    hovered: hover.containsMouse
                    focused: card.activeFocus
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
                    anchors.leftMargin: theme.metrics.spacing
                    anchors.right: parent.right
                    anchors.rightMargin: theme.metrics.spacing
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2

                    C.Label {
                        width: parent.width
                        text: card.modelData.name
                        elide: Text.ElideRight
                        textStyle: "bodyStrong"
                    }
                    C.Label {
                        width: parent.width
                        text: card.kindLabel + " · " + Fmt.count(card.modelData.count, "song")
                        elide: Text.ElideRight
                        textStyle: "meta"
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
