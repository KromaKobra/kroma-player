pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import App
import Quilt as Q
import Quilt.Controls as C
import Quilt.Style as S
import "../components/playback"
import "../components/settings"

// Quilt's standard controls in Nocturne's theme, inside real dock groups, with
// the appearance settings beside them to change live. Development only:
// main.qml never loads it. Run it with scripts/preview-quilt, which keeps its
// settings in memory.
//
// Each sample is named, with its control in `control`, which is how
// tests/test_quilt_theme.py finds it.
Window {
    id: window
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Stand-ins for a playing track: covers to take the backdrop from, and the
    // palettes extracted from them, in the shape of artworkPaletteVM.palette.
    property var covers: []
    property var palettes: []
    property var panels: []        // and those of artworkPaletteVM.panel
    property int cover: -1

    // Both themes Quilt was given have Nocturne's colours. Read by the smoke test.
    readonly property bool themed: [S.Theme.palette, appearance.S.ThemeScope.instance.palette].every(
        palette => Qt.colorEqual(palette.accent, theme.palette.accent) && Qt.colorEqual(palette.text, theme.palette.text))

    width: 1180
    height: 760
    minimumWidth: dock.minimumWidth
    minimumHeight: dock.minimumHeight
    visible: true
    color: theme.palette.canvas
    title: "Nocturne on Quilt"

    Binding {
        target: Appearance
        property: "artworkPalette"
        value: window.palettes[window.cover] || ({})
    }

    Binding {
        target: Appearance
        property: "artworkPanel"
        value: window.panels[window.cover] || ({})
    }

    Binding {
        target: Appearance
        property: "artwork"
        readonly property string hash: window.covers[window.cover] || ""
        value: hash ? "image://cover/" + hash : ""
    }

    S.Part {
        anchors.fill: parent
        S.ThemeScope.spec: Appearance.shell
        kind: S.Part.Canvas
        color: "transparent"
    }

    component Caption: C.Label {
        textStyle: "caption"
    }

    // One control, with its name beside it.
    component Sample: RowLayout {
        id: sample
        property string label: ""
        property Item control: null
        spacing: theme.metrics.spacingLarge
        Caption { text: sample.label; Layout.preferredWidth: 78 }
        Item {
            data: [sample.control]
            implicitHeight: sample.control ? sample.control.height : 0
            Layout.preferredWidth: 220
        }
    }

    Q.DockArea {
        id: dock
        objectName: "dock"
        anchors.fill: parent
        allowPopOut: false
        S.ThemeScope.spec: Appearance.page

        // ------------------------------------------------------ live settings

        Q.DockPanel {
            id: appearance
            panelId: "appearance"
            title: "Appearance"
            area: Q.Dock.Left
            areaSize: 0.22
            minimumWidth: 220
            closable: false
            S.ThemeScope.spec: Appearance.sidebar

            Column {
                x: theme.metrics.spacing
                y: theme.metrics.spacing
                width: parent.width - 2 * x
                spacing: theme.metrics.spacingSmall

                C.SegmentedButton {
                    objectName: "mode"
                    width: parent.width
                    model: Appearance.modeKeys.map((key, i) => ({ text: Appearance.modeLabels[i], value: key }))
                    value: Appearance.themeMode
                    onEdited: key => Appearance.setMode(key)
                }
                Flow {
                    width: parent.width
                    spacing: theme.metrics.spacingTiny
                    Repeater {
                        model: Appearance.accentKeys
                        delegate: C.Button {
                            required property string modelData
                            text: Appearance.accentLabel(modelData)
                            checkable: true
                            checked: Appearance.accent === modelData
                            onClicked: Appearance.setAccent(modelData)
                        }
                    }
                }
                SettingButton {
                    visible: window.palettes.length > 0
                    text: window.cover < 0 ? "Play a cover" : "Next cover"
                    onClicked: window.cover = (window.cover + 1) % window.palettes.length
                }
                Repeater {
                    model: [["followArtwork", "Follow the artwork"],
                            ["ambient", "Ambient backdrop"],
                            ["reducedMotion", "Reduce motion"]]
                    delegate: ToggleSwitch {
                        required property var modelData
                        width: parent.width
                        label: modelData[1]
                        checked: Appearance[modelData[0]]
                        onToggled: value => Appearance[modelData[0]] = value
                    }
                }
            }
        }

        // ---------------------------------------------------------- standard

        Q.DockPanel {
            panelId: "controls"
            title: "Controls"
            minimumWidth: 600

            ColumnLayout {
                x: theme.metrics.spacingLarge
                y: theme.metrics.spacingLarge
                spacing: theme.metrics.spacing

                Sample {
                    objectName: "button"
                    label: "Button"
                    control: C.Button { text: "Rescan"; font.pixelSize: theme.type.fontSizeSmall }
                }
                Sample {
                    objectName: "primary"
                    label: "Main action"
                    control: C.Button { text: "Import"; primary: true; font.weight: Font.DemiBold; horizontalPadding: 16 }
                }
                Sample {
                    objectName: "disabled"
                    label: "Disabled"
                    control: C.Button { text: "Import"; primary: true; enabled: false; font.weight: Font.DemiBold; horizontalPadding: 16 }
                }
                Sample {
                    objectName: "icon"
                    label: "Icon"
                    control: C.IconButton { iconName: "settings"; tip: "Settings" }
                }
                Sample {
                    objectName: "field"
                    label: "Text"
                    control: C.TextField { width: 220; placeholderText: "Title" }
                }
                Sample {
                    objectName: "choice"
                    label: "Choice"
                    control: C.ComboBox { width: 220; model: ["Opus", "FLAC", "MP3"]; currentIndex: 0; font.pixelSize: theme.type.fontSizeSmall }
                }
                Sample {
                    objectName: "segments"
                    label: "Segments"
                    control: C.SegmentedButton {
                        property string shown: "Queue"
                        model: ["Queue", "History"]
                        font.pixelSize: theme.type.fontSizeSmall
                        value: shown
                        onEdited: value => shown = value
                    }
                }
                Sample {
                    objectName: "switch"
                    label: "Switch"
                    control: C.Switch { text: "Normalise"; onEdited: value => checked = value }
                }
                Sample {
                    objectName: "check"
                    label: "Check"
                    control: C.CheckBox { text: "Lyrics"; checked: true; onEdited: value => checked = value }
                }
                Sample {
                    objectName: "slider"
                    label: "Slider"
                    control: C.Slider { width: 160; value: 0.4; onEdited: next => value = next }
                }
                Sample {
                    objectName: "menu"
                    label: "Menu"
                    control: C.Button {
                        text: "Open"
                        font.pixelSize: theme.type.fontSizeSmall
                        onClicked: quiltMenu.popup(this, 0, height + 4)
                        S.Menu {
                            id: quiltMenu
                            objectName: "quiltMenu"
                            S.MenuItem { text: "Play next" }
                            S.MenuItem { text: "Edit track"; shortcutText: "E" }
                            S.MenuItem { text: "Unavailable"; enabled: false }
                        }
                    }
                }
            }
        }

        // A second tab, for the tab states.
        Q.DockPanel {
            panelId: "empty"
            title: "Clear panel"
            Caption { anchors.centerIn: parent; text: "The backdrop, with nothing drawn over it." }
        }

        // ------------------------------------------------------------- music

        // Nocturne's transport controls, unchanged, in a dock panel.
        Q.DockPanel {
            panelId: "transport"
            title: "Playback"
            area: Q.Dock.Right
            areaSize: 0.26
            S.ThemeScope.spec: Appearance.sidebar

            Column {
                id: transport
                property real position: 74
                property real volume: 0.6
                x: theme.metrics.spacing
                y: theme.metrics.spacingLarge
                width: parent.width - 2 * x
                spacing: theme.metrics.spacing

                SeekBar {
                    objectName: "seekBar"
                    width: parent.width
                    position: transport.position
                    duration: 214
                    onSeeked: seconds => transport.position = seconds
                }
                Item {
                    width: parent.width
                    height: 14
                    Caption { text: Fmt.duration(transport.position) }
                    Caption { anchors.right: parent.right; text: Fmt.duration(214) }
                }
                VolumeControl {
                    objectName: "volume"
                    volume: transport.volume
                    sliderWidth: 120
                    onVolumeRequested: value => transport.volume = value
                }
                EqualizerBars { playing: !Appearance.reducedMotion }
            }
        }
        Q.DockPanel {
            panelId: "queue"
            title: "Queue"
            area: Q.Dock.Right
            S.ThemeScope.spec: Appearance.sidebar

            ListView {
                anchors.fill: parent
                anchors.margins: theme.metrics.spacing
                clip: true
                model: 40
                C.ScrollBar.vertical: C.ScrollBar { }
                delegate: Caption {
                    required property int index
                    height: 28
                    text: "Track " + (index + 1)
                }
            }
        }
    }
}
