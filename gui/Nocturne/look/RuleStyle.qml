import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.fill: look.palette.border
    pressed.fill: look.palette.accent
}
