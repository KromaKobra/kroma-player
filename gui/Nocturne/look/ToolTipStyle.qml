import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.controlRadius
    rest { fill: look.tokens.toolTip; border: look.tokens.borderStrong; borderWidth: 1 }
}
