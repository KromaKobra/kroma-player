import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: look.palette.raised; border: look.tokens.borderStrong; borderWidth: 1 }
}
