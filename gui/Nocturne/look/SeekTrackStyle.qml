import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.alpha(look.palette.text, 0.2) }
}
