import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.alpha(look.palette.text, 0.07); ink: look.palette.text }
    hovered.fill: look.palette.controlHover
    pressed.fill: look.palette.selection
    focused { border: look.palette.accent; borderWidth: look.metrics.focusWidth }
}
