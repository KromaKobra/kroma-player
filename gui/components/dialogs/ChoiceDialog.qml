import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import "../controls"

// Two-way choice. Used by the import flow, which asks a couple of questions
// before it starts matching files.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string heading: ""
    property string body: ""
    property string primaryText: "Continue"
    property string secondaryText: "Alternative"

    signal primary()
    signal secondary()

    modal: true
    dim: true
    padding: 0
    closePolicy: Popup.CloseOnEscape

    anchors.centerIn: Overlay.overlay
    width: Math.min(460, (Overlay.overlay?.width ?? Infinity) - 32)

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
            width: root.width - theme.metrics.spacingLarge * 2
            text: root.heading
            wrapMode: Text.WordWrap
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
        }

        C.Label {
            width: root.width - theme.metrics.spacingLarge * 2
            text: root.body
            visible: text !== ""
            wrapMode: Text.WordWrap
            lineHeight: 1.4
            textStyle: "secondary"
        }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: theme.metrics.spacingLarge
            spacing: theme.metrics.spacingSmall

            C.Button {
                text: root.secondaryText
                flat: true
                onClicked: {
                    root.secondary()
                    root.close()
                }
            }
            C.Button {
                text: root.primaryText
                primary: true
                onClicked: {
                    root.primary()
                    root.close()
                }
            }
        }
    }
}
