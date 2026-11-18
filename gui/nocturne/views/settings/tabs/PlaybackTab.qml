import QtQuick
import Nocturne
import "../../../components/settings"
import "../../../components/dialogs"

SettingsPane {
    id: pane
    title: "Playback"
    description: "Choose where you listen and how your queue remembers."
    SettingsGroup {
        width: parent.width
        title: "Audio output"
        visible: typeof playerVM !== "undefined"
        searchAvailable: typeof playerVM !== "undefined"
        ChoiceSetting {
            width: parent.width
            label: "Output device"
            description: "System default follows your desktop’s audio output, including connected headphones."
            keywords: "speaker headphones sound audio"
            options: typeof playerVM === "undefined" ? [] : ["System default"].concat(playerVM.audioOutputDevices.map(function(d) { return d.name }))
            currentIndex: typeof playerVM === "undefined" ? 0 : playerVM.audioOutputDevices.findIndex(function(d) { return d.id === playerVM.audioOutputDeviceId }) + 1
            onSelected: function(index) { playerVM.audioOutputDeviceId = index === 0 ? "" : playerVM.audioOutputDevices[index - 1].id }
        }
        Text {
            width: parent.width
            wrapMode: Text.WordWrap
            text: typeof playerVM === "undefined" ? "" : (playerVM.audioOutputDeviceMissing ? "Selected device disconnected. Using " : "Currently playing through ") + playerVM.activeAudioOutputName + (playerVM.audioOutputDeviceMissing ? " until it returns." : ".")
            color: typeof playerVM !== "undefined" && playerVM.audioOutputDeviceMissing ? Theme.warning : Theme.dim
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzSmall
        }
    }
    SettingsGroup {
        width: parent.width
        title: "Queue & history"
        visible: typeof playerVM !== "undefined"
        searchAvailable: typeof playerVM !== "undefined"
        NumberSetting {
            width: parent.width
            label: "Counts as listened after"
            description: "Tracks played for less than this stay in the queue when you start something else."
            minimum: 0; maximum: 60; step: 1; suffix: "s"
            value: typeof playerVM !== "undefined" ? playerVM.listenedThresholdSeconds : 3
            onCommitted: function(v) { playerVM.listenedThresholdSeconds = v }
        }
        NumberSetting {
            width: parent.width
            label: "History length"
            description: "Number of played tracks to remember. The Previous button steps through this history."
            minimum: 10; maximum: 1000; step: 10; suffix: " tracks"
            value: typeof playerVM !== "undefined" ? playerVM.maxHistorySize : 100
            onCommitted: function(v) { playerVM.maxHistorySize = v }
        }
        NumberSetting {
            width: parent.width
            label: "Queue saved on exit"
            description: "Maximum tracks restored on your next launch. Set to 0 to start with an empty queue."
            minimum: 0; maximum: 5000; step: 50; suffix: " tracks"
            value: typeof playerVM !== "undefined" ? playerVM.persistedQueueLimit : 500
            onCommitted: function(v) { playerVM.persistedQueueLimit = v }
        }
    }

    SettingsGroup {
        width: parent.width
        title: "Listening history"
        visible: typeof activityVM !== "undefined"
        searchAvailable: typeof activityVM !== "undefined"
        ToggleSwitch {
            objectName: "historyEnabled"
            width: parent.width
            label: "Keep listening history"
            description: "Store what you hear in this vault, on this computer. Existing history stays until you clear it."
            checked: typeof activityVM !== "undefined" && activityVM.enabled
            onToggled: function(v) { activityVM.enabled = v }
        }
        ToggleSwitch {
            objectName: "historyPrivate"
            width: parent.width
            label: "Private session"
            description: "Discard the current listen and pause history and recent searches. Resets when Kroma closes."
            checked: typeof activityVM !== "undefined" && activityVM.privateSession
            onToggled: function(v) { activityVM.privateSession = v }
        }
        ChoiceSetting {
            objectName: "historyRetention"
            width: parent.width
            label: "Keep detailed history for"
            description: "Older detail is removed. Lifetime listening totals are retained."
            options: ["Forever", "5 years", "2 years", "1 year", "90 days"]
            readonly property var days: [0, 1825, 730, 365, 90]
            currentIndex: typeof activityVM !== "undefined" ? days.indexOf(activityVM.retentionDays) : 0
            enabled: typeof activityVM !== "undefined" && activityVM.available && !activityVM.busy
            onSelected: function(index) { activityVM.retentionDays = days[index] }
        }
        ChoiceSetting {
            id: clearRange
            objectName: "historyClearRange"
            width: parent.width
            label: "Clear history from"
            description: "Removes these listens from history and statistics. Everything also clears Previous and recent searches."
            options: ["Last hour", "Today", "Last 7 days", "Everything"]
            property int selectedRange: 0
            readonly property var ranges: ["hour", "today", "week", "everything"]
            currentIndex: selectedRange
            onSelected: function(index) { selectedRange = index }
        }
        SettingRow {
            width: parent.width
            label: "Clear listening history"
            description: "Clearing cannot be undone."
            SettingButton {
                objectName: "historyClearButton"
                text: typeof activityVM !== "undefined" && activityVM.busy ? "Working…" : "Clear history…"
                enabled: typeof activityVM !== "undefined" && activityVM.available && !activityVM.busy
                onClicked: clearHistoryDialog.open()
            }
        }
        Text {
            objectName: "historyStatus"
            width: parent.width; wrapMode: Text.WordWrap
            text: typeof activityVM !== "undefined" ? activityVM.status : ""
            color: Theme.dim; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall
        }
        Text {
            width: parent.width; wrapMode: Text.WordWrap
            text: typeof activityVM !== "undefined" ? activityVM.error : ""
            visible: text !== ""
            color: Theme.danger; font.family: Theme.fontFamily; font.pixelSize: Theme.fzSmall
        }
    }
    ConfirmDialog {
        id: clearHistoryDialog
        objectName: "clearHistoryDialog"
        title: "Clear listening history?"
        body: "Remove " + clearRange.options[clearRange.selectedRange].toLowerCase()
              + " from your listening history and statistics? This cannot be undone."
        confirmText: "Clear history"
        danger: true
        onConfirmed: activityVM.clearHistory(clearRange.ranges[clearRange.selectedRange])
    }
}
