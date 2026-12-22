import QtQuick
import "../../../components/settings"

SettingsPane {
    id: pane
    title: "Backing"
    SettingsGroup {
        width: parent.width
        label: "Instrumental playback"
        ChoiceSetting {
            width: parent.width
            label: "When no instrumental exists"
            info: "What the queue does in instrumental mode when a track has no instrumental. A track you pick yourself always plays."
            keywords: "missing karaoke skip mix"
            segmented: true
            options: ["Play the mix", "Skip the track"]
            currentIndex: playerVM.backingMissingBehavior === "skip" ? 1 : 0
            onSelected: index => playerVM.backingMissingBehavior = index === 1 ? "skip" : "mix"
        }
        SliderSetting {
            width: parent.width
            label: "Instrumental level"
            info: "Makes every instrumental louder or quieter as it plays. The files stay as they are. To boost them, keep the player’s volume a little below full."
            keywords: "gain loudness decibels volume"
            minimum: -12; maximum: 12; step: 0.5; decimals: 1; suffix: " dB"
            value: playerVM.backingGainDb
            onCommitted: v => playerVM.backingGainDb = v
        }
    }
}
