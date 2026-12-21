import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.alpha(look.tokens.card, 0.72); border: look.palette.border; borderWidth: 1 }
    hovered.fill: look.palette.controlHover
    checked.border: look.palette.accent
    focused.border: look.palette.accent
}
