import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls

import App
// One tab of the Settings page: the scroll surface its controls sit on, and the
// glide that carries it on and off screen.
//
// Every tab is the same shape — a column of sections capped at a readable
// width — so the shape is written once here and each tab file declares only
// what is in it. Anything declared inside a SettingsPane lands in that column,
// visual or not, which is what lets a tab keep its own menus and dialogs beside
// the controls that open them.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Which tab this is, and which one is up. `index < currentIndex` is the
    // whole of the direction logic: a tab to the left of the current one waits
    // off the left edge and one to the right waits off the right, so moving to
    // a higher index brings the new page in from the right and takes the old
    // one out to the left without anything having to remember which way the
    // last move went. It is still right when the tab was restored from
    // preferences rather than clicked.
    property int index: 0
    property int currentIndex: 0
    readonly property bool current: index === currentIndex

    // True while the Settings page itself is up. Combined with `current` below
    // so each tab can hang its own backend refresh off being looked at —
    // opening Settings no longer probes audio devices nobody asked about.
    property bool viewActive: false
    readonly property bool active: viewActive && current

    // The parent owns the Toast, for the reason ExportDialog gives: a page that
    // slides off screen has nowhere sensible to put one, and a message raised
    // on the tab you just left should not leave with it.
    signal notify(string message, bool isError)

    default property alias content: column.data

    // Short, not a screen's width. A full-width slide at theme.motion.duration across a
    // thousand-pixel page is around five thousand pixels a second, which reads
    // as a flinch rather than a movement — and the direction, which is the only
    // thing the gesture has to say, is lost in the blur. A hint of offset under
    // a cross-fade is what the eye actually reads it from. One page margin.
    property real slide: S.Theme.reduceMotion ? 0 : 12
    property string title: ""
    property string description: ""

    function searchEntries() {
        var entries = []
        function walk(item, trail) {
            if (item.searchAvailable === false) return
            if (item.settingsSearchText !== undefined && item.label) {
                var key = trail.concat([item.label]).join(" › ")
                entries.push({ label: item.label, description: item.description || "",
                               key: key, context: trail.join(" › "),
                               search: key + " " + item.settingsSearchText,
                               target: item, pane: root, tab: root.index })
                trail = trail.concat([item.label])
            }
            var children = item.children || []
            for (var i = 0; i < children.length; ++i) walk(children[i], trail)
        }
        walk(column, [])
        return entries
    }

    property var highlightedItem: null
    function reveal(item) {
        if (highlightedItem) highlightedItem.highlighted = false
        highlightedItem = item
        item.highlighted = true
        flick.contentY = Math.max(0, Math.min(item.mapToItem(column, 0, 0).y - 16,
                                             flick.contentHeight - flick.height))
        if (item.focusEditor) item.focusEditor()
        highlightTimer.restart()
    }
    Timer {
        id: highlightTimer
        interval: 2400
        onTriggered: {
            if (root.highlightedItem) root.highlightedItem.highlighted = false
            root.highlightedItem = null
        }
    }

    x: current ? 0 : (index < currentIndex ? -slide : slide)
    opacity: current ? 1 : 0
    visible: opacity > 0

    // `current` has already flipped by the time a Behavior it triggered runs,
    // so the travel knows which half of the move it is: arriving decelerates,
    // leaving accelerates, the rule the rest of the package follows.
    Behavior on x {
        NumberAnimation {
            duration: theme.motion.duration
            easing.type: root.current ? theme.motion.easing : Easing.InCubic
        }
    }

    // The fade, by contrast, is symmetric and unshaped — the same bare
    // `duration` main.qml uses to cross-fade the views. It has to be: two pages
    // whose opacities do not sum to one are both half-there at once, and the
    // overlap reads as a smear rather than as one page replacing another. Eased
    // or given different durations per direction, that is exactly what happens.
    // Quicker than the travel, so the arriving page is solid well before it
    // finishes moving.
    Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }

    Flickable {
        id: flick
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: flick }
        anchors.fill: parent
        contentHeight: column.implicitHeight + theme.metrics.spacingHuge
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        ScrollBar.vertical: PaneScrollBar {}

        Column {
            id: column
            x: 24
            width: Math.min(flick.width - 48, 860)
            spacing: 26

            Column {
                width: parent.width
                spacing: 6
                C.Label {
                    text: root.title
                    color: theme.palette.text
                    textStyle: "pageTitle"
                    font.weight: Font.Bold
                    font.letterSpacing: -0.6
                }
                C.Label {
                    width: parent.width
                    text: root.description
                    wrapMode: Text.WordWrap
                    textStyle: "caption"
                }
            }
        }
    }

    // Keep input on the current tab throughout the cross-fade.
    enabled: current
}
