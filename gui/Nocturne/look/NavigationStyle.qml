import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 8
    rest.fill: "transparent"
    hovered.fill: look.alpha(look.palette.text, 0.05)
    checked.fill: look.alpha(look.palette.text, 0.09)
    pressed.fill: look.alpha(look.palette.text, 0.13)
    focused { border: look.palette.accent; borderWidth: 1 }
}
