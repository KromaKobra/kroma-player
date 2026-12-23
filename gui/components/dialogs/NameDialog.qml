import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import "../controls"

// Single-field dialog: a heading, one line to type into, cancel and confirm.
//
// Named for what it was first asked to do — playlists — and kept general
// enough for anything else shaped the same way, which so far means a plugin's
// import source asking for a line of text. The three openers below set every label they depend on rather
// than any of them, so a dialog reopened for a different job cannot come up
// wearing the last one's prompt.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string heading: "New playlist"
    property string actionText: "Create"
    property string iconName: "playlist"
    property string placeholder: "Playlist name"
    property int editId: -1
    // Says why a name will not do, or "". Asked again as it is typed, and the
    // dialog stays open until there is nothing left to say.
    property var problem: null
    readonly property string complaint: problem && field.text.trim() !== "" ? problem(field.text) : ""

    // `editId` is -1 for anything that is not a rename, which is every caller
    // but one. The field is the payload; the id only says what to do with it.
    signal submitted(string name, int editId)

    modal: true
    dim: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    anchors.centerIn: Overlay.overlay
    width: Math.min(400, (Overlay.overlay?.width ?? Infinity) - 32)

    // The general opener. Every label is an argument because every label is
    // stateful: leave one out and it keeps whatever the previous caller set.
    function openFor(headingText, action, icon, hint, initialText, id) {
        heading = headingText
        actionText = action
        iconName = icon
        placeholder = hint
        editId = id === undefined ? -1 : id
        field.text = initialText === undefined ? "" : initialText
        open()
        field.forceActiveFocus()
    }

    function openBlank() {
        openFor("New playlist", "Create", "playlist", "Playlist name")
    }

    function openRename(id, currentName) {
        openFor("Rename playlist", "Rename", "playlist", "Playlist name",
                currentName, id)
    }

    function _submit() {
        var name = field.text.trim()
        if (name === "" || complaint !== "")
            return
        root.submitted(name, root.editId)
        root.close()
    }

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
            text: root.heading
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
        }

        C.TextField {
            live: true
            id: field
            width: root.width - theme.metrics.spacingLarge * 2
            placeholderText: root.placeholder
            onAccepted: root._submit()
        }

        C.Label {
            objectName: "nameComplaint"
            width: field.width
            visible: text !== ""
            text: root.complaint
            wrapMode: Text.WordWrap
            color: theme.palette.error
            textStyle: "small"
        }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: theme.metrics.spacingLarge
            spacing: theme.metrics.spacingSmall

            // A click on the disabled action would leave the popup itself
            // focused. Return typing to the name so it can be corrected.
            TapHandler {
                enabled: !save.enabled
                onTapped: point => {
                    if (point.position.x >= save.x) field.forceActiveFocus()
                }
            }
            C.Button {
                text: "Cancel"
                flat: true
                onClicked: root.close()
            }
            C.Button {
                id: save
                text: root.actionText
                primary: true
                enabled: field.text.trim() !== "" && root.complaint === ""
                onClicked: root._submit()
            }
        }
    }
}
