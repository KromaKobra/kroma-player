import QtQuick

// The window's AmbientCanvas already blurs the artwork. Let that shared
// wash show through instead of sampling and blurring it again per sidebar.
Rectangle {
    required property bool ambient
    required property color panelFill
    required property color ink

    gradient: Gradient {
        GradientStop {
            position: 0.0
            color: ambient ? Qt.alpha(panelFill, 0.50) : panelFill
        }
        GradientStop {
            position: 0.55
            color: ambient ? Qt.alpha(panelFill, 0.62) : panelFill
        }
        GradientStop {
            position: 1.0
            color: ambient ? Qt.alpha(panelFill, 0.76) : panelFill
        }
    }

    // A quiet reflection gives the material depth while the heavier tint
    // below keeps navigation and metadata readable in either colour mode.
    Rectangle {
        anchors.fill: parent
        visible: ambient
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.alpha(ink, 0.035) }
            GradientStop { position: 0.45; color: Qt.alpha(ink, 0.01) }
            GradientStop { position: 1.0; color: Qt.alpha(ink, 0.0) }
        }
    }
}
