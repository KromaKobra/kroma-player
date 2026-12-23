pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import App
import Quilt as Q
import Quilt.Controls as C
import Quilt.Style as S
import "../components/artwork"
import "../components/controls"
import "../components/playback"

// Every Quilt control in Nocturne's theme, in one window, arranged the way an
// application would use them: a title bar with menus, then two sidebars, pages,
// a queue and a property inspector in dock panels. For looking at: main.qml
// never loads it. Open it with
//
//     python scripts/preview-quilt --showcase
//
// The Theme menu and the Appearance panel change mode, accent, cover, backdrop
// and motion live. Settings are kept in memory, and every value the controls
// edit lives in `track` below and goes nowhere.
//
// The player bar is Nocturne's own PlayerBar, outside the dock and across the
// bottom as in main.qml. The script gives it stand-in view models: a track that
// plays, seeks and changes volume, and reaches no player.
Window {
    id: window
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    readonly property S.Part largeArtworkShape: S.Part { name: "largeArtwork"; kind: S.Part.Item; theme: S.ThemeScope.instance; showFace: false }
    readonly property S.Part artworkShape: S.Part { name: "artwork"; kind: S.Part.Item; theme: S.ThemeScope.instance; showFace: false }

    // Every named kind and text style the theme declares, in the order its
    // Look lists them. Read from the Look, so a new one shows up here by itself.
    readonly property var kindNames: theme.look.data.filter(style => style.name && style.rest !== undefined).map(style => style.name)
    readonly property var textStyleNames: theme.look.data.filter(style => style.name && style.rest === undefined).map(style => style.name)

    // Stand-ins for a playing track: covers to take the backdrop from, and the
    // palettes extracted from them, in the shape of artworkPaletteVM.palette.
    property var covers: []
    property var palettes: []
    property var panels: []        // and those of artworkPaletteVM.panel
    property int cover: -1

    // Both themes Quilt was given have Nocturne's colours. Read by the tests.
    readonly property bool themed: [S.Theme.palette, inspectorPanel.S.ThemeScope.instance.palette].every(
        palette => Qt.colorEqual(palette.accent, theme.palette.accent) && Qt.colorEqual(palette.text, theme.palette.text))

    function nextCover() {
        // No cover, then each one in turn.
        cover = (cover + 2) % (palettes.length + 1) - 1
    }

    width: 1440
    height: 900
    minimumWidth: dock.minimumWidth
    minimumHeight: titleBar.height + dock.minimumHeight + player.height
    visible: true
    color: theme.palette.canvas
    title: "Nocturne on Quilt · Showcase"

    Binding {
        target: Appearance
        property: "artworkPalette"
        value: window.palettes[window.cover] || ({})
    }

    Binding {
        target: Appearance
        property: "artworkPanel"
        value: window.panels[window.cover] || ({})
    }

    // ------------------------------------------------------------- the document

    // What the inspector and the fields edit. The player bar shows its title,
    // artist and the cover.
    QtObject {
        id: track
        property string title: "Glass Harbour"
        property string artist: "The Lanterns"
        property string album: "Night Ferries"
        property string genre: "Ambient"
        property int year: 2024
        property int number: 3
        // JS Date months count from 0: 8 is September.
        property date released: new Date(2024, 8, 13)
        property bool explicit: false
        property bool normalise: true
        property real gain: -1.5
        property real speed: 1
        property vector2d fades: Qt.vector2d(2, 4)
        property real crossfade: 4
        property color tint: theme.palette.accent
        property vector2d focus: Qt.vector2d(0.5, 0.4)
        property real opacity: 0.85
        property string notes: "Recorded on the last ferry out.\nDrag a number sideways to change it, or click it to type."
        property int queued: 2
    }

    Binding { target: playerVM; property: "current_track_title"; value: track.title }
    Binding { target: playerVM; property: "current_track_artist"; value: track.artist }
    Binding { target: playerVM; property: "current_track_cover_hash"; value: window.covers[window.cover] || "" }

    readonly property var queue: [
        ["Harbour Lights", "The Lanterns", 198], ["Low Tide", "The Lanterns", 241],
        ["Glass Harbour", "The Lanterns", 214], ["Signal Fires", "Northbound", 187],
        ["Paper Moons", "Ilse Varga", 263], ["Undertow", "Northbound", 229],
        ["Slow Weather", "Ilse Varga", 305], ["Static Bloom", "Moth Radio", 176],
        ["Driftwood", "The Lanterns", 222], ["Copper Sky", "Moth Radio", 251],
        ["Night Ferry", "The Lanterns", 289], ["Salt Roads", "Northbound", 207],
        ["Quiet Engines", "Moth Radio", 233], ["Last Call", "Ilse Varga", 192]
    ]

    // ---------------------------------------------------------------- helpers

    // A titled run of controls on a page.
    component Group: Column {
        id: group
        property alias title: heading.text
        default property alias content: flow.data
        width: parent ? parent.width : 0
        spacing: theme.metrics.spacing
        C.Label { id: heading; textStyle: "title" }
        Flow {
            id: flow
            width: group.width
            spacing: theme.metrics.spacingLarge
        }
    }

    // A caption under or beside a control.
    component Caption: C.Label {
        dim: true
        font.pixelSize: theme.type.fontSizeSmall
    }

    // The name in front of a field on the Fields page.
    component Name: Caption { Layout.preferredWidth: 110 }

    // A page that scrolls when the panel is short.
    component Page: Flickable {
        id: page
        default property alias content: column.data
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: column.height + 2 * theme.metrics.spacingHuge
        boundsBehavior: Flickable.StopAtBounds
        C.ScrollBar.vertical: C.ScrollBar { }
        Column {
            id: column
            x: theme.metrics.spacingHuge
            y: theme.metrics.spacingHuge
            width: page.width - 2 * x
            spacing: theme.metrics.spacingHuge
        }
    }

    Binding {
        target: Appearance
        property: "artwork"
        readonly property string hash: window.covers[window.cover] || ""
        value: hash ? "image://cover/" + hash : ""
    }

    S.Part {
        anchors.fill: parent
        S.ThemeScope.spec: Appearance.shell
        kind: S.Part.Canvas
        color: "transparent"
    }

    // -------------------------------------------------------------- title bar

    C.TitleBar {
        id: titleBar
        // This framed preview has a single menu row below the native title bar.
        height: theme.metrics.controlHeight
        anchors { left: parent.left; right: parent.right; top: parent.top }
        S.ThemeScope.spec: Appearance.page
        title: "Showcase"

        trailing: [
            C.TextField {
                width: 220
                search: true
                live: true
                placeholderText: "Filter the inspector"
                onEdited: text => inspector.filter = text
            },
            C.IconButton {
                iconName: "reset"
                tip: "Reset the layout"
                onClicked: dock.resetLayout()
            }
        ]

        S.Menu {
            title: "File"
            S.Action { text: "Close"; shortcut: StandardKey.Close; onTriggered: window.close() }
        }
        S.Menu {
            id: viewMenu
            title: "View"
            // One checkable item per panel, ticked while the panel is open.
            Instantiator {
                model: [appearancePanel, libraryPanel, controlsPanel, fieldsPanel, tokensPanel,
                        kindsPanel, iconsPanel, queuePanel, inspectorPanel]
                delegate: S.Action {
                    required property Q.DockPanel modelData
                    text: modelData.title
                    checkable: true
                    checked: modelData.isOpen
                    enabled: modelData.closable
                    onTriggered: modelData.isOpen ? modelData.close() : modelData.open()
                }
                onObjectAdded: (index, object) => viewMenu.insertAction(index, object as S.Action)
            }
            S.MenuSeparator { }
            S.Action { text: "Reset layout"; onTriggered: dock.resetLayout() }
        }
        S.Menu {
            title: "Theme"
            S.Menu {
                id: modeMenu
                title: "Mode"
                Instantiator {
                    model: Appearance.modeKeys
                    delegate: S.Action {
                        required property string modelData
                        required property int index
                        text: Appearance.modeLabels[index]
                        checkable: true
                        checked: Appearance.themeMode === modelData
                        onTriggered: Appearance.setMode(modelData)
                    }
                    onObjectAdded: (index, object) => modeMenu.insertAction(index, object as S.Action)
                }
            }
            S.Menu {
                id: accentMenu
                title: "Accent"
                Instantiator {
                    model: Appearance.accentKeys
                    delegate: S.Action {
                        required property string modelData
                        text: Appearance.accentLabel(modelData)
                        checkable: true
                        checked: Appearance.accent === modelData
                        onTriggered: Appearance.setAccent(modelData)
                    }
                    onObjectAdded: (index, object) => accentMenu.insertAction(index, object as S.Action)
                }
            }
            S.MenuSeparator { }
            S.Action {
                text: "Follow the artwork"
                checkable: true
                checked: Appearance.followArtwork
                onTriggered: Appearance.followArtwork = !Appearance.followArtwork
            }
            S.Action {
                text: "Ambient backdrop"
                checkable: true
                checked: Appearance.ambient
                onTriggered: Appearance.ambient = !Appearance.ambient
            }
            S.Action {
                text: "Reduce motion"
                checkable: true
                checked: Appearance.reducedMotion
                onTriggered: Appearance.reducedMotion = !Appearance.reducedMotion
            }
            S.MenuSeparator { }
            S.Action {
                text: "Next cover"
                enabled: window.palettes.length > 0
                onTriggered: window.nextCover()
            }
        }
    }

    // ------------------------------------------------------------------- dock

    Q.DockArea {
        id: dock
        objectName: "dock"
        anchors { left: parent.left; right: parent.right; top: titleBar.bottom; bottom: player.top }
        allowPopOut: false
        S.ThemeScope.spec: Appearance.page

        defaultLayout: ({
            row: [
                { tabs: ["appearance", "library"], current: "appearance", size: 0.18 },
                { column: [
                    { tabs: ["controls", "fields", "tokens", "kinds", "icons"], current: "controls" },
                    { tabs: ["queue"], size: 0.24 }
                ], size: 0.57 },
                { tabs: ["inspector"], size: 0.25 }
            ]
        })

        // ------------------------------------------------- left: appearance

        Q.DockPanel {
            id: appearancePanel
            panelId: "appearance"
            title: "Appearance"
            minimumWidth: 220
            closable: false
            S.ThemeScope.spec: Appearance.sidebar

            Column {
                x: theme.metrics.spacingLarge
                y: theme.metrics.spacingLarge
                width: parent.width - 2 * x
                spacing: theme.metrics.spacingSmall

                C.Label { text: "MODE"; textStyle: "title" }
                C.SegmentedButton {
                    objectName: "mode"
                    width: parent.width
                    model: Appearance.modeKeys.map((key, i) => ({ text: Appearance.modeLabels[i], value: key }))
                    value: Appearance.themeMode
                    onEdited: key => Appearance.setMode(key)
                }

                C.Label { text: "ACCENT"; textStyle: "title"; topPadding: theme.metrics.spacing }
                C.ComboBox {
                    objectName: "accent"
                    width: parent.width
                    model: Appearance.accentKeys.map(key => ({ text: Appearance.accentLabel(key), value: key }))
                    value: Appearance.accent
                    onEdited: key => Appearance.setAccent(key)
                }

                C.Label { text: "BACKDROP"; textStyle: "title"; topPadding: theme.metrics.spacing }
                C.Button {
                    text: window.cover < 0 ? "Play a cover" : "Cover " + (window.cover + 1) + " of " + window.palettes.length
                    iconName: "play"
                    enabled: window.palettes.length > 0
                    onClicked: window.nextCover()
                }
                Repeater {
                    model: [["followArtwork", "Follow the artwork"],
                            ["ambient", "Ambient backdrop"],
                            ["playerCoverColours", "Cover colours in the player"],
                            ["reducedMotion", "Reduce motion"]]
                    delegate: C.Switch {
                        required property var modelData
                        width: parent.width
                        text: modelData[1]
                        checked: Appearance[modelData[0]]
                        onEdited: value => Appearance[modelData[0]] = value
                    }
                }
                Caption {
                    width: parent.width
                    topPadding: theme.metrics.spacing
                    wrapMode: Text.Wrap
                    text: "Every panel follows these at once. Nothing is saved."
                }
            }
        }

        // ---------------------------------------------------- left: library

        // A navigation list drawn with Quilt's row part, as a menu's rows are.
        Q.DockPanel {
            id: libraryPanel
            panelId: "library"
            title: "Library"
            closable: false
            S.ThemeScope.spec: Appearance.sidebar

            Column {
                id: library
                property int current: 1
                x: theme.metrics.spacingSmall
                y: theme.metrics.spacingSmall
                width: parent.width - 2 * x
                spacing: 2

                Repeater {
                    model: [["grid", "Home", ""], ["file", "Songs", "1,284"], ["layers", "Albums", "96"],
                            ["folder", "Playlists", "12"], ["calendar", "History", ""],
                            ["search", "Search", ""], ["settings", "Settings", ""]]
                    delegate: Item {
                        id: row
                        required property var modelData
                        required property int index
                        width: library.width
                        height: theme.metrics.controlHeight

                        S.Part {
                            id: face
                            anchors.fill: parent
                            kind: S.Part.Item
                            hovered: hover.hovered
                            checked: library.current === row.index
                        }
                        HoverHandler { id: hover }
                        TapHandler { onTapped: library.current = row.index }

                        S.Icon {
                            x: theme.metrics.spacing
                            anchors.verticalCenter: parent.verticalCenter
                            name: row.modelData[0]
                            color: face.ink
                        }
                        C.Label {
                            x: theme.metrics.spacing + 24
                            anchors.verticalCenter: parent.verticalCenter
                            text: row.modelData[1]
                            color: face.ink
                        }
                        Caption {
                            anchors { right: parent.right; rightMargin: theme.metrics.spacing; verticalCenter: parent.verticalCenter }
                            text: row.modelData[2]
                        }
                    }
                }
            }
        }

        // ------------------------------------------------- centre: controls

        Q.DockPanel {
            id: controlsPanel
            panelId: "controls"
            title: "Controls"
            minimumWidth: 420
            closable: false

            Page {
                Group {
                    title: "BUTTONS"
                    C.Button { text: "Cancel" }
                    C.Button { text: "Import"; primary: true }
                    C.Button { text: "Reset"; iconName: "reset"; flat: true }
                    C.Button { text: "Shuffle"; checkable: true; checked: true }
                    C.Button { text: "Disabled"; enabled: false }
                    Row {
                        spacing: theme.metrics.spacingTiny
                        C.IconButton { iconName: "search"; tip: "Search" }
                        C.IconButton { iconName: "filter"; tip: "Filter" }
                        C.IconButton { iconName: "link"; tip: "Linked"; checkable: true; checked: true }
                        C.IconButton { iconName: "copy"; tip: "Copy" }
                        C.IconButton { iconName: "trash"; tip: "Delete" }
                        C.IconButton { iconName: "more"; tip: "More" }
                    }
                }

                Group {
                    title: "TOGGLES"
                    Row {
                        spacing: theme.metrics.spacingLarge
                        C.CheckBox { text: "Show lyrics"; checked: true }
                        C.CheckBox { text: "Skip silence" }
                        C.CheckBox { text: "Some tracks"; paramState: C.Param.Mixed }
                        C.CheckBox { text: "Disabled"; enabled: false }
                    }
                    Row {
                        spacing: theme.metrics.spacingLarge
                        C.Switch { text: "Crossfade"; checked: true }
                        C.Switch { text: "Gapless" }
                        C.Switch { text: "Disabled"; enabled: false }
                    }
                }

                Group {
                    title: "CHOICES"
                    C.SegmentedButton { model: ["Songs", "Albums", "Artists"]; value: "Albums" }
                    // Not exclusive: each segment toggles, and the value is a list.
                    C.SegmentedButton {
                        model: [{ text: "Title", value: "title", tip: "Search titles" },
                                { text: "Artist", value: "artist", tip: "Search artists" },
                                { text: "Album", value: "album", tip: "Search albums" }]
                        exclusive: false
                        value: ["title", "artist"]
                    }
                    Row {
                        spacing: theme.metrics.spacingLarge
                        C.ComboBox { width: 140; model: ["Opus", "FLAC", "MP3", "AAC"]; value: "FLAC" }
                        C.ComboBox {
                            width: 140
                            model: [{ text: "Low", value: 1 }, { text: "Medium", value: 2 }, { text: "High", value: 3 }]
                            value: 2
                        }
                        C.ComboBox { width: 140; model: ["Disabled"]; enabled: false }
                    }
                }

                Group {
                    title: "RANGES"
                    Column {
                        spacing: theme.metrics.spacingSmall
                        Row {
                            spacing: theme.metrics.spacing
                            C.Slider {
                                id: level
                                width: 200
                                anchors.verticalCenter: parent.verticalCenter
                                value: 0.62
                                defaultValue: 0.5
                            }
                            Caption { anchors.verticalCenter: parent.verticalCenter; text: Math.round(level.value * 100) + "%" }
                        }
                        Row {
                            spacing: theme.metrics.spacing
                            C.Slider {
                                id: steps
                                width: 200
                                anchors.verticalCenter: parent.verticalCenter
                                from: 0
                                to: 10
                                stepSize: 1
                                value: 4
                            }
                            Caption { anchors.verticalCenter: parent.verticalCenter; text: steps.value + " of 10" }
                        }
                    }
                    // An equaliser: vertical sliders, each centred on 0 dB.
                    Row {
                        spacing: theme.metrics.spacing
                        Repeater {
                            model: [["60", 3], ["250", 1], ["1k", -1], ["4k", 2], ["16k", 4]]
                            delegate: Column {
                                id: band
                                required property var modelData
                                spacing: theme.metrics.spacingTiny
                                C.Slider {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    orientation: Qt.Vertical
                                    height: 72
                                    from: -12
                                    to: 12
                                    value: band.modelData[1]
                                    defaultValue: 0
                                }
                                Caption { anchors.horizontalCenter: parent.horizontalCenter; text: band.modelData[0] }
                            }
                        }
                    }
                    Row {
                        spacing: theme.metrics.spacingLarge
                        C.Knob { text: "Gain"; from: -12; to: 12; decimals: 1; suffix: " dB"; value: -1.5; defaultValue: 0 }
                        C.Knob { text: "Pan"; from: -1; to: 1; bipolar: true; value: -0.3; defaultValue: 0 }
                        C.Knob { text: "Mix"; value: 0.5; displayScale: 100; suffix: "%"; decimals: 0; valueVisible: true }
                        C.Knob { text: "Drive"; value: 0.8; paramState: C.Param.Driven; message: "Follows the loudness" }
                    }
                }

                Group {
                    title: "PROGRESS"
                    Row {
                        height: theme.metrics.controlHeight
                        spacing: theme.metrics.spacingLarge
                        // Follows the first slider under Ranges.
                        C.ProgressBar { width: 200; anchors.verticalCenter: parent.verticalCenter; value: level.value }
                        C.ProgressBar { width: 140; anchors.verticalCenter: parent.verticalCenter; indeterminate: true }
                        C.BusyIndicator { anchors.verticalCenter: parent.verticalCenter; running: true }
                        Caption { anchors.verticalCenter: parent.verticalCenter; text: "Scanning the library…" }
                    }
                }

                Group {
                    title: "MENUS AND TOOLTIPS"
                    C.Button {
                        id: menuButton
                        text: "Track menu"
                        iconName: "chevron-down"
                        onClicked: trackMenu.popup(menuButton, 0, menuButton.height + 4)
                    }
                    C.Button {
                        id: tipButton
                        text: "Hover for a tooltip"
                        flat: true
                        S.ToolTip {
                            visible: tipButton.hovered
                            text: "A tooltip, in Nocturne's colours"
                        }
                    }
                    C.Label {
                        height: theme.metrics.controlHeight
                        verticalAlignment: Text.AlignVCenter
                        dim: true
                        text: "Or this label"
                        HoverHandler { id: labelHover }
                        S.Tip {
                            text: "A Tip exists only while it is shown"
                            shown: labelHover.hovered
                        }
                    }
                    Caption {
                        height: theme.metrics.controlHeight
                        verticalAlignment: Text.AlignVCenter
                        text: "Right-click a track in the queue for its menu."
                    }
                }

                Group {
                    title: "TEXT"
                    C.Label { text: "Body text" }
                    C.Label { text: "Strong text"; font.weight: S.Theme.type.fontWeightStrong }
                    C.Label { text: "Secondary text"; dim: true }
                    C.Label { text: "Disabled text"; enabled: false }
                }
            }
        }

        // --------------------------------------------------- centre: fields

        Q.DockPanel {
            id: fieldsPanel
            panelId: "fields"
            title: "Fields"

            Page {
                GridLayout {
                    columns: 2
                    columnSpacing: theme.metrics.spacingHuge
                    rowSpacing: theme.metrics.spacing

                    Name { text: "Text" }
                    C.TextField { Layout.preferredWidth: 280; placeholderText: "Title" }
                    Name { text: "Search" }
                    C.TextField { Layout.preferredWidth: 280; search: true; live: true; placeholderText: "Search the library" }
                    Name { text: "Read-only" }
                    C.TextField { Layout.preferredWidth: 280; readOnly: true; text: "Music/The Lanterns/Night Ferries" }
                    Name { text: "Invalid" }
                    C.TextField {
                        Layout.preferredWidth: 280
                        text: "Glass Harbour "
                        paramState: C.Param.Invalid
                        message: "A title cannot end with a space"
                    }
                    Name { text: "Disabled" }
                    C.TextField { Layout.preferredWidth: 280; enabled: false; text: "Glass Harbour" }
                    Name { text: "Notes"; Layout.alignment: Qt.AlignTop; Layout.topMargin: theme.metrics.spacingSmall }
                    C.TextArea { Layout.preferredWidth: 280; text: track.notes; onEdited: text => track.notes = text }

                    Name { text: "Gain" }
                    C.NumberField {
                        Layout.preferredWidth: 280
                        value: track.gain; defaultValue: 0; from: -12; to: 12; decimals: 1; suffix: " dB"
                        onEdited: value => track.gain = value
                    }
                    Name { text: "Track" }
                    C.NumberField {
                        Layout.preferredWidth: 280
                        value: track.number; integer: true; minimum: 1; maximum: 99; steppers: true
                        onEdited: value => track.number = value
                    }
                    Name { text: "Sample rate" }
                    C.NumberField { Layout.preferredWidth: 280; value: 44100; from: 8000; to: 192000; logarithmic: true; decimals: 0; suffix: " Hz" }
                    Name { text: "Opacity" }
                    C.NumberField {
                        Layout.preferredWidth: 280
                        value: track.opacity; defaultValue: 1; from: 0; to: 1; displayScale: 100; suffix: "%"
                        onEdited: value => track.opacity = value
                    }
                    Name { text: "Driven" }
                    C.NumberField {
                        Layout.preferredWidth: 280
                        value: track.gain / 2; suffix: " dB"
                        paramState: C.Param.Driven; expression: "gain / 2"; message: "Follows Gain"
                    }
                    Name { text: "Size" }
                    C.VectorField { Layout.preferredWidth: 280; value: Qt.vector2d(600, 600); integer: true; linkable: true; linked: true; suffix: " px" }
                    Name { text: "Position" }
                    C.VectorField { Layout.preferredWidth: 280; value: Qt.vector3d(12, -4, 0); defaultValue: Qt.vector3d(0, 0, 0) }
                    Name { text: "Colour" }
                    C.ColorField {
                        Layout.preferredWidth: 280
                        value: track.tint
                        swatches: Appearance.accentKeys.map(key => Appearance.accentOf(key))
                        onEdited: colour => track.tint = colour
                    }
                    Name { text: "Date" }
                    C.DateField { value: track.released; mode: "date"; onEdited: date => track.released = date }
                    Name { text: "Time" }
                    C.DateField { mode: "time"; seconds: true }
                    Name { text: "Date and time" }
                    C.DateField { value: track.released; mode: "datetime" }
                }
            }
        }

        // --------------------------------------------------- centre: tokens

        // What the theme hands Quilt: the palette's roles, the text styles and
        // the corner radii.
        Q.DockPanel {
            id: tokensPanel
            panelId: "tokens"
            title: "Tokens"

            Page {
                Group {
                    title: "QUILT PALETTE"
                    Repeater {
                        model: ["canvas", "surface", "raised", "control", "controlHover", "controlFill", "border",
                                "well", "text", "textSecondary", "textTertiary", "accent", "accent2", "accentInk",
                                "driven", "error", "warning", "success", "danger", "dangerInk", "selection",
                                "textSelection", "rowHover", "scrim"]
                        delegate: Column {
                            id: swatch
                            required property string modelData
                            readonly property color value: S.Theme.palette[modelData]
                            spacing: 2
                            Rectangle {
                                width: 104
                                height: 44
                                radius: theme.metrics.controlRadius
                                color: swatch.value
                                border { color: theme.palette.border; width: 1 }
                            }
                            C.Label { text: swatch.modelData; font.pixelSize: theme.type.fontSizeSmall }
                            Caption {
                                // Qt writes a translucent colour as #AARRGGBB.
                                readonly property string hex: String(theme.alpha(swatch.value, 1))
                                text: hex.toUpperCase() + (swatch.value.a < 1 ? " · " + Math.round(swatch.value.a * 100) + "%" : "")
                                font.pixelSize: theme.look.textStyles.fine?.size ?? theme.type.fontSize
                            }
                        }
                    }
                }

                Group {
                    title: "TEXT STYLES"
                    Column {
                        spacing: theme.metrics.spacingSmall
                        Repeater {
                            model: window.textStyleNames
                            delegate: Row {
                                id: sample
                                required property string modelData
                                readonly property S.TextStyle style: theme.look.textStyles[modelData]
                                objectName: "textStyle-" + modelData
                                spacing: theme.metrics.spacingLarge
                                Caption {
                                    width: 110
                                    anchors.baseline: shown.baseline
                                    text: sample.modelData + " · " + sample.style.size
                                }
                                C.Label {
                                    id: shown
                                    text: "Recorded on the last ferry out"
                                    textStyle: sample.modelData
                                }
                            }
                        }
                    }
                }

                Group {
                    title: "CORNERS"
                    Repeater {
                        model: [["radiusSm", theme.metrics.controlRadius], ["radius", theme.metrics.radius],
                                ["radiusLg", artworkShape.style?.radius ?? theme.metrics.radius], ["radiusXl", largeArtworkShape.style?.radius ?? theme.metrics.radius]]
                        delegate: Column {
                            id: corner
                            required property var modelData
                            spacing: 2
                            Rectangle {
                                width: 72
                                height: 48
                                radius: corner.modelData[1]
                                color: theme.palette.controlHover
                                border { color: theme.palette.border; width: 1 }
                            }
                            Caption { text: corner.modelData[0] + " · " + corner.modelData[1] }
                        }
                    }
                }
            }
        }

        // ---------------------------------------------------- centre: kinds

        // Each of Nocturne's named kinds at rest, hovered, pressed and checked,
        // with its ink on it.
        Q.DockPanel {
            id: kindsPanel
            panelId: "kinds"
            title: "Kinds"

            Page {
                Group {
                    title: "NOCTURNE'S KINDS: REST, HOVERED, PRESSED, CHECKED"
                    Repeater {
                        model: window.kindNames
                        delegate: Column {
                            id: entry
                            required property string modelData
                            objectName: "kind-" + modelData
                            spacing: theme.metrics.spacingTiny
                            Row {
                                spacing: theme.metrics.spacingTiny
                                Repeater {
                                    model: ["rest", "hovered", "pressed", "checked"]
                                    delegate: S.Part {
                                        id: face
                                        required property string modelData
                                        width: 44
                                        height: 30
                                        name: entry.modelData
                                        kind: S.Part.Button
                                        hovered: modelData === "hovered"
                                        pressed: modelData === "pressed"
                                        checked: modelData === "checked"
                                        C.Label {
                                            anchors.centerIn: parent
                                            text: "Aa"
                                            color: face.ink
                                        }
                                    }
                                }
                            }
                            Caption { text: entry.modelData }
                        }
                    }
                }
            }
        }

        // ---------------------------------------------------- centre: icons

        Q.DockPanel {
            id: iconsPanel
            panelId: "icons"
            title: "Icons"

            S.Icon { id: glyphs; visible: false }

            Page {
                Group {
                    title: "QUILT'S GLYPHS"
                    Repeater {
                        model: glyphs.names
                        delegate: Column {
                            id: glyph
                            required property string modelData
                            objectName: "icon-" + modelData
                            width: 84
                            spacing: theme.metrics.spacingTiny
                            S.Icon {
                                anchors.horizontalCenter: parent.horizontalCenter
                                name: glyph.modelData
                                size: 16
                                color: S.Theme.palette.text
                            }
                            Caption {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideRight
                                font.pixelSize: theme.look.textStyles.fine?.size ?? theme.type.fontSize
                                text: glyph.modelData
                            }
                        }
                    }
                }
            }
        }

        // ------------------------------------------------------ bottom: queue

        Q.DockPanel {
            id: queuePanel
            panelId: "queue"
            title: "Queue"
            S.ThemeScope.spec: Appearance.sidebar

            ListView {
                id: queueList
                anchors { fill: parent; margins: theme.metrics.spacingSmall }
                clip: true
                model: window.queue
                currentIndex: track.queued
                boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: C.ScrollBar { }

                delegate: Item {
                    id: entry
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: theme.metrics.controlHeight

                    S.Part {
                        id: rowFace
                        anchors.fill: parent
                        kind: S.Part.Item
                        hovered: rowHover.hovered
                        checked: entry.ListView.isCurrentItem
                    }
                    HoverHandler { id: rowHover }
                    TapHandler { onTapped: queueList.currentIndex = entry.index }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: { queueList.currentIndex = entry.index; trackMenu.popup() }
                    }

                    RowLayout {
                        anchors { fill: parent; leftMargin: theme.metrics.spacing; rightMargin: theme.metrics.spacing }
                        spacing: theme.metrics.spacing
                        Item {
                            Layout.preferredWidth: 20
                            Layout.fillHeight: true
                            Caption {
                                anchors.verticalCenter: parent.verticalCenter
                                visible: entry.index !== track.queued
                                text: entry.index + 1
                            }
                            EqualizerBars {
                                anchors.centerIn: parent
                                visible: entry.index === track.queued
                                playing: playerVM.is_playing
                                color: theme.palette.accent
                                maxHeight: 13
                            }
                        }
                        C.Label {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: entry.modelData[0]
                            color: rowFace.ink
                        }
                        Caption { Layout.preferredWidth: 110; elide: Text.ElideRight; text: entry.modelData[1] }
                        Caption { text: Fmt.duration(entry.modelData[2]) }
                    }
                }
            }
        }

        // ------------------------------------------------------ right: inspector

        Q.DockPanel {
            id: inspectorPanel
            panelId: "inspector"
            title: "Inspector"
            minimumWidth: 280
            S.ThemeScope.spec: Appearance.sidebar

            C.Inspector {
                id: inspector
                anchors.fill: parent
                // The fades at either end, over the sidebar's material.
                background: Appearance.ambient ? "transparent" : theme.palette.surface

                C.PropertyRow {
                    label: "Title"
                    C.TextField { text: track.title; onEdited: text => track.title = text }
                }

                C.Section {
                    title: "Track"
                    C.PropertyRow {
                        label: "Artist"
                        C.TextField { text: track.artist; onEdited: text => track.artist = text }
                    }
                    C.PropertyRow {
                        label: "Album"
                        C.TextField { text: track.album; onEdited: text => track.album = text }
                    }
                    C.PropertyRow {
                        label: "Genre"
                        C.ComboBox {
                            model: ["Ambient", "Electronic", "Folk", "Jazz", "Rock", "Soundtrack"]
                            value: track.genre
                            onEdited: value => track.genre = value
                        }
                    }
                    C.PropertyRow {
                        label: "Year"
                        C.NumberField { value: track.year; integer: true; minimum: 1900; maximum: 2100; onEdited: value => track.year = value }
                    }
                    C.PropertyRow {
                        label: "Number"
                        C.NumberField { value: track.number; integer: true; minimum: 1; maximum: 99; steppers: true; onEdited: value => track.number = value }
                    }
                    C.PropertyRow {
                        label: "Released"
                        C.DateField { value: track.released; mode: "date"; onEdited: date => track.released = date }
                    }
                    C.PropertyRow {
                        label: "Explicit"
                        C.CheckBox { checked: track.explicit; defaultValue: false; onEdited: value => track.explicit = value }
                    }
                }

                // Switched on and off from its header: while off, the rows dim.
                C.Section {
                    title: "Loudness"
                    contentEnabled: track.normalise
                    accessory: C.Switch { checked: track.normalise; onEdited: value => track.normalise = value }
                    C.PropertyRow {
                        label: "Gain"
                        description: "Added after normalising."
                        C.NumberField {
                            value: track.gain; defaultValue: 0; from: -12; to: 12; decimals: 1; suffix: " dB"
                            onEdited: value => track.gain = value
                        }
                    }
                    C.PropertyRow {
                        label: "Speed"
                        C.NumberField {
                            value: track.speed; defaultValue: 1; from: 0.5; to: 2; displayScale: 100; decimals: 0; suffix: "%"
                            onEdited: value => track.speed = value
                        }
                    }
                    C.PropertyRow {
                        label: "Fades"
                        C.VectorField {
                            value: track.fades; labels: ["In", "Out"]; linkable: true; suffix: " s"; step: 0.5; decimals: 1
                            onEdited: value => track.fades = value
                        }
                    }
                    C.PropertyRow {
                        label: "Crossfade"
                        C.Slider { from: 0; to: 12; stepSize: 1; value: track.crossfade; defaultValue: 4; onEdited: value => track.crossfade = value }
                    }
                }

                C.Section {
                    title: "Artwork"
                    C.PropertyRow {
                        label: "Tint"
                        C.ColorField {
                            value: track.tint
                            swatches: Appearance.accentKeys.map(key => Appearance.accentOf(key))
                            onEdited: colour => track.tint = colour
                        }
                    }
                    C.PropertyRow {
                        label: "Focus"
                        C.VectorField {
                            value: track.focus; defaultValue: Qt.vector2d(0.5, 0.5); displayScale: 100; decimals: 0; suffix: "%"
                            onEdited: value => track.focus = value
                        }
                    }
                    C.PropertyRow {
                        label: "Opacity"
                        C.NumberField {
                            value: track.opacity; defaultValue: 1; from: 0; to: 1; displayScale: 100; suffix: "%"
                            onEdited: value => track.opacity = value
                        }
                    }
                    C.PropertyRow {
                        label: "Fit"
                        fill: false
                        C.SegmentedButton { model: ["Fill", "Fit", "Centre"]; value: "Fill" }
                    }
                }

                C.Section {
                    title: "Notes"
                    C.PropertyRow {
                        label: "Notes"
                        C.TextArea { text: track.notes; onEdited: text => track.notes = text }
                    }
                }

                // Every parameter state, set by hand.
                C.Section {
                    title: "States"
                    C.PropertyRow {
                        label: "Driven"
                        C.NumberField { value: track.gain / 2; suffix: " dB"; paramState: C.Param.Driven; expression: "gain / 2"; message: "Follows Gain" }
                    }
                    C.PropertyRow { label: "Mixed"; C.NumberField { paramState: C.Param.Mixed } }
                    C.PropertyRow {
                        label: "Invalid"
                        C.NumberField { value: 2; paramState: C.Param.Invalid; expression: "2 * (3"; message: "Missing ')'" }
                    }
                    C.PropertyRow { label: "Read-only"; C.NumberField { value: 44.1; readOnly: true; suffix: " kHz" } }
                    C.PropertyRow { label: "Disabled"; C.NumberField { value: 12; enabled: false } }
                    C.PropertyRow { label: "Mixed tick"; C.CheckBox { paramState: C.Param.Mixed } }
                    C.PropertyRow { label: "Mixed list"; C.ComboBox { model: ["One", "Two"]; paramState: C.Param.Mixed } }
                    C.PropertyRow { label: "Mixed colour"; C.ColorField { paramState: C.Param.Mixed } }
                }
            }
        }
    }

    // ----------------------------------------------------------------- player

    // Nocturne's own, unchanged: its transport is not made of Quilt controls.
    PlayerBar {
        id: player
        objectName: "player"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        onArtworkClicked: window.nextCover()
        onBackingToggled: playerVM.toggleBackingTrack()
    }

    // The menu for a track, from the Controls page and the queue.
    S.Menu {
        id: trackMenu
        objectName: "trackMenu"
        S.MenuItem { text: "Play next"; shortcutText: "Ctrl+Enter" }
        S.MenuItem { text: "Add to queue" }
        S.Menu {
            title: "Add to playlist"
            S.MenuItem { text: "Late drives" }
            S.MenuItem { text: "Focus" }
            S.MenuSeparator { }
            S.MenuItem { text: "New playlist…" }
        }
        S.MenuSeparator { }
        S.MenuItem { text: "Show lyrics"; checkable: true; checked: true }
        S.MenuItem { text: "Edit track"; shortcutText: "E" }
        S.MenuItem { text: "Unavailable"; enabled: false }
    }
}
