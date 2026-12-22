import QtQuick
import Quilt.Style as S

// A pill: a contributor, a search filter. Checked is a filter that is on;
// invalid, one that needs attention.
S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.palette.well; border: look.palette.border; borderWidth: 1; ink: look.palette.textSecondary }
    hovered { fill: look.palette.controlHover; ink: look.palette.text }
    checked { fill: look.alpha(look.palette.accent, 0.16); border: look.alpha(look.palette.accent, 0.45); ink: look.palette.text }
    checkedHovered.fill: look.alpha(look.palette.accent, 0.24)
    focused.border: look.palette.accent
    invalid { fill: look.alpha(look.palette.warning, 0.16); border: look.alpha(look.palette.warning, 0.45); ink: look.palette.text }
}
