import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 0
    rest { fill: look.alpha(look.tokens.playerBar, 0.94) }
}
