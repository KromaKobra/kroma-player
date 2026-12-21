pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S

S.PartStyle {
    id: style
    required property S.Look look

    property bool detail: false

    // DockArea also paints a canvas. Let the window's wash show through it.
    rest.fill: detail || look.drawCanvas ? look.palette.canvas : "transparent"
    painter: detail || look.drawCanvas ? backdrop : null
    readonly property Component backdrop: AmbientCanvas {
        urlString: style.detail ? parent?.artwork ?? "" : style.look.artwork.toString()
        intensity: style.detail ? 0.6 : style.look.ambient ? 1 : 0
        saturation: style.look.tokens.ambientSaturation
        brightness: style.look.tokens.ambientBrightness
        canvas: style.look.palette.canvas
    }
}
