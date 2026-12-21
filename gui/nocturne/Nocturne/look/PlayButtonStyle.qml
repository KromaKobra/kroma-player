import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.accent; fill2: look.palette.accent2; ink: look.palette.accentInk }
    hovered.scale: 1.06
    pressed.scale: 0.93
}
