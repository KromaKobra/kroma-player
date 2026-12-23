import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import "../controls"

// Modal confirmation card. Used before anything destructive.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string title: ""
    property string body: ""
    property string confirmText: "Confirm"
    property string cancelText: "Cancel"
    property bool danger: false
    property bool confirmable: true
    // A second thing to do instead, between the two.
    property string otherText: ""
    // Opens with the keyboard on its answer, so that Enter gives it. On Cancel if that
    // is grayed out, and never on what was pressed last.
    property bool takesKeys: false
    onAboutToShow: if (takesKeys) (confirmable ? confirm : cancel).focus = true

    signal confirmed()
    signal other()

    modal: true
    focus: takesKeys
    dim: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    anchors.centerIn: Overlay.overlay
    width: Math.min(420, (Overlay.overlay?.width ?? Infinity) - 32)

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: theme.motion.duration }
            NumberAnimation { property: "scale"; from: 0.94; to: 1
                              duration: theme.motion.duration; easing.type: theme.motion.easing }
        }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: theme.motion.durationFast }
    }

    background: S.Part { name: "dialog"; kind: S.Part.Popup; theme: S.ThemeScope.instance }

    contentItem: Column {
        spacing: theme.metrics.spacing
        topPadding: theme.metrics.spacingLarge
        bottomPadding: theme.metrics.spacingLarge
        leftPadding: theme.metrics.spacingLarge
        rightPadding: theme.metrics.spacingLarge

        C.Label {
            width: parent.width - theme.metrics.spacingLarge * 2
            text: root.title
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }

        C.Label {
            width: parent.width - theme.metrics.spacingLarge * 2
            text: root.body
            visible: text !== ""
            textStyle: "secondary"
            lineHeight: 1.35
            wrapMode: Text.WordWrap
        }

        Item { width: 1; height: theme.metrics.spacingTiny }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: theme.metrics.spacingLarge
            spacing: theme.metrics.spacingSmall

            C.Button {
                id: cancel
                text: root.cancelText
                flat: true
                onClicked: root.close()
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
            }

            C.Button {
                text: root.otherText
                visible: text !== ""
                flat: true
                onClicked: {
                    root.other()
                    root.close()
                }
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
            }

            C.Button {
                id: confirm
                text: root.confirmText
                primary: true
                styleName: root.danger ? "dangerButton" : ""
                enabled: root.confirmable
                onClicked: {
                    root.confirmed()
                    root.close()
                }
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
            }
        }
    }
}
