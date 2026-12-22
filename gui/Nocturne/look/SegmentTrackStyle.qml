import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.control; border: look.palette.controlBorder; borderWidth: 1 }
    focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
}
