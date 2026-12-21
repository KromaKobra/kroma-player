import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: look.radiusLg
    rest { fill: look.tokens.dialog; border: look.tokens.borderStrong; borderWidth: 1 }
}
