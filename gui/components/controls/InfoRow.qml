import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Label/value pair in the details panel. Hides itself when there is no value,
// so the panel never shows a column of blanks.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string label: ""
    property string value: ""
    property bool mono: false

    width: parent ? parent.width : 0
    height: visible ? Math.max(24, valueText.implicitHeight + 8) : 0
    visible: value !== "" && value !== "—"

    C.Label {
        id: labelText
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.topMargin: 4
        width: 74
        text: root.label
        textStyle: "meta"
    }

    C.Label {
        id: valueText
        anchors.left: labelText.right
        anchors.leftMargin: theme.metrics.spacingSmall
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.topMargin: 4
        text: root.value
        wrapMode: Text.WordWrap
        color: theme.palette.text
        textStyle: root.mono ? "fine" : "small"
    }
}
