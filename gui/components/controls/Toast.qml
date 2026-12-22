import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Transient status message. Slides up from the bottom of its parent and
// dismisses itself; clicking closes it early. It can offer to do one thing, such as
// taking back what it tells of, and then stays for longer.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property int duration: 3600
    property string message: ""
    property bool isError: false
    property bool shown: false

    property string action: ""
    property var _run: null

    function show(text, error, offer, run) {
        message = text
        isError = error === true
        action = offer ?? ""
        _run = run ?? null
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
        interval: root.action !== "" ? 2 * root.duration : root.duration
        onTriggered: root.shown = false
    }

    S.Part {
        name: "toast"
        kind: S.Part.Popup
        theme: root.theme
        invalid: root.isError
        id: card
        width: label.width + glyph.width + 42 + (offer.visible ? offer.width : 0)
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
            width: Math.min(implicitWidth, (root.parent?.width ?? Infinity) - glyph.width - 66 - (offer.visible ? offer.width : 0))
            elide: Text.ElideRight
            text: root.message
            textStyle: "body"
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.dismiss()
        }
        C.Button {
            id: offer
            objectName: "toastAction"
            anchors.right: parent.right
            anchors.rightMargin: 6
            anchors.verticalCenter: parent.verticalCenter
            visible: root.action !== ""
            flat: true
            text: root.action
            onClicked: {
                const run = root._run
                root.dismiss()
                if (run) run()
            }
        }
    }
}
