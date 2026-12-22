import QtQuick
import Quilt.Controls as C

SettingRow {
    id: root
    property string path: ""
    property string placeholder: "No folder selected"
    property string actionText: "Choose…"
    property string secondaryText: ""
    signal requested()
    signal secondaryRequested()
    controlWidth: 480
    Column {
        width: parent.width
        spacing: theme.metrics.spacingSmall
        C.TextField {
            width: parent.width
            text: root.path
            placeholderText: root.placeholder
            readOnly: true
            leftPadding: 0      // read-only, it has no frame to stand clear of
            Accessible.name: root.label
            Accessible.description: root.info || root.description
        }
        Flow {
            width: parent.width
            spacing: theme.metrics.spacingSmall
            C.Button { text: root.actionText; onClicked: root.requested() }
            C.Button { text: root.secondaryText; visible: text !== ""; onClicked: root.secondaryRequested() }
        }
    }
}
