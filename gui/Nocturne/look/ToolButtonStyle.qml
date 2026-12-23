import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: "transparent"; ink: look.palette.textSecondary }
    hovered { fill: look.palette.controlHover; ink: look.palette.text }
    checked.ink: look.tokens.accentText
    focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
    pressed.scale: 0.9
    danger { fill: look.palette.danger; ink: look.palette.dangerInk }
}
