import QtQuick
import "../dialogs"

// What can be done to a playlist, and the dialogs that ask first. The grid arms
// it from the cell under the cursor and a playlist's page from itself, so the
// ways in cannot drift apart.
Item {
    id: root

    property alias menu: menu
    property int playlistId: -1
    property string name: ""
    property int count: 0

    // In a panel of its own, from where the full page can be opened.
    property alias docked: menu.docked

    signal openRequested(int playlistId)
    signal openFullRequested()
    // Said before it goes, so a page showing it can leave first.
    signal aboutToDelete(int playlistId)
    signal notify(string message, bool isError)

    function arm(id, title, tracks) {
        playlistId = id
        name = String(title || "")
        count = Number(tracks) || 0
    }
    function popupForPage(id, title, tracks) {
        arm(id, title, tracks)
        menu.entries = playlistsVM.playbackEntries([id])
        menu.selectionCount = 1
        menu.inDetail = true
        menu.contentType = "playlist"
        menu.contentId = id
        menu.popup()
    }
    function createBlank() { nameDialog.openBlank() }
    function exportPlaylist(id, title, tracks) { exportDialog.openFor(id, title, tracks) }

    LibraryCollectionMenu {
        id: menu
        objectName: "playlistCollectionMenu"
        playlist: true
        onOpenRequested: root.openRequested(root.playlistId)
        onOpenFullRequested: root.openFullRequested()
        onRenameRequested: nameDialog.openRename(root.playlistId, root.name)
        onExportRequested: root.exportPlaylist(root.playlistId, root.name, root.count)
        onDeleteRequested: confirmDelete.open()
    }

    NameDialog {
        id: nameDialog
        onSubmitted: function (name, editId) {
            if (editId > 0)
                playlistsVM.renamePlaylist(editId, name)
            else {
                // Opened because it was made here. One made from Add to playlist
                // must not change what a page beside that list is showing.
                const made = playlistsVM.createPlaylist(name)
                if (made > 0) root.openRequested(made)
            }
        }
    }

    ConfirmDialog {
        id: confirmDelete
        objectName: "confirmDeletePlaylist"
        title: "Delete this playlist?"
        body: "“" + root.name + "” will be removed. "
              + "The tracks stay in your library."
        confirmText: "Delete"
        danger: true
        onConfirmed: {
            root.aboutToDelete(root.playlistId)
            playlistsVM.deletePlaylist(root.playlistId)
        }
    }

    ExportDialog {
        id: exportDialog
        onNotify: function (message, isError) { root.notify(message, isError) }
    }
}
