import QtQuick
import QtQuick.Controls
import Nocturne
import "../controls"

NocturneMenu {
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

    MenuRow {
        text: "Play"; iconName: "play"; enabled: root.entries.length > 0
        onTriggered: playerVM.playEntries(root.entries)
    }
    MenuRow {
        text: "Play next"; iconName: "next"; enabled: root.entries.length > 0
        onTriggered: queueVM.insertNextEntries(root.entries)
    }
    MenuRow {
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
    MenuRow {
        objectName: "openFullPage"
        text: "Open full page"; iconName: "navPlaylist"
        visible: root.docked; height: visible ? implicitHeight : 0
        onTriggered: root.openFullRequested()
    }
    MenuSeparator { visible: root.selectionCount === 1; height: visible ? implicitHeight : 0 }
    MenuRow {
        text: "Open"; iconName: "chevronRight"
        visible: root.selectionCount === 1 && !root.inDetail; height: visible ? implicitHeight : 0
        onTriggered: root.openRequested()
    }
    MenuRow {
        text: "Edit…"; iconName: "edit"
        visible: root.selectionCount === 1 && !root.playlist; height: visible ? implicitHeight : 0
        onTriggered: root.editRequested()
    }
    MenuRow {
        text: "Rename…"; iconName: "edit"
        visible: root.selectionCount === 1 && root.playlist; height: visible ? implicitHeight : 0
        onTriggered: root.renameRequested()
    }
    MenuRow {
        text: "Export…"; iconName: "download"
        visible: root.selectionCount === 1 && root.playlist; height: visible ? implicitHeight : 0
        enabled: root.entries.length > 0
        onTriggered: root.exportRequested()
    }
    MenuRow {
        text: "Delete playlist"; iconName: "trash"; danger: true
        visible: root.selectionCount === 1 && root.playlist; height: visible ? implicitHeight : 0
        onTriggered: root.deleteRequested()
    }
}
