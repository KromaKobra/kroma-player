import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Mute toggle plus a slider. Clicking the icon mutes and remembers the previous
// level so unmuting restores it.
Row {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property real volume: 0.5
    property int sliderWidth: 84    // 0 for the button alone
    property int buttonSize: 30
    property real _restore: 0.5

    signal volumeRequested(real value)

    spacing: 2
    height: Math.max(32, buttonSize)

    readonly property string glyph: volume <= 0.001 ? "volume-mute"
                                  : (volume < 0.5 ? "volume-low" : "volume-high")

    C.IconButton {
        objectName: "muteButton"
        anchors.verticalCenter: parent.verticalCenter
        iconName: root.glyph
        implicitWidth: root.buttonSize
        implicitHeight: implicitWidth
        focusPolicy: Qt.TabFocus    // As in PlayerBar: a click leaves the keyboard alone
        tip: root.volume <= 0.001 ? "Unmute" : "Mute"
        onClicked: {
            if (root.volume > 0.001) {
                root._restore = root.volume
                root.volumeRequested(0)
            } else {
                root.volumeRequested(root._restore > 0.02 ? root._restore : 0.4)
            }
        }
    }

    Item {
        objectName: "volumeSlider"
        visible: width > 0
        width: root.sliderWidth
        height: root.height
        anchors.verticalCenter: parent.verticalCenter

        S.Part {
            name: "seekTrack"
            kind: S.Part.SliderTrack
            theme: S.ThemeScope.instance
            id: groove
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: slideMouse.containsMouse || slideMouse.pressed ? 5 : 3

            Behavior on height { NumberAnimation { duration: theme.motion.durationFast } }

            S.Part {
                name: "seekFill"
                kind: S.Part.SliderFill
                theme: S.ThemeScope.instance
                flat: true
                hovered: slideMouse.containsMouse || slideMouse.pressed
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: parent.width * Math.min(1, Math.max(0, root.volume))
            }
        }

        S.Part {
            name: "seekThumb"
            kind: S.Part.SliderThumb
            theme: S.ThemeScope.instance
            width: 11
            height: 11

            anchors.verticalCenter: groove.verticalCenter
            x: groove.width * Math.min(1, Math.max(0, root.volume)) - width / 2
            scale: slideMouse.containsMouse || slideMouse.pressed ? 1.2 : 1
            Behavior on scale { NumberAnimation { duration: theme.motion.durationFast } }
        }

        MouseArea {
            id: slideMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            preventStealing: true

            function apply(x) {
                root.volumeRequested(Math.min(1, Math.max(0, x / Math.max(1, groove.width))))
            }
            onPressed: function (e) { apply(e.x) }
            onPositionChanged: function (e) { if (pressed) apply(e.x) }
            onWheel: function (e) {
                var step = e.angleDelta.y > 0 ? 0.05 : -0.05
                root.volumeRequested(Math.min(1, Math.max(0, root.volume + step)))
            }
        }
    }
}
