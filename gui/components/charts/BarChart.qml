import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App

// Listening time side by side, as thin bars standing on one line.
//
// `bars` is a list of { label, name, ms, state }. The label goes under the bar,
// where there is room for it, and the name is what the bar is called when it is
// read out. A state of "before" or "future" is a time with nothing to show: before
// there was any history, and still to come.
ChartMarks {
    id: root
    property var bars: []
    property int selected: -1       // drawn as the only one that counts, if there is one
    property real plotHeight: 132

    readonly property real slot: count > 0 ? width / count : 0
    readonly property real thickness: Math.max(1, Math.min(24, slot - Math.max(2, slot * 0.3)))
    readonly property real most: bars.reduce((most, bar) => Math.max(most, bar.ms), 0)
    readonly property int tallest: bars.findIndex(bar => bar.ms === most)
    // Every label, or every so many of them. The first and the last are moved in to
    // stay inside the chart, so they come closer to the next one than the others do.
    // A year among months is one that stays.
    readonly property real labelWidth: bars.reduce((most, bar) => Math.max(most, small.advanceWidth(bar.label)), 0)
    readonly property int every: {
        const needed = slot > 0 ? Math.ceil((labelWidth + 8 + Math.max(0, labelWidth - slot) / 2) / slot) : 1
        return [1, 2, 3, 5, 7, 10, 14, 21, 31].find(step => step >= needed) ?? needed
    }
    readonly property int anchor: Math.max(0, bars.findIndex(bar => /^\d{4}$/.test(bar.label))) % every
    // What each bar comes to is written over it if there is room over all of them,
    // and over the tallest one if not.
    readonly property bool roomy: slot >= 52

    count: bars.length
    implicitHeight: 20 + plotHeight + 22

    function heightOf(ms) { return ms > 0 && most > 0 ? Math.max(3, ms / most * plotHeight) : 0 }
    function markAt(x, y) { return slot > 0 && x >= 0 && x < width ? Math.min(count - 1, Math.floor(x / slot)) : -1 }
    function boxOf(index) { return Qt.rect(index * slot, 0, slot, 20 + plotHeight) }
    function canActivate(index) { return bars[index].ms > 0 }
    function startAt() {
        if (selected >= 0) return selected
        for (let index = count - 1; index > 0; --index) if (bars[index].ms > 0) return index
        return 0
    }
    function readingOf(index) {
        const bar = bars[index]
        return bar.name + ": " + (bar.ms > 0 ? Fmt.longDuration(bar.ms / 1000)
            : bar.state === "future" ? "still to come" : bar.state === "before" ? "before there was any history" : "nothing played")
    }

    FontMetrics { id: small; font: sample.font }
    C.Label { id: sample; visible: false; textStyle: "micro" }

    Repeater {
        model: root.count
        Item {
            id: bar
            required property int index
            readonly property var one: root.bars[index] ?? { label: "", ms: 0, state: "" }
            x: index * root.slot
            width: root.slot
            height: root.height

            Rectangle {
                id: fill
                anchors.horizontalCenter: parent.horizontalCenter
                y: 20 + root.plotHeight - height
                width: root.thickness
                height: root.heightOf(bar.one.ms)
                topLeftRadius: Math.min(4, width / 2)
                topRightRadius: topLeftRadius
                color: root.selected < 0 || root.selected === bar.index ? theme.palette.accent
                    : theme.alpha(theme.palette.accent, 0.35)
            }
            C.Label {
                visible: bar.one.ms > 0 && (root.roomy || root.tallest === bar.index)
                // Over the middle of its bar, but not past either end of the chart.
                x: Math.max(-bar.x, Math.min(root.width - bar.x - width, (bar.width - width) / 2))
                y: fill.y - height - 3
                text: Fmt.briefDuration(bar.one.ms / 1000)
                color: theme.palette.textSecondary
                textStyle: "micro"
            }
            C.Label {
                visible: bar.index % root.every === root.anchor
                x: Math.max(-bar.x, Math.min(root.width - bar.x - width, (bar.width - width) / 2))
                y: 20 + root.plotHeight + 6
                text: bar.one.label
                color: bar.index === root.selected ? theme.palette.text : theme.palette.textTertiary
                opacity: bar.one.state ? 0.55 : 1
                textStyle: "micro"
            }
        }
    }
    Rectangle {
        y: 20 + root.plotHeight
        width: parent.width; height: 1
        color: theme.palette.border
    }
}
