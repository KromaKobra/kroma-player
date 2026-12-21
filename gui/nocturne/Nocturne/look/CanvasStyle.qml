pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S

S.PartStyle {
    id: style
    required property S.Look look

    rest.fill: look.palette.canvas
    painter: Component { AmbientCanvas { look: style.look } }
}
