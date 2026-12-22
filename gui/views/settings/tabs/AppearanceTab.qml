import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../../components/controls"
import "../../../components/settings"

SettingsPane {
    id: pane
    title: "Appearance"
    description: "Your colours, your atmosphere, your interface."

    SettingsGroup {
        width: parent.width
        title: "Theme"
        description: "Choose a look, or follow your desktop’s light and dark schedule."
        keywords: "system dark light mode"
        Row {
            width: parent.width
            spacing: 10
            Repeater {
                model: Appearance.modeKeys
                delegate: C.Button {
                    id: themeCard
                    required property int index
                    required property string modelData
                    width: (parent.width - 20) / 3
                    height: 122
                    Accessible.name: Appearance.modeLabels[index] + " theme"
                    Accessible.role: Accessible.RadioButton
                    Accessible.checked: Appearance.themeMode === modelData
                    onClicked: Appearance.setMode(modelData)
                    background: Rectangle {
                        radius: theme.metrics.radius
                        color: Appearance.themeMode === themeCard.modelData ? theme.palette.selection : "transparent"
                        border.color: themeCard.visualFocus || Appearance.themeMode === themeCard.modelData ? theme.palette.accent : theme.palette.border
                        border.width: 2
                    }
                    contentItem: Item {
                        Rectangle {
                            x: 4; y: 4
                            width: parent.width - 8; height: 72
                            radius: 6
                            S.ThemeScope.dark: themeCard.modelData !== "light"
                            color: S.ThemeScope.instance.palette.canvas
                            Rectangle {
                                anchors.right: parent.right
                                width: parent.width / 2; height: parent.height
                                radius: 6
                                visible: themeCard.modelData === "system"
                                S.ThemeScope.dark: false
                                color: S.ThemeScope.instance.palette.canvas
                            }
                            Rectangle { x: 8; y: 10; width: parent.width * 0.23; height: 4; radius: 2; color: theme.palette.accent }
                            Rectangle { x: 8; y: 21; width: parent.width * 0.23; height: 3; radius: 1; color: S.ThemeScope.instance.palette.textTertiary }
                            Rectangle {
                                x: parent.width * 0.38; y: 10
                                width: parent.width * 0.54; height: 50; radius: 5
                                gradient: Gradient {
                                    GradientStop { position: 0; color: theme.palette.accent }
                                    GradientStop { position: 1; color: theme.palette.accent2 }
                                }
                            }
                        }
                        C.Label {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 87
                            text: (Appearance.themeMode === themeCard.modelData ? "✓  " : "") + Appearance.modeLabels[themeCard.index]
                            textStyle: "small"
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }
    }
    SettingsGroup {
        width: parent.width
        title: "Colour & atmosphere"
        ToggleSwitch {
            width: parent.width
            label: "Follow the artwork"
            description: "Match accents to the playing track’s cover. Your chosen colour is used when artwork is unavailable."
            checked: Appearance.followArtwork
            onToggled: function(value) { Appearance.followArtwork = value }
        }
        SettingRow {
            width: parent.width
            label: Appearance.followArtwork ? "Fallback colour" : "Accent colour"
            description: "Choose the colour used for buttons, selections and highlights."
            keywords: "color accent aurora ember bloom verdant ice gold"
            stacked: true
            Flow {
                width: parent.width
                spacing: 10
                Repeater {
                    model: Appearance.accentKeys
                    delegate: C.Button {
                        id: swatch
                        required property string modelData
                        width: 66; height: 66
                        Accessible.name: Appearance.accentLabel(modelData)
                        Accessible.role: Accessible.RadioButton
                        Accessible.checked: Appearance.accent === modelData
                        styleName: "swatch"
                        checked: Appearance.accent === modelData
                        onClicked: Appearance.setAccent(modelData)
                        contentItem: Column {
                            spacing: 6
                            Rectangle {
                                anchors.horizontalCenter: parent.horizontalCenter
                                width: 32; height: 32; radius: 16
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: Appearance.accentOf(swatch.modelData) }
                                    GradientStop { position: 1; color: Appearance.accentAltOf(swatch.modelData) }
                                }
                                C.Label { textStyle: "body"; anchors.centerIn: parent; text: Appearance.accent === swatch.modelData ? "✓" : ""; color: theme.palette.accentInk; }
                            }
                            C.Label { anchors.horizontalCenter: parent.horizontalCenter; text: Appearance.accentLabel(swatch.modelData); color: theme.palette.text; textStyle: "fine"}
                        }
                    }
                }
            }
        }
        ToggleSwitch {
            width: parent.width
            label: "Ambient artwork"
            description: "Add a soft wash of the playing track’s cover behind the interface."
            checked: Appearance.ambient
            onToggled: function(value) { Appearance.ambient = value }
        }
    }
    SettingsGroup {
        width: parent.width
        title: "Motion"
        ToggleSwitch {
            width: parent.width
            label: "Reduce motion"
            description: "Switch settings pages and resize sidebars immediately, with less control animation."
            checked: Appearance.reducedMotion
            onToggled: function(value) { Appearance.reducedMotion = value }
        }
    }

    Item { width: 1; height: theme.metrics.spacingLarge }
}
