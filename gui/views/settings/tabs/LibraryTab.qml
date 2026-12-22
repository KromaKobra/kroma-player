import QtQuick
import Quilt.Controls as C
import "../../../components/settings"

SettingsPane {
    id: pane
    title: "Library"
    description: "Keep your music together, backed up and organised."
    signal backupRequested()
    function vaultUrl() {
        var p = String(libraryVM.vaultPath).replace(/\\/g, "/")
        return (p.charAt(0) === "/" ? "file://" : "file:///") + p
    }
    SettingsGroup {
        width: parent.width
        title: "Storage"
        PathSetting {
            width: parent.width
            label: "Library vault"
            description: "Your audio, database and artwork live together in this folder."
            keywords: "location directory move files storage"
            path: libraryVM.vaultPath
            actionText: "Open folder"
            secondaryText: "Move vault…"
            onRequested: Qt.openUrlExternally(pane.vaultUrl())
            onSecondaryRequested: vaultGuide.open()
        }
        SettingRow {
            width: parent.width
            label: "Library backup"
            description: "Back up your vault to another folder. Only changes since the last backup are copied."
            keywords: "backup back up copy protect restore music database artwork"
            C.Button {
                objectName: "libraryBackupButton"
                text: "Back up library…"
                onClicked: pane.backupRequested()
            }
        }
    }
    SettingsGroup {
        width: parent.width
        title: "Importing"
        ToggleSwitch {
            objectName: "clearImportedToggle"
            width: parent.width
            label: "Hide imported tracks in the list"
            description: "Hide tracks once they are in your library. Turn this off to show them again; the “in library” count always includes them."
            keywords: "clear completed duplicates"
            checked: importVM.clearImported
            onToggled: function(value) { importVM.clearImported = value }
        }
    }
    VaultMoveGuide {
        id: vaultGuide
        vaultPath: libraryVM.vaultPath
        onPathCopied: pane.notify("Vault path copied", false)
    }
}
