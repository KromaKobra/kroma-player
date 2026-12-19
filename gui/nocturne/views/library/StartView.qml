import QtQuick
import Nocturne
import "../../components/controls"

// The browsing tab with nothing in it. It is only there when Home and every part
// of the library are open beside it already, and has nothing to keep.
Item {
    id: root
    signal destinationRequested(int view, int mode)

    Column {
        anchors.centerIn: parent
        width: Math.min(320, parent.width - 2 * Theme.gap)
        spacing: Theme.gap
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: "Choose where to go next"
            color: Theme.dim
            font.family: Theme.displayFamily
            font.pixelSize: Theme.fzMed
            font.weight: Font.DemiBold
        }
        Repeater {
            model: [
                { view: 13, icon: "navHome", label: "Home" },
                { view: 4, mode: 0, icon: "navSong", label: "Songs" },
                { view: 4, mode: 2, icon: "navAlbum", label: "Albums" },
                { view: 4, mode: 1, icon: "navArtist", label: "Artists" },
                { view: 3, icon: "navPlaylist", label: "Playlists" },
                { view: 2, icon: "navSearch", label: "Search" }
            ]
            AppButton {
                id: link
                required property var modelData
                objectName: "start_" + modelData.label
                anchors.horizontalCenter: parent.horizontalCenter
                width: 180
                variant: "ghost"
                text: modelData.label
                iconName: modelData.icon
                activeFocusOnTab: true
                Accessible.role: Accessible.Link
                Accessible.name: text
                Accessible.focusable: true
                Accessible.onPressAction: clicked()
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
                Keys.onSpacePressed: clicked()
                onClicked: root.destinationRequested(modelData.view, modelData.mode ?? 0)
                Rectangle {
                    anchors.fill: parent
                    visible: link.activeFocus
                    radius: Theme.radius
                    color: "transparent"
                    border.color: Theme.accent
                }
            }
        }
    }
}
