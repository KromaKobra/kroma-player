import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.alpha(look.palette.warning, 0.14); border: look.alpha(look.palette.warning, 0.38); borderWidth: 1 }
    hovered.fill: look.alpha(look.palette.warning, 0.22)
    focused.fill: look.alpha(look.palette.accent, 0.12)
    checked.fill: look.palette.selection
    pressed.fill: look.palette.selection
}
