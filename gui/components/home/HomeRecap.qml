import QtQuick
import Quilt.Controls as C
import App
import "../charts"

// The last whole week in numbers. It stays the same until the next one is over.
HomeContent {
    id: root
    readonly property var recap: homeVM.recap
    readonly property var tracks: (recap.tracks ?? []).slice(0, 3)
    signal weekRequested()

    actions: C.Button {
        objectName: "weeklyRecapButton"
        text: "See the week"
        flat: true
        onClicked: root.weekRequested()
    }

    Column {
        width: parent.width
        spacing: 2
        C.Label {
            width: parent.width
            text: Fmt.longDuration((root.recap.ms ?? 0) / 1000)
            elide: Text.ElideRight
            textStyle: "heading"
        }
        C.Label {
            width: parent.width
            text: [root.recap.range, Fmt.count(root.recap.plays ?? 0, "play"),
                   root.recap.firstPlays > 0 ? Fmt.count(root.recap.firstPlays, "first play") : ""].filter(part => part).join("  ·  ")
            elide: Text.ElideRight
            textStyle: "caption"
        }
    }
    RankedBars {
        width: parent.width
        rowName: "homeRecapTrack_"
        rows: root.tracks.map(track => ({ title: track.title, value: Fmt.count(track.plays, "play"),
            share: track.plays / root.tracks[0].plays, available: track.available }))
        onActivated: index => homeVM.playRecapTrack(index)
    }
    C.Label {
        width: parent.width
        text: [root.recap.artist ? "Top artist: " + root.recap.artist : "", root.recap.busiest ? "Busiest day: " + root.recap.busiest : "",
               root.recap.openMs > 0 ? "Kroma open for " + Fmt.longDuration(root.recap.openMs / 1000) + ", in focus for "
                   + Fmt.longDuration(root.recap.focusMs / 1000) : ""].filter(part => part).join(". ") + "."
        wrapMode: Text.WordWrap
        textStyle: "meta"
    }
}
