import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest.fill: "transparent"
    hovered.fill: look.alpha(look.palette.text, 0.04)
    checked.fill: look.palette.selection
    pressed.fill: look.palette.controlHover
    focused { border: look.palette.accent; borderWidth: 1 }
}
