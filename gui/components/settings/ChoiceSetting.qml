import QtQuick
import Quilt.Controls as C

SettingRow {
    id: root
    property var options: []
    property int currentIndex: -1
    property bool segmented: false
    signal selected(int index)
    controlWidth: segmented ? 260 : 230
    C.SegmentedButton {
        objectName: "choiceSegments"
        visible: root.segmented
        width: parent.width
        model: root.segmented ? root.options : []
        value: root.options[root.currentIndex]
        Accessible.name: root.label
        Accessible.description: root.info || root.description
        onEdited: value => root.selected(root.options.indexOf(value))
    }
    C.ComboBox {
        visible: !root.segmented
        width: parent.width
        model: root.segmented ? [] : root.options
        value: root.options[root.currentIndex]
        Accessible.name: root.label
        Accessible.description: root.info || root.description
        onEdited: value => root.selected(root.options.indexOf(value))
    }
}
