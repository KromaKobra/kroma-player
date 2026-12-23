import QtQuick

// The player in the colours of the playing track's cover, in dark mode;
// NocturneCoverLight.qml has those for light mode. `cover` holds the four that `extract_panel()` finds: `deep`, `mid`
// and `hot` from the dark side of the background to the bright one, and `warm`
// for what is lit. Their brightness is always the same, so white is readable on
// all of it.
NocturneColors {
    property var cover: ({})
    readonly property color deep: cover.deep ?? "#141414"
    readonly property color mid: cover.mid ?? "#343434"
    readonly property color warm: cover.warm ?? "#E4E4E4"

    dark: true
    primary: warm
    secondary: warm
    accentInk: deep
    foreground: "#FFFFFF"
    textSecondary: Qt.rgba(1, 1, 1, 0.80)
    textTertiary: Qt.rgba(1, 1, 1, 0.75)
    hairline: Qt.rgba(1, 1, 1, 0.16)
    borderSoft: Qt.rgba(1, 1, 1, 0.10)
    borderStrong: Qt.rgba(1, 1, 1, 0.24)
    controlHover: Qt.rgba(1, 1, 1, 0.12)
    controlFill: Qt.rgba(1, 1, 1, 0.24)
    playerBar: mid
    keyTop: Qt.tint(mid, Qt.rgba(1, 1, 1, 0.22))
    keyBottom: Qt.tint(mid, Qt.rgba(1, 1, 1, 0.09))
    rimTop: Qt.rgba(1, 1, 1, 0.42)
    rimBottom: Qt.rgba(1, 1, 1, 0.08)
    keyShadow: Qt.rgba(0, 0, 0, 0.30)
    handleRing: deep

    // Hints and menus opened from the player.
    canvas: deep
    surface: deep
    card: mid
    fieldFill: deep
    panelFill: deep
    raised: mid
    dialog: deep
    toast: deep
    toolTip: deep
    scrim: Qt.rgba(0, 0, 0, 0.66)
    error: "#FCA5A5"
    success: "#86EFAC"
    warning: "#FCD34D"
    warningInk: "#1A1206"
    removeBed: "#3F1218"
    removeBedInk: "#FECACA"
    ambientBrightness: -0.34
    ambientSaturation: 0.55
}
