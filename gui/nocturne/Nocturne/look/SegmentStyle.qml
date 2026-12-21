import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: "transparent"; ink: look.palette.textTertiary }
    hovered.ink: look.palette.textSecondary
    checked {
        fill: look.tokens.accentGlow
        border: look.palette.textSelection
        borderWidth: 1
        ink: look.palette.text
    }
    focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
}
