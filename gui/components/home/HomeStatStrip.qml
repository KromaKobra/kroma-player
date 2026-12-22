import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

Rectangle {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property var stats: ({})
    property string trackingSince: ""
    function duration(ms) {
        var minutes = Math.floor((ms || 0) / 60000)
        return minutes >= 60 ? Math.floor(minutes / 60) + "h " + minutes % 60 + "m" : minutes + "m"
    }
    implicitHeight: content.implicitHeight + 32
    color: theme.palette.well
    radius: theme.metrics.radius
    Column {
        id: content
        anchors.left: parent.left; anchors.right: parent.right
        anchors.margins: 16
        y: 16
        spacing: 8
        C.Label {
            text: "This week"
            color: theme.palette.text; textStyle: "subheading"
        }
        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            text: root.duration(root.stats.today_ms) + " today  ·  " + root.duration(root.stats.week_ms)
                  + " this week  ·  " + (root.stats.plays || 0) + " plays  ·  "
                  + (root.stats.distinct_tracks || 0) + " distinct tracks"
            color: theme.palette.textSecondary; textStyle: "body"
        }
        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            text: root.duration(root.stats.open_ms) + " with Kroma open  ·  "
                  + root.duration(root.stats.foreground_ms) + " in focus this week"
            color: theme.palette.textSecondary; textStyle: "small"
        }
        C.Label {
            width: parent.width; wrapMode: Text.WordWrap
            text: (root.stats.top_artist ? "Most heard artist: " + root.stats.top_artist + "  ·  " : "")
                  + (root.trackingSince ? "History since " + root.trackingSince : "No listening history yet")
            color: theme.palette.textTertiary; textStyle: "small"
        }
    }
}
