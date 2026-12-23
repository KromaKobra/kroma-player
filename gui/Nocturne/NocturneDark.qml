import QtQuick

NocturneColors {
    dark: true
    canvas: "#08090D"
    surface: "#0F1118"
    card: "#161A24"
    controlHover: "#1E2331"
    fieldFill: "#0B0D13"
    foreground: "#EDEFF5"
    textSecondary: "#9BA3B7"
    textTertiary: "#646C81"
    error: "#F87171"
    success: "#4ADE80"
    warning: "#FBBF24"
    hairline: Qt.rgba(1, 1, 1, 0.07)
    borderSoft: Qt.rgba(1, 1, 1, 0.04)
    borderStrong: Qt.rgba(1, 1, 1, 0.13)
    playerBar: "#0A0C12"
    keyTop: Qt.tint(playerBar, tint(foreground, 0.15))
    keyBottom: Qt.tint(playerBar, tint(foreground, 0.05))
    rimTop: Qt.rgba(1, 1, 1, 0.30)
    rimBottom: Qt.rgba(1, 1, 1, 0.05)
    keyShadow: Qt.rgba(0, 0, 0, 0.45)
    panelFill: "#0C0E15"
    raised: "#11131A"
    dialog: "#12141C"
    toast: "#151821"
    toolTip: "#0A0C12"
    scrim: Qt.rgba(0.016, 0.020, 0.039, 0.66)
    accentInk: "#0A0B10"
    warningInk: "#1A1206"
    removeBed: "#3F1218"
    removeBedInk: "#FECACA"
    glass: Qt.rgba(1, 1, 1, 0.05)
    glassEnd: Qt.rgba(1, 1, 1, 0.018)
    glassHover: Qt.rgba(1, 1, 1, 0.095)
    glassHoverEnd: Qt.rgba(1, 1, 1, 0.045)
    glassRim: Qt.rgba(1, 1, 1, 0.085)
    glassLight: Qt.rgba(1, 1, 1, 0.46)
    glassLightFar: Qt.rgba(1, 1, 1, 0.20)
    glassLightFocus: Qt.rgba(1, 1, 1, 0.72)
    ambientBrightness: -0.34
    ambientSaturation: 0.55
}
