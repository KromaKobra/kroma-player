import QtQuick
import Quilt.Style as S

// The handle on the seek bar: a white dot in a ring, of the accent if there is one
// that white stands out from.
S.PartStyle {
    required property S.Look look

    radius: 999
    rest { fill: look.tokens.imageInk; border: look.tokens.handleRing; borderWidth: 3 }
}
