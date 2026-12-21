import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: "transparent" }
    hovered.fill: look.alpha(look.palette.text, 0.045)
    focused.fill: look.alpha(look.palette.accent, 0.12)
    checked.fill: look.palette.selection
    pressed.fill: look.palette.selection
}
