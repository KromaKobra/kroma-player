import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.palette.accent; ink: look.palette.accentInk }
    hovered.fill: Qt.lighter(look.palette.accent, 1.14)
    focused { border: look.palette.text; borderWidth: look.metrics.focusWidth }
    pressed.scale: 0.975
}
