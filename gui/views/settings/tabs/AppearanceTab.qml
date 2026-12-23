import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../../components/settings"

SettingsPane {
    id: pane
    title: "Appearance"

    SettingsGroup {
        width: parent.width
        label: "Theme"
        ChoiceSetting {
            width: parent.width
            label: "Mode"
            info: "System follows your desktop, including when it switches between light and dark."
            keywords: "theme dark light system night"
            segmented: true
            options: Appearance.modeLabels
            currentIndex: Appearance.modeKeys.indexOf(Appearance.themeMode)
            onSelected: index => Appearance.setMode(Appearance.modeKeys[index])
        }
        SettingRow {
            width: parent.width
            label: Appearance.followArtwork ? "Fallback colour" : "Accent colour"
            info: (Appearance.followArtwork
                   ? "Used for buttons, selections and highlights when the playing track has no artwork."
                   : "Used for buttons, selections and highlights.")
                  + " A custom colour is made lighter or darker where text would be hard to read."
            keywords: "accent color custom picker hex " + Appearance.accentKeys.map(key => Appearance.accentLabel(key)).join(" ")
            controlWidth: 7 * 36 + 6 * theme.metrics.spacingTiny - 8     // all seven in a row
            Column {
                width: parent.width
                spacing: theme.metrics.spacingSmall
                Flow {
                    objectName: "accentSwatches"
                    spacing: theme.metrics.spacingTiny
                    x: -4       // the rings hang out, so the colours line up with the fields
                    width: parent.width + 8
                    Repeater {
                        model: Appearance.accentKeys.concat("custom")
                        delegate: C.Button {
                            id: swatch
                            required property string modelData
                            readonly property bool custom: modelData === "custom"
                            // No colour of its own until one is picked.
                            readonly property bool blank: custom && !Appearance.customAccent
                            objectName: "accent-" + modelData
                            width: 36; height: 36
                            horizontalPadding: 4
                            verticalPadding: 4
                            Accessible.name: Appearance.accentLabel(modelData)
                            Accessible.role: Accessible.RadioButton
                            Accessible.checked: checked
                            styleName: "swatch"
                            checked: Appearance.accent === modelData
                            onClicked: {
                                Appearance.setAccent(modelData)
                                if (custom)
                                    customField.openPicker()
                            }
                            contentItem: Item {
                                Rectangle {
                                    anchors.fill: parent
                                    visible: !swatch.blank
                                    radius: width / 2
                                    gradient: Gradient {
                                        orientation: Gradient.Horizontal
                                        GradientStop { position: 0; color: Appearance.accentOf(swatch.modelData) }
                                        GradientStop { position: 1; color: Appearance.accentAltOf(swatch.modelData) }
                                    }
                                }
                                Rectangle {
                                    anchors.fill: parent
                                    visible: swatch.blank
                                    radius: width / 2
                                    color: theme.palette.control
                                }
                                // Tells it from the presets, and makes way for the colour being picked.
                                S.Icon {
                                    objectName: swatch.custom ? "customAccentPlus" : ""
                                    theme: pane.theme
                                    anchors.centerIn: parent
                                    visible: swatch.custom && !customField.pickerOpen
                                    name: "plus"
                                    strokeWidth: 1.6        // it has to show on a colour
                                    color: swatch.blank ? theme.palette.text : theme.palette.accentInk
                                }
                            }
                            S.Tip { text: Appearance.accentLabel(swatch.modelData); shown: swatch.hovered || swatch.visualFocus }
                        }
                    }
                }
                C.ColorField {
                    id: customField
                    objectName: "customAccentField"
                    width: Math.min(parent.width, 230)
                    // Quilt lays its parts out for a field 24 high.
                    verticalPadding: (height - 24) / 2
                    leftPadding: verticalPadding
                    visible: Appearance.accent === "custom"
                    alpha: false
                    swatches: Appearance.accentKeys.map(key => Appearance.accentOf(key))
                    value: Appearance.customAccent || Appearance.accentOf("custom")
                    onEdited: colour => Appearance.customAccent = colour.toString()
                    Accessible.name: "Custom colour"
                }
            }
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Artwork"
        ToggleSwitch {
            width: parent.width
            label: "Follow the artwork"
            info: "Take the accent colour from the cover of the playing track."
            keywords: "accent colour color cover match"
            checked: Appearance.followArtwork
            onToggled: value => Appearance.followArtwork = value
        }
        ToggleSwitch {
            width: parent.width
            label: "Ambient artwork"
            info: "Spread a soft blur of the playing track’s cover behind the interface."
            keywords: "background blur cover backdrop"
            checked: Appearance.ambient
            onToggled: value => Appearance.ambient = value
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Windows"
        ToggleSwitch {
            width: parent.width
            label: "Player in every window"
            info: "Show the player at the bottom of the windows that panels are opened in too, and not only in the main one."
            keywords: "controls transport bar playback panel popout detach"
            checked: Appearance.playerInWindows
            onToggled: value => Appearance.playerInWindows = value
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Player"
        ChoiceSetting {
            objectName: "playerLayoutSetting"
            width: parent.width
            label: "Layout"
            info: "Deck has the seek bar over the buttons. Edge has it along the top of the panel, from side to side. Inline has it in one row with everything else."
            keywords: "player panel bar seek"
            segmented: true
            options: Appearance.playerLayoutLabels
            currentIndex: Appearance.playerLayoutKeys.indexOf(Appearance.playerLayout)
            onSelected: index => Appearance.playerLayout = Appearance.playerLayoutKeys[index]
        }
        ToggleSwitch {
            objectName: "playerArcSetting"
            width: parent.width
            available: Appearance.playerLayout === "deck"
            label: "Arc"
            info: "Curve the seek bar over the buttons."
            keywords: "player panel seek bar curve straight"
            checked: Appearance.playerArc
            onToggled: value => Appearance.playerArc = value
        }
        SliderSetting {
            objectName: "playerArcAmountSetting"
            width: parent.width
            available: Appearance.playerLayout === "deck" && Appearance.playerArc
            label: "Arc size"
            info: "How far the seek bar curves. Hold Ctrl to stop anywhere between the five steps."
            keywords: "player panel seek bar curve amount height"
            minimum: Appearance.playerArcStops[0]
            maximum: Appearance.playerArcStops[4]
            step: Appearance.playerArcStops[1] - Appearance.playerArcStops[0]
            fineStep: 0.1
            suffix: "%"
            value: Appearance.playerArcAmount
            onCommitted: value => Appearance.playerArcAmount = value
        }
        ToggleSwitch {
            objectName: "playerCompactSetting"
            width: parent.width
            label: "Compact"
            info: "A lower player with smaller buttons, in any layout."
            keywords: "player panel bar small size height"
            checked: Appearance.playerCompact
            onToggled: value => Appearance.playerCompact = value
        }
        ChoiceSetting {
            objectName: "playerSeekBarSetting"
            width: parent.width
            label: "Seek bar"
            info: "How the song is drawn. Bars show how loud it is along its length. The player is a little lower with a straight line."
            keywords: "player panel progress line wave straight waveform loudness volume"
            segmented: true
            options: Appearance.playerSeekBarLabels
            currentIndex: Appearance.playerSeekBarKeys.indexOf(Appearance.playerSeekBar)
            onSelected: index => Appearance.playerSeekBar = Appearance.playerSeekBarKeys[index]
        }
        C.Label {
            objectName: "barsNeedFfmpeg"
            width: parent.width
            bottomPadding: theme.metrics.spacingSmall
            visible: Appearance.playerSeekBar === "bars" && !loudnessVM.available
            text: "Bars need ffmpeg, which is not installed. The straight line is shown instead."
            wrapMode: Text.WordWrap
            textStyle: "warningNote"
        }
        ToggleSwitch {
            objectName: "playerCoverColoursSetting"
            width: parent.width
            label: "Cover colours"
            info: "Fill the player with the colours of the playing track's cover."
            keywords: "player panel artwork album art background tint color"
            checked: Appearance.playerCoverColours
            onToggled: value => Appearance.playerCoverColours = value
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Motion"
        ToggleSwitch {
            width: parent.width
            label: "Reduce motion"
            info: "Change pages and resize sidebars at once, without animation."
            keywords: "animation accessibility"
            checked: Appearance.reducedMotion
            onToggled: value => Appearance.reducedMotion = value
        }
    }
}
