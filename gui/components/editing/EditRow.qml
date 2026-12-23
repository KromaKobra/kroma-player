import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// One labelled row of an editor: a name, an optional hint under it, and beside them
// whatever is declared inside. Where there is no room beside the name it goes on top.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string label: ""
    property string hint: ""
    default property alias content: body.data

    // Where the inputs begin, for what a page puts under one. EntityChips has the same.
    readonly property bool stacked: width < 392
    readonly property int labelWidth: stacked ? 0 : 116

    implicitHeight: stacked ? labels.implicitHeight + theme.metrics.spacingTiny + body.implicitHeight
                            : Math.max(body.implicitHeight, labels.implicitHeight)

    Column {
        id: labels
        y: root.stacked ? 0 : Math.floor((root.height - height) / 2)
        width: root.stacked ? root.width : root.labelWidth - theme.metrics.spacing
        spacing: 2

        C.Label {
            width: parent.width
            text: root.label
            wrapMode: Text.WordWrap
            textStyle: "caption"
        }
        C.Label {
            width: parent.width
            text: root.hint
            visible: text !== ""
            wrapMode: Text.WordWrap
            textStyle: "hint"
            lineHeight: 1.2
        }
    }

    Item {
        id: body
        x: root.labelWidth
        y: root.stacked ? root.height - height : Math.round((root.height - height) / 2)
        width: root.width - x
        height: implicitHeight
        implicitHeight: childrenRect.height
    }
}
