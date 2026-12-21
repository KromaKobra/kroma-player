import QtQuick
import Quilt.Style as S

// The large faint glyph over an empty page or panel. Only its ink is drawn.
S.PartStyle {
    required property S.Look look

    rest { fill: "transparent"; ink: look.alpha(look.palette.text, 0.18) }
}
