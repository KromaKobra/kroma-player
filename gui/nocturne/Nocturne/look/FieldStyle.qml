import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.palette.control; border: look.palette.controlBorder; borderWidth: 1 }
    flat { fill: "transparent"; borderWidth: 0 }
    focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
    invalid { border: look.palette.error; borderWidth: look.metrics.focusWidth }
}
