import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../controls"

// Pick a playlist for the given tracks, or type a name to create one.
// Preferred over a nested submenu: it scrolls, and it can create inline.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property var trackIds: []

    modal: true
    dim: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    anchors.centerIn: Overlay.overlay
    width: Math.min(400, (Overlay.overlay?.width ?? Infinity) - 32)
    height: Math.min(520, 200 + listView.contentHeight)

    property var _playlists: []

    function openFor(ids) {
        trackIds = ids || []
        _playlists = playlistsVM.playlistList()
        nameField.text = ""
        open()
    }

    function _add(playlistId) {
        if (trackIds.length === 0)
            return
        playlistsVM.addTracksToPlaylist(playlistId, trackIds)
        close()
    }

    function _createAndAdd() {
        var name = nameField.text.trim()
        if (name === "")
            return
        var id = playlistsVM.createPlaylist(name)
        if (id > 0)
            _add(id)
        else
            close()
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

    contentItem: Item {

        Column {
            id: header
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: theme.metrics.spacingLarge
            spacing: 4

            C.Label {
                text: "Add to playlist"
                color: theme.palette.text
                textStyle: "heading"
                font.weight: Font.DemiBold
            }
            C.Label {
                text: Fmt.count(root.trackIds.length, "track") + " selected"
                textStyle: "caption"
            }
        }

        ListView {
            id: listView
            maximumFlickVelocity: 6000
            flickDeceleration: 3000
            ScrollGesture { target: listView }
            anchors.top: header.bottom
            anchors.topMargin: theme.metrics.spacing
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: footer.top
            anchors.bottomMargin: theme.metrics.spacingSmall
            anchors.leftMargin: theme.metrics.spacingSmall
            anchors.rightMargin: theme.metrics.spacingSmall
            clip: true
            model: root._playlists
            spacing: 2

            ScrollBar.vertical: PaneScrollBar {}

            delegate: S.Part {
                id: plRow
                required property var modelData

                name: "listRow"
                kind: S.Part.Item
                theme: S.ThemeScope.instance
                hovered: plMouse.containsMouse
                width: ListView.view.width
                height: 42

                S.Icon {
                    theme: S.ThemeScope.instance
                    id: plIcon
                    anchors.left: parent.left
                    anchors.leftMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    name: "playlist"
                    size: 17
                    color: plMouse.containsMouse ? theme.palette.accent : theme.palette.textTertiary
                }

                C.Label {
                    anchors.left: plIcon.right
                    anchors.leftMargin: 11
                    anchors.right: parent.right
                    anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: plRow.modelData.name
                    elide: Text.ElideRight
                    textStyle: "body"
                }

                MouseArea {
                    id: plMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root._add(plRow.modelData.playlistId)
                }
            }

            C.Label {
                anchors.centerIn: parent
                visible: listView.count === 0
                text: "No playlists yet"
                textStyle: "tertiary"
            }
        }

        Item {
            id: footer
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: theme.metrics.spacingLarge
            height: 40

            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.topMargin: -theme.metrics.spacing
                height: 1
                color: theme.palette.border
            }

            C.TextField {
                live: true
                id: nameField
                anchors.left: parent.left
                anchors.right: createButton.left
                anchors.rightMargin: theme.metrics.spacingSmall
                height: parent.height
                placeholderText: "New playlist name…"
                onAccepted: root._createAndAdd()
            }

            C.Button {
                id: createButton
                anchors.right: parent.right
                height: parent.height
                text: "Create"
                primary: true
                enabled: nameField.text.trim() !== ""
                onClicked: root._createAndAdd()
            }
        }
    }
}
