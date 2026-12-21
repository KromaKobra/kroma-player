import QtQuick
import Quilt.Style as S

// Quilt draws the label, shortcut and selection. Reserve the left edge for
// Kroma actions, which can carry either a themed glyph or a plugin image.
S.MenuItem {
    id: row
    property string iconName
    property url iconSource
    leftPadding: 38 + leadingWidth
    implicitWidth: Math.max(232, implicitContentWidth + leftPadding + rightPadding)

    S.Icon {
        theme: row.theme
        x: 11
        anchors.verticalCenter: parent.verticalCenter
        visible: !row.checked && row.iconSource.toString() === "" && name !== ""
        name: row.iconName
        size: 16
        color: !row.enabled ? theme.palette.textTertiary
             : row.styleName ? row.background.ink : row.highlighted ? theme.palette.text : theme.palette.textSecondary
    }
    Image {
        x: 11
        anchors.verticalCenter: parent.verticalCenter
        width: 16
        height: 16
        sourceSize: Qt.size(32, 32)
        source: row.iconSource
        fillMode: Image.PreserveAspectFit
        opacity: row.enabled ? 1 : 0.5
    }
}
