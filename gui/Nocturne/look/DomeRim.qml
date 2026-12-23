import QtQuick
import QtQuick.Shapes
import Quilt.Style as S

// The rim of a DomeStyle: a ring just inside the edge, `lit` at the top and
// fading to `dim`. A focused button shows its focus ring there instead.
Shape {
    id: rim
    readonly property S.Part host: parent as S.Part

    property color lit
    property color dim
    property real thickness: 1

    visible: !host?.focused
    preferredRendererType: Shape.CurveRenderer

    ShapePath {
        strokeColor: "transparent"
        fillRule: ShapePath.OddEvenFill
        fillGradient: LinearGradient {
            y1: 0
            y2: rim.height
            GradientStop { position: 0; color: rim.lit }
            GradientStop { position: 1; color: rim.dim }
        }
        PathRectangle {
            width: rim.width
            height: rim.height
            radius: Math.min(width, height) / 2
        }
        PathRectangle {
            x: rim.thickness
            y: rim.thickness
            width: rim.width - 2 * rim.thickness
            height: rim.height - 2 * rim.thickness
            radius: Math.min(width, height) / 2
        }
    }
}
