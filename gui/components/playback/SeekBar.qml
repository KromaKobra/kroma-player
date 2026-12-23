import QtQuick
import QtQuick.Shapes
import QtQuick.Templates as T
import Quilt.Style as S

import App
import "SeekLine.js" as SeekLine

// Scrub bar: a line, straight or part of a circle, with a handle where the song
// is. SeekLine.js has the line itself, and everything here is drawn along it.
//
// While dragging, the displayed position comes from the drag rather than from
// the backend, so the handle does not fight position updates arriving at the
// player's tick rate.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property real position: 0
    property real duration: 0
    property bool interactive: true

    property real rise: 0               // how far the middle is above the ends
    property real amp: 21               // how tall a bar may be
    property real hang: 0               // how much of a bar is below the line: 0 stands on it, 1 hangs from it
    property real wall: 0               // 1 where the line runs into the window's sides, and the handle stays inside
    // "wave" drifts while `playing`. "bars" show `levels`, how loud the song is
    // along its length, from 0 to 1. Without any it is "straight".
    property string look: "straight"
    property bool playing: false
    property var levels: []

    signal seeked(real seconds)

    readonly property bool usable: interactive && duration > 0
    readonly property real fraction: duration > 0
                                     ? Math.min(1, Math.max(0, position / duration)) : 0
    property bool dragging: false
    property real dragFraction: 0
    readonly property real shownFraction: dragging ? dragFraction : fraction
    readonly property real shownPosition: dragging ? dragFraction * duration : position
    readonly property bool hot: (mouse.containsMouse || dragging) && usable

    // The line, and where in this item its ends are.
    readonly property var line: SeekLine.make(width, rise)
    readonly property real lineY: height - 8
    readonly property real reached: shownFraction * line.length

    implicitHeight: 16 + rise

    // The wave: how far it has drifted, and how much of it there is. It lies flat
    // while nothing plays, and with reduced motion it stands still.
    property real slide: 0
    property real strength: look === "wave" && playing ? 1 : 0
    Behavior on strength {
        enabled: !S.Theme.reduceMotion
        NumberAnimation { duration: 250 }
    }
    // As much as the bars let it: they sink into a line that is still flat there.
    readonly property real swing: strength * (1 - growth)
    function outAt(s: real): real { return swing * SeekLine.wave(s, reached, slide) }

    readonly property bool moving: look === "wave" && playing && usable && visible && !S.Theme.reduceMotion
                                   && Window.visibility !== Window.Hidden && Window.visibility !== Window.Minimized
    // Two thirds of a pixel at a time. What costs is redrawing the window, so a
    // FrameAnimation, at the screen's full rate, would take several times as much.
    Timer {
        property real last: 0
        interval: 42
        repeat: true
        running: root.moving
        onRunningChanged: last = Date.now()
        onTriggered: {
            const now = Date.now()
            root.slide = (root.slide + Math.min(100, now - last) * 0.0147) % SeekLine.WAVE
            last = now
        }
    }

    // The bars, which grow out of the line when the song's loudness arrives, and sink
    // back into it when they are not wanted any more. The loudness is gone by then, so
    // they are drawn from the last there was.
    readonly property bool barred: look === "bars" && levels.length > 0
    property real growth: barred ? 1 : 0
    Behavior on growth {
        NumberAnimation { duration: root.theme.motion.durationSlow; easing.type: root.theme.motion.easing }
    }
    property var _heights: []
    onLevelsChanged: _keep()
    Component.onCompleted: _keep()
    function _keep() {
        if (levels.length > 0)
            _heights = levels
    }
    readonly property var bars: growth > 0 ? SeekLine.bars(line, _heights, 5, amp * growth, hang) : []
    readonly property int _playedBars: Math.round(shownFraction * bars.length)

    // Let go of a drag without seeking: the song it was in is over.
    function cancel() {
        dragging = false
    }

    // Asks the theme what a groove looks like, and draws nothing itself.
    S.Part {
        id: groove
        name: "seekTrack"
        kind: S.Part.SliderTrack
        theme: S.ThemeScope.instance
        showFace: false
    }

    // What is drawn along the line, between two places across it. Whatever it shows is
    // drawn once, so a song that plays on or a wave that drifts moves things and
    // draws next to nothing anew.
    component Strip: Item {
        id: strip
        property real from
        property real to
        default property alias marks: sheet.data
        x: from
        y: -root.rise - 30
        width: Math.max(0, to - from)
        height: root.rise + 60
        clip: true
        Item { id: sheet; x: -strip.x; y: -strip.y }
    }

    component Stroke: Shape {
        property alias color: stroke.strokeColor
        property alias thickness: stroke.strokeWidth
        property alias path: data.path
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            id: stroke
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { id: data; path: root._whole }
        }
    }

    readonly property string _whole: SeekLine.path(line, 0, line.length)

    // Where one strip ends and the next begins, a little past a whole pixel: halfway
    // across a screen pixel, the two can round apart and leave a gap.
    function _edge(s: real): real { return Math.round(line.at(s).x) + 0.1 }

    // From the accent to its partner. A stroke has one colour, so the played line is
    // a row of strips, each too like the next to tell apart.
    readonly property int _pieces: 16
    readonly property real _piece: line.length / _pieces
    // At a part of the line, 0 to 1.
    function _colorAt(part: real): color {
        return Qt.tint(theme.palette.accent, theme.alpha(theme.palette.accent2, Math.min(1, part)))
    }

    // The wave rises from the line over its first 16 px and returns to it over its
    // last 20. Those two ends are drawn anew as it drifts.
    readonly property bool _wavy: swing > 0
    readonly property real _risen: Math.min(16, reached * 16 / 36)
    readonly property real _falling: Math.max(_risen, reached - 20)

    // The line, which is there as much as the bars are not.
    Item {
        objectName: "seekLine"
        y: root.lineY
        opacity: 1 - root.growth
        visible: opacity > 0

        Strip {
            from: handle.spot.x
            to: root.width + 10
            Stroke { color: groove.fill; thickness: 2.5 }
        }

        Strip {
            visible: root.reached > 0.5
            from: -10
            to: handle.spot.x

            // The glow: wider and wider, and fainter and fainter.
            Repeater {
                model: [[15, 0.035], [12, 0.045], [9, 0.06], [6.5, 0.09]]
                Stroke {
                    required property var modelData
                    thickness: modelData[0]
                    color: root.theme.alpha(root.theme.palette.accent, modelData[1])
                }
            }

            Strip {
                from: root._wavy ? root._edge(root._risen) : -10
                to: root._wavy ? root._edge(root._falling) : root.width + 10

                Repeater {
                    model: root._pieces
                    Strip {
                        id: piece
                        required property int index
                        readonly property real start: index * root._piece
                        from: index === 0 ? -10 : root._edge(start)
                        to: index === root._pieces - 1 ? root.width + 10 : root._edge(start + root._piece)
                        visible: root._edge(start) < handle.spot.x

                        Stroke {
                            color: root._colorAt((piece.index + 0.5) / root._pieces)
                            thickness: 3.5
                            path: !piece.visible ? "" : !root._wavy ? root._whole
                                : SeekLine.path(root.line, piece.start - SeekLine.WAVE - 8, piece.start + root._piece + 8,
                                                s => root.swing * SeekLine.swell(s), 4.8)
                            // Along the line: round the middle of the circle, or sideways.
                            transform: [
                                Translate { x: root._wavy && !root.line.radius ? root.slide : 0 },
                                Rotation {
                                    origin { x: root.width / 2; y: root.line.radius - root.rise }
                                    angle: root._wavy && root.line.radius ? root.slide / root.line.radius * 180 / Math.PI : 0
                                }
                            ]
                        }
                    }
                }
            }

            component WaveEnd: Strip {
                id: end
                property real start
                property real stop
                visible: root._wavy
                Stroke {
                    color: root._colorAt((end.start + end.stop) / 2 / root.line.length)
                    thickness: 3.5
                    path: root._wavy ? SeekLine.path(root.line, end.start, end.stop, root.outAt, 4.8) : ""
                }
            }
            WaveEnd {
                from: -10
                to: root._edge(root._risen)
                start: 0
                stop: Math.min(root.reached, root._risen + 6)
            }
            WaveEnd {
                from: root._edge(root._falling)
                to: root.width + 10
                start: Math.max(0, root._falling - 6)
                stop: root.reached
            }
        }
    }

    // The bars: those to come, and those played in a strip's colour each. Sunk, they are
    // a row of dots on the line, and go.
    Item {
        objectName: "seekBars"
        y: root.lineY
        opacity: Math.min(1, root.growth * 4)
        visible: opacity > 0

        Stroke {
            color: groove.fill
            thickness: 3
            path: SeekLine.marks(root.bars.slice(root._playedBars))
        }
        Repeater {
            model: root._pieces
            Stroke {
                required property int index
                color: root._colorAt((index + 0.5) / root._pieces)
                thickness: 3
                path: SeekLine.marks(root.bars.slice(
                    Math.round(index / root._pieces * root.bars.length),
                    Math.min(root._playedBars, Math.round((index + 1) / root._pieces * root.bars.length))))
            }
        }
    }

    S.Part {
        id: handle
        objectName: "seekHandle"
        name: "seekHandle"
        kind: S.Part.SliderThumb
        theme: S.ThemeScope.instance

        readonly property var spot: root.line.at(root.reached)
        visible: root.usable && root.growth < 1
        width: 15
        height: 15
        x: Math.max(-half * (1 - root.wall), Math.min(root.width - half * (1 + root.wall), spot.x - half))
        y: root.lineY + spot.y - half
        readonly property real half: width / 2
        property real swell: root.dragging ? 1.25 : root.hot ? 1.12 : 1
        Behavior on swell { NumberAnimation { duration: theme.motion.durationFast; easing.type: theme.motion.easing } }
        scale: swell * (1 - root.growth)
    }

    // In bars, a mark across them.
    Rectangle {
        id: mark
        objectName: "seekMark"
        readonly property real reach: 2 + (height - 4) * (1 - root.hang)    // above the line
        visible: root.usable && root.growth > 0
        width: root.hot ? 3 : 2
        height: root.amp + 3 + 2 * Math.abs(2 * root.hang - 1)
        radius: width / 2
        color: root.theme.palette.text
        x: handle.spot.x - width / 2
        y: root.lineY + handle.spot.y - reach
        transform: [
            Scale { origin.y: mark.reach; yScale: root.growth },
            Rotation {
                origin { x: root.hot ? 1.5 : 1; y: mark.reach }
                angle: Math.atan2(handle.spot.nx, -handle.spot.ny) * 180 / Math.PI
            }
        ]
    }

    // The time under the pointer, over the line there.
    Item {
        readonly property var spot: root.line.at((root.dragging ? root.dragFraction : mouse.part) * root.line.length)
        x: spot.x
        y: root.lineY + spot.y - (root.barred ? Math.max(8, mouse.above) : 8)

        S.ToolTip {
            objectName: "seekTip"
            visible: root.hot
            delay: 0
            closePolicy: T.Popup.NoAutoClose
            text: Fmt.duration((root.dragging ? root.dragFraction : mouse.part) * root.duration)
        }
    }

    MouseArea {
        id: mouse
        // Only a band along the line, which is what the mask below leaves of this.
        readonly property real above: root.amp * (1 - root.hang) + 4
        readonly property real below: root.hang > 0 ? root.amp * root.hang + 3 : 8
        property real part: 0

        function partAt(event) {
            return root.line.follow(event.x + x, event.y + y - root.lineY, above, below)
        }

        x: -6
        y: root.lineY - root.rise - above
        width: root.width + 12
        height: root.rise + above + below
        containmentMask: QtObject {
            function contains(point: point): bool {
                const away = root.line.away(point.x + mouse.x, point.y + mouse.y - root.lineY)
                return point.x >= 0 && point.x <= mouse.width && away <= mouse.above && away >= -mouse.below
            }
        }

        hoverEnabled: true
        enabled: root.usable
        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        preventStealing: true

        onPressed: function (event) {
            root.dragFraction = part = partAt(event)
            root.dragging = true
        }
        onPositionChanged: function (event) {
            part = partAt(event)
            if (root.dragging)
                root.dragFraction = part
        }
        onReleased: function (event) {
            if (!root.dragging)
                return
            root.dragging = false
            root.seeked(partAt(event) * root.duration)
        }
        onCanceled: root.cancel()
    }
}
