import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import Nocturne
import App
import "../../components/controls"

Item {
    id: root
    property bool active: false
    signal backRequested()
    property string exportedPath: ""
    readonly property bool hasHistory: typeof activityVM !== "undefined" && typeof activityVM.historyModel !== "undefined"
    onActiveChanged: if (hasHistory) activityVM.setHistoryActive(active)
    Component.onCompleted: if (hasHistory) activityVM.setHistoryActive(active)
    ViewHeader {
        id: header
        width: parent.width
        title: "Listening history"
        subtitle: root.hasHistory ? activityVM.status : "Listening history is unavailable."
        AppButton { text: "Back to Home"; variant: "ghost"; onClicked: root.backRequested() }
        AppButton { text: "Refresh"; enabledAction: root.hasHistory && !activityVM.historyLoading; onClicked: activityVM.refreshHistory() }
        AppButton {
            objectName: "exportHistoryButton"
            text: root.hasHistory && activityVM.exportBusy ? "Exporting…" : "Export JSON…"
            enabledAction: root.hasHistory && activityVM.available && !activityVM.exportBusy
            onClicked: exportPicker.open()
        }
    }
    Connections {
        target: root.hasHistory ? activityVM : null
        function onHistory_exported(path) { root.exportedPath = path }
    }
    FileDialog {
        id: exportPicker
        title: "Export listening history"
        fileMode: FileDialog.SaveFile
        nameFilters: ["JSON files (*.json)"]
        defaultSuffix: "json"
        onAccepted: activityVM.exportHistory(selectedFile.toString())
    }
    Text {
        id: message
        anchors.top: header.bottom
        x: Theme.gapXl
        width: parent.width - 2 * x
        text: root.hasHistory && activityVM.historyError !== "" ? activityVM.historyError
            : (root.exportedPath !== "" ? "History exported to " + root.exportedPath : "")
        visible: text !== ""
        wrapMode: Text.WordWrap
        color: root.hasHistory && activityVM.historyError !== "" ? Theme.danger : Theme.dim; font.family: Theme.fontFamily
    }
    ListView {
        id: listing
        objectName: "activityHistoryList"
        anchors.top: message.visible ? message.bottom : header.bottom
        anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        leftMargin: Theme.gapXl; rightMargin: Theme.gapXl
        clip: true
        spacing: 4
        model: root.hasHistory ? activityVM.historyModel : null
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ScrollGesture { target: listing }
        delegate: Rectangle {
            id: historyRow
            required property int index
            required property string title
            required property string artist
            required property string when
            required property int listenedMs
            required property string outcome
            required property string contextKind
            required property string contextTitle
            required property bool removed
            width: listing.width - listing.leftMargin - listing.rightMargin
            height: 88
            radius: Theme.radius
            color: Theme.sunken
            Column {
                anchors.left: parent.left; anchors.right: play.left
                anchors.margins: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 5
                Text {
                    width: parent.width; elide: Text.ElideRight
                    text: (historyRow.title || "Removed track") + (historyRow.artist ? " · " + historyRow.artist : "")
                    color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: Theme.fzBody
                }
                Text {
                    width: parent.width; elide: Text.ElideRight
                    text: historyRow.when + " · " + Fmt.longDuration(Math.floor(historyRow.listenedMs/1000))
                        + " · " + historyRow.outcome + (historyRow.contextKind ? " · " + (historyRow.contextTitle || historyRow.contextKind) : "")
                        + (historyRow.removed ? " · Removed from library" : "")
                    color: Theme.dim; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall
                }
            }
            AppButton {
                id: play
                anchors.right: parent.right; anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "Play"
                enabledAction: !historyRow.removed
                onClicked: activityVM.playHistoryRow(historyRow.index)
            }
        }
        footer: Item {
            width: listing.width
            height: 64
            AppButton {
                anchors.centerIn: parent
                text: root.hasHistory && activityVM.historyLoading ? "Loading…" : "Load more"
                visible: root.hasHistory && (activityVM.historyHasMore || activityVM.historyLoading)
                enabledAction: root.hasHistory && activityVM.historyHasMore && !activityVM.historyLoading
                onClicked: activityVM.loadMoreHistory()
            }
        }
        Text {
            anchors.centerIn: parent
            visible: listing.count === 0 && root.hasHistory && !activityVM.historyLoading && activityVM.historyError === ""
            text: "No listening history yet."
            color: Theme.dim; font.family: Theme.fontFamily
        }
    }
}
