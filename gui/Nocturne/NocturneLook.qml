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

    // The larger radii, for the styles in look/ that draw cards, tiles,
    // dialogs and artwork. Quilt has no role for them.
    readonly property int radiusLg: 16
    readonly property int radiusXl: 22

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

    Parts.ToolButtonStyle { name: "transportButton"; look: themeLook }
    Parts.DialogStyle { name: "dialog"; look: themeLook }
    Parts.ToastStyle { name: "toast"; look: themeLook }
    Parts.DangerButtonStyle { name: "dangerButton"; look: themeLook }
    Parts.DangerMenuItemStyle { name: "dangerMenuItem"; look: themeLook }
    Parts.PlayerBarStyle { name: "playerBar"; look: themeLook }
    Parts.PlayerBarStyle { name: "playerFace"; look: themeLook }
    Parts.PlayButtonStyle { name: "playButton"; look: themeLook }
    Parts.DomeStyle {
        name: "playerKey"
        look: themeLook
        faceTop: themeLook.tokens.keyTop
        faceBottom: themeLook.tokens.keyBottom
        rimTop: themeLook.tokens.rimTop
        rimBottom: themeLook.tokens.rimBottom
        ink: themeLook.palette.text
        hoverLight: themeLook.palette.dark ? 1.13 : 0.97
    }
    Parts.DomeStyle {
        name: "playerPlay"
        look: themeLook
        faceTop: themeLook.tokens.playTop
        faceBottom: themeLook.tokens.playBottom
        rimTop: themeLook.tokens.playRimTop
        rimBottom: themeLook.tokens.playRimBottom
        rimWidth: 1.5
        ink: themeLook.palette.accentInk
        ring: themeLook.palette.text
    }
    Parts.SeekTrackStyle { name: "seekTrack"; look: themeLook }
    Parts.SeekFillStyle { name: "seekFill"; look: themeLook }
    Parts.SeekThumbStyle { name: "seekThumb"; look: themeLook }
    Parts.SeekHandleStyle { name: "seekHandle"; look: themeLook }
    Parts.RemoveBedStyle { name: "removeBed"; look: themeLook }
    Parts.WarningBadgeStyle { name: "warningBadge"; look: themeLook }
    Parts.ImageScrimStyle { name: "imageScrim"; look: themeLook }
    Parts.CardStyle { name: "card"; look: themeLook }
    Parts.TileStyle { name: "tile"; look: themeLook }
    Parts.ChipStyle { name: "chip"; look: themeLook }
    Parts.ArtBadgeStyle { name: "artBadge"; look: themeLook }
    Parts.ArtworkStyle { name: "artwork"; look: themeLook }
    Parts.LargeArtworkStyle { name: "largeArtwork"; look: themeLook }
    Parts.RowStyle { name: "row"; look: themeLook }
    Parts.AttentionRowStyle { name: "attentionRow"; look: themeLook }
    Parts.ListRowStyle { name: "listRow"; look: themeLook }
    Parts.MatchCardStyle { name: "matchCard"; look: themeLook }
    Parts.SwatchStyle { name: "swatch"; look: themeLook }
    Parts.ChipRemoveStyle { name: "chipRemove"; look: themeLook }
    Parts.AccentBadgeStyle { name: "accentBadge"; look: themeLook }
    Parts.ColumnHandleStyle { name: "columnHandle"; look: themeLook }
    Parts.LyricLineStyle { name: "lyricLine"; look: themeLook }
    Parts.LyricBlockStyle { name: "lyricBlock"; look: themeLook }
    Parts.LyricSyncStyle { name: "lyricSync"; look: themeLook }
    Parts.EmptyGlyphStyle { name: "emptyGlyph"; look: themeLook }
    Parts.NoticeStyle { name: "notice"; look: themeLook; edge: 0.35 }
    Parts.NoticeStyle { name: "warningNotice"; look: themeLook; tone: themeLook.palette.warning; edge: 0.45 }
    Parts.NoticeStyle { name: "errorNotice"; look: themeLook; tone: themeLook.palette.error; edge: 1 }

    Parts.NavigationStyle { name: "navigation"; look: themeLook }
    Parts.SearchPillStyle { name: "searchPill"; look: themeLook }
    Parts.SettingsTabStyle { name: "settingsTab"; look: themeLook }

    Parts.PrimaryButtonStyle { name: "headerPrimary"; look: themeLook; radius: 999 }
    Parts.HeaderButtonStyle { name: "headerButton"; look: themeLook }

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
    S.TextStyle { name: "hint"; size: 11; color: themeLook.alpha(themeLook.palette.text, 0.3); weight: Font.Normal }
    S.TextStyle { name: "title"; size: themeLook.type.fontSizeTitle; color: themeLook.palette.textTertiary; weight: Font.DemiBold; letterSpacing: themeLook.type.titleLetterSpacing }
    S.TextStyle { name: "brand"; size: 15; color: themeLook.alpha(themeLook.palette.text, 0.55); weight: Font.Bold }
    S.TextStyle { name: "subheading"; size: 15; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "heading"; size: 19; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "pageTitle"; size: 27; color: themeLook.palette.text; weight: Font.DemiBold }
    S.TextStyle { name: "hero"; size: 40; color: themeLook.palette.text; weight: Font.Bold }
    S.TextStyle { name: "accent"; size: themeLook.type.fontSize; color: themeLook.tokens.accentText; weight: Font.Normal }
    S.TextStyle { name: "accent2"; size: themeLook.type.fontSize; color: themeLook.tokens.accent2Text; weight: Font.Normal }
    S.TextStyle { name: "successNote"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.success; weight: Font.Normal }
    S.TextStyle { name: "warningNote"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.warning; weight: Font.Normal }
    S.TextStyle { name: "errorNote"; size: themeLook.type.fontSizeSmall; color: themeLook.palette.error; weight: Font.Normal }
}
