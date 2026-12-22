import QtQuick
import QtQuick.Controls
import Quilt.Style as S
import "../controls"

// What can be done with a song on Home. One menu for all of its shelves.
S.Menu {
    id: root
    objectName: "homeSongMenu"
    property int song: -1
    property string songTitle: ""
    property string widget: ""
    property int index: -1
    property Item shelf: null
    readonly property var entries: song > 0 ? [{ id: song, sourceType: "home", surface: widget }] : []
    signal lessened(int song, string title, string before)

    function openFor(from, card, x, y) {
        shelf = from
        song = card.song
        songTitle = card.cardTitle
        widget = card.widget
        index = card.index
        popup(card, x, y)
    }
    onClosed: if (shelf) shelf.regain(index)

    ActionMenuItem { text: "Play"; iconName: "play"; onTriggered: homeVM.playTrack(root.widget, root.index) }
    ActionMenuItem { text: "Play next"; iconName: "next"; onTriggered: queueVM.insertNextEntries(root.entries) }
    ActionMenuItem { objectName: "homeSongQueue"; text: "Add to queue"; iconName: "plus"; onTriggered: queueVM.appendEntries(root.entries) }
    MenuSeparator {
        padding: 0; topPadding: 4; bottomPadding: 4
        contentItem: Rectangle { implicitHeight: 1; color: root.theme.palette.border }
    }
    OpinionMenuRow { objectName: "homeSongFavorite"; songs: root.song > 0 ? [root.song] : [] }
    OpinionMenuRow {
        objectName: "homeSongLess"
        opinion: "less"
        songs: root.song > 0 ? [root.song] : []
        onAnswered: (now, before) => { if (now === "less") root.lessened(root.song, root.songTitle, before) }
    }
}
