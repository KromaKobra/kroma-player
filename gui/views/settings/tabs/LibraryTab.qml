import QtQuick
import Quilt.Controls as C
import "../../../components/settings"

SettingsPane {
    id: pane
    title: "Library"
    signal backupRequested()
    function vaultUrl() {
        var p = String(libraryVM.vaultPath).replace(/\\/g, "/")
        return (p.charAt(0) === "/" ? "file://" : "file:///") + p
    }
    SettingsGroup {
        width: parent.width
        label: "Storage"
        PathSetting {
            width: parent.width
            label: "Library vault"
            info: "The folder that holds your audio, database and artwork."
            keywords: "location directory folder move files storage"
            path: libraryVM.vaultPath
            actionText: "Open folder"
            secondaryText: "Move vault…"
            onRequested: Qt.openUrlExternally(pane.vaultUrl())
            onSecondaryRequested: vaultGuide.open()
        }
        SettingRow {
            width: parent.width
            label: "Library backup"
            info: "Copies your vault to another folder. After the first time, only what changed is copied."
            keywords: "back up copy protect restore music database artwork"
            C.Button {
                objectName: "libraryBackupButton"
                text: "Back up library…"
                onClicked: pane.backupRequested()
            }
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Importing"
        ToggleSwitch {
            objectName: "clearImportedToggle"
            width: parent.width
            label: "Hide imported tracks in the list"
            info: "Takes tracks off the import list once they are in your library. Turn this off to see them again. The “in library” count always includes them."
            keywords: "clear completed duplicates"
            checked: importVM.clearImported
            onToggled: value => importVM.clearImported = value
        }
    }
    VaultMoveGuide {
        id: vaultGuide
        vaultPath: libraryVM.vaultPath
        onPathCopied: pane.notify("Vault path copied", false)
    }
}
