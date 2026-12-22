import QtQuick
import Quilt.Controls as C
import App
import "../artwork"

// The current song and what is left of the queue. As tall whatever there is in it,
// because it changes with every song.
HomeContent {
    id: root
    readonly property bool queued: queueVM.count > 0
    readonly property string rest: {
        if (!queued) return Fmt.count(homeVM.libraryCount, "song") + " in your library"
        const left = []
        if (queueVM.upNextCount > 0) left.push(queueVM.upNextCount + " up next")
        if (queueVM.restCount > 0) left.push(queueVM.restCount + " more" + (queueVM.collectionName ? " from " + queueVM.collectionName : ""))
        if (left.length > 0) return left.join(", then ")
        if (queueVM.similarCount > 0) return "Then songs like it"
        return queueVM.count > 1 ? queueVM.count - 1 + " more in the queue" : "The last one in the queue"
    }

    Item {
        width: parent.width
        height: 64
        // The first row of the queue. The player has nothing loaded after a restart.
        Repeater {
            model: queueVM.current
            Item {
                id: song
                required property string title
                required property string artist
                required property string coverHash
                width: words.x + words.width
                height: 64
                CoverArt {
                    width: 64; height: 64
                    hash: song.coverHash
                    placeholderText: song.title
                }
                Column {
                    id: words
                    x: 64 + theme.metrics.spacing
                    width: play.x - x - theme.metrics.spacing
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    C.Label { width: parent.width; text: song.title; elide: Text.ElideRight; textStyle: "bodyStrong" }
                    C.Label { width: parent.width; text: song.artist; elide: Text.ElideRight; textStyle: "caption" }
                    C.Label { width: parent.width; text: root.rest; elide: Text.ElideRight; textStyle: "meta" }
                }
            }
        }
        Column {
            visible: !root.queued
            anchors.verticalCenter: parent.verticalCenter
            width: shuffle.x - theme.metrics.spacing
            spacing: 2
            C.Label { width: parent.width; text: "Nothing in the queue"; elide: Text.ElideRight; textStyle: "bodyStrong" }
            C.Label { width: parent.width; text: root.rest; elide: Text.ElideRight; textStyle: "meta" }
        }
        C.Button {
            id: play
            objectName: "homeContinue"
            visible: root.queued
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 92       // for either word
            primary: !playerVM.is_playing
            iconName: playerVM.is_playing ? "pause" : "play"
            text: playerVM.is_playing ? "Pause" : "Play"
            onClicked: if (playerVM.is_playing) playerVM.pause(); else homeVM.continueListening()
        }
        C.Button {
            id: shuffle
            objectName: "homeShuffleAll"
            visible: !root.queued
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            iconName: "shuffle"
            text: "Shuffle all songs"
            onClicked: homeVM.shuffleAll()
        }
    }
}
