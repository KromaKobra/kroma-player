import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

import App
// The parent owns selection and persistence. A column beside the page when there
// is room for one, and a row above it when there is not.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property var tabs: []
    property var icons: ["settings", "volume-high", "mic", "library", "sparkle", "download", "info"]
    // The tab that is up, or -1 when none is, as during a search.
    property int currentIndex: 0
    property bool compact: false
    signal selected(int index)
    implicitHeight: compact ? theme.metrics.tabHeight : column.implicitHeight
    function ensureCurrentVisible() {
        var item = compact ? horizontalTabs.itemAt(currentIndex) : verticalTabs.itemAt(currentIndex)
        if (!item) return
        if (compact) flick.contentX = Math.max(0, Math.min(item.x, flick.contentWidth - flick.width))
        else flick.contentY = Math.max(0, Math.min(item.y, flick.contentHeight - flick.height))
    }
    onCurrentIndexChanged: Qt.callLater(ensureCurrentVisible)
    onCompactChanged: Qt.callLater(ensureCurrentVisible)
    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: root.compact ? row.implicitWidth : width
        contentHeight: root.compact ? height : column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: column
            width: parent.width
            spacing: 2
            visible: !root.compact
            Repeater {
                id: verticalTabs
                model: root.compact ? [] : root.tabs
                delegate: navItem
            }
        }
        Row {
            id: row
            spacing: 2
            visible: root.compact
            Repeater {
                id: horizontalTabs
                model: root.compact ? root.tabs : []
                delegate: navItem
            }
        }
    }
    WheelSteps {
        anchors.fill: parent
        onStepped: function(delta) {
            if (root.currentIndex < 0) return
            var next = Math.max(0, Math.min(root.tabs.length - 1, root.currentIndex + delta))
            if (next !== root.currentIndex) root.selected(next)
        }
    }
    Component {
        id: navItem
        C.Button {
            id: button
            required property int index
            required property var modelData
            width: root.compact ? title.implicitWidth + 24 : root.width
            height: root.compact ? root.theme.metrics.tabHeight : 40
            Accessible.name: modelData
            Accessible.role: Accessible.PageTab
            Accessible.selected: checked
            onClicked: root.selected(index)
            horizontalPadding: 12
            styleName: "settingsTab"
            checked: root.currentIndex === index
            contentItem: Item {
                S.Icon {
                    id: icon
                    theme: root.theme
                    visible: !root.compact
                    anchors.verticalCenter: parent.verticalCenter
                    name: root.icons[button.index] || "settings"
                    size: 18
                    color: button.checked ? root.theme.palette.accent : root.theme.palette.textSecondary
                }
                C.Label {
                    id: title
                    x: root.compact ? 0 : icon.width + 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: button.modelData
                    color: button.checked || button.hovered ? root.theme.palette.text : root.theme.palette.textSecondary
                    textStyle: "bodyStrong"
                }
            }
        }
    }
}
