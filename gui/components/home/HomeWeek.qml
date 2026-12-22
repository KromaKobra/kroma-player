import QtQuick
import Quilt.Controls as C
import App
import "../charts"

// The last seven days, as long as each was listened to.
HomeContent {
    id: root
    readonly property var week: homeVM.week
    readonly property bool paused: !activityVM.enabled || activityVM.privateSession || !activityVM.available
    signal dayRequested(string day)         // or "" for Statistics as it is
    signal settingsRequested()

    actions: C.Button {
        objectName: "homeWeekStatistics"
        text: "Statistics"
        flat: true
        onClicked: root.dayRequested("")
    }

    Column {
        width: parent.width
        spacing: 2
        C.Label {
            width: parent.width
            text: Fmt.longDuration((root.week.ms ?? 0) / 1000)
            elide: Text.ElideRight
            textStyle: "heading"
        }
        // One line even with nothing to compare, so that nothing below it moves.
        C.Label {
            width: parent.width
            text: !root.week.compared ? " " : root.week.change === 0 ? "The same as the 7 days before"
                : Fmt.longDuration(Math.abs(root.week.change) / 1000) + (root.week.change > 0 ? " more" : " less") + " than the 7 days before"
            elide: Text.ElideRight
            textStyle: "caption"
        }
    }
    BarChart {
        objectName: "homeWeek"
        width: parent.width
        plotHeight: 112
        title: "Listening time, last 7 days"
        bars: root.week.days ?? []
        selected: 6
        onActivated: index => root.dayRequested(root.week.days[index].day)
    }
    Item {
        objectName: "homeHistoryOff"
        width: parent.width
        height: Math.max(said.implicitHeight, settings.height)
        visible: root.paused
        C.Label {
            id: said
            anchors.verticalCenter: parent.verticalCenter
            width: settings.x - theme.metrics.spacingSmall
            text: activityVM.status
            wrapMode: Text.WordWrap
            textStyle: "caption"
        }
        C.Button {
            id: settings
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: "Settings"
            Accessible.name: "Listening history settings"
            onClicked: root.settingsRequested()
        }
    }
}
