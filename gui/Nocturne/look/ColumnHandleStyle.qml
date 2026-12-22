import QtQuick
import Quilt.Style as S

// The line between two track-list column headings, where a column is resized.
// Hidden until the pointer is over the header; firm over the handle itself.
S.PartStyle {
    required property S.Look look

    radius: 0
    rest.fill: "transparent"
    hovered.fill: look.alpha(look.palette.text, 0.14)
    pressed.fill: look.alpha(look.palette.text, 0.45)
}
