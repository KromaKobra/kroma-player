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
    controlWidth: 176
    C.NumberField {
        objectName: "numberInput"
        width: parent.width
        minimum: root.minimum
        maximum: root.maximum
        step: root.step
        decimals: root.decimals
        integer: root.decimals === 0
        value: root.value
        suffix: root.suffix
        steppers: true
        Accessible.name: root.label
        Accessible.description: (root.info || root.description) + " Range: " + minimum + " to " + maximum
        onEdited: value => root.committed(value)
    }
}
