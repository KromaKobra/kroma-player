import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: look.palette.accent; opacity: 0.7 }
}
