import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import "../../components/controls"
import "../../components/home"
import "../../components/library"

Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property bool active: false
    signal settingsRequested()
    signal historyRequested()
    signal recentlyAddedRequested()
    signal openArtistRequested(int id)
    signal openAlbumRequested(int id)
    signal openPlaylistRequested(int id)
    readonly property bool hasHome: typeof homeVM !== "undefined"
    onActiveChanged: if (hasHome) homeVM.setActive(active)
    Component.onCompleted: if (hasHome) homeVM.setActive(active)
    Connections {
        target: root.hasHome ? homeVM : null
        function onOpen_requested(kind, id) {
            if (kind === "artist") root.openArtistRequested(id)
            else if (kind === "album") root.openAlbumRequested(id)
            else if (kind === "playlist") root.openPlaylistRequested(id)
        }
    }
    ViewHeader {
        id: header
        width: parent.width
        title: "Home"
        subtitle: "Your library, picked up where you left it."
        C.Button {
            objectName: "homeHistoryButton"
            text: "Listening history"
            onClicked: root.historyRequested()
        }
        C.Button {
            text: "Refresh"
            visible: root.hasHome && homeVM.state === "error"
            onClicked: homeVM.refresh()
        }
    }
    WeeklyRecapDialog { id: recapDialog; recap: root.hasHome ? homeVM.recap : ({}) }
    ScrollView {
        anchors.top: header.bottom; anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        clip: true
        contentWidth: availableWidth
        Column {
            width: parent.width
            padding: theme.metrics.spacingHuge
            spacing: theme.metrics.spacingLarge
            Rectangle {
                width: parent.width - 2 * theme.metrics.spacingHuge
                implicitHeight: 72
                radius: theme.metrics.radius
                color: theme.palette.well
                visible: typeof queueVM !== "undefined" && queueVM.count > 0 && !playerVM.is_playing
                C.Label {
                    anchors.left: parent.left; anchors.leftMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Continue listening"
                    color: theme.palette.text; textStyle: "subheading"
                }
                C.Button {
                    objectName: "homeContinue"
                    anchors.right: parent.right; anchors.rightMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Play"
                    onClicked: if (root.hasHome) homeVM.continueListening()
                }
            }
            C.Label {
                width: parent.width - 2 * theme.metrics.spacingHuge
                visible: typeof activityVM !== "undefined" && (!activityVM.enabled || activityVM.privateSession || !activityVM.available)
                text: typeof activityVM !== "undefined" ? activityVM.status : ""
                wrapMode: Text.WordWrap
                color: theme.palette.textSecondary; textStyle: "small"
            }
            Repeater {
                model: root.hasHome ? homeVM.sections : []
                delegate: HomeShelf {
                    required property var modelData
                    width: parent.width - 2 * theme.metrics.spacingHuge
                    sectionKey: modelData.key
                    objectName: "homeShelf_" + sectionKey
                    title: modelData.title
                    isCards: modelData.kind === "cards"
                    reasonMap: homeVM.reasons[sectionKey] || ({})
                    // sections changes after the id vectors, keeping cached row data live.
                    trackModel: isCards ? null : homeVM.tracks(sectionKey)
                    cardModel: isCards ? homeVM.cards(sectionKey) : []
                    onSeeAllRequested: root.recentlyAddedRequested()
                }
            }
            C.Button {
                objectName: "weeklyRecapButton"
                text: "Your weekly recap"
                visible: root.hasHome && Object.keys(homeVM.recap).length > 0
                onClicked: recapDialog.open()
            }
            HomeStatStrip {
                objectName: "homeStats"
                width: parent.width - 2 * theme.metrics.spacingHuge
                stats: root.hasHome ? homeVM.stats : ({})
                trackingSince: typeof activityVM !== "undefined" ? activityVM.trackingSince : ""
            }
            Rectangle {
                objectName: "historyExplainer"
                width: parent.width - 2 * theme.metrics.spacingHuge
                implicitHeight: explainer.implicitHeight + 32
                radius: theme.metrics.radius
                color: theme.palette.selection
                visible: typeof activityVM !== "undefined" && !activityVM.explainerDismissed
                Column {
                    id: explainer
                    x: 16; y: 16; width: parent.width - 32
                    spacing: 12
                    C.Label {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "A Home that grows with your listening"
                        color: theme.palette.text; textStyle: "subheading"
                    }
                    C.Label {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "Listening history stays on this computer, in your vault. It helps you find your favourites again. You can pause recording, listen privately, or clear history in Playback settings."
                        color: theme.palette.textSecondary; textStyle: "body"
                    }
                    Row {
                        spacing: 8
                        C.Button { text: "History settings"; onClicked: root.settingsRequested() }
                        C.Button { text: "Got it"; flat: true; onClicked: activityVM.dismissExplainer() }
                    }
                }
            }
        }
    }
}
