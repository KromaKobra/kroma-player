import QtQuick
import Nocturne

Rectangle {
    id: root
    property var stats: ({})
    property string trackingSince: ""
    function duration(ms) {
        var minutes = Math.floor((ms || 0) / 60000)
        return minutes >= 60 ? Math.floor(minutes / 60) + "h " + minutes % 60 + "m" : minutes + "m"
    }
    implicitHeight: content.implicitHeight + 32
    color: Theme.sunken
    radius: Theme.radius
    Column {
        id: content
        anchors.left: parent.left; anchors.right: parent.right
        anchors.margins: 16
        y: 16
        spacing: 8
        Text {
            text: "This week"
            color: Theme.text; font.family: Theme.displayFamily; font.pixelSize: Theme.fzMed
        }
        Text {
            width: parent.width
            wrapMode: Text.WordWrap
            text: root.duration(root.stats.today_ms) + " today  ·  " + root.duration(root.stats.week_ms)
                  + " this week  ·  " + (root.stats.plays || 0) + " plays  ·  "
                  + (root.stats.distinct_tracks || 0) + " distinct tracks"
            color: Theme.dim; font.family: Theme.fontFamily; font.pixelSize: Theme.fzBody
        }
        Text {
            width: parent.width
            wrapMode: Text.WordWrap
            text: root.duration(root.stats.open_ms) + " with Kroma open  ·  "
                  + root.duration(root.stats.foreground_ms) + " in focus this week"
            color: Theme.dim; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall
        }
        Text {
            width: parent.width; wrapMode: Text.WordWrap
            text: (root.stats.top_artist ? "Most heard artist: " + root.stats.top_artist + "  ·  " : "")
                  + (root.trackingSince ? "History since " + root.trackingSince : "No listening history yet")
            color: Theme.faint; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall
        }
    }
}
