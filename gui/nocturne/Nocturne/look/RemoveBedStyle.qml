import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.metrics.radius
    rest { fill: look.tokens.removeBed; ink: look.tokens.removeBedInk }
}
