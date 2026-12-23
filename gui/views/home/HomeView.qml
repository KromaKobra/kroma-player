import QtQuick
import QtQuick.Controls
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/controls"
import "../../components/home"
import "../../components/statistics"

// Where to go on from. A page of widgets that the listener chooses and arranges:
// `homeVM` says what is in them, and `ViewPrefs` keeps the arrangement.
//
// Nothing here moves by itself while the pointer or the keyboard is on it.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property bool active: false
    property bool editing: false
    signal settingsRequested()
    signal weekRequested()
    signal statisticsRequested(string day)      // "" for as it is
    signal recentlyAddedRequested()
    signal openArtistRequested(int id)
    signal openAlbumRequested(int id)
    signal openPlaylistRequested(int id)

    // The same as the heading above has, see PanelChrome.
    readonly property real margin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge
    readonly property bool unrecorded: !activityVM.enabled || activityVM.privateSession || !activityVM.available
    readonly property var arrangement: homeVM.widgets.arrangement
    readonly property bool held: active && (hover.hovered || keyboard.keyed)

    property bool _restored: false
    Component.onCompleted: {
        homeVM.widgets.restore(ViewPrefs.homeWidgets)
        _restored = true
        homeVM.setActive(active)
        homeVM.setHeld(held)
    }
    onActiveChanged: {
        if (!active) editing = false
        if (_restored) homeVM.setActive(active)
    }
    onHeldChanged: if (_restored) homeVM.setHeld(held)
    Connections {
        target: homeVM
        function onOpen_requested(kind, id) {
            if (kind === "artist") root.openArtistRequested(id)
            else if (kind === "album") root.openAlbumRequested(id)
            else if (kind === "playlist") root.openPlaylistRequested(id)
        }
    }
    Connections {
        target: homeVM.widgets
        function onEdited() { ViewPrefs.homeWidgets = homeVM.widgets.saved }
    }

    Keys.onEscapePressed: event => {
        event.accepted = editing
        if (grid.lifting) grid.cancelDrag()
        else if (editing) {
            editing = false
            edit.forceActiveFocus(Qt.ShortcutFocusReason)
        }
    }

    ViewHeader {
        id: header
        width: parent.width
        sideMargin: root.margin
        title: "Home"
        subtitle: root.editing ? "Drag to move, or use Alt and the arrow keys" : "Your library, picked up where you left it"
        C.Button {
            text: "Refresh"
            visible: homeVM.state === "error"
            onClicked: homeVM.refresh()
        }
        C.Button {
            id: edit
            objectName: "homeEdit"
            text: root.editing ? "Done" : "Edit Home"
            primary: root.editing
            onClicked: root.editing = !root.editing
        }
    }

    FocusReveal {
        id: keyboard
        flickable: scroll
        active: root.active
    }
    Flickable {
        id: scroll
        objectName: "homeScroll"
        anchors.top: header.bottom; anchors.bottom: parent.bottom
        width: parent.width
        contentHeight: page.implicitHeight + theme.metrics.spacingHuge
        clip: true
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        boundsBehavior: Flickable.StopAtBounds
        acceptedButtons: root.editing ? Qt.NoButton : Qt.LeftButton
        ScrollBar.vertical: PaneScrollBar {}
        ScrollGesture { target: scroll }
        HoverHandler { id: hover }

        Column {
            id: page
            x: root.margin
            width: scroll.width - 2 * x
            spacing: theme.metrics.spacing

            // The chart says this, if it is there.
            StatsCard {
                objectName: "homeNotice"
                width: parent.width
                visible: root.unrecorded && !root.arrangement.some(one => one.name === "last_7_days" && one.filled)
                title: "Listening history"
                note: activityVM.status
                C.Button {
                    objectName: "homeNoticeSettings"
                    text: "History settings"
                    onClicked: root.settingsRequested()
                }
            }
            HomeGrid {
                id: grid
                width: parent.width
                visible: shown > 0
                wide: root.width >= 720
                editing: root.editing
                watched: root.active && root.Window.active
                scroller: scroll
                contents: ({ "continue": continuing, week: week, tracks: tracks, cards: collections,
                             artists: artists, explored: explored, hours: hours, recap: recap, album: album })
                onRearranged: keyboard.reveal()
                onEmptied: edit.forceActiveFocus(Qt.TabFocusReason)
            }
            StatsCard {
                objectName: "homeNothing"
                width: parent.width
                visible: homeVM.state === "ready" && grid.shown === 0
                title: root.arrangement.length > 0 ? "Nothing to show yet" : "Home is empty"
                note: root.editing ? "Add a widget below." : root.arrangement.length > 0
                    ? "Add some music, and what is new and what you play will be here." : "Edit Home to choose what is on it."
            }
            HomeGallery {
                id: gallery
                objectName: "homeGallery"
                width: parent.width
                visible: root.editing
                onEmptied: edit.forceActiveFocus(Qt.TabFocusReason)
                HoverHandler { id: choosing }
                // What is added goes above it. It stays where it is, to add another.
                property real was: 0
                onYChanged: {
                    if (visible && choosing.hovered) scroll.contentY = Math.max(0, scroll.contentY + y - was)
                    was = y
                }
            }
            StatsCard {
                objectName: "historyExplainer"
                width: parent.width
                visible: !activityVM.explainerDismissed
                title: "A Home that grows with your listening"
                note: "Listening history stays on this computer, in your vault. It helps you find your favorites again. You can pause recording, listen privately, or clear history in Playback settings."
                Flow {
                    width: parent.width
                    spacing: theme.metrics.spacingSmall
                    C.Button { text: "History settings"; onClicked: root.settingsRequested() }
                    C.Button { text: "Got it"; flat: true; onClicked: activityVM.dismissExplainer() }
                }
            }
        }
    }

    Component { id: continuing; HomeContinue {} }
    Component {
        id: week
        HomeWeek {
            onDayRequested: day => root.statisticsRequested(day)
            onSettingsRequested: root.settingsRequested()
        }
    }
    Component { id: recap; HomeRecap { onWeekRequested: root.weekRequested() } }
    Component {
        id: tracks
        HomeShelf {
            id: shelf
            onSeeAllRequested: root.recentlyAddedRequested()
            onMenuRequested: (card, x, y) => songMenu.openFor(shelf, card, x, y)
        }
    }
    Component { id: album; HomeAlbum {} }
    Component { id: collections; HomeShelf { collections: true } }
    Component { id: artists; HomeArtists {} }
    Component { id: explored; HomeExplored {} }
    Component { id: hours; HomeHours {} }

    HomeSongMenu {
        id: songMenu
        onLessened: (song, title, before) => toast.show("Kroma will suggest “" + title + "” less", false,
            "Undo", () => feedbackVM.setOpinion([song], before))
    }
    Toast { id: toast }
}
