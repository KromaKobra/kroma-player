import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../controls"

/*
 * A plugin's terms, asked before it is turned on.
 *
 * Deliberately not a ConfirmDialog: this one is wider, scrolls, and renders the
 * plugin's own agreement text — handed over by `pluginsVM.consent_required`
 * and read from the plugin's `consent` file — rather than a string written
 * here. That is the point of it: what the user reads has to be the same text
 * the backend records them as having accepted, so there is exactly one copy of
 * it, and it ships with the plugin.
 *
 * Cancel closes and changes nothing. Only Agree emits, and the caller answers
 * that with `pluginsVM.acceptConsent(pluginId)`, which records the agreement
 * and turns the plugin on.
 */
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string pluginId: ""
    property string pluginName: ""
    property string agreementText: ""

    signal agreed(string pluginId)

    function openFor(id, name, text) {
        pluginId = id
        pluginName = name
        agreementText = text
        open()
    }

    modal: true
    dim: true
    padding: 0
    // No click-outside dismissal: this is a question, and a stray click on the
    // scrim should not count as either answer. Escape still cancels.
    closePolicy: Popup.CloseOnEscape

    anchors.centerIn: Overlay.overlay
    width: Math.min(540, (Overlay.overlay?.width ?? Infinity) - 32)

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
            text: "Before you turn on " + (root.pluginName || "this plugin")
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }

        // Capped rather than free-growing, so a longer revision of the terms
        // scrolls instead of pushing the buttons off the bottom of the screen.
        Item {
            width: parent.width - theme.metrics.spacingLarge * 2
            height: termsFlick.height

            Flickable {
                id: termsFlick
                maximumFlickVelocity: 6000
                flickDeceleration: 3000
                ScrollGesture { target: termsFlick }
                width: parent.width
                height: Math.min(terms.implicitHeight, 340)
                contentHeight: terms.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                ScrollBar.vertical: PaneScrollBar {}

                C.Label {
                    id: terms
                    width: parent.width - 10
                    text: root.agreementText
                    textFormat: Text.MarkdownText
                    textStyle: "secondary"
                    lineHeight: 1.35
                    wrapMode: Text.WordWrap
                }
            }
        }

        Item { width: 1; height: theme.metrics.spacingTiny }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: theme.metrics.spacingLarge
            spacing: theme.metrics.spacingSmall

            C.Button {
                text: "Cancel"
                flat: true
                onClicked: root.close()
            }

            C.Button {
                text: "Agree"
                primary: true
                onClicked: {
                    root.agreed(root.pluginId)
                    root.close()
                }
            }
        }
    }
}
