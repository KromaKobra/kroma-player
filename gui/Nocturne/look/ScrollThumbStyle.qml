import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.fill: look.alpha(look.palette.text, 0.18)
    hovered.fill: look.alpha(look.palette.text, 0.34)
    pressed.fill: look.alpha(look.palette.text, 0.5)
}
