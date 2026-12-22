import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../controls"

// What the Search page says when it has no rows to show: a glyph, a sentence,
// an optional second one, and whatever the page offers to do about it —
// declared inside, and stacked under the words.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string iconName: "search"
    property string title: ""
    property string description: ""
    default property alias actions: actionColumn.data

    width: Math.min(460, parent ? parent.width - 2 * theme.metrics.spacingHuge : 460)
    spacing: theme.metrics.spacingSmall

    EmptyGlyph {
        anchors.horizontalCenter: parent.horizontalCenter
        name: root.iconName
    }

    Item { width: 1; height: 2 }

    C.Label {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
        text: root.title
        color: theme.palette.textSecondary
        textStyle: "subheading"
        font.weight: Font.DemiBold
    }

    C.Label {
        width: parent.width
        visible: text !== ""
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        maximumLineCount: 4
        elide: Text.ElideRight
        text: root.description
        textStyle: "meta"
    }

    Item { width: 1; height: actionColumn.children.length > 0 ? theme.metrics.spacingSmall : 0 }

    Column {
        id: actionColumn
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: theme.metrics.spacingSmall
    }
}
