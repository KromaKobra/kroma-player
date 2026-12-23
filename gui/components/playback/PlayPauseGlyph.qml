import QtQuick
import QtQuick.Shapes
import Quilt.Style as S

// The icon on the play button: a triangle that splits into two bars when
// playback starts, and closes again when it stops.
Item {
    id: root

    property bool playing: false
    property color ink
    property real size: 16

    // 0 is play and 1 is pause. The spring runs a little past both.
    readonly property real progress: Math.max(-0.12, Math.min(1.12, _spring))
    property real _spring: playing ? 1 : 0
    Behavior on _spring {
        enabled: !S.Theme.reduceMotion
        SpringAnimation { spring: 6.7; damping: 0.42; epsilon: 0.005 }
    }

    // Both icons are the same eight points, on a 24-unit grid.
    readonly property var _play: [
        [[6, 4.6], [12.8, 8.4], [12.8, 15.6], [6, 19.4]],
        [[12.4, 8.2], [19.4, 12], [19.4, 12], [12.4, 15.8]]]
    readonly property var _pause: [
        [[6.4, 4.8], [9.2, 4.8], [9.2, 19.2], [6.4, 19.2]],
        [[14.8, 4.8], [17.6, 4.8], [17.6, 19.2], [14.8, 19.2]]]

    function _outlines(progress: real, scale: real): var {
        return _play.map((outline, i) => {
            const points = outline.map(([x, y], j) => {
                const [toX, toY] = _pause[i][j]
                return Qt.point((x + (toX - x) * progress) * scale, (y + (toY - y) * progress) * scale)
            })
            return [...points, points[0]]
        })
    }

    implicitWidth: size
    implicitHeight: size

    // In an item of its own, because a Shape sizes itself to what it draws and
    // would not stay centred.
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            fillColor: root.ink
            fillRule: ShapePath.WindingFill
            strokeColor: root.ink
            strokeWidth: 2.6 * root.size / 24
            joinStyle: ShapePath.RoundJoin
            capStyle: ShapePath.RoundCap
            PathMultiline { paths: root._outlines(root.progress, root.size / 24) }
        }
    }
}
