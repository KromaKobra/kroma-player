import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.accent; fill2: look.palette.accent2 }
    flat { fill: look.alpha(look.palette.text, 0.85); fill2: look.alpha(look.palette.text, 0.85) }
    hovered { fill: look.palette.accent; fill2: look.palette.accent }
}
