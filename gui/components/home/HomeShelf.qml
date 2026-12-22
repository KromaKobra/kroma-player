import QtQuick
import QtQuick.Controls
import Quilt.Controls as C

// Songs, or albums, artists and playlists, side by side.
HomeContent {
    id: root
    property bool collections: false        // rather than songs
    signal seeAllRequested()
    signal menuRequested(Item card, real x, real y)

    // After its menu the keyboard goes back to the card, or to the one in its place: the
    // menu can take a card away, before it has closed or after.
    function regain(index) {
        if (list.keyed) Qt.callLater(() => list.itemAtIndex(Math.min(index, list.count - 1))?.forceActiveFocus(Qt.TabFocusReason))
    }

    readonly property var reasons: homeVM.reasons[widget] ?? ({})
    readonly property var played: homeVM.played[widget] ?? ({})
    readonly property bool explained: Object.keys(reasons).length > 0

    actions: Row {
        spacing: 4
        C.Button {
            objectName: "homePlayAll_" + root.widget
            visible: !root.collections
            text: "Play all"
            iconName: "play"
            flat: true
            onClicked: homeVM.playShelf(root.widget)
        }
        C.Button {
            visible: root.widget === "recently_added"
            text: "See all"
            flat: true
            onClicked: root.seeAllRequested()
        }
    }

    ListView {
        id: list
        objectName: "homeShelf_" + root.widget
        // The covers line up with the title. What shows under the pointer reaches past them.
        x: -4
        width: parent.width + 8
        height: ruler.height + 10       // with the scroll bar under them
        orientation: ListView.Horizontal
        spacing: 12
        clip: true
        model: root.widget === "" ? null : root.collections ? homeVM.cards(root.widget) : homeVM.tracks(root.widget)
        delegate: root.collections ? collectionCard : trackCard
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.horizontal: C.ScrollBar { policy: ScrollBar.AsNeeded }
        // Also at either end, where the arrow keys would otherwise seek in the song. With
        // Ctrl they are the player's, for the song before and after, which the list's own
        // handling would keep to itself.
        keyNavigationEnabled: false
        Keys.onLeftPressed: event => step(event, -1)
        Keys.onRightPressed: event => step(event, 1)
        function step(event, by) {
            event.accepted = !(event.modifiers & Qt.ControlModifier)
            if (!event.accepted) return
            currentIndex = Math.max(0, Math.min(count - 1, currentIndex + by))
            // The list has handed the focus on, but not as something the keyboard did.
            currentItem.focusReason = Qt.TabFocusReason
        }
        property bool keyed: false      // whether the last menu was asked for with the keyboard
    }
    HomeCard {
        id: ruler
        visible: false
        cardTitle: " "
        subtitle: " "
        explained: root.explained
    }
    Component {
        id: trackCard
        HomeCard {
            id: card
            required property int index
            required property string title
            required property string artist
            required property int trackId
            required coverHash
            readonly property int song: trackId
            readonly property string widget: root.widget
            cardTitle: title
            subtitle: artist
            reason: root.reasons[String(trackId)] ?? ""
            played: root.played[String(trackId)] ?? false
            moreName: "homeCardMore_" + root.widget + "_" + index
            onMenuRequested: (x, y) => {
                list.keyed = visualFocus
                root.menuRequested(card, x, y)
            }
            ListView.onRemove: if (activeFocus) root.regain(index)
            explained: root.explained
            objectName: "homeTrack_" + root.widget + "_" + index
            onKeyed: list.currentIndex = index
            onActivated: homeVM.playTrack(root.widget, index)
            onPlayRequested: homeVM.playTrack(root.widget, index)
            HomeSeen {
                readonly property real middle: card.x + card.width / 2 - list.contentX
                widget: root.widget
                suggested: card.trackId
                running: card.reason !== "" && middle >= 0 && middle <= list.width && root.inSight(list.y + list.height / 2)
            }
        }
    }
    Component {
        id: collectionCard
        HomeCard {
            required property int index
            required property string title
            required subtitle
            required coverHash
            cardTitle: title
            objectName: "homeCollection_" + root.widget + "_" + index
            onKeyed: list.currentIndex = index
            onActivated: homeVM.openCard(root.widget, index)
            onPlayRequested: homeVM.playCard(root.widget, index)
        }
    }
}
