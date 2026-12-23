import QtQuick

// NocturneCover.qml for light mode. `cover` holds the `light` colours that
// `extract_panel()` finds: `deep`, `mid` and `hot` are a pale background, `warm`
// fills what is lit, and `ink` is for words and icons that are. Their brightness
// is always the same, so black is readable on all of it.
NocturneColors {
    property var cover: ({})
    readonly property color deep: cover.deep ?? "#EEEEEE"
    readonly property color mid: cover.mid ?? "#DEDEDE"
    readonly property color warm: cover.warm ?? "#9A9A9A"

    dark: false
    primary: warm
    secondary: warm
    accentText: cover.ink ?? "#4A4A4A"
    accent2Text: accentText
    accentInk: foreground
    foreground: "#111318"
    textSecondary: tint(foreground, 0.80)
    textTertiary: tint(foreground, 0.72)
    hairline: tint(foreground, 0.13)
    borderSoft: tint(foreground, 0.08)
    borderStrong: tint(foreground, 0.24)
    controlHover: tint(foreground, 0.08)
    controlFill: tint(foreground, 0.16)
    playerBar: mid
    keyTop: Qt.tint(mid, Qt.rgba(1, 1, 1, 0.92))
    keyBottom: Qt.tint(mid, Qt.rgba(1, 1, 1, 0.62))
    rimTop: "#FFFFFF"
    rimBottom: tint(foreground, 0.12)
    keyShadow: Qt.rgba(0.118, 0.133, 0.235, 0.22)

    // Hints and menus opened from the player.
    canvas: deep
    surface: deep
    card: "#FFFFFF"
    fieldFill: mid
    panelFill: deep
    raised: deep
    dialog: deep
    toast: deep
    toolTip: deep
    scrim: Qt.rgba(0.102, 0.114, 0.145, 0.42)
    error: "#A81E1E"
    success: "#0B5E33"
    warning: "#7A4509"
    warningInk: "#FFFFFF"
    removeBed: "#C62222"
    removeBedInk: "#FFFFFF"
    ambientBrightness: 0.30
    ambientSaturation: 0.42
}
