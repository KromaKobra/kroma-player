import QtQuick
import Quilt.Style as S

// A best match above the search results: faintly raised at rest, so the row
// of them reads as a group before the pointer reaches one.
S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.alpha(look.palette.text, 0.045); border: "transparent"; borderWidth: 1 }
    hovered.fill: look.palette.controlHover
    focused.border: look.palette.accent
}
