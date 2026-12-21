import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.fill: look.palette.text
    checked.fill: look.palette.accentInk
}
