import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.controlRadius
    inset: 4
    rest { fill: "transparent"; ink: look.palette.textSecondary }
    hovered { fill: look.palette.rowHover; ink: look.palette.text }
    checked { fill: look.alpha(look.palette.text, 0.09); ink: look.palette.text }
    focused.fill: look.palette.selection
}
