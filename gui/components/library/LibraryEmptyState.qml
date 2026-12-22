import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../controls"

Column {
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property string iconName: ""
    property string title: ""
    property string description: ""
    width: Math.min(320, parent.width)
    spacing: theme.metrics.spacing
    EmptyGlyph {
        anchors.horizontalCenter: parent.horizontalCenter
        name: parent.iconName
        size: 40
    }
    C.Label {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: parent.title
        color: theme.palette.textSecondary
        textStyle: "subheading"
        font.weight: Font.DemiBold
    }
    C.Label {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: parent.description
        textStyle: "meta"
    }
}
