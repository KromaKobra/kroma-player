import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.radiusLg
    rest { fill: "transparent" }
    hovered.fill: look.alpha(look.palette.text, 0.06)
    focused.fill: look.alpha(look.palette.accent, 0.12)
    checked.fill: look.palette.selection
    pressed.fill: look.palette.selection
}
