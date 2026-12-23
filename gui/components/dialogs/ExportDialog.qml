import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import QtQuick.Dialogs
import App
import "../controls"

// Copying a collection's audio out to a folder the user owns. Format,
// destination, progress and cancel all in one card, because the whole
// interaction is short enough that sending it through a wizard would be worse
// than the task.
//
// Two ways in, because there are two kinds of subject. A playlist is exported by
// id, so the backend reads its running order itself and the copy stays correct
// even if the list is edited between opening this card and pressing Export. An
// album has no such slot, so it hands over the ids it has — and its name, which
// is what the folder is called either way.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Still `playlistName` after the album learned to export: it is what the
    // card says out loud ("Export “X”", "Files go into a “X” folder"), and both
    // sentences are true of whatever is being copied. Renaming it would touch
    // five bindings to say the same thing.
    property string playlistName: ""
    property int trackCount: 0

    // The parent owns the Toast — a Popup that outlives its own dismissal has
    // nowhere sensible to put one.
    signal notify(string message, bool isError)

    property int _playlistId: -1
    // Null means "this is a playlist, export it by id". A list means these
    // tracks, in this order.
    property var _trackIds: null
    property string _error: ""

    function openFor(playlistId, name, count) {
        _playlistId = playlistId
        _trackIds = null
        playlistName = String(name || "")
        trackCount = count
        _error = ""
        open()
    }

    // For an album, or anything else that is a set of tracks rather than a row
    // in the playlists table.
    function openForTracks(ids, name) {
        _playlistId = -1
        _trackIds = ids
        playlistName = String(name || "")
        trackCount = ids ? ids.length : 0
        _error = ""
        open()
    }

    modal: true
    dim: true
    padding: 0
    // No click-outside while running: the export keeps going either way, and a
    // card that vanishes mid-progress reads as a cancel that did not happen.
    closePolicy: exportVM.isRunning
                 ? Popup.NoAutoClose
                 : (Popup.CloseOnEscape | Popup.CloseOnPressOutside)

    anchors.centerIn: Overlay.overlay
    width: Math.min(480, (Overlay.overlay?.width ?? Infinity) - 32)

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

    Connections {
        target: exportVM

        function onError_occurred(message) {
            // Inline while the card is up: a toast belongs to the view behind
            // it, so the modal dim would bury the one message that matters.
            if (root.visible)
                root._error = message
            else
                root.notify(message, true)
        }
        function onExport_finished(exported, skipped, destination) {
            var text = Fmt.count(exported, "track") + " exported"
            if (skipped > 0)
                text += " · " + skipped + " skipped"
            root.notify(text, false)
            root.close()
        }
    }

    FolderDialog {
        id: folderDialog
        title: "Choose where to export"
        onAccepted: {
            // The view model strips the file:// scheme.
            exportVM.destination = selectedFolder
            // Picking a folder is an attempt to fix whatever the last message
            // complained about. Cleared here rather than on settings_changed,
            // which also fires when a run ends — and would wipe its failure.
            root._error = ""
        }
    }

    contentItem: Column {
        id: card
        spacing: theme.metrics.spacing
        topPadding: theme.metrics.spacingLarge
        bottomPadding: theme.metrics.spacingLarge
        leftPadding: theme.metrics.spacingLarge
        rightPadding: theme.metrics.spacingLarge

        // Column padding does not shrink its children, so anything that wants
        // to fill the card has to subtract it by hand.
        property real innerWidth: width - theme.metrics.spacingLarge * 2

        C.Label {
            width: card.innerWidth
            text: "Export “" + root.playlistName + "”"
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }

        C.Label {
            width: card.innerWidth
            text: Fmt.count(root.trackCount, "track") + " will be copied out of the library"
            textStyle: "secondary"
        }

        // ---------------------------------------------------------- format

        C.Label { textStyle: "title"; text: "FORMAT" }

        Row {
            spacing: theme.metrics.spacingSmall

            C.SegmentedButton {
                model: exportVM.formatLabels
                onEdited: function (value) {
                    const index = model.indexOf(value)
                    exportVM.format = exportVM.formats[index]
                    root._error = ""
                }
                value: model[Math.max(0, exportVM.formats.indexOf(exportVM.format))]
            }

            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                text: exportVM.format === "opus"
                      ? "Copied as-is — no quality lost"
                      : "Transcoded, then re-tagged"
                textStyle: "meta"
            }
        }

        C.Label {
            width: card.innerWidth
            text: root._error !== "" ? root._error : exportVM.unavailableReason
            visible: text !== ""
            color: theme.palette.error
            textStyle: "small"
            wrapMode: Text.WordWrap
        }

        // ----------------------------------------------------- destination

        C.Label { textStyle: "title"; text: "DESTINATION" }

        Rectangle {
            width: card.innerWidth
            height: 38
            radius: theme.metrics.radius
            color: theme.palette.well
            border.width: 1
            border.color: theme.palette.border

            C.Label {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.right: chooseButton.left
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: exportVM.destination !== "" ? exportVM.destination : "No folder chosen"
                elide: Text.ElideMiddle
                color: exportVM.destination !== "" ? theme.palette.textSecondary : theme.palette.textTertiary
                textStyle: "small"
            }

            C.Button {
                id: chooseButton
                anchors.right: parent.right
                anchors.rightMargin: 4
                anchors.verticalCenter: parent.verticalCenter
                text: "Choose…"
                iconName: "folder"
                flat: true
                enabled: !exportVM.isRunning
                onClicked: folderDialog.open()
            }
        }

        C.Label {
            width: card.innerWidth
            visible: exportVM.destination !== ""
            text: "Files go into a “" + root.playlistName + "” folder inside it"
            textStyle: "meta"
            elide: Text.ElideMiddle
        }

        // -------------------------------------------------------- progress

        S.Part {
            name: "card"
            kind: S.Part.Panel
            theme: S.ThemeScope.instance
            width: card.innerWidth
            height: 46

            visible: exportVM.isRunning || exportVM.processed > 0

            C.Label {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: (exportVM.stage !== "" ? exportVM.stage + " · " : "")
                      + exportVM.processed + " of " + exportVM.total
                elide: Text.ElideRight
                textStyle: "caption"
            }

            Rectangle {
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                anchors.margins: 1
                height: 2
                radius: 1
                color: theme.palette.accent
                width: (parent.width - 2) * Math.min(1, exportVM.progress / 100)

                Behavior on width { NumberAnimation { duration: theme.motion.duration } }
            }
        }

        Item { width: 1; height: theme.metrics.spacingTiny }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: theme.metrics.spacingLarge
            spacing: theme.metrics.spacingSmall

            C.Button {
                text: exportVM.isRunning ? "Stop" : "Close"
                flat: true
                onClicked: {
                    if (exportVM.isRunning)
                        exportVM.cancel()
                    else
                        root.close()
                }
            }

            C.Button {
                text: "Export"
                iconName: "download"
                primary: true
                visible: !exportVM.isRunning
                enabled: exportVM.canExport && root.trackCount > 0
                onClicked: {
                    root._error = ""
                    if (root._trackIds)
                        exportVM.exportTracks(root._trackIds, root.playlistName)
                    else
                        exportVM.exportPlaylist(root._playlistId)
                }
            }
        }
    }
}
