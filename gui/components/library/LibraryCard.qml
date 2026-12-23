import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Window
import QtQuick.Controls
import App
import "../artwork"
import "../playback"
import "../tracks/TrackColumns.js" as Catalog

// Shared library entry. Role adapters supply data; the owning view supplies actions.
FocusScope {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    readonly property var view: GridView.view || ListView.view
    readonly property bool listMode: view ? view.listMode : false
    property var controller: view ? view.controller : null
    property int entityId: -1
    property int rowIndex: -1
    property string displayTitle: ""
    property string subtitle: ""
    property string artworkHash: ""
    property int count: -1
    property real contentTime: 0
    property int releaseDate: 0
    property bool centered: false
    property bool attention: false
    property bool complete: false
    property bool playable: false
    property bool contextActions: true
    property bool placeholderGlyph: true
    property bool selected: controller ? controller.selectedIds.has(entityId) : false
    readonly property int selectionEdges: selected && view && !listMode
                                         ? view.selectionEdges(rowIndex) : 0
    property bool playing: false
    property bool pooled: false
    property bool mouseFocus: false
    onActiveFocusChanged: if (!activeFocus) mouseFocus = false
    readonly property var columnLayout: controller ? controller.columnLayout : null
    readonly property real leadWidth: controller ? controller.leadWidth : 0
    signal activated()
    signal contextRequested()
    signal playRequested()

    function select(ctrl, shift) {
        if (controller) controller.handleClick(entityId, ctrl, shift)
    }
    function open() {
        if (controller) controller.prepareActivation(entityId)
        activated()
    }
    function menu() {
        if (controller && typeof controller.openContext === "function") controller.openContext(entityId)
        else contextRequested()
    }
    function play() {
        if (controller && typeof controller.playEntity === "function") controller.playEntity(entityId)
        else playRequested()
    }
    function cellText(key) {
        if (key === "trackCount") return String(count)
        if (key === "totalDuration") return Fmt.duration(contentTime)
        if (key === "releaseDate") return Fmt.releaseDate(releaseDate)
        return ""
    }
    width: view ? view.cellWidth : 0
    height: view ? view.cellHeight : 0
    transform: [reflow.resizing, reflow.translation]
    LibraryReflow {
        id: reflow
        target: root
        view: root.view
        active: root.visible && !root.pooled && !root.listMode && root.view !== null
                && root.Window.window && root.Window.window.visible
                && !S.Theme.reduceMotion
    }
    activeFocusOnTab: true
    Accessible.role: Accessible.ListItem
    Accessible.name: displayTitle + ", " + subtitle
    Accessible.selected: selected
    Accessible.description: (count >= 0 ? Fmt.count(count, "track") : "")
                            + (playing ? ", now playing" : "")
    Accessible.onPressAction: select(false, false)
    Keys.onReturnPressed: open()
    Keys.onEnterPressed: open()
    Keys.onSpacePressed: function(event) {
        mouseFocus = false
        select(Boolean(event.modifiers & Qt.ControlModifier), Boolean(event.modifiers & Qt.ShiftModifier))
    }
    Keys.onMenuPressed: if (contextActions) menu()
    ListView.onPooled: pooled = true
    ListView.onReused: pooled = false
    GridView.onPooled: pooled = true
    GridView.onReused: { reflow.prepare(); pooled = false }

    Rectangle {
        objectName: "entrySelectionBackground"
        anchors.fill: parent
        anchors.leftMargin: (root.selectionEdges & 1) ? 0 : root.listMode ? 2 : 3
        anchors.rightMargin: (root.selectionEdges & 2) ? 0 : root.listMode ? 2 : 3
        anchors.topMargin: (root.selectionEdges & 4) ? 0 : root.listMode ? 2 : 3
        anchors.bottomMargin: (root.selectionEdges & 8) ? 0 : root.listMode ? 2 : 3
        radius: (root.selectionEdges & 3) === 3 || (root.selectionEdges & 12) === 12
                ? 0 : tile.style?.radius ?? theme.metrics.radius
        topLeftRadius: (root.selectionEdges & 5) ? 0 : radius
        topRightRadius: (root.selectionEdges & 6) ? 0 : radius
        bottomLeftRadius: (root.selectionEdges & 9) ? 0 : radius
        bottomRightRadius: (root.selectionEdges & 10) ? 0 : radius
        color: tile.fill
        S.Part {
            id: tile
            name: "tile"
            kind: S.Part.Item
            theme: root.theme
            showFace: false
            checked: root.selected
            pressed: mouse.pressed
            hovered: entryHover.hovered
            focused: root.activeFocus && !root.mouseFocus
        }
    }
    HoverHandler { id: entryHover; enabled: !TrackDrag.carried }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: root.contextActions ? Qt.LeftButton | Qt.RightButton : Qt.LeftButton
        onClicked: function(event) {
            root.forceActiveFocus(Qt.MouseFocusReason)
            root.mouseFocus = true
            if (event.button === Qt.RightButton) root.menu()
            else root.select(Boolean(event.modifiers & Qt.ControlModifier), Boolean(event.modifiers & Qt.ShiftModifier))
        }
        onDoubleClicked: function(event) { if (event.button === Qt.LeftButton) root.open() }
    }
    Item {
        id: content
        anchors.fill: parent
        anchors.margins: root.view ? root.view.artworkPadding : 0
        Item {
            width: Catalog.NUM_W
            height: parent.height
            visible: root.listMode
            C.Label {
                anchors.centerIn: parent
                text: root.rowIndex + 1
                visible: !root.playing
                color: theme.palette.textTertiary
                textStyle: "fine"
            }
            EqualizerBars {
                anchors.centerIn: parent
                visible: root.playing
                playing: root.playing && playerVM.is_playing && root.visible && !root.pooled
                maxHeight: 13
            }
        }
        Item {
            id: artwork
            x: root.listMode ? Catalog.NUM_W + theme.metrics.spacing : 0
            width: root.view ? root.view.artSize : 0
            height: width
            y: root.listMode ? (parent.height - height) / 2 : 0
            CoverArt {
                anchors.fill: parent
                radius: root.view && root.view.roundArtwork ? width / 2
                        : root.view ? root.view.artworkRadius : theme.metrics.radius
                tier: root.listMode ? 128 : 512
                maskSource: root.view ? root.view.artMask : null
                hash: root.artworkHash
                placeholderText: root.displayTitle
                showPlaceholderGlyph: root.placeholderGlyph
            }
            Loader {
                anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 2
                width: 22; height: 22
                active: root.attention
                sourceComponent: S.Part {
                    name: "artBadge"
                    kind: S.Part.Item
                    theme: S.ThemeScope.instance

                    S.Icon { theme: S.ThemeScope.instance; anchors.centerIn: parent; name: "warning"; size: 12; color: theme.palette.accent2 }
                }
            }
            S.Part {
                name: "artBadge"
                kind: S.Part.Item
                theme: S.ThemeScope.instance
                anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 8
                width: 28; height: 26
                visible: !root.listMode && root.playing

                EqualizerBars {
                    anchors.centerIn: parent
                    playing: root.playing && playerVM.is_playing && root.visible && !root.pooled
                }
            }
            Row {
                anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 8
                spacing: 5
                visible: !root.listMode && root.count >= 0 && !(root.view && root.view.roundArtwork)
                S.Part {
                    name: "artBadge"
                    kind: S.Part.Item
                    theme: S.ThemeScope.instance
                    objectName: "libraryTrackCountChip"
                    width: countText.implicitWidth + 14; height: 25

                    C.Label {
                        id: countText
                        anchors.centerIn: parent; text: root.count
                        // A shade under full text: a figure on the art, not a title.
                        color: theme.alpha(theme.palette.text, 0.85)
                        textStyle: "fine"
                    }
                }
                CompleteMark { anchors.verticalCenter: parent.verticalCenter; complete: root.complete; visible: root.complete; size: 16 }
            }
            LibraryPlayButton {
                id: playControl
                objectName: "collectionPlayButton"
                width: root.listMode ? artwork.width : 36
                height: width
                anchors.right: parent.right; anchors.bottom: parent.bottom
                anchors.margins: root.listMode ? 0 : 8
                visible: root.playable && (entryHover.hovered || root.activeFocus || hovered || visualFocus || root.playing)
                artworkOverlay: root.listMode
                artworkRadius: root.view && root.view.roundArtwork ? width / 2 : root.view ? root.view.artworkRadius : theme.metrics.radius
                displayTitle: root.displayTitle
                onClicked: root.play()
            }
        }
        Column {
            id: labels
            x: root.listMode ? root.leadWidth : 0
            y: root.listMode ? (parent.height - height) / 2 : artwork.height + 10
            width: root.listMode && root.columnLayout ? root.columnLayout.titleWidth : parent.width - x
            spacing: 3
            C.Label {
                width: parent.width
                horizontalAlignment: !root.listMode && root.centered ? Text.AlignHCenter : Text.AlignLeft
                objectName: "libraryEntryTitle"
                text: root.displayTitle; elide: Text.ElideRight
                color: root.playing ? theme.palette.accent : theme.palette.text
                textStyle: "bodyStrong"
            }
            C.Label {
                width: parent.width
                horizontalAlignment: !root.listMode && root.centered ? Text.AlignHCenter : Text.AlignLeft
                objectName: "libraryEntrySubtitle"
                text: root.subtitle; elide: Text.ElideRight
                color: theme.palette.textSecondary
                textStyle: "fine"
            }
        }
        Row {
            x: root.leadWidth + (root.columnLayout ? root.columnLayout.titleWidth : 0) + theme.metrics.spacing
            height: parent.height
            spacing: theme.metrics.spacing
            visible: root.listMode
            Repeater {
                model: root.listMode && root.columnLayout ? root.columnLayout.renderedColumns : []
                delegate: Item {
                    required property var modelData
                    width: root.columnLayout.renderedWidths[modelData.key]
                    height: content.height
                    C.Label {
                        anchors.fill: parent
                        verticalAlignment: Text.AlignVCenter
                        horizontalAlignment: modelData.align === "right" ? Text.AlignRight : Text.AlignLeft
                        text: root.cellText(modelData.key); elide: Text.ElideRight
                        color: root.playing ? theme.palette.accent : theme.palette.textSecondary
                        textStyle: "fine"
                        font.features: modelData.numeric ? ({"tnum": 1}) : ({})
                        visible: modelData.key !== "isComplete"
                    }
                    CompleteMark {
                        anchors.centerIn: parent; complete: root.complete; size: 16
                        visible: modelData.key === "isComplete" && root.complete
                    }
                }
            }
        }
    }
    Rectangle {
        anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
        width: 3; height: 26; radius: 2; color: theme.palette.accent
        visible: root.listMode && root.playing
    }
}
