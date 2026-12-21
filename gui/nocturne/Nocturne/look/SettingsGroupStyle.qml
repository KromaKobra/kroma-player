import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.radiusLg
    rest { fill: look.alpha(look.tokens.card, 0.85); border: look.tokens.borderSoft; borderWidth: 1 }
    checked.border: look.palette.accent
}
