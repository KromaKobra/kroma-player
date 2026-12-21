import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// One pill on the Search page: a kind tab ("Artists 2"), a filter ("BPM > 120
// ✕") or a recent search. They are one component because they are one idea —
// a short label that says what the list below is showing, pressed to change
// it — and looking alike is what lets a filter be read as easily as a tab.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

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

    S.Part {
        id: face
        anchors.fill: parent
        name: "chip"
        kind: S.Part.Button
        theme: root.theme
        hovered: body.containsMouse
        checked: root.lit
        invalid: root.warning
        focused: root.activeFocus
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

        S.Icon {
            theme: S.ThemeScope.instance
            anchors.verticalCenter: parent.verticalCenter
            visible: root.iconName !== "" || root.warning
            name: root.warning ? "warning" : root.iconName
            size: 14
            color: root.warning ? theme.palette.warning : (root.lit ? theme.palette.text : theme.palette.textTertiary)
        }

        C.Label {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, root.maxLabelWidth)
            text: root.text
            elide: Text.ElideRight
            color: face.ink
            textStyle: "small"
            font.weight: root.lit ? Font.DemiBold : Font.Medium
        }

        C.Label {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.detail !== ""
            text: root.detail
            textStyle: "meta"
        }

        // Inside the pill but its own target: pressing the label edits a
        // filter, and only this takes it away.
        Item {
            visible: root.removable
            anchors.verticalCenter: parent.verticalCenter
            width: 20
            height: 20

            S.Part {
                id: crossFace
                anchors.fill: parent
                name: "chipRemove"
                kind: S.Part.ToolButton
                theme: root.theme
                hovered: cross.containsMouse
            }
            S.Icon {
                theme: S.ThemeScope.instance
                anchors.centerIn: parent
                name: "x"
                size: 11
                strokeWidth: 1.1
                color: crossFace.ink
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
