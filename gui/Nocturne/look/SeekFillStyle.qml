import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.accent; fill2: look.palette.accent2 }
    flat { fill: look.alpha(look.palette.text, 0.62); fill2: look.alpha(look.palette.text, 0.62) }
    hovered { fill: look.palette.accent; fill2: look.palette.accent }
}
