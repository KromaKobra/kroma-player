import QtQuick
import Quilt.Controls as C
import Quilt.Style as S

// The name of a section of a menu. Not a row, so the keyboard goes past it, and not a
// separator, which Qt does not show at the top.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property string text
    implicitWidth: name.implicitWidth + 22
    implicitHeight: name.implicitHeight + 12
    C.Label {
        id: name
        x: 11; y: 8
        text: root.text
        color: theme.palette.textTertiary
        textStyle: "small"
        font.weight: Font.DemiBold
    }
}
