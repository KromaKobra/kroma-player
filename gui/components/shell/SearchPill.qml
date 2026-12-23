pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// The search box in the main window’s title bar. It is small until it has the keyboard or
// something in it, and then opens to the right as far as `room` lets it.
Item {
    id: pill
    objectName: "searchPill"
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property real room: openWidth
    property string placeholder
    property alias text: field.text
    signal edited(string text)
    signal accepted(string text)

    readonly property bool open: field.activeFocus || field.length > 0
    readonly property real restWidth: 168
    readonly property real openWidth: 420
    // From 0 to 1. The width follows it, so that only opening is animated: the box keeps up
    // with the window and the sidebar as they are resized.
    property real opening: 0
    readonly property real most: Math.max(120, Math.min(openWidth, room))
    readonly property real least: Math.min(restWidth, most)
    width: Math.round(least + (most - least) * opening)
    height: 34

    function takeKeys() { field.forceActiveFocus(); field.selectAll() }

    states: State {
        name: "open"
        when: pill.open
        PropertyChanges { pill.opening: 1 }
    }
    transitions: [
        Transition {
            to: "open"
            NumberAnimation { property: "opening"; duration: pill.theme.motion.durationSlow; easing.type: Easing.OutQuint }
        },
        Transition {
            from: "open"
            NumberAnimation { property: "opening"; duration: pill.theme.motion.durationSlow * 0.7; easing.type: Easing.OutCubic }
        }
    ]

    S.Part {
        anchors.fill: parent
        kind: S.Part.Field
        name: "searchPill"
        theme: pill.theme
        hovered: hover.hovered
        focused: field.activeFocus
        checked: pill.open
    }
    HoverHandler { id: hover }
    // The ends of the box, which the field stops short of.
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.IBeamCursor
        onPressed: field.forceActiveFocus(Qt.MouseFocusReason)
    }

    C.TextField {
        id: field
        objectName: "globalSearchField"
        // Quilt's magnifier takes this colour, which is too faint on glass.
        S.ThemeScope.overrides: ({ textTertiary: pill.theme.palette.textSecondary })
        anchors { fill: parent; leftMargin: 2; rightMargin: 6 }
        leftPadding: 36
        flat: true
        search: true
        live: true
        Accessible.name: "Search music"
        placeholderText: pill.open ? pill.placeholder : "Search"
        onEdited: text => pill.edited(text)
        onAccepted: pill.accepted(text)
    }
}
