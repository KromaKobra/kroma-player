import QtQuick
import Quilt.Controls as C
import Quilt.Style as S
import App

/*
 * *Edit timings*: the timeline with its bar, or the page to tap along on while that runs.
 *
 * The draft is `lyricTimingVM`'s, which also knows what every change here does to it. While
 * lines still have no time there is nothing to draw on a timeline, so tapping comes first.
 */
FocusScope {
    id: root
    objectName: "lyricsTimingEditor"
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property real songLength: 0     // In seconds, or 0 if it is not known

    signal saveRequested()
    signal cancelRequested()

    readonly property bool tapping: lyricTimingVM.tapping || !lyricTimingVM.complete
    readonly property bool narrow: width < 300

    // For lyrics that were just opened.
    function open() {
        timeline.selected = -1
        timeline.follow = true
        forceActiveFocus()
    }

    // ---------------------------------------------------------------- the keys
    //
    // The window undoes the arrangement of its panels with Ctrl+Z too, and would get it
    // first if it were not claimed here.
    Keys.onShortcutOverride: event => {
        event.accepted = event.matches(StandardKey.Undo) || event.matches(StandardKey.Redo)
    }
    Keys.onPressed: event => {
        event.accepted = true
        if (event.matches(StandardKey.Undo)) step(false)
        else if (event.matches(StandardKey.Redo)) step(true)
        else if (event.matches(StandardKey.Save)) {
            _refused = false
            timeline.finishTyping()
            if (!_refused) saveRequested()
        } else if (event.key === Qt.Key_Escape && timeline.dragging) timeline.letGo()
        else if (event.key === Qt.Key_Escape && !lyricTimingVM.tapping) cancelRequested()
        else event.accepted = false
    }
    property bool _refused: false       // whether the last time that was typed is none
    function step(forward) {
        const before = lyricTimingVM.lines.join("\n")
        if (forward) lyricTimingVM.redo()
        else lyricTimingVM.undo()
        // Its line went somewhere else.
        if (lyricTimingVM.lines.join("\n") !== before) timeline.selected = -1
    }

    // -------------------------------------------------------------- tapping along

    Loader {
        anchors.fill: parent
        active: lyricTimingVM.is_open && root.tapping
        sourceComponent: Component { LyricsTapAlong {} }
    }

    // --------------------------------------------------------------- the timeline

    LyricsTimeline {
        id: timeline
        objectName: "lyricsTimeline"
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: bar.top }
        visible: !root.tapping

        times: lyricTimingVM.times
        lines: lyricTimingVM.lines
        estimated: lyricTimingVM.estimated
        live: lyricTimingVM.playing
        position: playerVM.position
        // Until the song ends, and with room for the last line in one that has no length.
        extent: Math.max(root.songLength, times.reduce((last, time) => Math.max(last, time), 0) + 5)
        later: moveLater.checked

        onSeekRequested: seconds => {
            root.forceActiveFocus()
            if (live) playerVM.seek(seconds)
        }
        onDragBegan: {
            root.forceActiveFocus()
            lyricTimingVM.beginDrag()
        }
        onDragged: (index, seconds, later) => {
            if (later) lyricTimingVM.shift(index, seconds)
            else lyricTimingVM.move(index, seconds)
        }
        onDragEnded: keep => lyricTimingVM.endDrag(keep)
        onTyped: (index, text) => {
            const to = lyricTimingVM.retype(index, text)
            root._refused = to < 0
            if (to < 0) return
            selected = to
            reveal(to)
        }
    }
    Connections {
        target: playerVM
        function onSeeked() { timeline.snap() }
    }

    component Tool: C.IconButton {
        implicitWidth: 28
        implicitHeight: 28
        focusPolicy: Qt.TabFocus            // A click leaves the space bar to the player
        styleName: "transportButton"        // Its ink reads on the page in both modes
    }
    // Words when there is room for them.
    component Wordy: C.Button {
        property string says
        property string sign
        property string tip: says
        text: root.narrow ? "" : says
        iconName: root.narrow ? sign : ""
        implicitHeight: 28
        horizontalPadding: root.narrow ? 7 : 12
        focusPolicy: Qt.TabFocus
        Accessible.name: says
        S.ToolTip { text: parent.tip; visible: parent.hovered && (root.narrow || parent.tip !== parent.says) }
    }

    Item {
        id: bar
        objectName: "lyricsTimingBar"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        visible: !root.tapping

        readonly property real edge: root.narrow ? 6 : 12
        readonly property bool oneRow: doing.width + looking.width + 3 * edge <= width
        height: visible ? (oneRow ? 28 : 60) + 14 : 0

        Rectangle {
            width: parent.width
            height: 1
            color: root.theme.palette.border
        }

        Row {
            id: doing
            x: bar.edge
            y: 7
            spacing: 6

            Tool {
                objectName: "lyricsPlay"
                iconName: playerVM.is_playing && lyricTimingVM.playing ? "pause" : "play"
                tip: playerVM.is_playing && lyricTimingVM.playing ? "Pause" : "Play"
                enabled: lyricTimingVM.playing
                onClicked: playerVM.toggle_playback()
            }
            Wordy {
                objectName: "lyricsTapAlong"
                says: "Tap along"
                sign: "clock"
                tip: timeline.selected >= 0 ? "Play from the selected line, and press Space as each line starts"
                                            : "Play the song, and press Space as each line starts"
                enabled: lyricTimingVM.playing
                onClicked: {
                    root.forceActiveFocus()
                    lyricTimingVM.beginTap(Math.max(0, timeline.selected))
                }
            }
            Wordy {
                id: moveLater
                objectName: "lyricsMoveLater"
                says: "Move later lines too"
                sign: "later"
                tip: "Dragging a line also moves every line after it"
                checkable: true
            }
        }
        Row {
            id: looking
            x: bar.oneRow ? bar.width - width - bar.edge : bar.edge
            y: bar.oneRow ? 7 : 39

            Tool { objectName: "lyricsUndo"; iconName: "undo"; tip: "Undo"; enabled: lyricTimingVM.can_undo; onClicked: root.step(false) }
            Tool { objectName: "lyricsRedo"; iconName: "redo"; tip: "Redo"; enabled: lyricTimingVM.can_redo; onClicked: root.step(true) }
            Tool {
                objectName: "lyricsFollow"
                iconName: "target"
                tip: timeline.follow ? "Following the song" : "Follow the song"
                checked: timeline.follow
                enabled: timeline.live
                onClicked: timeline.follow = true
            }
            Tool { objectName: "lyricsZoomOut"; iconName: "minus"; tip: "Zoom out"; enabled: timeline.pxPerSec > timeline.minPxPerSec; onClicked: timeline.zoomOut() }
            Tool { objectName: "lyricsZoomIn"; iconName: "plus"; tip: "Zoom in"; enabled: timeline.pxPerSec < timeline.maxPxPerSec; onClicked: timeline.zoomIn() }
        }
    }
}
