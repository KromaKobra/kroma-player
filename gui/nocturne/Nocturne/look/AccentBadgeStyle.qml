import QtQuick
import Quilt.Style as S

// A small accent-edged pill: what kind of result a row is, a step's number.
S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.selection; border: look.alpha(look.palette.accent, 0.35); borderWidth: 1; ink: look.palette.textSecondary }
}
