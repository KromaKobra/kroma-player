pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../controls"

// Every workspace, with what can be done to each. Built-in ones can be opened
// and duplicated. Up, Down and Return choose one, F2 renames and Delete deletes.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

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

    anchors.centerIn: Overlay.overlay
    width: Math.min(440, (Overlay.overlay?.width ?? Infinity) - 32)
    height: Math.min((Overlay.overlay?.height ?? Infinity) - 48, 520, 148 + list.contentHeight)

    onOpened: {
        list.currentIndex = Math.max(0, list.rows.findIndex(one => one.id === currentId))
        list.forceActiveFocus()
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
        C.Label {
            id: heading
            x: theme.metrics.spacingLarge
            y: theme.metrics.spacingLarge
            text: "Workspaces"
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
        }

        ListView {
            id: list
            objectName: "workspaceList"
            anchors.fill: parent
            anchors.topMargin: 64
            anchors.bottomMargin: 76
            anchors.leftMargin: theme.metrics.spacingSmall
            anchors.rightMargin: theme.metrics.spacingSmall
            maximumFlickVelocity: 6000
            flickDeceleration: 3000
            ScrollGesture { target: list }
            ScrollBar.vertical: PaneScrollBar { }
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

            delegate: S.Part {
                id: row
                required property var modelData
                required property int index
                readonly property bool builtIn: root.workspaces.isBuiltIn(modelData.id)
                readonly property bool current: modelData.id === root.currentId
                objectName: "workspaceRow_" + modelData.id
                width: ListView.view.width
                height: 44
                name: "listRow"
                kind: S.Part.Item
                theme: S.ThemeScope.instance
                hovered: hover.hovered
                focused: ListView.isCurrentItem && list.activeFocus
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.name + (current ? ", current" : "")

                HoverHandler { id: hover }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.openRequested(row.modelData.id)
                }
                S.Icon {
                    theme: S.ThemeScope.instance
                    id: mark
                    x: 12
                    anchors.verticalCenter: parent.verticalCenter
                    name: row.current ? "check" : "panel"
                    size: 17
                    color: row.current ? theme.palette.accent : theme.palette.textTertiary
                }
                C.Label {
                    anchors.left: mark.right
                    anchors.leftMargin: 11
                    anchors.right: actions.left
                    anchors.rightMargin: theme.metrics.spacingSmall
                    anchors.verticalCenter: parent.verticalCenter
                    text: row.modelData.name
                    elide: Text.ElideRight
                    textStyle: "body"
                }
                Row {
                    id: actions
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    C.Label {
                        visible: row.builtIn
                        anchors.verticalCenter: parent.verticalCenter
                        rightPadding: 8
                        text: "Built in"
                        textStyle: "meta"
                    }
                    C.IconButton {
                        objectName: "duplicateWorkspace"
                        implicitWidth: 32; implicitHeight: implicitWidth;                        iconName: "copy"; tip: "Duplicate"
                        onClicked: root.duplicateRequested(row.modelData.id)
                    }
                    C.IconButton {
                        objectName: "renameWorkspace"
                        visible: !row.builtIn
                        implicitWidth: 32; implicitHeight: implicitWidth;                        iconName: "edit"; tip: "Rename"
                        onClicked: root.renameRequested(row.modelData.id, row.modelData.name)
                    }
                    C.IconButton {
                        objectName: "deleteWorkspace"
                        visible: !row.builtIn
                        implicitWidth: 32; implicitHeight: implicitWidth;                        iconName: "trash"; tip: "Delete"
                        onClicked: root.deleteRequested(row.modelData.id, row.modelData.name)
                    }
                }
            }
        }

        C.Button {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: theme.metrics.spacingLarge
            text: "Close"
            flat: true
            onClicked: root.close()
        }
    }
}
