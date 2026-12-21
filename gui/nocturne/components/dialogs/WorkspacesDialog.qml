pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Nocturne
import App
import "../controls"

// Every workspace, with what can be done to each. Built-in ones can be opened
// and duplicated. Up, Down and Return choose one, F2 renames and Delete deletes.
Popup {
    id: root

    property var workspaces: null      // the WorkspaceStore
    property string currentId: ""

    signal openRequested(string id)
    signal renameRequested(string id, string name)
    signal duplicateRequested(string id)
    signal deleteRequested(string id, string name)

    modal: true
    dim: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 440
    height: Math.min(parent ? parent.height - 48 : 520, 520, 148 + list.contentHeight)

    onOpened: {
        list.currentIndex = Math.max(0, list.rows.findIndex(one => one.id === currentId))
        list.forceActiveFocus()
    }

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.normal }
            NumberAnimation { property: "scale"; from: 0.94; to: 1
                              duration: Theme.normal; easing.type: Theme.easing }
        }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.fast }
    }

    Overlay.modal: Rectangle { color: Theme.scrim }

    background: Rectangle {
        color: Theme.dialogBg
        radius: Theme.radiusLg
        border.width: 1
        border.color: Theme.lineHard
    }

    contentItem: Item {
        Text {
            id: heading
            x: Theme.gapLg
            y: Theme.gapLg
            text: "Workspaces"
            color: Theme.text
            font.family: Theme.displayFamily
            font.pixelSize: Theme.fzLarge
            font.weight: Font.DemiBold
        }

        ListView {
            id: list
            objectName: "workspaceList"
            anchors.fill: parent
            anchors.topMargin: 64
            anchors.bottomMargin: 76
            anchors.leftMargin: Theme.gapSm
            anchors.rightMargin: Theme.gapSm
            maximumFlickVelocity: 6000
            flickDeceleration: 3000
            ScrollGesture { target: list }
            ScrollBar.vertical: EdgeScrollBar { }
            clip: true
            spacing: 2
            // A list given a new model goes back to the top. Renaming one is no
            // reason to lose the place.
            readonly property var rows: root.workspaces ? root.workspaces.all : []
            onRowsChanged: {
                const at = currentIndex
                model = rows
                currentIndex = Math.min(Math.max(0, at), count - 1)
            }

            Keys.onPressed: event => {
                const row = currentItem
                if (!row) return
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) root.openRequested(row.modelData.id)
                else if (event.key === Qt.Key_F2 && !row.builtIn) root.renameRequested(row.modelData.id, row.modelData.name)
                else if (event.key === Qt.Key_Delete && !row.builtIn) root.deleteRequested(row.modelData.id, row.modelData.name)
                else return
                event.accepted = true
            }

            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property bool builtIn: root.workspaces.isBuiltIn(modelData.id)
                readonly property bool current: modelData.id === root.currentId
                objectName: "workspaceRow_" + modelData.id
                width: ListView.view.width
                height: 44
                radius: Theme.radiusSm
                color: hover.hovered ? Theme.raised
                    : ListView.isCurrentItem && list.activeFocus ? Theme.alpha(Theme.accent, 0.12) : "transparent"
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.name + (current ? ", current" : "")

                HoverHandler { id: hover }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.openRequested(row.modelData.id)
                }
                Icon {
                    id: mark
                    x: 12
                    anchors.verticalCenter: parent.verticalCenter
                    name: row.current ? "check" : "panel"
                    size: 17
                    color: row.current ? Theme.accent : Theme.faint
                }
                Text {
                    anchors.left: mark.right
                    anchors.leftMargin: 11
                    anchors.right: actions.left
                    anchors.rightMargin: Theme.gapSm
                    anchors.verticalCenter: parent.verticalCenter
                    text: row.modelData.name
                    elide: Text.ElideRight
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzBody
                }
                Row {
                    id: actions
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                        visible: row.builtIn
                        anchors.verticalCenter: parent.verticalCenter
                        rightPadding: 8
                        text: "Built in"
                        color: Theme.faint
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fzSmall
                    }
                    IconButton {
                        objectName: "duplicateWorkspace"
                        diameter: 32; iconSize: 16
                        icon: "copy"; tooltip: "Duplicate"
                        onClicked: root.duplicateRequested(row.modelData.id)
                    }
                    IconButton {
                        objectName: "renameWorkspace"
                        visible: !row.builtIn
                        diameter: 32; iconSize: 16
                        icon: "edit"; tooltip: "Rename"
                        onClicked: root.renameRequested(row.modelData.id, row.modelData.name)
                    }
                    IconButton {
                        objectName: "deleteWorkspace"
                        visible: !row.builtIn
                        diameter: 32; iconSize: 16
                        icon: "trash"; tooltip: "Delete"
                        onClicked: root.deleteRequested(row.modelData.id, row.modelData.name)
                    }
                }
            }
        }

        AppButton {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: Theme.gapLg
            text: "Close"
            variant: "ghost"
            onClicked: root.close()
        }
    }
}
