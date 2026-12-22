import QtQuick
import Quilt.Style as S

// A synced lyric line that seeks when clicked.
S.PartStyle {
    required property S.Look look

    radius: 4
    rest.fill: "transparent"
    hovered.fill: look.palette.selection
    focused.fill: look.palette.selection
    pressed.fill: look.alpha(look.palette.accent, 0.22)
}
