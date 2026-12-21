import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// A tick box with a label, a figure beside it, and a line of small print under
// it. Written for the import options card, where the list of what was found is
// also the control for what gets taken — so each row has to carry a count and a
// consequence as well as a name.
//
// It follows ToggleSwitch's discipline rather than Pill's: it never ticks
// itself. It draws the `checked` it is handed and says it was clicked, which is
// what lets a card cancel without an undo — nothing changed.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool checked: true
    // The thing being chosen, and how many of it there are. `detail` sits to
    // the right of the count, greyed, and is where the cost of the choice goes.
    property string label: ""
    property string count: ""
    property string detail: ""
    // Small print under the row. Empty hides the line rather than reserving it.
    property string hint: ""
    property bool enabledAction: true

    signal toggled(bool value)

    implicitHeight: Math.max(34, textColumn.implicitHeight + 10)
    implicitWidth: 300

    // An unticked row is still readable — it has to be, or it could not be
    // ticked back on — but it stops competing with the ones that are in.
    opacity: !root.enabledAction ? 0.45 : (root.checked ? 1 : 0.55)

    Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

    C.CheckBox {
        id: box
        anchors.left: parent.left
        anchors.top: parent.top
        checked: root.checked
        enabled: root.enabledAction
        Accessible.name: root.label
        onEdited: value => root.toggled(value)
    }

    Column {
        id: textColumn
        anchors.left: box.right
        anchors.leftMargin: theme.metrics.spacingSmall + 2
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1

        Row {
            spacing: theme.metrics.spacingSmall

            C.Label {
                text: root.label
                textStyle: "body"
                font.weight: Font.Medium
            }
            C.Label {
                text: root.count
                visible: text !== ""
                textStyle: "secondary"
                // Figures line up down the column only if they do not reflow
                // with the width of the word beside them.
                font.features: ({ "tnum": 1 })
            }
            C.Label {
                text: root.detail
                visible: text !== ""
                textStyle: "meta"
                anchors.verticalCenter: parent.verticalCenter
            }
        }

        C.Label {
            width: textColumn.width
            text: root.hint
            visible: text !== ""
            wrapMode: Text.WordWrap
            color: theme.palette.textTertiary
            textStyle: "fine"
        }
    }

    MouseArea {
        anchors.fill: parent
        anchors.leftMargin: box.width
        enabled: root.enabledAction
        cursorShape: Qt.PointingHandCursor
        onClicked: root.toggled(!root.checked)
    }
}
