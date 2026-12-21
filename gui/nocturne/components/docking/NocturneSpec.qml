import QtQuick
import Nocturne
import App
import Quilt.Style as S

// Nocturne's tokens in the roles Quilt draws with. Every value is a binding on
// Nocturne's Theme, which stays the only place one is written down, so a new
// accent, cover, mode or motion setting reaches Quilt as it reaches the rest
// of the interface.
//
// Theme has already resolved each token for the mode in force, so this is a
// one-mode spec whose only palette follows it: `light` is the slot, not the
// look, and no single panel can be light while the window is dark. The palette
// is written inline because Quilt may ask for it before bindings have run.
S.ThemeSpec {
    id: spec

    // Draw panels in the sidebars' translucent material instead of leaving
    // them clear over the backdrop. See QuiltBridge.
    property bool sidebar: false
    property bool windowDividers: false

    name: sidebar ? "Nocturne sidebar" : "Nocturne"
    look: Component { NocturneLook { sidebar: spec.sidebar; windowDividers: spec.windowDividers } }

    light: S.Colors {
        dark: !Appearance.isLight

        canvas: Theme.bg
        surface: Theme.surface
        raised: Theme.menuBg
        control: Theme.sunken
        controlHover: Theme.raised
        controlFill: Theme.groove
        controlBorder: Theme.line
        border: Theme.line
        well: Theme.sunken

        text: Theme.text
        textSecondary: Theme.dim
        textTertiary: Theme.faint

        accent: Theme.accent
        accent2: Theme.accentAlt
        accentInk: Theme.accentInk
        driven: Theme.accentAlt
        error: Theme.danger
        warning: Theme.warning
        danger: Theme.closeHover
        dangerInk: Theme.closeHoverInk

        selection: Theme.accentSoft
        textSelection: Theme.alpha(Theme.accent, 0.45)
        rowHover: Theme.alpha(Theme.text, 0.05)
    }

    type {
        fontFamily: Theme.fontFamily
        fontSize: Theme.fzBody
        fontSizeSmall: Theme.fzSmall
        fontWeight: Font.Medium
        fontWeightStrong: Font.DemiBold
        // Nocturne leaves text at Qt's default. Native rendering beside it
        // reads as a second typeface.
        textRenderType: Text.QtRendering
    }

    metrics {
        controlHeight: Theme.controlHeight
        tabHeight: Theme.controlHeight
        controlPadding: 12
        gap: 0
        radius: Theme.radius
        controlRadius: Theme.radiusSm
        innerRadius: Theme.radiusSm
        focusWidth: Theme.focusWidth
        switchWidth: Theme.switchWidth
        switchHeight: Theme.switchHeight
        checkSize: Theme.checkSize
        trackThickness: Theme.grooveHeight
        thumbSize: Theme.thumbSize
    }

    // Reduced motion zeroes all of these through S.Theme.reduceMotion.
    motion {
        durationFast: Theme.fast
        duration: Theme.normal
        durationLayout: Theme.normal
        easing: Theme.easing
        springFrequency: 8      // a press settles in about Theme.fast, with no bounce
    }
}
