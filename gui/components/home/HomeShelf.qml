import QtQuick
import QtQuick.Controls
import Quilt.Controls as C

// Songs, or albums, artists and playlists, side by side.
HomeContent {
    id: root
    property bool collections: false        // rather than songs
    signal seeAllRequested()

    readonly property var reasons: homeVM.reasons[widget] ?? ({})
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
            required property int index
            required property string title
            required property string artist
            required property int trackId
            required coverHash
            cardTitle: title
            subtitle: artist
            reason: root.reasons[String(trackId)] ?? ""
            explained: root.explained
            objectName: "homeTrack_" + root.widget + "_" + index
            onKeyed: list.currentIndex = index
            onActivated: homeVM.playTrack(root.widget, index)
            onPlayRequested: homeVM.playTrack(root.widget, index)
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
