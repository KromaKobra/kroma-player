pragma ComponentBehavior: Bound

import QtQuick
import Nocturne
import Quilt.Style as S
import "../shell"

// How Quilt draws each of its parts as Nocturne. The comment on a style names
// the component it copies; change the two together.
//
// Focus is drawn on the control's own edge, as Nocturne's controls do, so
// `focusRing` is unset and every part that can take the focus has a `focused`
// state. Colours come from `look.palette` where there is a role for them, so a
// ThemeScope's overrides still work.
//
// Parts for property inspectors (knobs, sections, number steppers) have no
// counterpart here and take Quilt's fallbacks.
S.Look {
    id: look

    property bool sidebar: false
    property bool windowDividers: false

    // ---------------------------------------------------------------- docking

    // Clear: the ambient backdrop belongs to the window and shows through.
    canvas: S.PartStyle { rest.fill: "transparent" }
    panel: S.PartStyle {
        radius: 0
        rest.fill: "transparent"
        painter: look.sidebar ? sidebarMaterial : null
    }
    panelDivider: S.PartStyle { rest.fill: look.windowDividers ? "transparent" : Theme.panelLine }

    // A hairline under the tabs; the strip itself is the panel's material.
    tabStrip: S.PartStyle {
        radius: 0
        edge: Qt.BottomEdge
        edgeWidth: 1
        rest.fill: Theme.lineSoft
    }
    // SettingsTabBar. The accent marks the panel in use, so a window of
    // several groups has one accented tab.
    tab: S.PartStyle {
        radius: look.metrics.controlRadius
        inset: 4
        rest { fill: "transparent"; ink: look.palette.textSecondary }
        hovered { fill: look.palette.rowHover; ink: look.palette.text }
        checked { fill: Theme.alpha(look.palette.text, 0.09); ink: look.palette.text }
        focused.fill: look.palette.selection
    }
    titleBar: S.PartStyle { rest.fill: Theme.panelBg }
    // SidebarResizeHandle's line, over the opacity Quilt gives a hovered one.
    splitHandle: S.PartStyle { rest { fill: look.palette.accent; opacity: 0.7 } }
    dropIndicator: S.PartStyle {
        rest { fill: Theme.alpha(look.palette.accent, 0.16); border: look.palette.accent; borderWidth: 1.5 }
    }

    Component {
        id: sidebarMaterial
        SidebarSurface { z: -1 }        // under the tab strip's line
    }

    // ----------------------------------------------------------------- popups

    // NocturneMenu, MenuRow and NocturneTooltip.
    popup: S.PartStyle {
        rest { fill: look.palette.raised; border: Theme.lineHard; borderWidth: 1 }
    }
    toolTip: S.PartStyle {
        radius: look.metrics.controlRadius
        rest { fill: Theme.tooltipBg; border: Theme.lineHard; borderWidth: 1 }
    }
    item: S.PartStyle {
        rest { fill: "transparent"; ink: look.palette.text }
        hovered.fill: look.palette.controlHover
        checked.fill: look.palette.selection
        disabled.ink: look.palette.textTertiary
    }
    rule: S.PartStyle {
        rest.fill: look.palette.border
        pressed.fill: look.palette.accent
    }

    // ---------------------------------------------------------------- buttons

    // SettingButton; checked, a chosen ChoiceSetting segment.
    button: S.PartStyle {
        rest { fill: look.palette.control; border: look.palette.controlBorder; borderWidth: 1 }
        flat { fill: "transparent"; borderWidth: 0 }
        hovered.fill: look.palette.controlHover
        checked { fill: look.palette.selection; border: look.palette.accent }
        focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
        pressed.fill: look.palette.selection
    }
    // AppButton, filled. On an accent fill the focus edge takes the text's
    // colour, as ToggleSwitch's does.
    primaryButton: S.PartStyle {
        radius: look.metrics.radius
        rest { fill: look.palette.accent; ink: look.palette.accentInk }
        hovered.fill: Qt.lighter(look.palette.accent, 1.14)
        focused { border: look.palette.text; borderWidth: look.metrics.focusWidth }
        pressed.scale: 0.975
    }
    // IconButton.
    toolButton: S.PartStyle {
        radius: 999
        rest { fill: "transparent"; ink: look.palette.textSecondary }
        hovered { fill: look.palette.controlHover; ink: look.palette.text }
        checked.ink: look.palette.accent
        focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
        pressed.scale: 0.9
        danger { fill: look.palette.danger; ink: look.palette.dangerInk }
    }

    // ----------------------------------------------------------------- fields

    // NocturneField. Dropdowns share this part and have no caret to show the
    // focus, so the edge is the full accent at the standard width.
    field: S.PartStyle {
        radius: look.metrics.radius
        rest { fill: look.palette.control; border: look.palette.controlBorder; borderWidth: 1 }
        flat { fill: "transparent"; borderWidth: 0 }
        focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
        invalid { border: look.palette.error; borderWidth: look.metrics.focusWidth }
    }

    // Pill.
    segmentTrack: S.PartStyle {
        radius: 999
        rest { fill: look.palette.control; border: look.palette.controlBorder; borderWidth: 1 }
        focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
    }
    segment: S.PartStyle {
        radius: 999
        rest { fill: "transparent"; ink: look.palette.textTertiary }
        hovered.ink: look.palette.textSecondary
        checked {
            fill: Theme.alpha(look.palette.accent, 0.16)
            border: Theme.alpha(look.palette.accent, 0.45)
            borderWidth: 1
            ink: look.palette.text
        }
        focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
    }

    // ---------------------------------------------------------------- toggles

    // CheckRow.
    checkBox: S.PartStyle {
        rest { fill: "transparent"; border: Theme.lineHard; borderWidth: 1 }
        checked { fill: look.palette.accent; border: look.palette.accent }
        focused { border: look.palette.text; borderWidth: look.metrics.focusWidth }
    }
    checkMark: S.PartStyle { rest.ink: look.palette.accentInk }
    // ToggleSwitch.
    switchTrack: S.PartStyle {
        rest.fill: Theme.alpha(look.palette.text, 0.15)
        checked.fill: look.palette.accent
        focused { border: look.palette.text; borderWidth: look.metrics.focusWidth }
        pressed.fill: Theme.alpha(look.palette.text, 0.25)
        checkedPressed.fill: look.palette.accent
    }
    switchThumb: S.PartStyle {
        rest.fill: look.palette.text
        checked.fill: look.palette.accentInk
    }

    // ----------------------------------------------------------------- ranges

    // TileSizeSlider. SeekBar and VolumeControl stay Nocturne's own.
    sliderTrack: S.PartStyle { rest.fill: look.palette.controlFill }
    sliderFill: S.PartStyle { rest.fill: look.palette.accent }
    sliderThumb: S.PartStyle {
        rest.fill: look.palette.text
        focused { border: look.palette.focus; borderWidth: look.metrics.focusWidth }
        pressed.fill: look.palette.accent
    }
    // EdgeScrollBar.
    scrollThumb: S.PartStyle {
        rest.fill: Theme.alpha(look.palette.text, 0.18)
        hovered.fill: Theme.alpha(look.palette.text, 0.34)
        pressed.fill: Theme.alpha(look.palette.text, 0.5)
    }
}
