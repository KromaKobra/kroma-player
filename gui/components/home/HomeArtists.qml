import QtQuick
import App
import "../charts"

// Who was listened to most over the last 4 weeks.
HomeContent {
    RankedBars {
        width: parent.width
        rowName: "homeArtist_"
        covers: true
        rows: homeVM.artists.map(artist => Object.assign({ value: Fmt.longDuration(artist.listenedMs / 1000) }, artist))
        onActivated: index => homeVM.openArtist(index)
    }
}
