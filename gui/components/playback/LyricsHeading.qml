import QtQuick
import Quilt.Controls as C
import Quilt.Style as S
import App

// What lyrics have in the heading of their panel: a menu, or Cancel and Save while they
// are being edited. LyricsPane says which, and does what is asked here.
Row {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Both are for the heading. See PanelChrome.pageSlot.
    property string title                   // What is being done, or "" for reading
    readonly property bool busy: title !== ""

    property bool synced: false
    property bool searching: false
    property bool savable: true
    property bool narrow: false             // No room for words on the buttons
    property int song: -1

    signal editRequested(string mode)       // "words" or "timings"
    signal searchRequested()
    signal exportRequested(bool synced)
    signal saveRequested()
    signal cancelRequested()

    anchors.verticalCenter: parent ? parent.verticalCenter : undefined
    spacing: narrow ? 0 : theme.metrics.spacingSmall

    property LyricsMenu _menu: null
    readonly property Component _maker: LyricsMenu {
        parent: more
        x: more.width - width
        y: more.height
        onEditRequested: mode => root.editRequested(mode)
        onSearchRequested: root.searchRequested()
        onExportRequested: synced => root.exportRequested(synced)
        onClosed: {
            root._menu = null
            destroy()
        }
    }
    function toggleMenu() {
        if (_menu) return _menu.close()
        _menu = _maker.createObject(root, { synced: synced, searching: searching })
        _menu.open()
    }
    // It was about the song before.
    onSongChanged: _menu?.close()

    C.BusyIndicator {
        anchors.verticalCenter: parent.verticalCenter
        visible: showing && !root.busy
        running: root.searching
        implicitWidth: 18
        implicitHeight: 18
    }
    C.IconButton {
        id: more
        objectName: "lyricsMenuButton"
        visible: !root.busy
        iconName: "more"
        tip: "Edit, search or export"
        implicitWidth: 30
        implicitHeight: 30
        focusPolicy: Qt.TabFocus            // A click leaves the space bar to the player
        checked: !!root._menu
        styleName: "transportButton"        // Its ink reads on the page in both modes
        onClicked: root.toggleMenu()
        Keys.onReturnPressed: root.toggleMenu()
        Keys.onEnterPressed: root.toggleMenu()
    }

    component Word: C.Button {
        visible: root.busy && !root.narrow
        focusPolicy: Qt.TabFocus
    }
    component Sign: C.IconButton {
        visible: root.busy && root.narrow
        implicitWidth: 30
        implicitHeight: 30
        focusPolicy: Qt.TabFocus
    }
    Word { objectName: "lyricsCancel"; text: "Cancel"; styleName: "headerButton"; onClicked: root.cancelRequested() }
    Word { objectName: "lyricsSave"; text: "Save"; primary: true; styleName: "headerPrimary"; enabled: root.savable; onClicked: root.saveRequested() }
    Sign { objectName: "lyricsCancel"; iconName: "x"; tip: "Cancel"; onClicked: root.cancelRequested() }
    Sign { objectName: "lyricsSave"; iconName: "check"; tip: "Save"; color: Ink.accent(theme); enabled: root.savable; onClicked: root.saveRequested() }
}
