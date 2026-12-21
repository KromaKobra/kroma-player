import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.fill: look.palette.text
    focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
    pressed.fill: look.palette.accent
}
