import QtQuick
import Quilt.Style as S

// An accent preset on the Appearance tab. The chosen one has a ring round it.
S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: "transparent"; border: "transparent"; borderWidth: 2; ink: look.palette.text }
    checked.border: look.palette.accent
    hovered.border: look.tokens.borderStrong
    focused.border: look.palette.text
    pressed.fill: look.palette.controlHover
}
