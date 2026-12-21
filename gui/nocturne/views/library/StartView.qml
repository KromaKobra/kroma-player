import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../../components/controls"

// The browsing tab with nothing in it. It is only there when Home and every part
// of the library are open beside it already, and has nothing to keep.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    signal destinationRequested(int view, int mode)

    Column {
        anchors.centerIn: parent
        width: Math.min(320, parent.width - 2 * theme.metrics.spacing)
        spacing: theme.metrics.spacing
        C.Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: "Choose where to go next"
            color: theme.palette.textSecondary
            textStyle: "subheading"
            font.weight: Font.DemiBold
        }
        Repeater {
            model: [
                { view: 13, icon: "nav-home", label: "Home" },
                { view: 4, mode: 0, icon: "nav-song", label: "Songs" },
                { view: 4, mode: 2, icon: "nav-album", label: "Albums" },
                { view: 4, mode: 1, icon: "nav-artist", label: "Artists" },
                { view: 3, icon: "nav-playlist", label: "Playlists" },
                { view: 2, icon: "nav-search", label: "Search" }
            ]
            C.Button {
                id: link
                required property var modelData
                objectName: "start_" + modelData.label
                anchors.horizontalCenter: parent.horizontalCenter
                width: 180
                flat: true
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
                    radius: theme.metrics.radius
                    color: "transparent"
                    border.color: theme.palette.accent
                }
            }
        }
    }
}
