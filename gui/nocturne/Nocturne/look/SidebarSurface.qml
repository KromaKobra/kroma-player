import QtQuick
import Quilt.Style as S

// The window's AmbientCanvas already blurs the artwork. Let that shared
// wash show through instead of sampling and blurring it again per sidebar.
Rectangle {
    required property S.Look look

    gradient: Gradient {
        GradientStop {
            position: 0.0
            color: look.ambient ? look.alpha(look.tokens.panelFill, 0.50) : look.tokens.panelFill
        }
        GradientStop {
            position: 0.55
            color: look.ambient ? look.alpha(look.tokens.panelFill, 0.62) : look.tokens.panelFill
        }
        GradientStop {
            position: 1.0
            color: look.ambient ? look.alpha(look.tokens.panelFill, 0.76) : look.tokens.panelFill
        }
    }

    // A quiet reflection gives the material depth while the heavier tint
    // below keeps navigation and metadata readable in either colour mode.
    Rectangle {
        anchors.fill: parent
        visible: look.ambient
        gradient: Gradient {
            GradientStop { position: 0.0; color: look.alpha(look.palette.text, 0.035) }
            GradientStop { position: 0.45; color: look.alpha(look.palette.text, 0.01) }
            GradientStop { position: 1.0; color: look.alpha(look.palette.text, 0.0) }
        }
    }
}
