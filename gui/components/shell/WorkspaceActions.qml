pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import QtQuick.Controls
import "../controls"
import "../dialogs"
import "../docking"
import "../docking/Panels.js" as Panels
import "../docking/Workspace.js" as Workspace

// The menu behind the title bar's workspace button, and the dialogs it leads to: the
// layouts to choose from, a new panel, and the workspaces. `workspace` is the DockShell,
// which does the work.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    required property var workspace
    readonly property var workspaces: workspace.workspaces
    readonly property bool isOwn: workspace.workspaceId !== "" && !workspaces.isBuiltIn(workspace.workspaceId)

    function open(anchor) { menu.popup(anchor, anchor.width - menu.width, anchor.height) }

    component Line: MenuSeparator {
        padding: 0; topPadding: 4; bottomPadding: 4
        contentItem: Rectangle { implicitHeight: 1; color: theme.palette.border }
    }

    S.Menu {
        id: menu
        objectName: "workspaceMenu"

        // Read as it opens, so the window is not compared with anything until then.
        property bool unsaved: false
        property bool hasLeft: false
        property bool chosen: false
        onAboutToShow: {
            chosen = false
            unsaved = root.workspace.unsaved()
            hasLeft = root.workspace.leftUnsaved() !== null
            room = Panels.shapes.map(shape => root.workspace.fits(shape.id))
            roomToAdd = root.workspace.roomToAdd()
            add.refresh()
        }
        property var room: []           // whether there is, for each of the layouts
        property bool roomToAdd: false
        // A menu hands the keyboard back to whatever had it, which is the button
        // that opened it. The space bar should pause, not open the menu again.
        onClosed: if (chosen) Qt.callLater(root.workspace.takeKeys)

        Instantiator {
            model: Panels.shapes
            delegate: ActionMenuItem {
                required property var modelData
                required property int index
                objectName: "layout_" + modelData.id
                text: modelData.name
                iconName: modelData.icon
                enabled: menu.room[index] ?? false
                shortcutText: enabled ? "" : "No room"
                Accessible.description: shortcutText
                onTriggered: {
                    menu.chosen = true
                    root.workspace.shape(modelData.id)
                }
            }
            onObjectAdded: (index, row) => menu.insertItem(index, row)
            onObjectRemoved: (index, row) => menu.removeItem(row)
        }
        PagesMenu {
            id: add
            objectName: "addPanelMenu"
            title: "Add panel"
            shell: root.workspace
            enabled: menu.roomToAdd
            listed: page => !root.workspace.panelOf(page)
            onChosen: page => {
                menu.chosen = true
                root.workspace.add(Workspace.routeTo(page))
            }
        }
        Line { id: divide }
        Instantiator {
            model: root.workspaces.all
            delegate: ActionMenuItem {
                required property var modelData
                readonly property bool current: modelData.id === root.workspace.workspaceId
                objectName: "workspace_" + modelData.id
                text: modelData.name
                iconName: current ? "check" : ""
                shortcutText: current && menu.unsaved ? "changed" : ""
                Accessible.name: text + (current ? menu.unsaved ? ", current, changed" : ", current" : "")
                onTriggered: {
                    menu.chosen = true
                    root.workspace.openWorkspace(modelData.id)
                }
            }
            // The layouts above may be there already, or not yet.
            onObjectAdded: (index, row) => {
                let at = 0
                while (menu.itemAt(at) !== divide) ++at
                menu.insertItem(at + 1 + index, row)
            }
            onObjectRemoved: (index, row) => menu.removeItem(row)
        }
        Line { }
        S.MenuItem {
            text: "Back to unsaved layout"
            visible: menu.hasLeft
            height: visible ? implicitHeight : 0
            onTriggered: {
                menu.chosen = true
                root.workspace.reopenUnsaved()
            }
        }
        S.MenuItem {
            text: "Save as new workspace…"
            onTriggered: nameDialog.ask("save", "", "Save workspace", "Save", "")
        }
        S.MenuItem {
            text: "Update “" + root.workspace.workspaceName + "”…"
            visible: root.isOwn
            height: visible ? implicitHeight : 0
            onTriggered: {
                confirmUpdate.subject = root.workspace.workspaceId
                confirmUpdate.name = root.workspace.workspaceName
                confirmUpdate.open()
            }
        }
        S.MenuItem {
            text: "Manage workspaces…"
            onTriggered: manager.open()
        }
        Line { }
        S.MenuItem {
            text: "Undo layout change"
            shortcutText: "Ctrl+Z"
            enabled: root.workspace.undoStack.length > 0
            onTriggered: root.workspace.undo()
        }
        S.MenuItem { text: "Reset layout"; onTriggered: root.workspace.reset() }
    }
    WorkspacesDialog {
        id: manager
        objectName: "workspacesDialog"
        workspaces: root.workspaces
        currentId: root.workspace.workspaceId
        onOpenRequested: id => {
            if (root.workspace.openWorkspace(id)) close()
        }
        onClosed: Qt.callLater(root.workspace.takeKeys)
        onRenameRequested: (id, name) => nameDialog.ask("rename", id, "Rename workspace", "Rename", name)
        onDuplicateRequested: id => nameDialog.ask("duplicate", id, "Duplicate workspace", "Duplicate",
                                                   root.workspaces.copyName(id))
        onDeleteRequested: (id, name) => {
            confirmDelete.subject = id
            confirmDelete.name = name
            confirmDelete.open()
        }
    }

    NameDialog {
        id: nameDialog
        objectName: "workspaceNameDialog"
        property string job: ""
        property string subject: ""
        function ask(what, id, heading, action, name) {
            job = what
            subject = id
            openFor(heading, action, "panel", "Workspace name", name)
        }
        // A name that is taken is refused here. Replacing a workspace is only
        // ever done by Update, which names the one it replaces.
        problem: name => root.workspaces.problem(name, nameDialog.job === "rename" ? nameDialog.subject : "")
        onSubmitted: name => {
            if (job === "rename") root.workspaces.rename(subject, name)
            else if (job === "duplicate") root.workspaces.duplicate(subject, name)
            else root.workspace.saveWorkspace(name)
        }
    }

    ConfirmDialog {
        id: confirmUpdate
        objectName: "updateWorkspaceDialog"
        property string subject: ""
        property string name: ""
        title: "Update this workspace?"
        body: "“" + name + "” will open the way the window is arranged now. "
              + "Its previous arrangement is not kept."
        confirmText: "Update"
        onConfirmed: root.workspace.updateWorkspace(subject)
    }
    ConfirmDialog {
        id: confirmDelete
        objectName: "deleteWorkspaceDialog"
        property string subject: ""
        property string name: ""
        title: "Delete this workspace?"
        body: "“" + name + "” will be removed. Your window stays as it is."
        confirmText: "Delete"
        danger: true
        onConfirmed: root.workspace.removeWorkspace(subject)
    }
}
