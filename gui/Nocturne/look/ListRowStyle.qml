import QtQuick
import Quilt.Style as S

// A row in a short list inside a dialog or popup: a playlist to add to, a
// workspace, a filter choice, a history entry. Shows only under the pointer.
S.PartStyle {
    required property S.Look look

    radius: look.metrics.controlRadius
    rest { fill: "transparent"; ink: look.palette.text }
    hovered.fill: look.palette.controlHover
    checked.fill: look.palette.controlHover
    focused.fill: look.alpha(look.palette.accent, 0.12)
    pressed.fill: look.palette.selection
}
