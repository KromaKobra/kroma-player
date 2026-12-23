pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import "Icons.js" as Glyphs

S.ThemeSpec {
    id: spec

    property var accent: Accents.presets.aurora
    property url artwork
    property bool ambient: true
    property bool drawCanvas: true
    property bool sidebar: false
    property bool windowDividers: false

    name: sidebar ? "Nocturne sidebar" : "Nocturne"
    credits: "Barlow by The Barlow Project Authors (SIL Open Font License 1.1)."
    fonts: [
        Qt.resolvedUrl("fonts/Barlow-Black.ttf"),
        Qt.resolvedUrl("fonts/Barlow-BlackItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-Bold.ttf"),
        Qt.resolvedUrl("fonts/Barlow-BoldItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-ExtraBold.ttf"),
        Qt.resolvedUrl("fonts/Barlow-ExtraBoldItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-ExtraLight.ttf"),
        Qt.resolvedUrl("fonts/Barlow-ExtraLightItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-Italic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-Light.ttf"),
        Qt.resolvedUrl("fonts/Barlow-LightItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-Medium.ttf"),
        Qt.resolvedUrl("fonts/Barlow-MediumItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-Regular.ttf"),
        Qt.resolvedUrl("fonts/Barlow-SemiBold.ttf"),
        Qt.resolvedUrl("fonts/Barlow-SemiBoldItalic.ttf"),
        Qt.resolvedUrl("fonts/Barlow-Thin.ttf"),
        Qt.resolvedUrl("fonts/Barlow-ThinItalic.ttf")
    ]

    dark: NocturneDark { primary: spec.accent.a; secondary: spec.accent.b }
    light: NocturneLight {
        primary: spec.accent.la; secondary: spec.accent.lb
        accentText: spec.accent.ia ?? primary; accent2Text: spec.accent.ib ?? secondary
    }

    type {
        fontFamily: "Barlow"
        fontSize: 13
        fontSizeSmall: 12
        fontSizeTitle: 11
        titleLetterSpacing: 1.4
        fontWeight: Font.Medium
        fontWeightStrong: Font.DemiBold
        textRenderType: Text.QtRendering
        icons: Glyphs.glyphs
        iconGrid: 24
        iconStrokeWidth: 0.85
    }

    metrics {
        controlHeight: 36
        tabHeight: 36
        titleBarHeight: 48
        controlPadding: 12
        gap: 0
        spacingTiny: 4
        spacingSmall: 8
        spacing: 14
        spacingLarge: 22
        spacingHuge: 34
        radius: 10
        controlRadius: 6
        innerRadius: 6
        windowRadius: 8     // not when maximized. Quilt's TitleBar cuts the corners
        focusWidth: 2
        switchWidth: 46
        switchHeight: 26
        checkSize: 18
        trackThickness: 4
        thumbSize: 12
        glyphSize: 16
    }

    motion {
        durationFast: 120
        duration: 190
        durationLayout: 190
        durationSlow: 340
        easing: Easing.OutCubic
        springFrequency: 8
    }

    look: Component {
        NocturneLook {
            artwork: spec.artwork
            ambient: spec.ambient
            drawCanvas: spec.drawCanvas
            sidebar: spec.sidebar
            windowDividers: spec.windowDividers
        }
    }
}
