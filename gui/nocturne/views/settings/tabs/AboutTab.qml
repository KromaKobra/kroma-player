import QtQuick
import Quilt.Controls as C
import "../../../components/settings"

// The reference card: what the keys do, and what this package is.
SettingsPane {
    id: pane
    title: "About"
    description: "App details and shortcuts to get around faster."

    onActiveChanged: {
        if (!active)
            return
        // Prints the API version and the install path, both of which come from
        // a refresh.
        if (typeof guiVM !== "undefined")
            guiVM.refresh()
    }

    // ==================================================== shortcuts
    SettingsGroup {
        title: "Keyboard shortcuts"
        keywords: "keys keyboard seek volume search"
        id: keyboard
        width: parent.width
        spacing: theme.metrics.spacingSmall

        Grid {
            width: parent.width
            id: shortcutGrid
            columns: width < 660 ? 1 : 2
            rowSpacing: 2
            columnSpacing: theme.metrics.spacingLarge

            Repeater {
                model: [
                    { keys: "Space",      what: "Play / pause" },
                    { keys: "Ctrl + →",   what: "Next track" },
                    { keys: "Ctrl + ←",   what: "Previous track" },
                    { keys: "→ / ←",      what: "Seek ±5 seconds" },
                    { keys: "↑ / ↓",      what: "Volume" },
                    { keys: "Ctrl + F",   what: "Search" },
                    { keys: "Ctrl + 1…6", what: "Jump to a section" },
                    { keys: "Esc",        what: "Close dialog / clear search" }
                ]

                delegate: Item {
                    required property var modelData
                    width: (shortcutGrid.width - (shortcutGrid.columns - 1) * theme.metrics.spacingLarge) / shortcutGrid.columns
                    height: 30

                    C.Label {
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        width: 96
                        text: modelData.keys
                        textStyle: "small"
                    }
                    C.Label {
                        anchors.left: parent.left
                        anchors.leftMargin: 104
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.what
                        elide: Text.ElideRight
                        textStyle: "meta"
                    }
                }
            }
        }
    }

    // ======================================================== about
    SettingsGroup {
        title: "Kroma Player"
        keywords: "version build interface API"
        width: parent.width
        spacing: 4

        // The application's own version, which this card never named. It is the
        // first thing any bug report needs — the GUI API version below says
        // which contract the interface was written against, and says nothing
        // about which build of Kroma is running it.
        C.Label {
            width: parent.width
            text: "Kroma Player "
                + (typeof updatesVM !== "undefined" ? updatesVM.currentVersion : "")
            visible: typeof updatesVM !== "undefined"
            textStyle: "body"
            font.weight: Font.Medium
        }

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            lineHeight: 1.45
            textStyle: "meta"
            text: "Nocturne is the official interface for Kroma Player, built against "
                + "GUI API version "
                + (typeof guiVM !== "undefined" ? guiVM.apiVersion : "?")
                + ".\nLoaded from "
                + (typeof guiVM !== "undefined" ? guiVM.currentBundle : "")
                + (typeof guiVM !== "undefined" && guiVM.currentBuildId
                   ? " (build " + guiVM.currentBuildId + ")" : "")
        }
    }

    Item { width: 1; height: theme.metrics.spacingLarge }
}
