import QtQuick
import Quilt.Controls as C
import QtQuick.Controls

SettingRow {
    id: root
    property real value: 0
    property real minimum: 0
    property real maximum: 100
    property real step: 1
    property int decimals: 0
    property string suffix: ""
    signal committed(real value)
    controlWidth: 260
    Column {
        width: parent.width
        spacing: 2
        C.Label {
            text: slider.value.toFixed(root.decimals) + root.suffix
            textStyle: "bodyStrong"
        }
        C.Slider {
            id: slider
            width: parent.width
            height: 28
            from: root.minimum
            to: root.maximum
            stepSize: root.step
            value: root.value
            Accessible.name: root.label
            Accessible.description: root.description
            onEdited: value => root.committed(value)
        }
        Row {
            width: parent.width
            C.Label { width: parent.width / 2; text: root.minimum + root.suffix; color: theme.palette.textSecondary; textStyle: "fine"}
            C.Label { width: parent.width / 2; horizontalAlignment: Text.AlignRight; text: root.maximum + root.suffix; color: theme.palette.textSecondary; textStyle: "fine"}
        }
    }
}
