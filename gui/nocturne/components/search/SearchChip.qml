import QtQuick
import Nocturne

// One pill on the Search page: a kind tab ("Artists 2"), a filter ("BPM > 120
// ✕") or a recent search. They are one component because they are one idea —
// a short label that says what the list below is showing, pressed to change
// it — and looking alike is what lets a filter be read as easily as a tab.
Item {
    id: root

    property string text: ""
    // A quieter trailing figure: how many a kind tab would show.
    property string detail: ""
    property string iconName: ""
    // The one of several that is in force — a kind tab.
    property bool selected: false
    // Drawn in the accent whether or not it is one of several — a filter,
    // which is always in force while it exists.
    property bool engaged: false
    // Carries its own ✕, which removes it rather than pressing it.
    property bool removable: false
    // Something is wrong with it: a filter that contradicts another.
    property bool warning: false
    property string accessibleName: text + (detail !== "" ? ", " + detail : "")
    property int maxLabelWidth: 260

    signal clicked()
    signal removed()

    implicitHeight: 30
    implicitWidth: content.implicitWidth + 12 + (removable ? 6 : 12)

    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    Accessible.onPressAction: root.clicked()

    Keys.onReturnPressed: root.clicked()
    Keys.onEnterPressed: root.clicked()
    Keys.onSpacePressed: root.clicked()
    Keys.onDeletePressed: function (event) {
        if (root.removable) root.removed()
        else event.accepted = false
    }

    readonly property bool lit: selected || engaged
    readonly property color tint: warning ? Theme.warning : Theme.accent

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: root.lit || root.warning
               ? Theme.alpha(root.tint, body.containsMouse ? 0.24 : 0.16)
               : (body.containsMouse ? Theme.raised : Theme.sunken)
        border.width: 1
        border.color: root.activeFocus ? Theme.accent
                    : (root.lit || root.warning ? Theme.alpha(root.tint, 0.45) : Theme.line)

        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }

    MouseArea {
        id: body
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }

    Row {
        id: content
        x: 12
        anchors.verticalCenter: parent.verticalCenter
        spacing: 6

        Icon {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.iconName !== "" || root.warning
            name: root.warning ? "warning" : root.iconName
            size: 14
            color: root.warning ? Theme.warning : (root.lit ? Theme.text : Theme.faint)
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, root.maxLabelWidth)
            text: root.text
            elide: Text.ElideRight
            color: root.lit || root.warning || body.containsMouse ? Theme.text : Theme.dim
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzSmall
            font.weight: root.lit ? Font.DemiBold : Font.Medium
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.detail !== ""
            text: root.detail
            color: Theme.faint
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzSmall
        }

        // Inside the pill but its own target: pressing the label edits a
        // filter, and only this takes it away.
        Item {
            visible: root.removable
            anchors.verticalCenter: parent.verticalCenter
            width: 20
            height: 20

            Rectangle {
                anchors.fill: parent
                radius: 10
                color: Theme.alpha(Theme.text, cross.containsMouse ? 0.14 : 0)
            }
            Icon {
                anchors.centerIn: parent
                name: "x"
                size: 11
                strokeWidth: 2.2
                color: cross.containsMouse ? Theme.text : Theme.dim
            }
            MouseArea {
                id: cross
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.removed()
            }
        }
    }
}
