import QtQuick
import Quilt.Controls as C
import "../../../components/settings"
import "../../../components/dialogs"

SettingsPane {
    id: pane
    title: "Playback"
    SettingsGroup {
        width: parent.width
        label: "Audio output"
        ChoiceSetting {
            width: parent.width
            label: "Output device"
            info: "System default follows your desktop, including when you connect headphones.\n\nPlaying through "
                  + playerVM.activeAudioOutputName + "."
            keywords: "speaker headphones sound"
            // Said out loud, because the music is not coming out where it was told to.
            description: playerVM.audioOutputDeviceMissing
                         ? "Disconnected. Using " + playerVM.activeAudioOutputName + " until it returns." : ""
            options: ["System default"].concat(playerVM.audioOutputDevices.map(function(d) { return d.name }))
            currentIndex: playerVM.audioOutputDevices.findIndex(function(d) { return d.id === playerVM.audioOutputDeviceId }) + 1
            onSelected: index => playerVM.audioOutputDeviceId = index === 0 ? "" : playerVM.audioOutputDevices[index - 1].id
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Volume leveling"
        ToggleSwitch {
            objectName: "volumeLeveling"
            width: parent.width
            label: "Play every song at the same loudness"
            info: "Turns loud songs down and quiet songs up as they start. The files stay as they are, and a track's own gain still applies on top.\n\n"
                  + "Kroma measures each song once, in the background. Until then it plays as it was recorded."
            keywords: "normalize normalise normalization replaygain gain lufs decibels quiet loud level volume"
            description: !levelingVM.enabled ? ""
                         : !levelingVM.available ? "Measuring songs needs ffmpeg, which is not installed."
                         : levelingVM.remaining > 0
                           ? "Measuring your library: " + levelingVM.remaining.toLocaleString(Qt.locale(), "f", 0)
                             + (levelingVM.remaining === 1 ? " song left" : " songs left")
                           : ""
            checked: levelingVM.enabled
            onToggled: v => levelingVM.enabled = v
        }
        SliderSetting {
            objectName: "volumeLevelingTarget"
            width: parent.width
            label: "Target loudness"
            info: "In LUFS, which is decibels as they are heard. −14 is about what streaming services use.\n\n"
                  + "A song quieter than this can only be turned up while the player's volume is below full. If quiet songs still stand out, choose a lower target."
            keywords: "normalize normalise lufs decibels db gain level volume"
            enabled: levelingVM.enabled
            minimum: -24; maximum: -8; step: 1; suffix: " LUFS"
            value: levelingVM.targetLufs
            onCommitted: v => levelingVM.targetLufs = v
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Queue"
        NumberSetting {
            width: parent.width
            label: "Counts as listened after"
            info: "A track played for less than this stays in the queue when you start something else."
            keywords: "seconds threshold skip history"
            minimum: 0; maximum: 60; step: 1; suffix: "s"
            value: playerVM.listenedThresholdSeconds
            onCommitted: v => playerVM.listenedThresholdSeconds = v
        }
        NumberSetting {
            width: parent.width
            label: "History length"
            info: "How many played tracks the Previous button can go back through."
            keywords: "recent previous played"
            minimum: 10; maximum: 1000; step: 10; suffix: " tracks"
            value: playerVM.maxHistorySize
            onCommitted: v => playerVM.maxHistorySize = v
        }
        ToggleSwitch {
            objectName: "autoplay"
            width: parent.width
            label: "Autoplay"
            info: "Plays similar songs from your library when an album or playlist ends. They share an artist, a genre or one of your playlists with it, and appear in the queue before the last song is over.\n\nWaits while repeat is on."
            keywords: "similar continue endless radio end queue"
            checked: playerVM.autoplay
            onToggled: v => playerVM.autoplay = v
        }
        ToggleSwitch {
            objectName: "adaptive"
            width: parent.width
            label: "Lean toward music you like"
            info: "Shuffle brings the songs you like up sooner, and Autoplay prefers them among songs that are about as similar. Kroma goes by what you finish and skip, your favorites and Suggest less.\n\n"
                  + "Shuffle still plays every song once. It keeps some of the first places for songs you have hardly heard, and what you have just heard comes later.\n\n"
                  + "Waits during a private session and while listening history is off."
            keywords: "shuffle autoplay adapt personalize personalise taste learn favorites random"
            checked: playerVM.adaptive
            onToggled: v => playerVM.adaptive = v
        }
        ToggleSwitch {
            objectName: "rememberQueue"
            width: parent.width
            label: "Remember the queue"
            info: "Brings back the queue and your place in it the next time you open Kroma. When this is off, you start with an empty queue."
            keywords: "restore launch startup save exit"
            checked: playerVM.rememberQueue
            onToggled: v => playerVM.rememberQueue = v
        }
    }
    SettingsGroup {
        width: parent.width
        label: "Listening history"
        // Only when something is wrong: what it says the rest of the time is in the
        // explanation below.
        description: activityVM.error !== "" ? activityVM.error : activityVM.available ? "" : activityVM.status
        ToggleSwitch {
            objectName: "historyEnabled"
            width: parent.width
            label: "Keep listening history"
            info: "Stored in this vault, on this computer. Turning this off keeps the history you have.\n\n"
                  + "Kroma records:\n"
                  + "• What you play, for how long, where you started it and how it ended\n"
                  + "• What Home suggests, and which suggestions were on screen\n"
                  + "• How long Kroma is open and in use\n"
                  + "• Changes to playlists, downloads, exports and backups\n\n"
                  + "What you search for is not saved.\n\n" + activityVM.status
            keywords: "privacy record track statistics"
            checked: activityVM.enabled
            onToggled: v => activityVM.enabled = v
        }
        ToggleSwitch {
            objectName: "historyPrivate"
            width: parent.width
            label: "Private session"
            info: "Leaves what you play and search for out of your history, starting with the current track. Ends when Kroma closes."
            keywords: "privacy incognito pause"
            checked: activityVM.privateSession
            onToggled: v => activityVM.privateSession = v
        }
        ChoiceSetting {
            objectName: "historyRetention"
            width: parent.width
            label: "Keep detailed history for"
            info: "Older plays are removed one by one. Your lifetime totals stay."
            keywords: "retention delete old privacy"
            options: ["Forever", "5 years", "2 years", "1 year", "90 days"]
            readonly property var days: [0, 1825, 730, 365, 90]
            currentIndex: days.indexOf(activityVM.retentionDays)
            enabled: activityVM.available && !activityVM.busy
            onSelected: index => activityVM.retentionDays = days[index]
        }
        SettingRow {
            id: clearHistory
            width: parent.width
            label: "Clear history"
            info: "Removes these plays from your history and statistics. Everything also clears Previous and your recent searches.\n\nFavorites and Suggest less stay until you change them."
            keywords: "delete erase remove privacy"
            controlWidth: 340
            readonly property var options: ["Last hour", "Today", "Last 7 days", "Everything"]
            readonly property var ranges: ["hour", "today", "week", "everything"]
            property int range: 0
            Flow {
                width: parent.width
                spacing: theme.metrics.spacingSmall
                C.ComboBox {
                    objectName: "historyClearRange"
                    width: 150
                    model: clearHistory.options
                    value: clearHistory.options[clearHistory.range]
                    Accessible.name: "How much history to clear"
                    onEdited: value => clearHistory.range = clearHistory.options.indexOf(value)
                }
                C.Button {
                    objectName: "historyClearButton"
                    text: activityVM.busy ? "Working…" : "Clear history…"
                    enabled: activityVM.available && !activityVM.busy
                    onClicked: clearHistoryDialog.open()
                }
            }
        }
    }
    ConfirmDialog {
        id: clearHistoryDialog
        objectName: "clearHistoryDialog"
        title: "Clear listening history?"
        body: "Remove " + clearHistory.options[clearHistory.range].toLowerCase()
              + " from your listening history and statistics? This cannot be undone."
        confirmText: "Clear history"
        danger: true
        onConfirmed: activityVM.clearHistory(clearHistory.ranges[clearHistory.range])
    }
}
