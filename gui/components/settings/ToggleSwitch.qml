import QtQuick
import Quilt.Controls as C

SettingRow {
    id: root
    property bool checked: false
    signal toggled(bool value)

    controlFirst: !trailing
    controlWidth: theme.metrics.switchWidth
    rowPadding: trailing ? 14 : 4
    onLabelClicked: control.activate()

    C.Switch {
        id: control
        checked: root.checked
        Accessible.name: root.label
        Accessible.description: root.info || root.description
        onEdited: value => root.toggled(value)
    }
}
