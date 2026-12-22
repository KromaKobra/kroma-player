import QtQuick
import Quilt.Controls as C
import QtQuick.Controls

SettingRow {
    id: root
    property string path: ""
    property string placeholder: "No folder selected"
    property string actionText: "Choose…"
    property string secondaryText: ""
    signal requested()
    signal secondaryRequested()
    stacked: true
    Column {
        width: parent.width
        spacing: 8
        C.TextField {
            width: parent.width
            height: theme.metrics.controlHeight
            text: root.path
            placeholderText: root.placeholder
            readOnly: true
            Accessible.name: root.label
        }
        Flow {
            width: parent.width
            spacing: 8
            C.Button { text: root.actionText; onClicked: root.requested() }
            C.Button { text: root.secondaryText; visible: text !== ""; onClicked: root.secondaryRequested() }
        }
    }
}
