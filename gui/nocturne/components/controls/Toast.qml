import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Transient status message. Slides up from the bottom of its parent and
// dismisses itself; clicking closes it early.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property int duration: 3600
    property string message: ""
    property bool isError: false
    property bool shown: false

    function show(text, error) {
        message = text
        isError = error === true
        shown = true
        timer.restart()
    }

    function dismiss() {
        shown = false
        timer.stop()
    }

    anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
    anchors.bottom: parent ? parent.bottom : undefined
    anchors.bottomMargin: shown ? theme.metrics.spacingHuge : -60
    width: card.width
    height: card.height
    opacity: shown ? 1 : 0
    visible: opacity > 0
    z: 100

    Behavior on anchors.bottomMargin {
        NumberAnimation { duration: theme.motion.duration; easing.type: theme.motion.easing }
    }
    Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

    Timer {
        id: timer
        interval: root.duration
        onTriggered: root.shown = false
    }

    S.Part {
        name: "toast"
        kind: S.Part.Popup
        theme: root.theme
        invalid: root.isError
        id: card
        width: label.implicitWidth + glyph.width + 42
        height: 44
        S.Icon {
            theme: S.ThemeScope.instance
            id: glyph
            anchors.left: parent.left
            anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            name: root.isError ? "info" : "check"
            size: 17
            color: root.isError ? theme.palette.error : theme.palette.success
        }

        C.Label {
            id: label
            anchors.left: glyph.right
            anchors.leftMargin: 11
            anchors.verticalCenter: parent.verticalCenter
            text: root.message
            textStyle: "body"
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.dismiss()
        }
    }
}
