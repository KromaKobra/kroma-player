import QtQuick
import Quilt.Controls as C

// The words of a setting: its name with the info button after it, then the few
// things that are always shown.
Column {
    id: root
    required property SettingItem setting
    property string textStyle: "bodyStrong"
    // Shown under the name whatever the listener does. Keep it for what must not
    // be missed.
    property string description: ""
    property alias labelItem: name

    spacing: 2

    Item {
        width: parent.width
        height: Math.max(name.implicitHeight, info.visible ? info.implicitHeight : 0)
        MarkedLabel {
            id: name
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, parent.width - (info.visible ? info.width + 4 : 0))
            plain: root.setting.label
            ranges: root.setting.searchResult ? root.setting.searchResult.label : []
            textStyle: root.textStyle
        }
        InfoButton {
            id: info
            visible: root.setting.info !== ""
            anchors.verticalCenter: parent.verticalCenter
            x: name.width + 4
            about: root.setting.label
            text: root.setting.info
        }
    }
    C.Label {
        width: parent.width
        visible: text !== ""
        text: root.description
        wrapMode: Text.WordWrap
        textStyle: "caption"
        lineHeight: 1.25
    }
    // Why a search found this, when what was typed is not in its name.
    MarkedLabel {
        readonly property var reason: root.setting.searchResult ? root.setting.searchResult.reason : null
        width: parent.width
        visible: reason !== null
        plain: reason ? reason.text : ""
        ranges: reason ? reason.ranges : []
        textStyle: "caption"
    }
}
