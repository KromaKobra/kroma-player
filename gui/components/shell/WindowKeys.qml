import QtQuick

// The shortcuts every window has. Back and Forward are the window's own, and undo is for
// all of them. A text box with the keyboard takes Ctrl+Z for its own typing. The search box
// and the pages by number are the main window's, which comes forward for them.
Item {
    id: keys
    property var shell                      // the DockShell
    property string windowId: "main"
    readonly property var editing: shell?.pages?.editing ?? null
    readonly property bool editsHere: !!editing?.panel && shell.windowOf(editing.panel) === windowId
    anchors.fill: parent
    z: -1

    Shortcut {
        sequence: "Escape"
        enabled: !!keys.shell?.carried
        onActivated: keys.shell.cancelDrag()
    }
    Shortcut {
        sequence: "Ctrl+S"
        enabled: keys.editsHere && !(keys.shell.pages.pages.lyrics?.editing && keys.shell.pages.pages.lyrics.activeFocus)
        onActivated: keys.editing.sheet.save()
    }
    Shortcut { sequence: "Alt+Up"; enabled: keys.editsHere && !!keys.editing.list; onActivated: keys.editing.step(-1) }
    Shortcut { sequence: "Alt+Down"; enabled: keys.editsHere && !!keys.editing.list; onActivated: keys.editing.step(1) }
    Shortcut {
        sequence: "Ctrl+Z"
        enabled: keys.shell?.undoStack.length > 0
        onActivated: keys.shell.undo()
    }
    Shortcut { sequence: "Alt+Left"; onActivated: keys.shell.pages.step(-1, keys.windowId) }
    Shortcut { sequence: "Alt+Right"; onActivated: keys.shell.pages.step(1, keys.windowId) }
    Shortcut { sequence: "Ctrl+F"; onActivated: keys.shell.commands.findRequested() }
    Shortcut { sequence: "Ctrl+I"; onActivated: keys.shell.commands.openDetails() }
    Instantiator {
        model: 6
        delegate: Shortcut {
            required property int index
            sequence: "Ctrl+" + (index + 1)
            onActivated: keys.shell.commands.selectTab(index)
        }
    }
    TapHandler {
        acceptedButtons: Qt.BackButton | Qt.ForwardButton
        onTapped: (point, button) => keys.shell.pages.step(button === Qt.BackButton ? -1 : 1, keys.windowId)
    }
}
