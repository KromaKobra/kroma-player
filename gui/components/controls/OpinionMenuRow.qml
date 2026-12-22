import QtQuick

// Makes the songs of a menu favorites, or ones to suggest less, and takes that back
// once it is so for all of them. `feedbackVM` holds what was said, so opening a menu
// reads nothing.
ActionMenuItem {
    id: root
    property string opinion: "favorite"     // or "less"
    property var songs: []                  // their ids in the library
    readonly property string said: { feedbackVM.revision; return feedbackVM.opinionOf(songs) }
    readonly property bool holds: said === opinion
    signal answered(string opinion, string before)

    text: opinion === "less" ? (holds ? "Suggest as usual" : "Suggest less") : (holds ? "Remove from favorites" : "Add to favorites")
    iconName: opinion === "less" ? "suggest-less" : holds ? "heart-filled" : "heart"
    visible: songs.length > 0
    height: visible ? implicitHeight : 0
    onTriggered: {
        const before = said, now = holds ? "" : opinion
        feedbackVM.setOpinion(songs, now)
        answered(now, before)
    }
}
