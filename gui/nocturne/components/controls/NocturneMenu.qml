import QtQuick
import QtQuick.Controls
import Nocturne

import App
// Popup chrome for every context menu in the interface.
Menu {
    id: root

    implicitWidth: 232
    padding: 6
    overlap: 0

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Appearance.reducedMotion ? 0 : Theme.fast }
            NumberAnimation { property: "scale"; from: Appearance.reducedMotion ? 1 : 0.96; to: 1; duration: Appearance.reducedMotion ? 0 : Theme.fast
                              easing.type: Theme.easing }
        }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Appearance.reducedMotion ? 0 : Theme.fast }
    }

    background: Rectangle {
        color: Theme.menuBg
        radius: Theme.radius
        border.width: 1
        border.color: Theme.lineHard
    }
}
