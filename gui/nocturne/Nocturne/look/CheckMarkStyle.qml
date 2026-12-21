import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.ink: look.palette.accentInk
}
