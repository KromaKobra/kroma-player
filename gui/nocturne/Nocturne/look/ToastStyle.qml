import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.tokens.toast; border: look.tokens.borderStrong; borderWidth: 1 }
    invalid.border: look.alpha(look.palette.error, 0.45)
}
