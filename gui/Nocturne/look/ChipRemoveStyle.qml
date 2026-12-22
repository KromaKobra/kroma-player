import QtQuick
import Quilt.Style as S

// The small round × inside a removable chip.
S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: "transparent"; ink: look.palette.textSecondary }
    hovered { fill: look.alpha(look.palette.text, 0.14); ink: look.palette.text }
}
