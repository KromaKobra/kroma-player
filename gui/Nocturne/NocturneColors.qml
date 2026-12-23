import QtQuick
import Quilt.Style as S

// The two palettes share these relationships and mode-independent colours.
S.Colors {
    // Quilt's built-in roles share one change signal. Bind related roles
    // to independent inputs so writing one cannot retrigger its own binding.
    required property color primary
    required property color secondary
    required property color foreground
    required property color fieldFill
    required property color hairline

    function tint(c: color, opacity: real): color { return Qt.rgba(c.r, c.g, c.b, opacity) }

    accent: primary
    accent2: secondary
    text: foreground
    control: fieldFill
    well: fieldFill
    border: hairline
    controlBorder: hairline
    driven: secondary
    selection: tint(primary, 0.10)
    textSelection: tint(primary, 0.45)
    rowHover: tint(foreground, 0.05)
    controlFill: tint(foreground, 0.13)
    danger: "#C0392B"
    dangerInk: "#FFFFFF"

    property color accentText: primary  // The accent in words and icons: the text style `accent`
    property color accent2Text: secondary
    property color card                 // Rows and cards above the page
    property color borderSoft           // Tab strip and solid panel dividers
    property color borderStrong         // Popup outlines and unchecked boxes
    property color playerBar            // Transport background
    property color panelFill            // Sidebars, details panel and title bar
    property color dialog               // Modal surface
    property color toast                // Temporary notification surface
    property color toolTip              // Hint bubble
    property color warningInk           // Text on a warning badge
    property color removeBed            // Surface exposed beneath a swiped row
    property color removeBedInk         // Removal action on that surface
    // The search box in the title bar: clear glass, and light along its rim.
    property color glass                // Its fill at the top, thinning to glassEnd
    property color glassEnd
    property color glassHover           // The same under the pointer or with the keyboard
    property color glassHoverEnd
    property color glassRim             // All the way round
    property color glassLight           // Where the rim catches the light
    property color glassLightFar        // The weaker light opposite
    property color glassLightFocus      // The first one, over an accent rim
    property real ambientBrightness     // Lightness adjustment for blurred artwork
    property real ambientSaturation     // Colour adjustment for blurred artwork
    property color keyTop               // Previous and Next, from the top...
    property color keyBottom            // ...to the bottom
    property color rimTop               // The rim around them
    property color rimBottom
    property color keyShadow            // Under every raised button. Never the accent
    property color handleRing: primary   // Around the dot on the seek bar
    readonly property color keyInset: Qt.rgba(0, 0, 0, 0.4) // Inside one that is pressed
    readonly property color playTop: Qt.tint(primary, Qt.rgba(1, 1, 1, 0.09)) // The play button
    readonly property color playBottom: Qt.tint(primary, Qt.rgba(0, 0, 0, 0.05))
    readonly property color playRimTop: Qt.rgba(1, 1, 1, 0.55)
    readonly property color playRimBottom: Qt.rgba(1, 1, 1, 0.10)
    readonly property color imageScrim: Qt.rgba(0, 0, 0, 0.55) // Wash over arbitrary covers
    readonly property color imageInk: "#FFFFFF" // Glyphs over the wash
    readonly property color accentGlow: tint(primary, 0.16) // Drop and selected segment fills
}
