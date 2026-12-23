pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S

// A raised round button: a slight gradient, a thin rim that catches the light
// at the top, and a plain dark shadow. Pressing it sinks it into the panel.
S.PartStyle {
    id: style
    required property S.Look look

    property color faceTop
    property color faceBottom
    property color rimTop
    property color rimBottom
    property real rimWidth: 1
    property color ink
    property color ring: look.palette.focus
    // Above 1 the face gets lighter under the pointer, below 1 darker.
    property real hoverLight: 1.13

    readonly property S.Material dome: S.Material {
        fill: style.faceTop
        fill2: style.faceBottom
        gradientAngle: 180
        raiseA { y: 3; blur: 8; color: style.look.tokens.keyShadow }
        insetA { y: 2; blur: 5; color: style.look.tokens.keyInset }
    }

    radius: 999
    rest { material: style.dome; elevation: 1; ink: style.ink }
    hovered { fill: Qt.lighter(style.faceTop, style.hoverLight); fill2: Qt.lighter(style.faceBottom, style.hoverLight) }
    focused { border: style.ring; borderWidth: look.metrics.focusWidth }
    pressed.elevation: -0.7

    painter: Component {
        DomeRim {
            lit: style.rimTop
            dim: style.rimBottom
            thickness: style.rimWidth
        }
    }
}
