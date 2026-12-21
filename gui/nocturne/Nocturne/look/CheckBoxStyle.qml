import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest { fill: "transparent"; border: look.tokens.borderStrong; borderWidth: 1 }
    checked { fill: look.palette.accent; border: look.palette.accent }
    focused { border: look.palette.text; borderWidth: look.metrics.focusWidth }
}
