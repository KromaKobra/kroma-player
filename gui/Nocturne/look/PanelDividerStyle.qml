import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    rest.fill: look.windowDividers ? "transparent" : (look.ambient ? look.palette.border : look.tokens.borderSoft)
}
