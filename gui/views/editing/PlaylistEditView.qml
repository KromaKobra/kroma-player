import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/artwork"
import "../../components/editing"

// One playlist, as the form of the editor.
//
// The smallest of the forms: a name is all that a playlist has to edit so far. Its tracks
// are changed on its page, where they are, and its cover is made of theirs.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // See TrackEditView.
    readonly property string title: "Edit playlist"
    readonly property string status: playlistEditVM.isDirty ? "Unsaved changes" : playlistEditVM.name
    readonly property bool busy: playlistEditVM.isSaving
    property bool leaving: false
    signal said(string message, bool error)
    function takeKeys() { nameRow.takeKeys() }

    spacing: theme.metrics.spacing

    // Pushed and not bound. See TrackEditView.syncFields().
    function syncFields() { nameRow.text = playlistEditVM.name }
    Component.onCompleted: syncFields()

    Connections {
        target: playlistEditVM
        function onPlaylist_changed() { root.syncFields() }
        function onError_occurred(message) { root.said(message, true) }
        function onSaved(playlistId) { root.said("Saved", false) }
    }

    // ------------------------------------------- identity card

    S.Part {
        name: "card"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        width: parent.width
        height: identity.implicitHeight + theme.metrics.spacing * 2

        Row {
            id: identity
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: theme.metrics.spacing
            anchors.rightMargin: theme.metrics.spacing
            spacing: theme.metrics.spacing

            CoverArt {
                id: sleeve
                width: 76
                height: 76
                radius: theme.metrics.radius
                tier: 128
                hash: playlistEditVM.coverHash
                placeholderText: playlistEditVM.name
                anchors.verticalCenter: parent.verticalCenter
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - sleeve.width - theme.metrics.spacing
                spacing: 4

                C.Label {
                    width: parent.width
                    text: playlistEditVM.name
                    elide: Text.ElideRight
                    color: theme.palette.text
                    textStyle: "heading"
                    font.weight: Font.DemiBold
                }
                C.Label {
                    width: parent.width
                    text: Fmt.count(playlistEditVM.trackCount, "track")
                    textStyle: "meta"
                }
            }
        }
    }

    // ---------------------------------------------------- playlist

    C.Label { textStyle: "title"; text: "PLAYLIST" }

    EditFieldRow {
        id: nameRow
        width: parent.width
        label: "Name"
        placeholder: "Required"
        onEdited: function (text) { playlistEditVM.name = text }
    }
}
