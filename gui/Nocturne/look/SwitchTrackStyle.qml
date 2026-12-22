import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.fill: look.alpha(look.palette.text, 0.15)
    checked.fill: look.palette.accent
    focused { border: look.palette.text; borderWidth: look.metrics.focusWidth }
    pressed.fill: look.alpha(look.palette.text, 0.25)
    checkedPressed.fill: look.palette.accent
}
