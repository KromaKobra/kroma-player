pragma Singleton

import QtQuick
import Kroma.Settings 1.0
import Nocturne

// The listener's look choices: the mode, the accent, whether the accent follows
// the artwork, the ambient backdrop and reduced motion. Only the settings page
// writes them.
//
// Choices only, never colours. Theme draws with them, and Quilt is told about
// them through QuiltBridge. The keys and defaults are the ones Theme.qml used,
// so settings.json needs no migration.
//
// Real properties rather than reads of `SettingsStore.value()` where they are
// used: `value()` is a method, not a notifying property, so a binding to it
// would never repaint. Each is seeded once and written back on change.
QtObject {
    id: root

    // Guards the writeback below. Every `onXChanged` fires while this object is
    // being constructed, so without it a first launch would write the whole set
    // of defaults straight back and materialise a file for settings nobody has
    // touched. `SettingsStore`'s compare-before-store absorbs the case where the
    // value was already on disk, but not the fresh-install one.
    property bool _ready: false
    Component.onCompleted: _ready = true

    // -------------------------------------------------------------- choices
    // Kept in settings.json, so they survive a lost session and travel in a
    // backup.

    property string accent: SettingsStore.value("accent", "aurora")
    onAccentChanged: if (root._ready) SettingsStore.setValue("accent", accent)

    property bool followArtwork: SettingsStore.value("followArtwork", true)
    onFollowArtworkChanged: if (root._ready) SettingsStore.setValue("followArtwork", followArtwork)

    // "dark" | "light" | "system". Defaults to following the desktop: an
    // interface that opens bright on a dark desktop at midnight is the one
    // complaint a music player cannot answer for.
    property string themeMode: SettingsStore.value("themeMode", "system")
    onThemeModeChanged: if (root._ready) SettingsStore.setValue("themeMode", themeMode)

    property bool ambient: SettingsStore.value("ambient", true)
    onAmbientChanged: if (root._ready) SettingsStore.setValue("ambient", ambient)

    property bool reducedMotion: SettingsStore.value("reducedMotion", false)
    onReducedMotionChanged: if (root._ready) SettingsStore.setValue("reducedMotion", reducedMotion)

    // ----------------------------------------------------------------- mode

    readonly property var modeKeys: ["system", "light", "dark"]
    readonly property var modeLabels: ["System", "Light", "Dark"]

    // Qt reports the desktop's scheme here and re-reports it when the desktop
    // changes, so "system" follows along live rather than only at startup.
    readonly property bool _systemLight:
        Application.styleHints.colorScheme === Qt.ColorScheme.Light

    readonly property bool isLight:
        themeMode === "light"
        || (themeMode !== "dark" && _systemLight)

    // The mode actually in force, with "system" already resolved.
    readonly property string mode: isLight ? "light" : "dark"

    function setMode(key) {
        if (modeKeys.indexOf(key) >= 0)
            themeMode = key
    }

    // Tell Qt which scheme it is drawing for. Nocturne styles its own controls,
    // but the handful that fall through to QtQuick Controls — scroll bars above
    // all — take their colours from here, and would otherwise stay dark on a
    // light interface whose owner had overridden the desktop.
    //
    // `Unknown` is Qt's own word for "no override": assigning it hands the
    // property back to the desktop, which is exactly what "system" means and is
    // why `_systemLight` above can keep reading the same property without ever
    // seeing a value of ours.
    property Binding schemeOverride: Binding {
        target: Application.styleHints
        property: "colorScheme"
        value: root.themeMode === "light" ? Qt.ColorScheme.Light
             : root.themeMode === "dark"  ? Qt.ColorScheme.Dark
             : Qt.ColorScheme.Unknown
        restoreMode: Binding.RestoreNone
    }

    // --------------------------------------------------------------- accent

    // The cover's accent pair, `{ a, b, la, lb }` like a preset, or empty when
    // there is none. The window bridges the backend into it. The chosen preset
    // is kept apart, so switching off artwork restores it immediately.
    property var artworkPalette: ({})

    function setAccent(key) {
        if (Theme.accentTable[key] !== undefined)
            accent = key
    }

    // For anything that has to paint an accent it has not selected — the
    // swatches in Settings — so a preview shows the pair that would actually
    // be used rather than the dark one in every mode.
    function accentOf(key) {
        var preset = Theme.accentTable[key] || Theme.accentTable["aurora"]
        return isLight ? preset.la : preset.a
    }

    function accentAltOf(key) {
        var preset = Theme.accentTable[key] || Theme.accentTable["aurora"]
        return isLight ? preset.lb : preset.b
    }
}
