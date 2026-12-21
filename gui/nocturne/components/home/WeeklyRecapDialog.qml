import QtQuick
import QtQuick.Controls
import Nocturne
import App
import "../controls"

Popup {
    id: root
    objectName: "weeklyRecapDialog"
    property var recap: ({})
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(560, parent ? parent.width - 48 : 560)
    height: Math.min(body.implicitHeight + 40, parent ? parent.height - 48 : 650)
    modal: true
    dim: true
    padding: 20
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: Rectangle { color: Theme.dialogBg; radius: Theme.radiusLg; border.color: Theme.lineHard }
    contentItem: ScrollView {
        clip: true
        contentWidth: availableWidth
        Column {
            id: body
            width: parent.width
            spacing: 12
            Text { text: "Your week in music"; color: Theme.text; font.family: Theme.displayFamily; font.pixelSize: Theme.fzMed }
            Text { text: (root.recap.start || "") + " — " + (root.recap.end || ""); color: Theme.dim; font.family: Theme.fontFamily }
            Text {
                width: parent.width; wrapMode: Text.WordWrap
                text: Fmt.longDuration(Math.floor((root.recap.listened_ms || 0)/1000)) + " listened · "
                    + (root.recap.plays || 0) + " plays · " + (root.recap.first_heard || 0) + " tracks first heard"
                color: Theme.text; font.family: Theme.fontFamily
            }
            Text {
                width: parent.width; wrapMode: Text.WordWrap
                text: root.recap.change_ms === null || root.recap.change_ms === undefined ? "Your first full tracked week"
                    : Fmt.longDuration(Math.floor(Math.abs(root.recap.change_ms)/1000))
                      + (root.recap.change_ms >= 0 ? " more than the week before" : " less than the week before")
                color: Theme.dim; font.family: Theme.fontFamily
            }
            Text { visible: (root.recap.tracks || []).length > 0; text: "TOP TRACKS"; color: Theme.faint; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall }
            Repeater {
                model: root.recap.tracks || []
                delegate: AppButton {
                    required property var modelData
                    required property int index
                    width: parent.width
                    text: (index + 1) + ". " + (modelData.title || "Removed track") + " · " + modelData.plays + " plays"
                    variant: "ghost"
                    enabledAction: modelData.id !== null
                    onClicked: homeVM.playRecapTrack(index)
                }
            }
            Text { text: "TOP ARTISTS"; color: Theme.faint; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall }
            Repeater {
                model: root.recap.artists || []
                delegate: Text {
                    required property var modelData
                    width: parent.width; wrapMode: Text.WordWrap
                    text: modelData.name + " · " + Fmt.longDuration(Math.floor(modelData.listened_ms/1000))
                    color: Theme.dim; font.family: Theme.fontFamily
                }
            }
            Text {
                property string day: root.recap.busiest_day || ""
                text: "Busiest day: " + day.slice(0, 4) + "-" + day.slice(4, 6) + "-" + day.slice(6, 8)
                color: Theme.dim; font.family: Theme.fontFamily
            }
            AppButton { text: "Close"; onClicked: root.close() }
        }
    }
}
