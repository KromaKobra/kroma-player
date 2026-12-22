import QtQuick
import Quilt.Controls as C
import App

// Keep the rail on the left on every platform. Quilt supplies the window
// controls and native move/resize gestures. The canvas extends behind the bar.
C.TitleBar {
    id: bar
    title: ""
    color: "transparent"
    buttonsOnLeft: false

    // Quilt's window buttons expose clicked() for accessibility. Keep them
    // reachable from the keyboard, alongside the navigation controls.
    Keys.onPressed: event => {
        const button = bar.window.activeFocusItem
        if (button?.parent?.objectName === "windowButtons"
                && [Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter].includes(event.key)) {
            event.accepted = true
            if (!event.isAutoRepeat) button.clicked()
        }
    }

    // The frame lives above the entire window. Yield to a scrollbar thumb
    // where it overlaps a grip, just as the navigation divider does.
    readonly property Component gripMask: Component {
        QtObject {
            required property Item grip
            function contains(point: point): bool {
                return ScrollBarPriority.resizeContains(grip, point)
            }
        }
    }
    Component.onCompleted: {
        for (const child of children) {
            if (child.objectName === "windowButtons")
                for (const button of child.children) button.activeFocusOnTab = true
        }
        for (const child of Window.contentItem.children) {
            if (child.objectName !== "resizeFrame") continue
            for (const grip of child.children)
                if (grip.edges !== undefined)
                    grip.containmentMask = gripMask.createObject(grip, { grip: grip })
        }
    }
}
