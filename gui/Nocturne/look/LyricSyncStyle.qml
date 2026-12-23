import QtQuick
import Quilt.Style as S

// The button over lyrics that takes them back to the song. They show through it.
S.PartStyle {
    required property S.Look look
    readonly property color glass: Qt.tint(look.palette.raised, look.alpha(look.palette.accent, 0.30))

    radius: 999
    rest { fill: look.alpha(glass, 0.68); border: look.tokens.borderStrong; borderWidth: 1; ink: look.palette.text }
    hovered.fill: look.alpha(glass, 0.9)
    pressed { fill: glass; scale: 0.975 }
    focused { border: look.palette.accent; borderWidth: look.metrics.focusWidth }
}
