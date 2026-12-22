import QtQuick
import Quilt.Style as S
import QtQuick.Controls
import "../controls"

S.Menu {
    id: root
    property var entries: []
    property int selectionCount: 1
    property bool playlist: false
    property bool inDetail: false
    property bool docked: false
    property string contentType: ""
    property int contentId: -1
    signal openRequested()
    signal openFullRequested()
    signal editRequested()
    signal renameRequested()
    signal exportRequested()
    signal deleteRequested()

    ActionMenuItem {
        text: "Play"; iconName: "play"; enabled: root.entries.length > 0
        onTriggered: playerVM.playCollection(root.entries, -1, null)
    }
    ActionMenuItem {
        text: "Play next"; iconName: "next"; enabled: root.entries.length > 0
        onTriggered: queueVM.insertNextEntries(root.entries)
    }
    ActionMenuItem {
        text: "Add to queue"; iconName: "plus"; enabled: root.entries.length > 0
        onTriggered: queueVM.appendEntries(root.entries)
    }
    PinMenuRow {
        contentType: root.contentType
        contentId: root.contentId
        eligible: root.selectionCount === 1
    }
    PanelMenuRow {
        contentType: root.contentType
        contentId: root.contentId
        eligible: root.selectionCount === 1
    }
    ActionMenuItem {
        objectName: "openFullPage"
        text: "Open full page"; iconName: "nav-playlist"
        visible: root.docked; height: visible ? implicitHeight : 0
        onTriggered: root.openFullRequested()
    }
    MenuSeparator { visible: root.selectionCount === 1; height: visible ? implicitHeight : 0 }
    ActionMenuItem {
        text: "Open"; iconName: "chevron-right"
        visible: root.selectionCount === 1 && !root.inDetail; height: visible ? implicitHeight : 0
        onTriggered: root.openRequested()
    }
    ActionMenuItem {
        text: "Edit…"; iconName: "edit"
        visible: root.selectionCount === 1 && !root.playlist; height: visible ? implicitHeight : 0
        onTriggered: root.editRequested()
    }
    ActionMenuItem {
        text: "Rename…"; iconName: "edit"
        visible: root.selectionCount === 1 && root.playlist; height: visible ? implicitHeight : 0
        onTriggered: root.renameRequested()
    }
    ActionMenuItem {
        text: "Export…"; iconName: "download"
        visible: root.selectionCount === 1 && root.playlist; height: visible ? implicitHeight : 0
        enabled: root.entries.length > 0
        onTriggered: root.exportRequested()
    }
    ActionMenuItem {
        text: "Delete playlist"; iconName: "trash"; styleName: "dangerMenuItem"
        visible: root.selectionCount === 1 && root.playlist; height: visible ? implicitHeight : 0
        onTriggered: root.deleteRequested()
    }
}
