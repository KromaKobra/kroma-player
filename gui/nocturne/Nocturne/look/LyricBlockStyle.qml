import QtQuick
import Quilt.Style as S

// One line's span on the lyrics timeline. Every block is faintly visible, so
// the gaps between lines show; the current line is selected.
S.PartStyle {
    required property S.Look look

    radius: 0
    rest.fill: look.alpha(look.palette.text, 0.03)
    hovered.fill: look.alpha(look.palette.text, 0.07)
    checked.fill: look.palette.selection
}
