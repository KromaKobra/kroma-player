import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../controls"

Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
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
    background: S.Part { name: "dialog"; kind: S.Part.Popup; theme: S.ThemeScope.instance }
    contentItem: ScrollView {
        clip: true
        contentWidth: availableWidth
        Column {
            id: body
            width: parent.width
            spacing: 12
            C.Label { text: "Your week in music"; color: theme.palette.text; textStyle: "subheading"}
            C.Label { textStyle: "body"; text: (root.recap.start || "") + " — " + (root.recap.end || ""); color: theme.palette.textSecondary; }
            C.Label {
                textStyle: "body"
                width: parent.width; wrapMode: Text.WordWrap
                text: Fmt.longDuration(Math.floor((root.recap.listened_ms || 0)/1000)) + " listened · "
                    + (root.recap.plays || 0) + " plays · " + (root.recap.first_heard || 0) + " tracks first heard"
                color: theme.palette.text;            }
            C.Label {
                textStyle: "body"
                width: parent.width; wrapMode: Text.WordWrap
                text: root.recap.change_ms === null || root.recap.change_ms === undefined ? "Your first full tracked week"
                    : Fmt.longDuration(Math.floor(Math.abs(root.recap.change_ms)/1000))
                      + (root.recap.change_ms >= 0 ? " more than the week before" : " less than the week before")
                color: theme.palette.textSecondary;            }
            C.Label { visible: (root.recap.tracks || []).length > 0; text: "TOP TRACKS"; color: theme.palette.textTertiary; textStyle: "small"}
            Repeater {
                model: root.recap.tracks || []
                delegate: C.Button {
                    required property var modelData
                    required property int index
                    width: parent.width
                    text: (index + 1) + ". " + (modelData.title || "Removed track") + " · " + modelData.plays + " plays"
                    flat: true
                    enabled: modelData.id !== null
                    onClicked: homeVM.playRecapTrack(index)
                }
            }
            C.Label { text: "TOP ARTISTS"; color: theme.palette.textTertiary; textStyle: "small"}
            Repeater {
                model: root.recap.artists || []
                delegate: C.Label { textStyle: "body";
                    required property var modelData
                    width: parent.width; wrapMode: Text.WordWrap
                    text: modelData.name + " · " + Fmt.longDuration(Math.floor(modelData.listened_ms/1000))
                    color: theme.palette.textSecondary;                }
            }
            C.Label {
                textStyle: "body"
                property string day: root.recap.busiest_day || ""
                text: "Busiest day: " + day.slice(0, 4) + "-" + day.slice(4, 6) + "-" + day.slice(6, 8)
                color: theme.palette.textSecondary;            }
            C.Button { text: "Close"; onClicked: root.close() }
        }
    }
}
