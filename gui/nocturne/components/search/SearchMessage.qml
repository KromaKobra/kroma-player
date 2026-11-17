import QtQuick
import Nocturne

// What the Search page says when it has no rows to show: a glyph, a sentence,
// an optional second one, and whatever the page offers to do about it —
// declared inside, and stacked under the words.
Column {
    id: root

    property string iconName: "search"
    property string title: ""
    property string description: ""
    default property alias actions: actionColumn.data

    width: Math.min(460, parent ? parent.width - 2 * Theme.gapXl : 460)
    spacing: Theme.gapSm

    Icon {
        anchors.horizontalCenter: parent.horizontalCenter
        name: root.iconName
        size: 34
        color: Theme.alpha(Theme.text, 0.18)
    }

    Item { width: 1; height: 2 }

    Text {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
        text: root.title
        color: Theme.dim
        font.family: Theme.displayFamily
        font.pixelSize: Theme.fzMed
        font.weight: Font.DemiBold
    }

    Text {
        width: parent.width
        visible: text !== ""
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        maximumLineCount: 4
        elide: Text.ElideRight
        text: root.description
        color: Theme.faint
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fzSmall
    }

    Item { width: 1; height: actionColumn.children.length > 0 ? Theme.gapSm : 0 }

    Column {
        id: actionColumn
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: Theme.gapSm
    }
}
