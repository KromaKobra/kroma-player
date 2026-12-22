import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App

// A week of hours: a row for each day, a square for each hour, and more colour
// where there was more listening.
//
// `values` is 168 numbers of milliseconds, from midnight on Monday.
ChartMarks {
    id: root
    property var values: []
    property var dayNames: []       // from Monday
    property var hourNames: []      // from midnight
    readonly property real most: values.reduce((most, ms) => Math.max(most, ms), 0)

    readonly property real gutter: 32
    readonly property real cell: Math.max(0, (width - gutter) / 24)
    readonly property real rowHeight: Math.max(14, Math.min(24, cell))
    readonly property int steps: 5

    count: values.length
    columns: 24
    ring: theme.palette.text        // the usual colour is that of a full square
    implicitHeight: 7 * rowHeight + 22 + 24

    // None at all, or one of five steps.
    function stepOf(ms) { return ms > 0 && most > 0 ? Math.max(1, Math.ceil(ms / most * steps)) : 0 }
    function colorOf(step) {
        return step > 0 ? theme.alpha(theme.palette.accent, [0.22, 0.4, 0.6, 0.8, 1][step - 1])
            : theme.alpha(theme.palette.text, 0.06)
    }
    function markAt(x, y) {
        const column = Math.floor((x - gutter) / cell), row = Math.floor(y / rowHeight)
        return column >= 0 && column < 24 && row >= 0 && row < 7 ? row * 24 + column : -1
    }
    function boxOf(index) {
        return Qt.rect(gutter + index % 24 * cell, Math.floor(index / 24) * rowHeight, cell, rowHeight)
    }
    function canActivate(index) { return values[index] > 0 }
    function startAt() { return Math.max(0, values.indexOf(most)) }
    function readingOf(index) {
        const hour = index % 24
        return dayNames[Math.floor(index / 24)] + ", " + hourNames[hour] + " to " + hourNames[(hour + 1) % 24] + ": "
            + (values[index] > 0 ? Fmt.longDuration(values[index] / 1000) : "nothing played")
    }

    Repeater {
        model: 7
        C.Label {
            required property int index
            y: index * root.rowHeight + (root.rowHeight - height) / 2
            text: (root.dayNames[index] ?? "").slice(0, 3)
            textStyle: "micro"
        }
    }
    Repeater {
        model: root.count
        Rectangle {
            required property int index
            x: root.gutter + index % 24 * root.cell + 1
            y: Math.floor(index / 24) * root.rowHeight + 1
            width: Math.max(1, root.cell - 2)
            height: root.rowHeight - 2
            radius: 2
            color: root.colorOf(root.stepOf(root.values[index] ?? 0))
        }
    }
    // Under the hour each begins.
    Repeater {
        model: root.cell >= 20 ? [0, 3, 6, 9, 12, 15, 18, 21] : [0, 6, 12, 18]
        C.Label {
            required property int modelData
            x: root.gutter + modelData * root.cell + 1
            y: 7 * root.rowHeight + 4
            text: root.hourNames[modelData] ?? ""
            textStyle: "micro"
        }
    }
    Row {
        anchors.right: parent.right
        y: 7 * root.rowHeight + 28
        spacing: 3
        C.Label { text: "Less"; textStyle: "micro"; anchors.verticalCenter: parent.verticalCenter; rightPadding: 3 }
        Repeater {
            model: root.steps + 1
            Rectangle {
                required property int index
                anchors.verticalCenter: parent?.verticalCenter
                width: 10; height: 10; radius: 2
                color: root.colorOf(index)
            }
        }
        C.Label { text: "More"; textStyle: "micro"; anchors.verticalCenter: parent.verticalCenter; leftPadding: 3 }
    }
}
