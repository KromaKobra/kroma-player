pragma Singleton

import QtQuick
import App
import Quilt.Style as S

// Compatibility names for views still importing Nocturne. Reading Appearance
// installs the app theme even when the fixed shell loads before any dock.
QtObject {
    readonly property S.ThemeInstance _t: Appearance.page && S.Theme.instance

    function alpha(c: color, a: real): color { return _t.alpha(c, a) }

    readonly property color bg: _t.palette.canvas
    readonly property color surface: _t.palette.surface
    readonly property color raised: _t.palette.controlHover
    readonly property color menuBg: _t.palette.raised
    readonly property color sunken: _t.palette.well
    readonly property color text: _t.palette.text
    readonly property color dim: _t.palette.textSecondary
    readonly property color faint: _t.palette.textTertiary
    readonly property color danger: _t.palette.error
    readonly property color positive: _t.palette.success
    readonly property color warning: _t.palette.warning
    readonly property color line: _t.palette.border
    readonly property color groove: _t.palette.controlFill
    readonly property color accent: _t.palette.accent
    readonly property color accentAlt: _t.palette.accent2
    readonly property color accentInk: _t.palette.accentInk
    readonly property color accentSoft: _t.palette.selection
    readonly property color closeHover: _t.palette.danger
    readonly property color closeHoverInk: _t.palette.dangerInk
    readonly property color scrim: _t.palette.scrim

    readonly property color card: _t.tokens.card
    readonly property color lineSoft: _t.tokens.borderSoft
    readonly property color lineHard: _t.tokens.borderStrong
    readonly property color barBg: _t.tokens.playerBar
    readonly property color panelBg: _t.tokens.panelFill
    readonly property color dialogBg: _t.tokens.dialog
    readonly property color toastBg: _t.tokens.toast
    readonly property color tooltipBg: _t.tokens.toolTip
    readonly property color warningInk: _t.tokens.warningInk
    readonly property color dangerBed: _t.tokens.removeBed
    readonly property color dangerBedInk: _t.tokens.removeBedInk
    readonly property color imageScrim: _t.tokens.imageScrim
    readonly property color imageInk: _t.tokens.imageInk
    readonly property color accentGlow: _t.tokens.accentGlow
    readonly property real ambientBrightness: _t.tokens.ambientBrightness
    readonly property real ambientSaturation: _t.tokens.ambientSaturation

    readonly property string fontFamily: _t.type.fontFamily
    readonly property string displayFamily: _t.type.fontFamilyTitle
    readonly property int fzBody: _t.type.fontSize
    readonly property int fzSmall: _t.type.fontSizeSmall
    readonly property int fzTiny: _t.type.fontSizeTitle

    readonly property int radiusSm: _t.metrics.controlRadius
    readonly property int radius: _t.metrics.radius
    readonly property int gapXs: _t.metrics.spacingTiny
    readonly property int gapSm: _t.metrics.spacingSmall
    readonly property int gap: _t.metrics.spacing
    readonly property int gapLg: _t.metrics.spacingLarge
    readonly property int gapXl: _t.metrics.spacingHuge
    readonly property int titleBarHeight: _t.metrics.titleBarHeight
    readonly property int controlHeight: _t.metrics.controlHeight
    readonly property int focusWidth: _t.metrics.focusWidth
    readonly property int switchWidth: _t.metrics.switchWidth
    readonly property int switchHeight: _t.metrics.switchHeight
    readonly property int checkSize: _t.metrics.checkSize
    readonly property int thumbSize: _t.metrics.thumbSize
    readonly property int grooveHeight: _t.metrics.trackThickness

    readonly property int fast: _t.motion.durationFast
    readonly property int normal: _t.motion.duration
    readonly property int slow: _t.motion.durationSlow
    readonly property int easing: _t.motion.easing

    readonly property color panelLine: _t.look.panelDivider.rest.fill
    readonly property int radiusLg: _t.look.radiusLg
    readonly property int radiusXl: _t.look.radiusXl
    readonly property int rowHeight: _t.look.rowHeight
    readonly property int navWidth: _t.look.navWidth
    readonly property int playerHeight: _t.look.playerHeight
    readonly property int tooltipDelay: S.Theme.toolTipDelay
    readonly property int fzMicro: _t.look.textStyles.micro.size
    readonly property int fzMed: _t.look.textStyles.subheading.size
    readonly property int fzLarge: _t.look.textStyles.heading.size
    readonly property int fzTitle: _t.look.textStyles.pageTitle.size
    readonly property int fzHero: _t.look.textStyles.hero.size
}
