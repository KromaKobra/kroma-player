import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.tokens.imageScrim; ink: look.tokens.imageInk }
    pressed.fill: Qt.darker(look.tokens.imageScrim, 1.2)
}
