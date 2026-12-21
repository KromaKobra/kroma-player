pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S
import "look" as Parts

S.Look {
    id: themeLook

    property url artwork
    property bool ambient: true
    property bool drawCanvas: true
    property bool sidebar: false
    property bool windowDividers: false

    // Local dimensions until the owning parts and components migrate.
    readonly property int radiusLg: 16
    readonly property int radiusXl: 22
    readonly property int rowHeight: 58
    readonly property int navWidth: 74
    readonly property int playerHeight: 86

    // Quilt parts
    canvas: Parts.CanvasStyle { look: themeLook }
    panel: Parts.PanelStyle { look: themeLook }
    panelDivider: Parts.PanelDividerStyle { look: themeLook }
    tabStrip: Parts.TabStripStyle { look: themeLook }
    tab: Parts.TabStyle { look: themeLook }
    titleBar: Parts.TitleBarStyle { look: themeLook }
    splitHandle: Parts.SplitHandleStyle { look: themeLook }
    dropIndicator: Parts.DropIndicatorStyle { look: themeLook }
    popup: Parts.PopupStyle { look: themeLook }
    toolTip: Parts.ToolTipStyle { look: themeLook }
    item: Parts.ItemStyle { look: themeLook }
    rule: Parts.RuleStyle { look: themeLook }
    button: Parts.ButtonStyle { look: themeLook }
    primaryButton: Parts.PrimaryButtonStyle { look: themeLook }
    toolButton: Parts.ToolButtonStyle { look: themeLook }
    field: Parts.FieldStyle { look: themeLook }
    segmentTrack: Parts.SegmentTrackStyle { look: themeLook }
    segment: Parts.SegmentStyle { look: themeLook }
    checkBox: Parts.CheckBoxStyle { look: themeLook }
    checkMark: Parts.CheckMarkStyle { look: themeLook }
    switchTrack: Parts.SwitchTrackStyle { look: themeLook }
    switchThumb: Parts.SwitchThumbStyle { look: themeLook }
    sliderTrack: Parts.SliderTrackStyle { look: themeLook }
    sliderFill: Parts.SliderFillStyle { look: themeLook }
    sliderThumb: Parts.SliderThumbStyle { look: themeLook }
    scrollThumb: Parts.ScrollThumbStyle { look: themeLook }

    // Named parts
    Parts.CanvasStyle { name: "detailCanvas"; look: themeLook; detail: true }
    Parts.PanelStyle { name: "sidebar"; look: themeLook; useSidebar: true }

    // Text styles
    S.TextStyle { name: "body"; size: themeLook.type.fontSize; color: themeLook.palette.text; weight: Font.Normal }
    S.TextStyle { name: "bodyStrong"; size: themeLook.type.fontSize; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "secondary"; size: themeLook.type.fontSize; color: themeLook.palette.textSecondary; weight: Font.Normal }
    S.TextStyle { name: "tertiary"; size: themeLook.type.fontSize; color: themeLook.palette.textTertiary; weight: Font.Normal }
    S.TextStyle { name: "small"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.text; weight: Font.Normal }
    S.TextStyle { name: "caption"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.textSecondary; weight: Font.Normal }
    S.TextStyle { name: "meta"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.textTertiary; weight: Font.Normal }
    S.TextStyle { name: "micro"; size: 10; color: themeLook.palette.textTertiary; weight: Font.Normal }
    S.TextStyle { name: "fine"; size: 11; color: themeLook.palette.textTertiary; weight: Font.Normal }
    S.TextStyle { name: "title"; size: themeLook.type.fontSizeTitle; color: themeLook.palette.textTertiary; weight: Font.DemiBold; letterSpacing: themeLook.type.titleLetterSpacing }
    S.TextStyle { name: "subheading"; size: 15; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "heading"; size: 19; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "pageTitle"; size: 27; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "hero"; size: 40; color: themeLook.palette.text; weight: Font.Bold }
    S.TextStyle { name: "successNote"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.success; weight: Font.Normal }
    S.TextStyle { name: "warningNote"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.warning; weight: Font.Normal }
    S.TextStyle { name: "errorNote"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.error; weight: Font.Normal }
}
