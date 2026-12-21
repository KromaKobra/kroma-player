pragma ComponentBehavior: Bound

import QtQuick
import Nocturne
import QtQuick.Layouts
import App
import Quilt as Q
import Quilt.Controls as C
import Quilt.Style as S
import "../components/artwork"
import "../components/controls"
import "../components/library"
import "../components/playback"
import "../components/settings"

// Nocturne's controls beside Quilt's in Nocturne's theme, inside real dock
// groups. Development only: main.qml never loads it. Run it with
// scripts/preview-quilt, which keeps its settings in memory.
//
// Each row of the comparison is named, with its two controls in `nocturne` and
// `quilt`, which is how tests/test_quilt_theme.py finds them.
Window {
    id: window
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Stand-ins for a playing track: covers to take the backdrop from, and the
    // palettes extracted from them, in the shape of artworkPaletteVM.palette.
    property var covers: []
    property var palettes: []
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

    // One control, twice.
    component Pair: RowLayout {
        id: pair
        property string label: ""
        property Item nocturne: null
        property Item quilt: null
        spacing: theme.metrics.spacingLarge
        Caption { text: pair.label; Layout.preferredWidth: 78 }
        Item {
            data: [pair.nocturne]
            implicitHeight: pair.nocturne ? pair.nocturne.height : 0
            Layout.preferredWidth: 220
        }
        Item {
            data: [pair.quilt]
            implicitHeight: pair.quilt ? pair.quilt.height : 0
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

                Pill {
                    objectName: "modePill"
                    model: Appearance.modeLabels
                    value: model[Appearance.modeKeys.indexOf(Appearance.themeMode)]
                    onEdited: value => Appearance.setMode(Appearance.modeKeys[model.indexOf(value)])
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

                RowLayout {
                    spacing: theme.metrics.spacingLarge
                    SectionLabel { Layout.preferredWidth: 78 }
                    SectionLabel { text: "NOCTURNE"; Layout.preferredWidth: 220 }
                    SectionLabel { text: "QUILT"; Layout.preferredWidth: 220 }
                }
                Pair {
                    objectName: "button"
                    label: "Button"
                    nocturne: SettingButton { text: "Rescan" }
                    quilt: C.Button { text: "Rescan"; font.pixelSize: theme.type.fontSizeSmall }
                }
                Pair {
                    objectName: "primary"
                    label: "Main action"
                    nocturne: AppButton { text: "Import"; variant: "filled" }
                    quilt: C.Button { text: "Import"; primary: true; font.weight: Font.DemiBold; horizontalPadding: 16 }
                }
                Pair {
                    objectName: "disabled"
                    label: "Disabled"
                    nocturne: AppButton { text: "Import"; variant: "filled"; enabledAction: false }
                    quilt: C.Button { text: "Import"; primary: true; enabled: false; font.weight: Font.DemiBold; horizontalPadding: 16 }
                }
                Pair {
                    objectName: "icon"
                    label: "Icon"
                    nocturne: IconButton { iconName: "settings" }
                    quilt: C.IconButton { iconName: "settings"; tip: "Settings" }
                }
                Pair {
                    objectName: "field"
                    label: "Text"
                    nocturne: NocturneField { width: 220; height: theme.metrics.controlHeight; placeholder: "Title" }
                    quilt: C.TextField { width: 220; placeholderText: "Title" }
                }
                Pair {
                    objectName: "choice"
                    label: "Choice"
                    nocturne: ChoiceSetting { width: 220; controlWidth: 220; height: theme.metrics.controlHeight; stacked: false; options: ["Opus", "FLAC", "MP3"]; currentIndex: 0 }
                    quilt: C.ComboBox { width: 220; model: ["Opus", "FLAC", "MP3"]; currentIndex: 0; font.pixelSize: theme.type.fontSizeSmall }
                }
                Pair {
                    objectName: "segments"
                    label: "Segments"
                    nocturne: Pill { options: ["Queue", "History"] }
                    quilt: C.SegmentedButton {
                        property string shown: "Queue"
                        model: ["Queue", "History"]
                        font.pixelSize: theme.type.fontSizeSmall
                        value: shown
                        onEdited: value => shown = value
                    }
                }
                Pair {
                    objectName: "switch"
                    label: "Switch"
                    nocturne: ToggleSwitch {
                        width: 220
                        height: theme.metrics.controlHeight
                        label: "Normalise"
                        onToggled: value => checked = value
                    }
                    quilt: C.Switch { text: "Normalise"; onEdited: value => checked = value }
                }
                Pair {
                    objectName: "check"
                    label: "Check"
                    nocturne: CheckRow { width: 220; label: "Lyrics"; onToggled: value => checked = value }
                    quilt: C.CheckBox { text: "Lyrics"; checked: true; onEdited: value => checked = value }
                }
                Pair {
                    objectName: "slider"
                    label: "Slider"
                    nocturne: TileSizeSlider { viewportWidth: 1000; sliderWidth: 160; onSizeRequested: size => tileSize = size }
                    quilt: C.Slider { width: 160; value: 0.4; onEdited: next => value = next }
                }
                Pair {
                    objectName: "menu"
                    label: "Menu"
                    nocturne: SettingButton {
                        text: "Open"
                        onClicked: nocturneMenu.popup(this, 0, height + 4)
                        NocturneMenu {
                            id: nocturneMenu
                            MenuRow { text: "Play next" }
                            MenuRow { text: "Edit track"; shortcutHint: "E" }
                            MenuRow { text: "Unavailable"; enabled: false }
                        }
                    }
                    quilt: C.Button {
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
