import QtQuick

// The shortcuts every window has. Back and Forward are the window's own, and undo is for
// all of them. A text box with the keyboard takes Ctrl+Z for its own typing. The search box
// and the pages by number are the main window's, which comes forward for them.
Item {
    id: keys
    property var shell                      // the DockShell
    property string windowId: "main"
    anchors.fill: parent
    z: -1

    Shortcut {
        sequence: "Escape"
        enabled: !!keys.shell?.carried
        onActivated: keys.shell.cancelDrag()
    }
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
