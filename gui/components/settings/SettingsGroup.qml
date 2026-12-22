import QtQuick
import Quilt.Style as S

// A section of a settings page: a heading and what is under it, with a thin line
// between it and the section before.
SettingItem {
    id: root
    default property alias content: body.data
    // Always shown under the heading. For something that is wrong, or must be known.
    property alias description: heading.description
    // The first section that is showing has nothing above it to be parted from.
    readonly property bool first: Positioner.isFirstItem

    implicitHeight: column.y + column.implicitHeight

    S.Part {
        kind: S.Part.Rule
        theme: root.theme
        visible: !root.first
        width: parent.width
        height: 1
    }
    Column {
        id: column
        y: root.first ? 0 : root.theme.metrics.spacingLarge
        width: parent.width
        spacing: root.theme.metrics.spacingSmall
        SettingLabel {
            id: heading
            width: parent.width
            setting: root
            textStyle: "heading"
        }
        Column {
            id: body
            width: parent.width
        }
    }
}
