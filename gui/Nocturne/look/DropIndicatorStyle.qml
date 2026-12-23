import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: look.tokens.accentGlow; border: look.palette.accent; borderWidth: 1.5 }
    flat { fill: "transparent" }
    // Where nothing can go.
    disabled { fill: look.alpha(look.palette.text, 0.06); border: look.palette.border }
}
