import QtQuick
import QtQuick.Controls
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../charts"

// Everything behind one part of the Statistics page: a whole ranking, or the
// songs of an hour, a year or a genre. The arrow keys move in it, and Enter plays
// or opens the row they are at.
Popup {
    id: root
    objectName: "statsListDialog"
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(560, parent ? parent.width - 32 : 560)
    height: Math.min(heading.height + listing.contentHeight + buttons.height + 2 * spacing + 2 * padding,
                     parent ? parent.height - 48 : 640)
    modal: true
    dim: true
    focus: true
    padding: 20
    spacing: 12
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: S.Part { name: "dialog"; kind: S.Part.Popup; theme: S.ThemeScope.instance }
    onAboutToShow: { listing.currentIndex = 0; listing.positionViewAtBeginning() }
    onOpened: listing.forceActiveFocus(Qt.PopupFocusReason)

    Connections {
        target: statsVM
        function onList_ready() { root.open() }
        function onList_closed() { root.close() }
        function onOpen_requested() { root.close() }
    }

    contentItem: Item {
        Column {
            id: heading
            width: parent.width
            spacing: 2
            C.Label { width: parent.width; text: statsVM.listTitle; elide: Text.ElideRight; textStyle: "subheading" }
            C.Label {
                width: parent.width
                text: [statsVM.listNote, String(listing.count) + (listing.count === 1 ? " entry" : " entries")]
                    .filter(part => part).join(" · ")
                elide: Text.ElideRight
                textStyle: "caption"
            }
        }
        ListView {
            id: listing
            objectName: "statsList"
            anchors.top: heading.bottom; anchors.topMargin: root.spacing
            anchors.bottom: buttons.top; anchors.bottomMargin: root.spacing
            width: parent.width
            clip: true
            model: statsVM.list
            keyNavigationEnabled: true
            activeFocusOnTab: true
            highlightMoveDuration: 0
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: PaneScrollBar {}
            ScrollGesture { target: listing }
            Accessible.role: Accessible.List
            Accessible.name: statsVM.listTitle
            Keys.onReturnPressed: statsVM.activateRow(currentIndex)
            Keys.onEnterPressed: statsVM.activateRow(currentIndex)
            Keys.onSpacePressed: statsVM.activateRow(currentIndex)
            delegate: RankedRow {
                required property int index
                required property real listenedMs
                required property int plays
                // The row's own, taken from the model. Declared over again they would
                // be new ones, and the row would draw its empty ones.
                required title
                required subtitle
                required coverHash
                required share
                required available
                width: listing.width - 12
                focusPolicy: Qt.NoFocus
                covers: true
                value: Fmt.longDuration(listenedMs / 1000) + " · " + Fmt.count(plays, "play")
                marked: listing.activeFocus && ListView.isCurrentItem
                onClicked: { listing.currentIndex = index; statsVM.activateRow(index) }
            }
        }
        Row {
            id: buttons
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            spacing: 8
            C.Button {
                objectName: "statsPlayList"
                text: "Play these"
                iconName: "play"
                visible: statsVM.listPlayable
                onClicked: statsVM.playList()
            }
            C.Button { text: "Close"; onClicked: root.close() }
        }
    }
}
