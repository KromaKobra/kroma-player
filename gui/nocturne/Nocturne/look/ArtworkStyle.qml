import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.radiusLg
    rest { fill: "transparent" }
}
