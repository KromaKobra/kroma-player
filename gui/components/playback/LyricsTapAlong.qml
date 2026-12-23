import QtQuick
import Quilt.Controls as C
import Quilt.Style as S

/*
 * *Tap along*: the lyrics as they will be, with the line lit that was tapped last and the
 * one pointed out that the next tap starts.
 *
 * The large button does what Space does. The keys are in RouteScope, which has them for
 * the player the rest of the time.
 */
Item {
    id: root
    objectName: "lyricsTapScreen"
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    readonly property bool running: lyricTimingVM.tapping
    readonly property bool narrow: width < 340
    readonly property real _side: narrow ? 34 : 72

    // The lines there are to tap. They stay the same during a pass, and are only handed on
    // when they do not, because the reader makes every one of them again then.
    readonly property var _shown: lyricTimingVM.shown
    property list<string> _words
    function _read() {
        const lines = lyricTimingVM.lines
        const now = _shown.map(line => lines[line].trim() || "♪")
        if (now.length !== _words.length || now.some((words, index) => words !== _words[index])) _words = now
    }
    on_ShownChanged: _read()
    Component.onCompleted: _read()

    // Where a pass goes on from, before it is started again.
    readonly property int _next: running ? _shown.indexOf(lyricTimingVM.tap_next)
                                         : _shown.findIndex(line => lyricTimingVM.times[line] < 0)

    LyricsReader {
        objectName: "lyricsTapLines"
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: controls.top }
        synced: true
        seekable: false
        lines: root._words
        current: root.running ? root._shown.indexOf(lyricTimingVM.tap_index) : root._next - 1
        next: root._next
        song: lyricTimingVM.track_id
    }

    Column {
        id: controls
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        topPadding: root.theme.metrics.spacingSmall
        bottomPadding: root.theme.metrics.spacing
        spacing: root.theme.metrics.spacingSmall

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: root.theme.metrics.spacingSmall

            component Side: C.Button {
                property string says
                property string sign
                anchors.verticalCenter: parent.verticalCenter
                visible: root.running
                text: root.narrow ? "" : says
                iconName: root.narrow ? sign : ""
                width: root._side
                height: 34
                focusPolicy: Qt.NoFocus
                Accessible.name: says
            }
            Side {
                objectName: "lyricsUntap"
                says: "Back"
                sign: "undo"
                onClicked: lyricTimingVM.untap()
                S.ToolTip { text: "Take the last one back, and hear that line again"; visible: parent.hovered }
            }
            // As it is pressed, because a line starts then and not when a finger lets go.
            C.Button {
                objectName: "lyricsTap"
                width: Math.min(220, root.width - 2 * (root._side + root.theme.metrics.spacingSmall) - 24)
                height: 48
                primary: true
                focusPolicy: Qt.NoFocus
                font.pixelSize: root.theme.type.fontSize + 2
                font.weight: Font.DemiBold
                enabled: lyricTimingVM.playing
                text: !root.running ? "Tap along" : playerVM.is_playing ? "Tap" : "Play"
                onPressed: {
                    if (root.running) lyricTimingVM.tap()
                    else lyricTimingVM.beginTap(-1)
                }
            }
            Side {
                objectName: "lyricsEndTap"
                says: "Done"
                sign: "check"
                onClicked: lyricTimingVM.endTap()
                S.ToolTip { text: "Stop here and keep what was tapped"; visible: parent.hovered }
            }
        }
        C.Label {
            x: 12
            width: parent.width - 24
            visible: root.height >= 380
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textStyle: "fine"
            text: !lyricTimingVM.playing ? "Play this song to tap along with it."
                : !root.running ? "Play the song, and press Space as each line starts."
                : "Space plays, then starts the next line. Backspace goes back, Enter stops, Esc stops and keeps nothing."
        }
    }
}
