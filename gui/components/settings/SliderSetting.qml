import QtQuick
import Quilt.Controls as C

SettingRow {
    id: root
    property real value: 0
    property real minimum: 0
    property real maximum: 100
    property real step: 1
    property int decimals: 0
    property string suffix: ""
    signal committed(real value)
    controlWidth: 320
    Item {
        width: parent.width
        height: theme.metrics.controlHeight
        C.Slider {
            id: slider
            width: parent.width - amount.width - root.gap
            height: parent.height
            from: root.minimum
            to: root.maximum
            stepSize: root.step
            value: root.value
            Accessible.name: root.label
            Accessible.description: root.info || root.description
            onEdited: value => root.committed(value)
        }
        C.Label {
            id: amount
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 64
            text: (slider.value > 0 && root.minimum < 0 ? "+" : "") + slider.value.toFixed(root.decimals) + root.suffix
            font.features: ({ "tnum": 1 })
            textStyle: "secondary"
        }
    }
}
