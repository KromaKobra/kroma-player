import QtQuick
import Nocturne
import "../../../components/settings"

SettingsPane {
    id: pane
    title: "Backing tracks"
    description: "Fine-tune how instrumentals play."
    SettingsGroup {
        width: parent.width
        title: "Instrumental playback"
        visible: typeof playerVM !== "undefined"
        searchAvailable: typeof playerVM !== "undefined"
        ChoiceSetting {
            width: parent.width
            label: "When no instrumental exists"
            description: "Choose what happens as the queue advances in instrumental mode. Tracks you pick manually always play."
            segmented: true
            options: ["Play the mix", "Skip the track"]
            currentIndex: typeof playerVM !== "undefined" && playerVM.backingMissingBehavior === "skip" ? 1 : 0
            onSelected: function(index) { playerVM.backingMissingBehavior = index === 1 ? "skip" : "mix" }
        }
        SliderSetting {
            width: parent.width
            label: "Instrumental level"
            description: "Adjust every instrumental during playback without changing its file. For more boost, leave some room below full player volume."
            keywords: "gain loudness decibels volume"
            minimum: -12; maximum: 12; step: 0.5; decimals: 1; suffix: " dB"
            value: typeof playerVM !== "undefined" ? playerVM.backingGainDb : 0
            onCommitted: function(v) { playerVM.backingGainDb = v }
        }
    }
}
