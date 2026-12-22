import QtQuick
import Quilt.Controls as C

SettingRow {
    id: root
    property string text: ""
    property string placeholder: ""
    signal edited(string text)
    controlWidth: 300
    C.TextField {
        width: parent.width
        text: root.text
        placeholderText: root.placeholder
        live: true
        Accessible.name: root.label
        Accessible.description: root.info || root.description
        onEdited: value => root.edited(value)
    }
}
