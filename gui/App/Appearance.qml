pragma Singleton
pragma ComponentBehavior: Bound

import QtQuick
import Kroma.Settings 1.0
import Nocturne
import Quilt.Style as S

// The listener's look choices: the mode, the accent, whether the accent follows
// the artwork, the ambient backdrop, reduced motion and the player in every
// window. Only the settings page writes them.
//
// Real properties rather than reads of `SettingsStore.value()` where they are
// used: `value()` is a method, not a notifying property, so a binding to it
// would never repaint. Each is seeded once and written back on change.
QtObject {
    id: root

    readonly property var accentKeys: Accents.keys
    function accentLabel(key) { return key === "custom" ? "Custom" : Accents.presets[key].label }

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

    // The listener's own colour, "#rrggbb" as they picked it, or "" before the first
    // time. In use while `accent` is "custom", and kept while a preset is.
    property string customAccent: _colour("customAccent")
    onCustomAccentChanged: if (root._ready) SettingsStore.setValue("customAccent", customAccent)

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

    // The main window always has one.
    property bool playerInWindows: SettingsStore.value("playerInWindows", false)
    onPlayerInWindowsChanged: if (root._ready) SettingsStore.setValue("playerInWindows", playerInWindows)

    // The player panel. A stored word this version does not know counts as the
    // starting one, and stays in the file: a newer version may have written it.
    readonly property var playerLayoutKeys: ["deck", "edge", "inline"]
    readonly property var playerLayoutLabels: ["Deck", "Edge", "Inline"]
    property string playerLayout: _choice("playerLayout", playerLayoutKeys, "deck")
    onPlayerLayoutChanged: if (root._ready) SettingsStore.setValue("playerLayout", playerLayout)

    // Deck's seek bar in an arc, and how far it curves, in percent. The slider stops
    // at these five, and anywhere between them with Ctrl.
    property bool playerArc: SettingsStore.value("playerArc", true)
    onPlayerArcChanged: if (root._ready) SettingsStore.setValue("playerArc", playerArc)
    readonly property var playerArcStops: [20, 40, 60, 80, 100]
    property real playerArcAmount: _within("playerArcAmount", playerArcStops[0], playerArcStops[4], playerArcStops[2])
    onPlayerArcAmountChanged: if (root._ready) SettingsStore.setValue("playerArcAmount", playerArcAmount)

    // Any layout, smaller.
    property bool playerCompact: SettingsStore.value("playerCompact", false)
    onPlayerCompactChanged: if (root._ready) SettingsStore.setValue("playerCompact", playerCompact)

    readonly property var playerSeekBarKeys: ["straight", "wave", "bars"]
    readonly property var playerSeekBarLabels: ["Straight", "Wave", "Bars"]
    property string playerSeekBar: _choice("playerSeekBar", playerSeekBarKeys, "straight")
    onPlayerSeekBarChanged: if (root._ready) SettingsStore.setValue("playerSeekBar", playerSeekBar)

    property bool playerCoverColours: SettingsStore.value("playerCoverColours", false)
    onPlayerCoverColoursChanged: if (root._ready) SettingsStore.setValue("playerCoverColours", playerCoverColours)

    function _choice(key, keys, start) {
        const stored = SettingsStore.value(key, start)
        return keys.includes(stored) ? stored : start
    }
    function _colour(key) {
        const stored = SettingsStore.value(key, "")
        return typeof stored === "string" && /^#[0-9a-f]{6}$/i.test(stored) ? stored : ""
    }
    function _within(key, least, most, start) {
        const stored = SettingsStore.value(key, start)
        return typeof stored === "number" && stored >= least && stored <= most ? stored : start
    }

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

    // The cover's accents, `{ a, b, la, lb, ia, ib }` like a preset, or empty when
    // there is none. The window bridges the backend into it. The chosen preset
    // is kept apart, so switching off artwork restores it immediately.
    property var artworkPalette: ({})

    // The accents for `customAccent`, in the same shape. The window bridges these too.
    property var customPalette: ({})

    function setAccent(key) {
        if (key === "custom") {
            // The first time, from the colour it replaces, so nothing jumps.
            if (!customAccent)
                customAccent = accentOf(accent)
            accent = key
        } else if (Accents.presets[key] !== undefined) {
            accent = key
        }
    }

    function _accents(key) {
        return key === "custom" && customPalette.a ? customPalette
             : Accents.presets[key] || Accents.presets.aurora
    }

    // For anything that has to paint an accent it has not selected — the
    // swatches in Settings — so a preview shows the pair that would actually
    // be used rather than the dark one in every mode.
    function accentOf(key) {
        const pair = _accents(key)
        return isLight ? pair.la : pair.a
    }

    function accentAltOf(key) {
        const pair = _accents(key)
        return isLight ? pair.lb : pair.b
    }

    // The window supplies a cover even when the accent does not follow it.
    property url artwork
    readonly property var _pair: followArtwork && artworkPalette.a ? artworkPalette : _accents(accent)

    // What the windows are drawn in: `_pair`, or on its way there. A new accent goes
    // through every window, and one that is being dragged is new several times a frame.
    // So the windows never follow it directly: once a frame they get a step closer.
    property var _shownPair: _pair
    on_PairChanged: {
        const standIn = _standIn
        _standIn = _waiting
        if (!_ready || reducedMotion || standIn) {
            _fade.stop()
            _shownPair = _pair
        } else {
            _fade.start()
        }
    }

    // At a launch Aurora stands in for a custom accent until the window has brought
    // its colours. Nobody chose that one, so nothing fades from it.
    readonly property bool _waiting: accent === "custom" && !customPalette.a
    property bool _standIn: _waiting

    readonly property bool fading: _fade.running
    readonly property FrameAnimation _fade: FrameAnimation {
        // A long frame is no reason to jump.
        onTriggered: root._stepAccent(1 - Math.exp(-Math.min(frameTime, 0.05) / 0.07))
    }
    function _stepAccent(share) {
        const next = {}
        let left = 0
        for (const key of ["a", "b", "la", "lb", "ia", "ib"]) {
            if (!_pair[key])
                continue
            const to = Qt.color(_pair[key]), shown = _shownPair[key] ?? to
            // Not one that is a colour already: `Qt.color()` rounds it to 8 bits, and
            // the last steps are smaller than that. The fade would never end.
            const from = typeof shown === "string" ? Qt.color(shown) : shown
            next[key] = _quilt.mix(from, to, share)
            left = Math.max(left, Math.abs(to.r - next[key].r), Math.abs(to.g - next[key].g), Math.abs(to.b - next[key].b))
        }
        if (left < 1 / 255) {
            _fade.stop()
            _shownPair = _pair
        } else {
            _shownPair = next
        }
    }

    // The player's colours from the cover, `{ deep, mid, hot, warm }` with those for
    // light mode in `light`, or empty. The window bridges the backend into it, like
    // the accents above.
    property var artworkPanel: ({})
    readonly property var playerPanel: (isLight ? artworkPanel.light : artworkPanel) ?? ({})
    readonly property bool playerIsColoured: playerCoverColours && !!playerPanel.mid

    // Keep specs alive for the engine's lifetime. A window can be destroyed
    // before the controls that still read its theme.
    readonly property Component _theme: Nocturne {
        accent: root._shownPair
        artwork: root.artwork
        ambient: root.ambient
    }

    // Quilt's Motion objects subscribe to reduceMotion in their constructors.
    // Resolve the singleton before creating any spec so live toggles reach all three.
    readonly property QtObject _quilt: S.Theme
    readonly property Nocturne page: _quilt && _theme.createObject(root, { drawCanvas: false })
    readonly property Nocturne shell: _quilt && _theme.createObject(root, { windowDividers: true })
    readonly property Nocturne sidebar: _quilt && _theme.createObject(root, { sidebar: true, drawCanvas: false })

    // The player's own, or the window's.
    readonly property Component _coverTheme: Nocturne {
        drawCanvas: false
        dark: NocturneCover { cover: root.artworkPanel }
        light: NocturneCoverLight { cover: root.artworkPanel.light ?? ({}) }
    }
    readonly property Nocturne _cover: _quilt && _coverTheme.createObject(root)
    readonly property Nocturne player: playerIsColoured ? _cover : shell

    readonly property list<QtObject> _bindings: [
        Binding { target: root._quilt; property: "spec"; value: root.page },
        Binding { target: root._quilt; property: "dark"; value: !root.isLight },
        Binding { target: root._quilt; property: "reduceMotion"; value: root.reducedMotion },
        Binding { target: root._quilt; property: "toolTipDelay"; value: 480 }
    ]
}
