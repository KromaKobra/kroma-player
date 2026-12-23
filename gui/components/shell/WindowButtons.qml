pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Templates as T
import Quilt.Style as S

// Minimize, maximize and close. Each is as tall as the title bar and close reaches the
// corner of the window, so that a maximized window closes with the pointer thrown there.
Row {
    id: buttons
    objectName: "windowControls"
    // The C.TitleBar these are for.
    required property var bar

    component WindowButton: T.AbstractButton {
        id: button
        required property string glyph
        required property string tip
        property bool danger: false

        width: 36
        height: buttons.height
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        Accessible.name: tip
        Keys.onPressed: event => {
            if (![Qt.Key_Return, Qt.Key_Enter].includes(event.key)) return
            event.accepted = true
            if (!event.isAutoRepeat) button.click()
        }

        contentItem: Item {
            S.Part {
                id: face
                anchors.centerIn: parent
                width: 32; height: 32
                kind: S.Part.ToolButton
                theme: S.ThemeScope.instance
                hovered: button.hovered
                pressed: button.down
                focused: button.visualFocus
                focusRing: true
                danger: button.danger
            }
            S.Icon {
                anchors.centerIn: parent
                theme: S.ThemeScope.instance
                name: button.glyph
                size: 15
                strokeWidth: 1.15
                scale: face.squish
                color: face.ink
            }
        }
        S.Tip { text: button.tip; shown: button.hovered; pressed: button.down }
    }

    WindowButton {
        glyph: "minimize"; tip: "Minimize"
        onClicked: buttons.bar.window.showMinimized()
    }
    WindowButton {
        glyph: buttons.bar.maximized ? "restore" : "maximize"
        tip: buttons.bar.maximized ? "Restore" : "Maximize"
        onClicked: buttons.bar.toggleMaximized()
    }
    WindowButton {
        glyph: "close"; tip: "Close"
        danger: true
        // Its circle stays as far from the last one as that is from the first.
        width: 44; rightPadding: 8
        onClicked: buttons.bar.window.close()
    }
}
