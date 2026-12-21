pragma Singleton

import QtQuick
import App

// Design tokens for Nocturne. One place for every colour, radius, and duration
// so the whole interface stays coherent.
//
// Every colour comes in two values, one per mode, and the interface reads only
// the resolved token — nothing outside this file knows which mode is on. That
// is the rule that keeps light mode working: a hex literal anywhere else is a
// colour that cannot follow the switch, so there are none.
//
// Looks only. What the listener chose — the mode, the accent, following the
// artwork, ambient, reduced motion — lives in App/Appearance.qml, and this file
// reads it to pick its tones.
QtObject {
    id: root

    // ---------------------------------------------------------------- accents

    // `a`/`b` are the pair a dark interface runs on; `la`/`lb` are the same two
    // hues taken deeper, because the bright originals are chosen to glow
    // against near-black and turn illegible the moment the page behind them is
    // white. Both pairs are used the same way — fill, hairline, and label — so
    // each has to carry text contrast on its own background, not just look like
    // the right colour.
    readonly property var accentTable: ({
        "aurora":  { label: "Aurora",  a: "#7C6CFF", b: "#22D3EE", la: "#5A45E0", lb: "#0E8FA8" },
        "ember":   { label: "Ember",   a: "#FF7A45", b: "#FFC061", la: "#D2451A", lb: "#A8680C" },
        "bloom":   { label: "Bloom",   a: "#FF5C8A", b: "#C86DD7", la: "#D62C63", lb: "#8E3FB0" },
        "verdant": { label: "Verdant", a: "#34D399", b: "#A3E635", la: "#0F8A5F", lb: "#4F7A12" },
        "ice":     { label: "Ice",     a: "#60A5FA", b: "#A78BFA", la: "#2563EB", lb: "#6D45D9" },
        "gold":    { label: "Gold",    a: "#E0B252", b: "#F5DCA4", la: "#96690F", lb: "#8A6B2E" }
    })

    readonly property var accentKeys: ["aurora", "ember", "bloom", "verdant", "ice", "gold"]
    // The cover's pair when following the artwork and there is one, otherwise
    // the chosen preset's.
    readonly property var _acc: Appearance.followArtwork && Appearance.artworkPalette.a
        ? Appearance.artworkPalette : (accentTable[Appearance.accent] || accentTable["aurora"])

    readonly property color accent:    Appearance.isLight ? _acc.la : _acc.a
    readonly property color accentAlt: Appearance.isLight ? _acc.lb : _acc.b

    // ------------------------------------------------------------- base tones

    readonly property var _darkTones: ({
        bg:       "#08090D",   // window
        surface:  "#0F1118",   // panels
        card:     "#161A24",   // cards, rows
        raised:   "#1E2331",   // hover
        sunken:   "#0B0D13",

        text:     "#EDEFF5",
        dim:      "#9BA3B7",
        faint:    "#646C81",

        danger:   "#F87171",
        positive: "#4ADE80",
        // Amber, from the same family as the two above. For a row that is not
        // wrong, only unverified — an import that matched nothing is still
        // importable, so it must not be dressed as an error.
        warning:  "#FBBF24",

        // Hairlines. Translucent so they read correctly over the ambient
        // backdrop, and drawn in the direction that separates: light on dark,
        // dark on light.
        line:     Qt.rgba(1, 1, 1, 0.07),
        lineSoft: Qt.rgba(1, 1, 1, 0.04),
        lineHard: Qt.rgba(1, 1, 1, 0.13),

        // Chrome and floating surfaces. These sit over the ambient backdrop
        // rather than in the flow of a page, so they are values of their own
        // rather than steps on the elevation scale above.
        barBg:     "#0A0C12",   // the transport
        panelBg:   "#0C0E15",   // the details panel
        menuBg:    "#11131A",
        dialogBg:  "#12141C",
        toastBg:   "#151821",
        tooltipBg: "#0A0C12",
        scrim:     Qt.rgba(0.016, 0.020, 0.039, 0.66),

        // Ink for a fill that is not one of the tones: the accent and the amber
        // badge. Both fills keep their colour across modes, so the ink on them
        // flips instead — dark on the bright dark-mode accents, white on the
        // deep light-mode ones.
        accentInk:  "#0A0B10",
        warningInk: "#1A1206",

        /* The bed a row is pulled off, which does not follow that rule.
         *
         * `danger` is bright here because it has to carry on a dark page as a
         * word or a hairline. Filling half a row with it is a different job: at
         * this size it stops reading as a warning and starts reading as a hole
         * punched in the page, far louder than the row it is about to remove.
         * So the fill goes the other way in dark mode — deep enough to sit in
         * the elevation scale with the cards around it — and the ink on it goes
         * light, which is the pairing every other dark surface here uses.
         *
         * Light mode keeps the deep `danger` red and white on it, because there
         * the same reasoning already lands on that answer.
         */
        dangerBed:    "#3F1218",
        dangerBedInk: "#FECACA",

        // How hard the artwork behind the window is pushed away from the tone
        // of the page: down toward black here, up toward white in light mode.
        ambientBrightness: -0.34,
        ambientSaturation:  0.55
    })

    readonly property var _lightTones: ({
        bg:       "#F1F2F7",
        surface:  "#FAFBFD",
        card:     "#FFFFFF",
        raised:   "#E9EBF2",
        sunken:   "#E7E9F0",

        text:     "#111318",
        dim:      "#4C5364",
        faint:    "#7A8294",

        danger:   "#D22C2C",
        positive: "#12874A",
        warning:  "#B4690E",

        line:     Qt.rgba(0, 0, 0, 0.09),
        lineSoft: Qt.rgba(0, 0, 0, 0.05),
        lineHard: Qt.rgba(0, 0, 0, 0.16),

        barBg:     "#F7F8FC",
        panelBg:   "#F7F8FC",
        menuBg:    "#FFFFFF",
        dialogBg:  "#FFFFFF",
        toastBg:   "#FFFFFF",
        tooltipBg: "#FFFFFF",
        // Lighter than the dark scrim by as much as it is paler: a modal still
        // has to sink the page behind it, but 66% of near-black over a white
        // interface reads as the lights going out.
        scrim:     Qt.rgba(0.102, 0.114, 0.145, 0.42),

        accentInk:  "#FFFFFF",
        warningInk: "#FFFFFF",

        // Already deep, already carrying white — see the dark-mode note.
        dangerBed:    "#C62222",
        dangerBedInk: "#FFFFFF",

        ambientBrightness: 0.30,
        ambientSaturation: 0.42
    })

    readonly property var tones: Appearance.isLight ? _lightTones : _darkTones

    readonly property color bg:       tones.bg
    readonly property color surface:  tones.surface
    readonly property color card:     tones.card
    readonly property color raised:   tones.raised
    readonly property color sunken:   tones.sunken

    readonly property color text:     tones.text
    readonly property color dim:      tones.dim
    readonly property color faint:    tones.faint

    readonly property color danger:   tones.danger
    readonly property color positive: tones.positive
    readonly property color warning:  tones.warning

    readonly property color line:     tones.line
    readonly property color lineSoft: tones.lineSoft
    readonly property color lineHard: tones.lineHard

    readonly property color barBg:     tones.barBg
    readonly property color panelBg:   tones.panelBg
    readonly property color menuBg:    tones.menuBg
    readonly property color dialogBg:  tones.dialogBg
    readonly property color toastBg:   tones.toastBg
    readonly property color tooltipBg: tones.tooltipBg
    readonly property color scrim:     tones.scrim

    readonly property color accentInk:  tones.accentInk
    readonly property color warningInk: tones.warningInk
    readonly property color dangerBed:    tones.dangerBed
    readonly property color dangerBedInk: tones.dangerBedInk

    readonly property real ambientBrightness: tones.ambientBrightness
    readonly property real ambientSaturation: tones.ambientSaturation

    // Album art is arbitrary imagery, so what is drawn on top of it cannot
    // follow the interface's tones: a wash over a cover has to darken it and
    // the glyph on that wash has to stay white in either mode.
    readonly property color imageScrim: Qt.rgba(0, 0, 0, 0.55)
    readonly property color imageInk:    "#FFFFFF"

    // The close button's hover state, which belongs to the shell's conventions
    // rather than to this palette: the same red under either mode, like every
    // other window on the desktop.
    readonly property color closeHover:   "#C0392B"
    readonly property color closeHoverInk: "#FFFFFF"

    // Typed parameters, so a colour written as a string literal at the call
    // site is converted rather than read for `.r` it does not have.
    function alpha(c: color, a: real): color { return Qt.rgba(c.r, c.g, c.b, a) }

    readonly property color accentGlow: alpha(accent, 0.16)
    readonly property color accentSoft: alpha(accent, 0.10)

    // The unfilled part of a seek bar, slider or level.
    readonly property color groove: alpha(text, 0.13)
    // Between a sidebar and the page. Softer over solid panels, which already
    // differ from the page, than over the artwork.
    readonly property color panelLine: Appearance.ambient ? line : lineSoft

    // -------------------------------------------------------------- geometry

    readonly property int radiusSm: 6
    readonly property int radius:   10
    readonly property int radiusLg: 16
    readonly property int radiusXl: 22

    readonly property int gapXs: 4
    readonly property int gapSm: 8
    readonly property int gap:   14
    readonly property int gapLg: 22
    readonly property int gapXl: 34

    readonly property int rowHeight:     58
    readonly property int navWidth:      74
    readonly property int playerHeight:  86
    readonly property int titleBarHeight: 64

    // Standard controls. Quilt's controls read the same values through
    // components/docking/NocturneSpec.qml, so the two sets line up.
    readonly property int controlHeight: 36
    readonly property int focusWidth:     2
    readonly property int switchWidth:   46
    readonly property int switchHeight:  26
    readonly property int checkSize:     18
    readonly property int grooveHeight:   4
    readonly property int thumbSize:     12
    readonly property int tooltipDelay: 480

    // ------------------------------------------------------------ typography

    // Barlow ships inside the bundle, in assets/fonts/barlow, so the interface
    // looks the same whether or not the font is installed. Every style there
    // is loaded, and all of them register as the one family "Barlow", so
    // `font.weight` and `font.italic` pick the matching file instead of
    // faking it. All eighteen cost about a millisecond more than the four
    // weights in use. A bundled file loads synchronously, so the family exists
    // before anything reads the names below. Monospace text stays on
    // "Consolas": Barlow has no monospace cut.
    readonly property Instantiator _barlow: Instantiator {
        model: ["Thin", "ThinItalic", "ExtraLight", "ExtraLightItalic", "Light", "LightItalic",
                "Regular", "Italic", "Medium", "MediumItalic", "SemiBold", "SemiBoldItalic",
                "Bold", "BoldItalic", "ExtraBold", "ExtraBoldItalic", "Black", "BlackItalic"]
        delegate: FontLoader {
            required property string modelData
            source: Qt.resolvedUrl("../assets/fonts/barlow/Barlow-" + modelData + ".ttf")
        }
    }

    readonly property string fontFamily: "Barlow"
    readonly property string displayFamily: "Barlow"

    readonly property int fzMicro: 10
    readonly property int fzTiny:  11
    readonly property int fzSmall: 12
    readonly property int fzBody:  13
    readonly property int fzMed:   15
    readonly property int fzLarge: 19
    readonly property int fzTitle: 27
    readonly property int fzHero:  40

    // --------------------------------------------------------------- motion

    readonly property int fast:   120
    readonly property int normal: 190
    readonly property int slow:   340
    readonly property int easing: Easing.OutCubic
}
