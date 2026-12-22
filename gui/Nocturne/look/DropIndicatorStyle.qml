import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: look.tokens.accentGlow; border: look.palette.accent; borderWidth: 1.5 }
}
