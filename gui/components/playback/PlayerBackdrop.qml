import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import Quilt.Style as S

// The player's background in the colours of a cover, with the cover itself at the
// left end, fading out under the title. Colours and cover change to the next
// song's over a moment.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property var colors: ({})       // `deep`, `mid` and `hot`, or empty for none
    property string hash: ""        // the cover's
    readonly property bool shown: !!colors.mid

    visible: shown
    clip: true
    opacity: shown ? 1 : 0
    Behavior on opacity {
        enabled: root.shown
        NumberAnimation { duration: root.theme.motion.durationSlow }
    }

    // The last colours there were. Without any, nothing here is seen.
    property color deep: "transparent"
    property color mid: "transparent"
    property color hot: "transparent"
    component Fade: ColorAnimation { duration: root.theme.motion.durationSlow }
    property bool _settled: false
    Behavior on deep { enabled: root._settled; Fade {} }
    Behavior on mid { enabled: root._settled; Fade {} }
    Behavior on hot { enabled: root._settled; Fade {} }
    onColorsChanged: _take()
    Component.onCompleted: { _take(); _turn() }
    function _take() {
        // Not `shown`, which may not have caught up yet.
        const some = !!colors.mid
        if (some) {
            deep = colors.deep
            mid = colors.mid
            hot = colors.hot
        }
        _settled = some
    }

    // Two pictures, so that one can fade out while the next fades in.
    property int _front: 0
    onHashChanged: _turn()
    function _turn() {
        const next = _front === 0 ? second : first
        next.hash = hash
        _front = 1 - _front
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: root.deep }
            GradientStop { position: 0.62; color: root.mid }
            GradientStop { position: 1; color: Qt.tint(root.mid, Qt.alpha(root.hot, 0.22)) }
        }
    }

    // A glow from above the right side: a circle, stretched to an ellipse.
    Shape {
        id: glow
        readonly property real across: root.width * 0.9
        readonly property real down: root.height * 1.8
        x: root.width * 0.78 - 50
        y: root.height * -0.4 - 50
        width: 100
        height: 100
        preferredRendererType: Shape.CurveRenderer
        transform: Scale { origin { x: 50; y: 50 } xScale: glow.across / 50; yScale: glow.down / 50 }
        ShapePath {
            strokeColor: "transparent"
            fillGradient: RadialGradient {
                centerX: 50; centerY: 50; centerRadius: 50
                focalX: 50; focalY: 50
                GradientStop { position: 0; color: Qt.alpha(root.hot, 0.62) }
                GradientStop { position: 0.62; color: Qt.alpha(root.hot, 0) }
            }
            PathRectangle { width: 100; height: 100 }
        }
    }

    // How much of the cover is there, from left to right.
    Rectangle {
        id: fade
        width: Math.round(root.height * 2.4)
        height: root.height
        visible: false
        layer.enabled: true
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.14; color: "white" }
            GradientStop { position: 0.34; color: Qt.alpha("white", 0.5) }
            GradientStop { position: 0.60; color: "transparent" }
        }
    }

    component Picture: Item {
        id: picture
        property string hash
        property bool front
        width: fade.width
        height: fade.height
        opacity: front && image.status === Image.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: root.theme.motion.durationSlow } }

        Image {
            id: image
            anchors.fill: parent
            source: picture.hash !== "" ? "image://cover/" + picture.hash : ""
            sourceSize { width: 512; height: 512 }
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            visible: false
        }
        MultiEffect {
            anchors.fill: parent
            source: image
            autoPaddingEnabled: false
            maskEnabled: true
            maskSource: fade
            // As in CoverArt.qml: without the spread a mask is a hard cut.
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
    }
    Picture { id: first; front: root._front === 0 }
    Picture { id: second; front: root._front === 1 }
}
