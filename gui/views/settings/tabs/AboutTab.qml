import QtQuick
import Quilt.Controls as C
import "../../../components/settings"

// The reference card: what the keys do, and which build this is.
SettingsPane {
    id: pane
    title: "About"

    SettingsGroup {
        width: parent.width
        label: "Keyboard shortcuts"
        keywords: "keys hotkeys"

        Repeater {
            model: [
                { keys: ["Space"],       what: "Play / pause" },
                { keys: ["Ctrl", "→"],   what: "Next track" },
                { keys: ["Ctrl", "←"],   what: "Previous track" },
                { keys: ["Ctrl", "S"],   what: "Shuffle on / off" },
                { keys: ["Ctrl", "R"],   what: "Repeat: off, all, one" },
                { keys: ["→", "←"],      what: "Seek ±5 seconds", either: true },
                { keys: ["↑", "↓"],      what: "Volume", either: true },
                { keys: ["Ctrl", "F"],   what: "Search" },
                { keys: ["Ctrl", "1…6"], what: "Jump to a section" },
                { keys: ["Esc"],         what: "Close dialog / clear search" }
            ]
            delegate: SettingRow {
                id: shortcut
                required property var modelData
                width: parent.width
                rowPadding: 4
                label: modelData.what
                keywords: modelData.keys.join(" ")
                Row {
                    spacing: theme.metrics.spacingTiny
                    Repeater {
                        model: shortcut.modelData.keys
                        delegate: Row {
                            id: key
                            required property string modelData
                            required property int index
                            spacing: theme.metrics.spacingTiny
                            C.Label {
                                visible: key.index > 0
                                anchors.verticalCenter: parent.verticalCenter
                                text: shortcut.modelData.either ? "/" : "+"
                                textStyle: "meta"
                            }
                            Rectangle {
                                width: Math.max(height, cap.implicitWidth + 16)
                                height: 24
                                radius: theme.metrics.controlRadius
                                color: theme.palette.well
                                border.color: theme.palette.border
                                C.Label {
                                    id: cap
                                    anchors.centerIn: parent
                                    text: key.modelData
                                    textStyle: "caption"
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    SettingsGroup {
        width: parent.width
        label: "Kroma Player"
        // The first thing any bug report needs.
        SettingRow {
            width: parent.width
            label: "Version"
            keywords: "build release"
            C.Label { text: updatesVM.currentVersion; textStyle: "secondary" }
        }
        SettingRow {
            width: parent.width
            label: "Interface"
            keywords: "credits font"
            controlWidth: 460
            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                text: "Nocturne, built with Quilt and set in Barlow"
                textStyle: "secondary"
            }
        }
    }
}
