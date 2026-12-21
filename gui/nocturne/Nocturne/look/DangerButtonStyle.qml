import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.alpha(look.palette.error, 0.12); ink: look.palette.error; border: look.alpha(look.palette.error, 0.4); borderWidth: 1 }
    flat.fill: "transparent"
    hovered.fill: look.alpha(look.palette.error, 0.22)
    pressed.scale: 0.975
}
