import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: look.palette.control; border: look.palette.controlBorder; borderWidth: 1 }
    flat { fill: "transparent"; border: look.palette.border; borderWidth: 1 }
    hovered.fill: look.palette.controlHover
    checked { fill: look.palette.selection; border: look.palette.accent }
    focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
    pressed.fill: look.palette.selection
}
