pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Back and Forward, for the title bar of any window. They are for the window they are in:
// they take back the last page change there, in whichever panel it was, or closing a panel.
Row {
    id: arrows
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    // What each arrow does, to go after its name (" to Queue"), or "" for nothing.
    property string backTo: ""
    property string forwardTo: ""
    signal stepRequested(int by)
    // For the list behind an arrow, to open under it.
    signal historyRequested(int by, Item arrow)
    spacing: theme.metrics.spacingTiny

    component Arrow: C.IconButton {
        id: arrow
        required property int by
        required property string word
        required property string keys
        required property string to
        iconName: by < 0 ? "chevron-left" : "chevron-right"
        tip: word + to + " (" + keys + ")"
        enabled: to !== ""
        // Pressed with either button, which also puts the tooltip away.
        down: pressed || other.pressed
        onClicked: arrows.stepRequested(by)
        Keys.onMenuPressed: arrows.historyRequested(by, arrow)
        MouseArea {
            id: other
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: arrows.historyRequested(arrow.by, arrow)
        }
    }
    Arrow {
        objectName: "navigationBackButton"
        by: -1; word: "Back"; keys: "Alt+Left"; to: arrows.backTo
    }
    Arrow {
        objectName: "navigationForwardButton"
        by: 1; word: "Forward"; keys: "Alt+Right"; to: arrows.forwardTo
    }
}
