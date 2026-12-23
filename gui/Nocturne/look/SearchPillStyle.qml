pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes
import Quilt.Style as S

// The search box in the title bar, in glass. It is nearly clear, so it is mostly its rim:
// one pixel, lit at the top and more weakly at the bottom. `checked` is an open box. The two
// lights slide past each other as it opens.
S.PartStyle {
    id: style
    required property S.Look look

    radius: 999
    rest { fill: look.tokens.glass; fill2: look.tokens.glassEnd; border: look.tokens.glassRim; borderWidth: 1 }
    hovered { fill: look.tokens.glassHover; fill2: look.tokens.glassHoverEnd }
    focused {
        fill: look.tokens.glassHover; fill2: look.tokens.glassHoverEnd
        border: look.alpha(look.palette.focus, 0.72)
    }

    painter: Component {
        Item {
            id: glass
            readonly property S.Part host: parent as S.Part
            readonly property bool focused: host?.focused ?? false

            // How far along the box the light at the top is.
            property real shine: host?.checked ? 0.8 : 0.2
            Behavior on shine {
                NumberAnimation { duration: glass.host?.theme.motion.durationSlow ?? 0; easing.type: Easing.OutQuint }
            }

            // The glow round it while it has the keyboard.
            Rectangle {
                anchors { fill: parent; margins: -3 }
                radius: height / 2
                color: "transparent"
                border { width: 3; color: style.look.alpha(style.look.palette.focus, 0.2) }
                opacity: glass.focused ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: glass.host?.theme.motion.durationFast ?? 0 } }
            }

            // The rim, filled with a light that is wide and flat, so that it follows the end
            // of the box round for a little and is gone before the far side.
            //
            // Moving it is all in the transform, and dimming it all in the opacity. Without a
            // graphics card Qt forgets the transform when the gradient changes after it.
            component Light: Shape {
                id: light
                required property real at           // along the box
                required property real edge         // the top or the bottom
                required property real reach        // up and down from there
                required property color tone
                readonly property color solid: Qt.alpha(tone, 1)
                anchors.fill: parent
                opacity: tone.a
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: "transparent"
                    fillRule: ShapePath.OddEvenFill
                    fillGradient: RadialGradient {
                        centerRadius: 70
                        GradientStop { position: 0; color: light.solid }
                        GradientStop { position: 1; color: Qt.alpha(light.solid, 0) }
                    }
                    fillTransform: PlanarTransform.fromAffineMatrix(1, 0, 0, light.reach / 70, light.at, light.edge)
                    PathRectangle { width: light.width; height: light.height; radius: height / 2 }
                    PathRectangle { x: 1; y: 1; width: light.width - 2; height: light.height - 2; radius: height / 2 }
                }
            }
            Light {
                at: glass.width * glass.shine; edge: 0; reach: 20
                tone: glass.focused ? style.look.tokens.glassLightFocus : style.look.tokens.glassLight
            }
            Light {
                at: glass.width * (1 - glass.shine); edge: glass.height; reach: 18
                tone: style.look.tokens.glassLightFar
            }
        }
    }
}
