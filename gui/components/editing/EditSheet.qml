pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../controls"
import "../shell"
import "../../views/editing"

// The editor as it is drawn: what is edited and a cross, the form, and Revert and Save, which
// stay in place as the form scrolls. There is one, and it is in the panel that Editing says.
// PagePanel gives it the room beside the page, or all of it.
//
// A form is one of gui/views/editing. It has the fields, and says what this draws around
// them: `title`, `status`, and `busy` while something is at work on the record.
FocusScope {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    required property Editing editing
    readonly property Item form: loader.item
    // As ViewHeader has it.
    readonly property int sideMargin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge
    readonly property int pad: height < 340 ? theme.metrics.spacingTiny : theme.metrics.spacing

    // To the first field, unless the keyboard is in here already.
    function takeKeys() {
        if (activeFocus) return
        form?.takeKeys()
        scroller.contentY = 0
    }
    // Escape puts back the text a field had when it got the keyboard. After a save, or with
    // another record in it, that is not what it holds any more. So it gets it once more.
    function refocus() {
        const field = Window.activeFocusItem
        if (!activeFocus || !field || field === head) return
        head.forceActiveFocus(Qt.OtherFocusReason)
        field.forceActiveFocus(Qt.OtherFocusReason)
    }
    // The button and Ctrl+S, which leaves the field as a click on the button does.
    function save() {
        editing.commit()
        refocus()
        if (saver.enabled) editing.save(editing.kind)
    }
    Keys.onEscapePressed: editing.close()

    Item {
        id: head
        width: root.width
        height: words.height + 2 * root.pad
        Column {
            id: words
            x: root.sideMargin
            y: root.pad
            width: (arrows.visible ? arrows.x : cross.x) - theme.metrics.spacingSmall - x
            spacing: 2
            C.Label {
                width: parent.width
                text: root.form?.title ?? ""
                elide: Text.ElideRight
                color: theme.palette.text
                textStyle: "subheading"
                font.weight: Font.DemiBold
            }
            C.Label {
                objectName: "editorStatus"
                width: parent.width
                text: root.form?.status ?? ""
                elide: Text.ElideRight
                textStyle: "meta"
            }
        }
        Row {
            id: arrows
            visible: root.editing.through
            anchors.right: cross.left
            anchors.verticalCenter: parent.verticalCenter
            Arrow { objectName: "editorPrevious"; by: -1; iconName: "chevron-left"; tip: "Previous " + root.editing.kind + " (Alt+Up)" }
            Arrow { objectName: "editorNext"; by: 1; iconName: "chevron-right"; tip: "Next " + root.editing.kind + " (Alt+Down)" }
        }
        C.IconButton {
            id: cross
            objectName: "editorClose"
            anchors.right: parent.right
            // The icon ends where the fields do.
            anchors.rightMargin: root.sideMargin - (width - 16) / 2
            anchors.verticalCenter: parent.verticalCenter
            implicitWidth: 30
            implicitHeight: 30
            iconName: "close"
            tip: "Close editor"
            Accessible.role: Accessible.Button
            Accessible.name: tip
            onClicked: root.editing.close()
        }
    }
    Line { y: head.height }

    Flickable {
        id: scroller
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: scroller }
        y: head.height + 1
        width: root.width
        height: root.height - y - foot.height
        clip: true
        contentHeight: loader.height + 2 * theme.metrics.spacing
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: PaneScrollBar {}

        Loader {
            id: loader
            x: root.sideMargin
            y: theme.metrics.spacing
            width: scroller.width - 2 * x
            sourceComponent: ({ track: track, artist: artist, album: album, playlist: playlist })[root.editing.kind] ?? null
            onLoaded: scroller.contentY = 0
        }
    }
    FocusReveal { flickable: scroller }
    // It opens at the top, and stays where it is on the way through a list.
    Connections {
        target: root.editing
        function onPanelChanged() { if (root.editing.panel) scroller.contentY = 0 }
    }
    Connections {
        target: root.editing.model
        ignoreUnknownSignals: true
        function onRefreshed() { root.refocus() }
    }
    Component { id: track; TrackEditView { objectName: "trackEditView"; leaving: root.editing.leaving } }
    Component { id: artist; ArtistEditView { objectName: "artistEditView"; leaving: root.editing.leaving } }
    Component { id: album; AlbumEditView { objectName: "albumEditView"; leaving: root.editing.leaving } }
    Component { id: playlist; PlaylistEditView { objectName: "playlistEditView"; leaving: root.editing.leaving } }
    Connections {
        target: root.form
        ignoreUnknownSignals: true
        function onSaid(message, error) {
            // One that is about the end of the record is said once the editor has closed.
            if (root.editing.orphaned) root.editing.farewell = message
            else if (root.editing.panel) toast.show(message, error)
            else root.editing.late(root.editing.kind, message, error)
        }
        function onOpenArtistRequested(id) { root.editing.invoke(content => content.openArtist(id)) }
        function onOpenAlbumRequested(id) { root.editing.invoke(content => content.openAlbum(id)) }
    }

    Item {
        anchors.fill: scroller
        clip: true
        Toast { id: toast; objectName: "editorToast" }
    }

    Line { y: foot.y }
    Item {
        id: foot
        y: root.height - height
        width: root.width
        height: saver.height + 2 * root.pad
        Row {
            anchors.right: parent.right
            anchors.rightMargin: root.sideMargin
            anchors.verticalCenter: parent.verticalCenter
            spacing: theme.metrics.spacingSmall
            C.Button {
                objectName: "editorRevert"
                text: "Revert"
                flat: true
                visible: !!root.editing.model?.isDirty
                enabled: !root.form?.busy
                onClicked: root.editing.model.revert()
            }
            C.Button {
                id: saver
                objectName: "editorSave"
                text: root.editing.model?.isSaving ? "Saving…" : "Save"
                iconName: "check"
                primary: true
                enabled: !!root.editing.model?.canSave && !root.form?.busy
                onClicked: root.save()
            }
        }
    }

    component Arrow: C.IconButton {
        required property int by
        implicitWidth: 30
        implicitHeight: 30
        enabled: (by < 0 ? root.editing.before : root.editing.after) !== -1 && !root.editing.busy
        Accessible.role: Accessible.Button
        Accessible.name: tip
        onClicked: root.editing.step(by)
    }
    component Line: Rectangle {
        width: root.width
        height: 1
        color: root.theme.palette.border
    }
}
