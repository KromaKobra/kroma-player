import QtQuick
import Quilt.Controls as C
import QtQuick.Controls

Column {
    id: root
    property string sectionKey: ""
    property string title: ""
    property bool isCards: false
    property var trackModel: null
    property var cardModel: []
    property var reasonMap: ({})
    signal seeAllRequested()
    spacing: 6
    HomeSection {
        width: parent.width
        title: root.title
        actionText: root.sectionKey === "recently_added" ? "See all" : ""
        onActionRequested: root.seeAllRequested()
    }
    ListView {
        width: parent.width
        height: Object.keys(root.reasonMap).length > 0 ? 282 : 218
        orientation: ListView.Horizontal
        spacing: 12
        clip: true
        model: root.isCards ? root.cardModel : root.trackModel
        delegate: root.isCards ? collectionCard : trackCard
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.horizontal: C.ScrollBar { policy: ScrollBar.AsNeeded }
        Component {
            id: trackCard
            HomeCard {
                required property int index
                required property string title
                required property string artist
                required property int trackId
                required coverHash
                // The model role is also the card's public artwork property.
                cardTitle: title
                subtitle: artist
                reason: root.reasonMap[String(trackId)] || ""
                objectName: "homeTrack_" + root.sectionKey + "_" + index
                onActivated: homeVM.playTrack(root.sectionKey, index)
                onPlayRequested: homeVM.playTrack(root.sectionKey, index)
            }
        }
        Component {
            id: collectionCard
            HomeCard {
                required property int index
                required property var modelData
                cardTitle: modelData.title
                subtitle: modelData.subtitle
                coverHash: modelData.coverHash
                objectName: "homeCollection_" + index
                onActivated: homeVM.openCard(root.sectionKey, index)
                onPlayRequested: homeVM.playCard(root.sectionKey, index)
            }
        }
    }
}
