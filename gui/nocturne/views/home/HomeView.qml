import QtQuick
import QtQuick.Controls
import Nocturne
import "../../components/controls"
import "../../components/home"
import "../../components/library"

Item {
    id: root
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
        AppButton {
            objectName: "homeHistoryButton"
            text: "Listening history"
            onClicked: root.historyRequested()
        }
        AppButton {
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
            padding: Theme.gapXl
            spacing: Theme.gapLg
            Rectangle {
                width: parent.width - 2 * Theme.gapXl
                implicitHeight: 72
                radius: Theme.radius
                color: Theme.sunken
                visible: typeof queueVM !== "undefined" && queueVM.count > 0 && !playerVM.is_playing
                Text {
                    anchors.left: parent.left; anchors.leftMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Continue listening"
                    color: Theme.text; font.family: Theme.displayFamily; font.pixelSize: Theme.fzMed
                }
                AppButton {
                    objectName: "homeContinue"
                    anchors.right: parent.right; anchors.rightMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Play"
                    onClicked: if (root.hasHome) homeVM.continueListening()
                }
            }
            Text {
                width: parent.width - 2 * Theme.gapXl
                visible: typeof activityVM !== "undefined" && (!activityVM.enabled || activityVM.privateSession || !activityVM.available)
                text: typeof activityVM !== "undefined" ? activityVM.status : ""
                wrapMode: Text.WordWrap
                color: Theme.dim; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall
            }
            Repeater {
                model: root.hasHome ? homeVM.sections : []
                delegate: HomeShelf {
                    required property var modelData
                    width: parent.width - 2 * Theme.gapXl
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
            AppButton {
                objectName: "weeklyRecapButton"
                text: "Your weekly recap"
                visible: root.hasHome && Object.keys(homeVM.recap).length > 0
                onClicked: recapDialog.open()
            }
            HomeStatStrip {
                objectName: "homeStats"
                width: parent.width - 2 * Theme.gapXl
                stats: root.hasHome ? homeVM.stats : ({})
                trackingSince: typeof activityVM !== "undefined" ? activityVM.trackingSince : ""
            }
            Rectangle {
                objectName: "historyExplainer"
                width: parent.width - 2 * Theme.gapXl
                implicitHeight: explainer.implicitHeight + 32
                radius: Theme.radius
                color: Theme.accentSoft
                visible: typeof activityVM !== "undefined" && !activityVM.explainerDismissed
                Column {
                    id: explainer
                    x: 16; y: 16; width: parent.width - 32
                    spacing: 12
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "A Home that grows with your listening"
                        color: Theme.text; font.family: Theme.displayFamily; font.pixelSize: Theme.fzMed
                    }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "Listening history stays on this computer, in your vault. It helps you find your favourites again. You can pause recording, listen privately, or clear history in Playback settings."
                        color: Theme.dim; font.family: Theme.fontFamily; font.pixelSize: Theme.fzBody
                    }
                    Row {
                        spacing: 8
                        AppButton { text: "History settings"; onClicked: root.settingsRequested() }
                        AppButton { text: "Got it"; variant: "ghost"; onClicked: activityVM.dismissExplainer() }
                    }
                }
            }
        }
    }
}
