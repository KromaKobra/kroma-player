import QtQuick
import QtQuick.Controls
import Quilt.Style as S

// What can be done with the lyrics on screen, behind the ⋮ in the panel's heading. It is
// made for one opening, about the lyrics there are then.
S.Menu {
    id: menu
    objectName: "lyricsMenu"

    property bool synced: false
    property bool searching: false

    signal editRequested(string mode)       // "words" or "timings"
    signal searchRequested()
    signal exportRequested(bool synced)

    // Not on a press on the button it came from, which closes it itself.
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent

    S.MenuItem { text: "Edit words"; onTriggered: menu.editRequested("words") }
    S.MenuItem { text: menu.synced ? "Edit timings" : "Add timings"; onTriggered: menu.editRequested("timings") }
    S.MenuSeparator { }
    S.MenuItem { text: "Search again"; enabled: !menu.searching; onTriggered: menu.searchRequested() }
    S.Menu {
        id: either
        title: "Export"
        S.MenuItem { text: "Synced (.lrc)"; onTriggered: menu.exportRequested(true) }
        S.MenuItem { text: "Plain text (.txt)"; onTriggered: menu.exportRequested(false) }
    }
    S.MenuItem { id: only; text: "Export as .txt"; onTriggered: menu.exportRequested(false) }
    // A menu inside a menu cannot be hidden, only left out.
    Component.onCompleted: synced ? removeItem(only) : removeMenu(either)
}
