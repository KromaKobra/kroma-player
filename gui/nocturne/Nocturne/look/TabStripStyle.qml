import QtQuick
import Quilt.Style as S

S.PartStyle {
    required property S.Look look

    radius: 0
    edge: Qt.BottomEdge
    edgeWidth: 1
    rest.fill: look.tokens.borderSoft
}
