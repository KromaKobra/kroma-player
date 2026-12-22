import QtQuick
import Quilt.Style as S

// An accent preset on the Appearance tab. The chosen one is outlined.
S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: "transparent"; border: "transparent"; borderWidth: 1; ink: look.palette.text }
    checked.border: look.palette.accent
    focused.border: look.palette.accent
    pressed.fill: look.palette.controlHover
}
