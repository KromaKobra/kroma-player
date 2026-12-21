import QtQuick
import Quilt.Style as S

// A boxed note inside a page or dialog, tinted with what it is about: the
// accent for information, the warning or error colour for trouble.
S.PartStyle {
    required property S.Look look
    property color tone: look.palette.accent
    property real edge: 0.4

    radius: look.metrics.radius
    rest { fill: look.alpha(tone, 0.10); border: look.alpha(tone, edge); borderWidth: 1 }
}
