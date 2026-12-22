import QtQuick
import Quilt.Controls as C
import QtQuick.Controls

import App
SettingRow {
    id: root
    property string accessibleLabel: label
    property bool checked: false
    signal toggled(bool value)
    stacked: false
    controlWidth: 50
    C.Switch {
        checked: root.checked
        Accessible.name: root.accessibleLabel
        Accessible.description: root.description
        onEdited: value => root.toggled(value)
    }
}
