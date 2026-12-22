import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.warning; ink: look.tokens.warningInk; border: look.palette.canvas; borderWidth: 2 }
}
