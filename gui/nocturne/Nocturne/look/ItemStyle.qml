import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: "transparent"; ink: look.palette.text }
    hovered.fill: look.palette.controlHover
    checked.fill: look.palette.selection
    disabled.ink: look.palette.textTertiary
}
