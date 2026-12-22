import QtQuick
import Quilt.Controls as C
import QtQuick.Controls

SettingRow {
    id: root
    property string text: ""
    property string placeholder: ""
    signal edited(string text)
    C.TextField {
        width: parent.width
        height: theme.metrics.controlHeight
        text: root.text
        placeholderText: root.placeholder
        live: true
        Accessible.name: root.label
        Accessible.description: root.description
        onEdited: value => root.edited(value)
    }
}
