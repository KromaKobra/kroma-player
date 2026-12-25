import QtQuick
import Quilt.Controls as C
import Quilt.Style as S
import QtQuick.Controls
import App
import "../artwork"
import "../docking/Workspace.js" as Workspace
import "../controls"
import "../tracks"

// Presentation belongs here; navigation and persistence belong to the window.
// Every entry whose page is on screen is lit. An artist, an album, an editor or a
// playlist lights its collection rather than having an entry of its own. Without a
// `workspace` there is one page, and the window says which through `currentIndex`.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property int currentIndex: 0
    property int libraryMode: 0
    property real expandedWidth: 240
    property bool collapsed: false
    property real maximumWidth: 360
    property bool reducedMotion: false
    property bool drawSurface: true
    // The DockShell, or null in standalone previews. With one, the entries and pins can
    // also be dragged into place, and every page on screen is lit.
    property var workspace
    readonly property var pages: workspace?.pages ?? null
    property Item resizeHost: null
    property Item headerHost: null
    readonly property Item headerToggle: toggleButton
    property bool headerHovered: false
    property var pinModel: null
    readonly property var pinnedItems: pinModel ? pinModel.items : []
    property string activePinType: ""
    property int activePinId: -1
    readonly property bool hovered: sidebarHover.hovered

    readonly property real minimumExpandedWidth: 200
    readonly property real collapsedWidth: 64
    readonly property real collapseThreshold: 156
    readonly property real labelOpacity: Math.max(0, Math.min(1, (width - 100) / 100))
    // Follow the same live geometry as the destination icons and labels,
    // including held threshold previews, reversals, and cancelled gestures.
    readonly property real toggleRowProgress: headerHost ? 1 - labelOpacity : 1
    readonly property bool resizing: resizeHandle.pressed
    // Under the pointer or springing to rest: the edge is moving either way.
    readonly property bool moving: resizeHandle.dragging || resizeHandle.animating
    readonly property real effectiveMaximum: resizeHandle.effectiveMaximum
    readonly property real targetWidth: resizeHandle.targetWidth

    signal navigated(int index)
    signal libraryNavigated(int mode)
    signal pinActivated(string contentType, int contentId)
    // Tracks were put down on a pinned playlist. See TrackDrag for what is carried.
    signal tracksDropped(int playlistId, string name, var carried)

    readonly property var sections: (workspace?.sections ?? Workspace.listed()).map(section => ({ name: section.name,
        entries: section.pages.filter(page => page !== "settings").map(entryOf) })).filter(section => section.entries.length)
    readonly property var settingsItem: entryOf("settings")
    readonly property var items: [].concat(...sections.map(section => section.entries)).concat([settingsItem])
    function entryOf(page) {
        const to = Workspace.viewOf(page)
        return { page: page, view: to.view, mode: to.libraryMode, icon: Workspace.iconOf(page), label: Workspace.titleOf(page) }
    }
    readonly property int currentSlot: items.findIndex(entry => isCurrent(entry) && isSelected(entry))
    function isCurrent(item) {
        return currentIndex === item.view
            && (item.mode === undefined || libraryMode === item.mode)
    }
    // On screen, in whichever panel.
    function isSelected(item) {
        return workspace ? !!workspace.lit[item.page] : isCurrent(item)
    }
    function activate(item) {
        if (item.mode !== undefined) libraryNavigated(item.mode)
        else navigated(item.view)
    }
    function pinRoute(pin) {
        const view = Workspace.views[pin.contentType]
        return view ? { view: view, entityId: pin.contentId, title: pin.title } : null
    }
    function toggle() { collapsed = !collapsed }

    // Resting on an entry shows the panel its page would open in. See DockShell.foresee().
    property Item resting: null
    function rest(entry, on) {
        if (on) resting = entry
        else if (resting === entry) resting = null
    }
    onRestingChanged: {
        workspace?.foresee(null)
        if (resting) hint.restart()
        else hint.stop()
    }
    Timer {
        id: hint
        interval: 150
        onTriggered: root.workspace?.foresee(root.resting?.route ?? null)
    }
    // The commands that are on both menus.
    component OpenRow: ActionMenuItem {
        property var route: null
        property bool possible: false
        text: "Open in new panel"; iconName: "panel"
        visible: !!root.workspace && !!route
        height: visible ? implicitHeight : 0
        enabled: possible
        function look() { possible = !!route && !root.pages.holding(route) && root.workspace.roomToAdd() }
        onTriggered: root.workspace.add(route)
    }
    component WindowRow: ActionMenuItem {
        property var route: null
        text: "Open in new window"; iconName: "external"
        visible: !!root.workspace && !!route
        height: visible ? implicitHeight : 0
        onTriggered: root.workspace.addWindow(route)
    }
    function wantsMenu(event) {
        return event.key === Qt.Key_Menu || event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier)
    }

    readonly property real displayedWidth: resizeHandle.displayedWidth
    width: displayedWidth
    implicitWidth: targetWidth

    S.Part { name: "sidebar"; kind: S.Part.Panel; anchors.fill: parent; visible: root.drawSurface }
    HoverHandler { id: sidebarHover }
    Rectangle {
        visible: root.drawSurface
        anchors.right: parent.right
        height: parent.height; width: 1
        color: theme.palette.border
    }
    C.Button {
        id: toggleButton
        objectName: "sidebarToggle"
        // One control retains focus and identity in both presentations. Its
        // visual parent is the toolbar, while this rail owns its behaviour.
        parent: root.headerHost || root
        x: root.headerHost ? Math.max(12, root.width - width - 12) : 12
        readonly property real headerY: root.headerHost
            ? (root.headerHost.height - height) / 2 : 8
        y: !root.headerHost ? 8 : headerY
            + (root.headerHost.height + 8 - headerY) * root.toggleRowProgress
        width: 40; height: 36
        focusPolicy: Qt.TabFocus
        opacity: root.toggleRowProgress > 0 || root.resizing || root.hovered || root.headerHovered
            || hovered || activeFocus ? 1 : 0
        Behavior on opacity {
            enabled: !root.reducedMotion
            NumberAnimation { duration: theme.motion.durationFast }
        }
        Accessible.name: resizeHandle.previewCollapsed ? "Expand sidebar" : "Collapse sidebar"
        onClicked: root.toggle()
        horizontalPadding: 0
        styleName: "navigation"
        contentItem: Item {
            S.Icon { theme: S.ThemeScope.instance; anchors.centerIn: parent; name: "nav-sidebar"; size: 18; color: theme.palette.textSecondary }
        }
        S.ToolTip {
            text: toggleButton.Accessible.name + " (Ctrl+B)"
            visible: toggleButton.hovered
        }
    }
    // Preserve wheel-to-destination navigation, with trackpad throttling.
    WheelSteps {
        anchors.fill: parent
        // With several panels there is no telling which one this would be for.
        enabled: scroll.contentHeight <= scroll.height && !(root.workspace?.order.length > 1)
        onStepped: function (delta) {
            const slot = root.currentSlot
            if (slot < 0) return
            const next = Math.max(0, Math.min(root.items.length - 1, slot + delta))
            if (next !== slot) root.activate(root.items[next])
        }
    }
    component Heading: Item {
        property string text
        width: navigation.width
        height: 36 - 20 * (1 - root.labelOpacity)
        clip: true
        C.Label {
            x: 24; anchors.bottom: parent.bottom; anchors.bottomMargin: 8
            text: parent.text; color: theme.palette.textTertiary
            textStyle: "small"
            font.weight: Font.DemiBold; font.letterSpacing: 0.15
            opacity: root.labelOpacity
        }
    }
    component Destination: C.Button {
        id: destination
        required property var entry
        objectName: "nav_" + entry.label
        x: 12; width: root.width - 24; height: 36
        horizontalPadding: 0
        hoverEnabled: !TrackDrag.carried    // they do not go to a page
        readonly property bool selected: root.isSelected(entry)
        readonly property var route: Workspace.routeTo(entry.page)
        readonly property bool aimed: hovered || visualFocus
        onAimedChanged: root.rest(destination, aimed)
        Accessible.name: entry.label
        Accessible.checkable: true
        Accessible.checked: selected
        down: pressed || grip.containsPress
        function place(locate) {
            root.resting = null
            if (root.pages) root.pages.navigate(route, { locate: locate })
            else root.activate(entry)
        }
        function openMenu(at) {
            if (!root.workspace) return
            pageMenu.route = route
            pageMenu.popup(destination, at ?? Qt.point(0, height))
        }
        Keys.onPressed: event => {
            if (!root.wantsMenu(event)) return
            openMenu()
            event.accepted = true
        }
        onClicked: place(false)
        Keys.onReturnPressed: place(false)
        PlaceDrag {
            id: grip
            anchors.fill: parent
            enabled: !!root.workspace
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            dock: root.workspace
            action: () => ({ route: destination.route })
            onTapped: e => {
                if (e.button === Qt.RightButton) destination.openMenu(Qt.point(e.x, e.y))
                else destination.place(true)
            }
        }
        onActiveFocusChanged: if (activeFocus) {
            reveal()
        }
        onSelectedChanged: if (selected) Qt.callLater(reveal)
        function reveal() {
            // The entries are made again when a plugin adds or hides one, so it may be gone.
            if (!navigation || entry.view === 5) return
            var position = mapToItem(navigation, 0, 0).y
            if (position >= 0 && position < navigation.height) {
                if (position < scroll.contentY) scroll.contentY = position
                else if (position + height > scroll.contentY + scroll.height)
                    scroll.contentY = Math.max(0, Math.min(scroll.contentHeight - scroll.height,
                                              position + height - scroll.height))
            }
        }
        styleName: "navigation"
        checked: selected
        contentItem: Item {
            clip: true
            S.Icon {
                theme: S.ThemeScope.instance
                x: 11; anchors.verticalCenter: parent.verticalCenter
                name: destination.entry.icon; size: 18; strokeWidth: 0.875
                color: destination.selected ? Ink.accent(theme) : theme.palette.textSecondary
            }
            C.Label {
                x: 40; width: Math.max(0, parent.width - x - 10)
                anchors.verticalCenter: parent.verticalCenter
                text: destination.entry.label; elide: Text.ElideRight
                textStyle: "body"
                font.weight: Font.Medium
                color: destination.selected || destination.hovered ? theme.palette.text : theme.palette.textSecondary
                opacity: root.labelOpacity
            }
        }
        S.ToolTip {
            text: destination.entry.label
            visible: destination.hovered && root.labelOpacity < 1
            x: destination.width + 8
        }
    }
    component PinnedDestination: C.Button {
        id: pin
        required property var entry
        objectName: "pinned_" + entry.contentType + "_" + entry.contentId
        x: 12; width: root.width - 24; height: 48
        horizontalPadding: 0
        hoverEnabled: !TrackDrag.carried    // they do not go to a page
        readonly property bool selected: root.pages ? root.pages.onScreen(entry.contentType, entry.contentId)
            : root.activePinType === entry.contentType && root.activePinId === entry.contentId
        down: pressed || pinGrip.containsPress
        readonly property var route: root.pages ? root.pinRoute(entry) : null
        readonly property bool aimed: hovered || visualFocus
        onAimedChanged: root.rest(pin, aimed)
        function place(locate) {
            root.resting = null
            if (route) root.pages.navigate(route, { locate: locate })
            else root.pinActivated(entry.contentType, entry.contentId)
        }
        Accessible.name: entry.title + ", " + entry.subtitle
        Accessible.checkable: true
        Accessible.checked: selected
        onClicked: place(false)
        Keys.onReturnPressed: place(false)
        onActiveFocusChanged: if (activeFocus) {
            var position = mapToItem(navigation, 0, 0).y
            if (position < scroll.contentY) scroll.contentY = position
            else if (position + height > scroll.contentY + scroll.height)
                scroll.contentY = Math.max(0, position + height - scroll.height)
        }
        function openMenu(at) {
            pinMenu.entry = entry
            pinMenu.popup(pin, at ?? Qt.point(0, height))
        }
        Keys.onPressed: event => {
            if (!root.wantsMenu(event)) return
            openMenu()
            event.accepted = true
        }
        PlaceDrag {
            id: pinGrip
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.RightButton | (root.workspace ? Qt.MiddleButton : Qt.NoButton)
            dock: root.workspace
            action: () => pin.route ? { route: pin.route } : null
            onTapped: e => {
                if (e.button === Qt.RightButton) pin.openMenu(Qt.point(e.x, e.y))
                else pin.place(true)
            }
        }
        styleName: "navigation"
        checked: selected
        contentItem: Item {
            clip: true
            CoverArt {
                id: artwork
                x: 4; anchors.verticalCenter: parent.verticalCenter
                width: 32; height: 32
                hash: pin.entry.coverHash
                radius: pin.entry.contentType === "artist" ? 16 : 5
                maskSource: pin.entry.contentType === "artist" ? roundPinMask : pinMask
                showPlaceholderGlyph: false
                S.Icon {
                    theme: S.ThemeScope.instance
                    anchors.centerIn: parent
                    visible: !artwork.ready
                    name: ({track: "nav-song", album: "nav-album", artist: "nav-artist",
                            playlist: "nav-playlist"})[pin.entry.contentType]
                    size: 18; color: theme.palette.textSecondary
                }
            }
            Column {
                x: 48; width: Math.max(0, parent.width - x - 8)
                anchors.verticalCenter: parent.verticalCenter
                opacity: root.labelOpacity
                spacing: 2
                C.Label {
                    width: parent.width
                    text: pin.entry.title; elide: Text.ElideRight
                    textStyle: "body"
                    font.weight: Font.Medium; color: theme.palette.text
                }
                C.Label {
                    width: parent.width
                    text: pin.entry.subtitle; elide: Text.ElideRight
                    textStyle: "caption"
                }
            }
        }
        TrackDrop {
            anchors.fill: parent
            takes: pin.entry.contentType === "playlist"
            onDropped: carried => root.tracksDropped(pin.entry.contentId, pin.entry.title, carried)
        }
        S.ToolTip {
            text: pin.entry.title + "\n" + pin.entry.subtitle
            visible: pin.hovered
            x: pin.width + 8
        }
    }
    S.Menu {
        id: pageMenu
        objectName: "sidebarPageMenu"
        property var route: null
        onAboutToShow: openPage.look()
        OpenRow { id: openPage; route: pageMenu.route }
        WindowRow { route: openPage.route }
    }
    S.Menu {
        id: pinMenu
        objectName: "sidebarPinMenu"
        property var entry: null
        readonly property string contentType: entry?.contentType ?? ""
        onAboutToShow: openPin.look()
        OpenRow { id: openPin; route: root.pages && pinMenu.entry ? root.pinRoute(pinMenu.entry) : null }
        WindowRow { route: openPin.route }
        ActionMenuItem {
            objectName: "unpinFromSidebar"
            text: "Unpin from sidebar"; iconName: "pin"
            onTriggered: if (root.pinModel) root.pinModel.unpin(pinMenu.entry.contentType, pinMenu.entry.contentId)
        }
    }
    CornerMask { id: pinMask; width: 32; height: 32; radius: 5 }
    CornerMask { id: roundPinMask; width: 32; height: 32; radius: 16 }
    Flickable {
        id: scroll
        anchors.top: parent.top
        anchors.topMargin: 8 + 44 * root.toggleRowProgress
        anchors.bottom: footer.top; anchors.bottomMargin: 8
        width: parent.width; contentHeight: navigation.height
        clip: true; boundsBehavior: Flickable.StopAtBounds
        // The wheel scrolls it when it does not fit. A press is for the entries.
        interactive: contentHeight > height
        acceptedButtons: Qt.NoButton
        ScrollGesture { target: scroll }
        ScrollBar.vertical: PaneScrollBar {}
        Column {
            id: navigation
            width: scroll.width; spacing: 1
            Repeater {
                model: root.sections
                delegate: Column {
                    id: section
                    required property var modelData
                    width: navigation.width
                    spacing: 1
                    Heading { text: section.modelData.name }
                    Repeater {
                        model: section.modelData.entries
                        delegate: Destination {
                            required property var modelData
                            entry: modelData
                        }
                    }
                }
            }
            Heading {
                objectName: "pinnedHeading"
                text: "Pinned"
                visible: root.pinnedItems.length > 0
            }
            Repeater {
                model: root.pinnedItems
                delegate: PinnedDestination {
                    required property var modelData
                    entry: modelData
                }
            }
        }
        onContentHeightChanged: contentY = Math.max(0, Math.min(contentY, contentHeight - height))
    }
    DropScroll { anchors.fill: scroll; view: scroll }
    Item {
        id: footer
        anchors.bottom: parent.bottom; width: parent.width; height: 57
        Rectangle { width: parent.width; height: 1; color: theme.palette.border }
        Destination { y: 10; entry: root.settingsItem }
    }
    ElasticResizeHandle {
        id: resizeHandle
        // Keep the grip above both panels, including its outer six pixels.
        parent: root.resizeHost || root
        z: 1
        // The outer half covers the page margin. A click there still
        // deselects, while dragging the grip preserves the selection.
        onTapped: localX => {
            if (root.resizeHost && localX >= width / 2) TrackSelection.clear()
        }
        objectName: "sidebarResizeHandle"
        x: root.width - width / 2
        height: parent.height
        expandedWidth: root.expandedWidth
        collapsed: root.collapsed
        collapsedWidth: root.collapsedWidth
        minimumExpandedWidth: root.minimumExpandedWidth
        maximumWidth: root.maximumWidth
        collapseThreshold: root.collapseThreshold
        reducedMotion: root.reducedMotion
        onResizeCommitted: function (preferredWidth, collapse) {
            root.expandedWidth = preferredWidth
            root.collapsed = collapse
        }
    }
}
