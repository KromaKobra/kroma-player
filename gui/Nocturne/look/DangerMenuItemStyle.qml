import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.controlRadius
    rest { fill: "transparent"; ink: look.palette.error }
    hovered.fill: look.alpha(look.palette.error, 0.12)
}
