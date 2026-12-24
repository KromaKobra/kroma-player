import QtQuick
import Quilt.Controls as C
import App

// Keep the rail on the left on every platform. Quilt supplies the native
// move/resize gestures. The canvas extends behind the bar.
//
// Only for a window that draws its own frame, and it does not ask the window whether it
// does: on Windows native_window.py takes FramelessWindowHint off again, so Quilt's
// `frameless` is false there.
C.TitleBar {
    id: bar
    title: ""
    color: "transparent"
    buttonsOnLeft: false
    windowButtons: false    // WindowButtons, below, in their place

    // What goes beside the window buttons. `trailing` is taken by the two together.
    property alias tools: toolSlot.data
    readonly property real trailingWidth: right.width
    trailing: Row {
        id: right
        height: bar.height
        // Quilt keeps 12 px clear at the end of the bar. The last button reaches it.
        transform: Translate { x: 12 }
        Row {
            id: toolSlot
            anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            rightPadding: 8
        }
        WindowButtons {
            bar: bar
            height: bar.height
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
        for (const child of Window.contentItem.children) {
            if (child.objectName !== "resizeFrame") continue
            // Quilt hides it, and the rounded corners with it, when `frameless` is false.
            child.visible = Qt.binding(() => !bar.maximized)
            for (const grip of child.children)
                if (grip.edges !== undefined)
                    grip.containmentMask = gripMask.createObject(grip, { grip: grip })
        }
    }
}
