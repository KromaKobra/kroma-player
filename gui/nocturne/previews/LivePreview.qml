pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Nocturne
import Quilt as Q
import Quilt.Style as S
import Quilt.Controls as C
import "../components/docking"
import "../components/docking/Workspace.js" as Workspace
import "../components/shell"

Window {
    id: win
    width: 1240; height: 780
    minimumWidth: 940; minimumHeight: 600
    visible: true
    title: "Kroma • Live workspaces"
    color: Theme.bg

    readonly property var pages: ["Home", "Albums", "Artists", "Queue", "Details"]
    readonly property var icons: ["navHome", "navAlbum", "navArtist", "navQueue", "info"]
    readonly property var albums: ["Night Swim", "Apricot", "Low Tide", "Altitude", "Drift", "Horizon", "Branches", "Halflight"]
    readonly property var artists: ["Lumen", "June West", "Pacific Club", "Nori", "Olive Lane", "Stereo Field", "Fern", "Aster"]
    readonly property var tracks: ["Glass Lake", "Sunday", "Back Again", "Lift", "In Bloom", "After Hours", "Morning", "Lighthouse"]
    property int selected: 0
    property int song: 0
    property bool playing: false
    property int elapsed: 0
    function play(i) { song = selected = (i + tracks.length) % tracks.length; elapsed = 0; playing = true }
    Timer {
        running: win.playing; repeat: true; interval: 1000
        onTriggered: if (++win.elapsed >= 210) win.play(win.song + 1)
    }

    property bool compact: false
    property string pending: ""
    property string action: ""
    property var layout: null
    property var drop: null
    property var history: []
    property string settled: ""
    property bool ready: false
    readonly property var panels: [home, albumsPanel, artistsPanel, queue, details]
    function snapshot() { return JSON.stringify(dock.saveLayout()) }
    function remember() {
        if (!ready || dock.resizing || edge.dragging) return
        const now = snapshot()
        if (now === settled) return
        if (settled) history = history.slice(-19).concat([settled])
        settled = now
    }
    function undo() {
        remember()
        if (!history.length) return
        settled = history[history.length - 1]
        history = history.slice(0, -1)
        pending = ""
        dock.restoreLayout(JSON.parse(settled))
    }
    Component.onCompleted: Qt.callLater(() => { ready = true; layout = dock.saveLayout(); remember() })

    function request(page, mode) {
        pending = ""
        const item = panels[pages.indexOf(page)]
        if (item.isOpen && mode === "replace") {
            item.raise()
            return
        }
        const tree = dock.saveLayout().main
        if (!tree) {
            item.open()
        } else if (tree.tabs) {
            place(page, tree.current, mode)
        } else {
            action = mode
            pending = page
        }
    }
    function groupFor(id) {
        if (!layout) return []
        for (const tree of [layout.main, ...layout.windows.map(w => w.layout)]) {
            const match = Workspace.find(tree, id)
            if (match) return match.group.tabs
        }
        return []
    }
    function place(page, target, side) {
        pending = ""
        const item = panels[pages.indexOf(page)]
        const id = item.panelId
        if (id === target) return
        const state = dock.saveLayout()
        if (!state.main) { item.open(); return }
        remember()
        state.main = Workspace.pruned(state.main, key => key !== id)
        state.closed = state.closed.filter(key => key !== id)
        const group = Workspace.find(state.main, target).group
        const host = dock.panel(target)
        if ((side === "right" || side === "left") && (host.width < 530 || dock.width < dock.minimumWidth + 265)
                || (side === "top" || side === "bottom") && host.height < 380) side = "tab"
        if (side === "replace") {
            group.tabs[group.tabs.indexOf(target)] = id
            group.current = id
            state.closed.push(target)
        } else if (side === "tab") {
            group.tabs.push(id)
            group.current = id
        } else {
            const old = { tabs: group.tabs, current: group.current, size: 0.58 }
            const fresh = { tabs: [id], current: id, size: 0.42 }
            delete group.tabs
            delete group.current
            group[side === "left" || side === "right" ? "row" : "column"] =
                side === "left" || side === "top" ? [fresh, old] : [old, fresh]
        }
        dock.restoreLayout(state)
    }
    function preview(point) {
        drop = null
        for (const p of panels) {
            if (!p.visible || p.isPoppedOut) continue
            const pos = p.mapToItem(dock, 0, 0)
            const x = (point.x - pos.x) / p.width, y = (point.y - pos.y) / p.height
            if (x < 0 || y < 0 || x > 1 || y > 1) continue
            const canSplit = p.width >= 530 && dock.width >= dock.minimumWidth + 265
            const side = canSplit && x < .25 ? "left" : canSplit && x > .75 ? "right"
                       : p.height >= 380 && y < .25 ? "top" : p.height >= 380 && y > .75 ? "bottom" : "tab"
            drop = { target: p.panelId, side: side,
                     x: pos.x + (side === "right" ? p.width * .58 : 0),
                     y: pos.y + (side === "bottom" ? p.height * .58 : 0),
                     w: p.width * (side === "left" || side === "right" ? .42 : 1),
                     h: p.height * (side === "top" || side === "bottom" ? .42 : 1) }
            return
        }
    }

    component Label: Text {
        color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 15
        elide: Text.ElideRight
    }
    component Cover: Rectangle {
        id: art
        required property int number
        height: width; radius: width * .065
        color: Qt.hsla((number * .41 + .62) % 1, .48, .3, 1)
        Repeater {
            model: 6
            Rectangle {
                required property int index
                width: art.width * (.8 - index * .105); height: width
                anchors.centerIn: parent
                anchors.verticalCenterOffset: art.width * index * .022
                radius: width * (art.number % 2 ? .18 : .5)
                rotation: art.number * 23 + index * 7
                color: Qt.hsla((art.number * .41 + .63 + index * .028) % 1, .65, .78 - index * .095, 1)
            }
        }
    }
    component Panel: Q.DockPanel {
        id: pane
        minimumWidth: 255; minimumHeight: 150
        openOnStart: panelId === "home"
        background: Theme.surface
        clip: true
        readonly property var others: win.groupFor(panelId).filter(key => key !== panelId)
        readonly property bool overflow: width < 205 + others.length * 32
        Label {
            id: heading
            x: 20; y: 18; font.pixelSize: 26; font.bold: true
            text: pane.title
            width: Math.min(implicitWidth, pane.width - switches.width - 100)
        }
        MouseArea {
            x: 0; y: 0; width: parent.width - 72; height: 55
            cursorShape: Qt.OpenHandCursor
            property point start
            onPressed: e => start = Qt.point(e.x, e.y)
            onPositionChanged: e => {
                if (pressed && Math.hypot(e.x - start.x, e.y - start.y) > Qt.styleHints.startDragDistance)
                    pane.dockArea.startDrag(pane)
            }
        }
        Rectangle {
            anchors.fill: switches
            visible: pane.others.length > 0
            color: Theme.raised
            radius: height / 2
        }
        Row {
            id: switches
            x: heading.x + heading.width + 8; y: 18
            Repeater {
                model: pane.overflow ? [] : pane.others
                IconButton {
                    required property string modelData
                    readonly property var view: dock.panel(modelData)
                    objectName: "switch-" + pane.panelId + "-" + modelData
                    diameter: 32; iconSize: 17
                    icon: win.icons[win.panels.indexOf(view)] || ""
                    tooltip: view ? "Switch to " + view.title : ""
                    onClicked: view.raise()
                }
            }
            IconButton {
                visible: pane.overflow && pane.others.length > 0
                diameter: 32; icon: "chevronDown"; tooltip: "Switch view"
                onClicked: switchMenu.popup()
            }
            Controls.Menu {
                id: switchMenu
                Instantiator {
                    model: pane.others
                    delegate: Controls.MenuItem {
                        required property string modelData
                        text: dock.panel(modelData)?.title ?? ""
                        onTriggered: dock.panel(modelData).raise()
                    }
                    onObjectAdded: (index, object) => switchMenu.insertItem(index, object)
                    onObjectRemoved: (index, object) => switchMenu.removeItem(object)
                }
            }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 6; y: 18
            IconButton {
                diameter: 32; iconSize: 15; icon: "external"
                visible: !pane.isPoppedOut
                tooltip: "Open in new window"; onClicked: pane.popOut()
            }
            IconButton {
                objectName: "close-" + pane.panelId
                diameter: 32; iconSize: 17; icon: "x"
                tooltip: "Close " + pane.title; onClicked: pane.close()
            }
        }
        Label {
            x: 23; y: 56; color: Theme.dim
            text: pane.title === "Home" ? "Recently played" : pane.title === "Queue" ? "Up next"
                : pane.title === "Details" ? "Selected track" : "Your library"
        }
        GridView {
            id: grid
            anchors.fill: parent; anchors.margins: 18; anchors.topMargin: 88
            clip: true
            readonly property bool list: pane.title === "Queue" || pane.title === "Artists"
            cellWidth: list ? width : width / Math.max(1, Math.floor(width / 176))
            cellHeight: list ? 66 : cellWidth + 51
            model: pane.title === "Details" ? 1 : win.albums.length
            delegate: Rectangle {
                id: tile
                required property int index
                readonly property int n: pane.title === "Details" ? win.selected
                    : pane.title === "Queue" ? (win.song + index + 1) % 8 : index
                width: grid.cellWidth - 6; height: grid.cellHeight - 5
                radius: 9
                color: tap.containsMouse ? Theme.raised : grid.list && win.selected === n ? Theme.card : "transparent"
                Cover {
                    id: picture
                    x: 6; y: 6; width: grid.list ? 48 : parent.width - 12
                    number: tile.n
                }
                Label {
                    id: first
                    x: grid.list ? 68 : 6; y: grid.list ? 9 : picture.height + 14
                    width: parent.width - x - 6; font.bold: true
                    text: pane.title === "Artists" ? win.artists[tile.n]
                        : pane.title === "Queue" || pane.title === "Details" ? win.tracks[tile.n] : win.albums[tile.n]
                }
                Label {
                    x: first.x; y: first.y + 22; width: first.width; color: Theme.dim; font.pixelSize: 13
                    text: pane.title === "Artists" ? win.albums[tile.n] : win.artists[tile.n]
                }
                MouseArea {
                    id: tap
                    anchors.fill: parent; hoverEnabled: true
                    onClicked: win.selected = tile.n
                    onDoubleClicked: win.play(tile.n)
                }
            }
        }
        Rectangle {
            anchors.fill: parent
            visible: win.pending !== "" && !pane.isPoppedOut
            color: Theme.alpha(Theme.bg, .78)
            border.color: placement.containsMouse ? Theme.accent : Theme.lineHard
            C.Button {
                id: choose
                objectName: "choose-" + pane.panelId
                anchors.centerIn: parent
                text: win.action === "replace" ? "Replace " + pane.title + " with " + win.pending
                    : win.action === "tab" || pane.width < 530 || dock.width < dock.minimumWidth + 265
                      ? "Stack " + win.pending + " here" : "Open " + win.pending + " beside"
                onClicked: win.place(win.pending, pane.panelId, win.action)
            }
            MouseArea {
                id: placement
                anchors.fill: parent; z: -1; hoverEnabled: true
                onClicked: win.place(win.pending, pane.panelId, win.action)
            }
        }
    }

    Shortcut { sequence: "Escape"; enabled: !!win.pending; onActivated: win.pending = "" }
    Row {
        x: 14; y: 9; spacing: 10
        C.Button { text: win.compact ? "Expand" : "Collapse"; onClicked: win.compact = !win.compact }
        C.Button { visible: !!win.pending; text: "Cancel"; onClicked: win.pending = "" }
        C.Button { objectName: "undo"; text: "Undo layout"; enabled: win.history.length > 0; onClicked: win.undo() }
        C.Button { objectName: "reset"; text: "Reset"; onClicked: { win.pending = ""; dock.resetLayout() } }
    }
    Label { anchors.right: parent.right; anchors.rightMargin: 20; y: 18; text: "Kroma   /   Workspace preview"; color: Theme.dim }

    Column {
        id: rail
        x: 10; y: 70; width: win.compact ? 48 : 184; spacing: 5
        Repeater {
            model: win.pages
            Rectangle {
                id: entry
                required property string modelData
                required property int index
                objectName: "nav" + modelData
                width: rail.width; height: 46; radius: 9
                activeFocusOnTab: true
                border.color: activeFocus ? Theme.accent : "transparent"
                color: win.panels[index].isCurrent ? Theme.alpha(Theme.accent, .16) : mouse.containsMouse ? Theme.card : "transparent"
                Keys.onReturnPressed: event => activate(event.modifiers)
                Keys.onMenuPressed: choices.popup()
                function activate(mods) {
                    win.request(modelData, mods & Qt.ControlModifier ? "right" : "replace")
                }
                Icon { x: 14; y: 13; name: win.icons[entry.index]; color: win.panels[entry.index].isCurrent ? Theme.accent : Theme.dim }
                Label { x: 46; y: 13; visible: !win.compact; text: entry.modelData }
                MouseArea {
                    id: mouse
                    anchors.fill: parent; hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    property bool moving: false
                    property point start
                    onPressed: e => { moving = false; start = Qt.point(e.x, e.y) }
                    onPositionChanged: e => {
                        if (!(pressedButtons & Qt.LeftButton)) return
                        if (Math.hypot(e.x-start.x, e.y-start.y) > Qt.styleHints.startDragDistance) moving = true
                        if (moving) win.preview(mapToItem(dock, e.x, e.y))
                    }
                    onCanceled: win.drop = null
                    onReleased: e => {
                        if (!moving) {
                            if (e.button === Qt.RightButton) choices.popup()
                            else entry.activate(e.modifiers)
                        } else if (win.drop) win.place(entry.modelData, win.drop.target, win.drop.side)
                        win.drop = null
                    }
                }
                IconButton {
                    anchors.right: parent.right; y: 5; visible: !win.compact
                    icon: "more"; tooltip: "Open options"; onClicked: choices.popup()
                }
                Controls.Menu {
                    id: choices
                    Controls.MenuItem { text: "Open beside     Ctrl+click"; onTriggered: win.request(entry.modelData, "right") }
                    Controls.MenuItem { text: "Open as tab"; onTriggered: win.request(entry.modelData, "tab") }
                }
            }
        }
    }
    Label {
        x: 20; anchors.bottom: dock.bottom; anchors.bottomMargin: 20
        visible: !win.compact; color: Theme.dim; font.pixelSize: 13
        text: "Ctrl+click to open beside\nDrag to split or stack"
    }
    Q.DockArea {
        id: dock
        objectName: "dock"
        x: rail.width + 20; y: 56
        width: win.width - x - 10; height: win.height - y - 90
        S.ThemeScope.spec: QuiltBridge.page
        style.animationDuration: 0
        style.allowMaximize: false
        style.hideSingleTabs: true
        style.tabHeight: 0
        allowPopOut: true
        windowClosePolicy: Q.Dock.ReturnPanels
        onLayoutChanged: {
            win.layout = saveLayout()
            Qt.callLater(win.remember)
        }
        onResizingChanged: if (!resizing) Qt.callLater(win.remember)
        Panel { id: home; panelId: "home"; title: "Home" }
        Panel { id: albumsPanel; panelId: "albums"; title: "Albums" }
        Panel { id: artistsPanel; panelId: "artists"; title: "Artists" }
        Panel { id: queue; panelId: "queue"; title: "Queue" }
        Panel {
            id: details; panelId: "details"; title: "Details"
            minimumWidth: edge.visible ? edge.displayedWidth : 255
            maximumWidth: edge.visible ? minimumWidth : Infinity
        }
    }
    Label {
        anchors.centerIn: dock
        visible: win.ready && !win.layout?.main
        text: "Choose a view from the sidebar"
        color: Theme.dim
    }
    SidebarResizeHandle {
        id: edge
        objectName: "detailsEdge"
        property bool eligible: false
        function inspect() {
            const row = dock.saveLayout()?.main?.row
            eligible = !!row && row.length === 2 && row[1].tabs?.length === 1 && row[1].tabs[0] === "details"
        }
        Connections { target: dock; function onLayoutChanged() { Qt.callLater(edge.inspect) } }
        visible: eligible && details.isOpen && details.title === "Details"
        rightSidebar: true; collapsedWidth: 0; minimumExpandedWidth: 255
        maximumWidth: Math.min(520, dock.width - 270)
        expandedWidth: 320; reducedMotion: true
        x: dock.x + dock.width - displayedWidth - width / 2
        y: dock.y; height: dock.height
        onResizeCommitted: (preferred, collapse) => {
            if (collapse) details.close()
            else expandedWidth = preferred
        }
    }
    Shortcut { sequence: "Escape"; enabled: edge.dragging; onActivated: edge.finish(true) }
    Rectangle {
        visible: !!win.drop
        x: dock.x + (win.drop?.x ?? 0); y: dock.y + (win.drop?.y ?? 0)
        width: win.drop?.w ?? 0; height: win.drop?.h ?? 0
        color: Theme.alpha(Theme.accent, .23); border.color: Theme.accent; radius: 10
        Label { anchors.centerIn: parent; text: win.drop?.side === "tab" ? "Add tab" : "Split " + win.drop?.side; font.bold: true }
    }
    Label {
        visible: edge.dragging && edge.previewCollapsed
        anchors.right: dock.right; y: dock.y + 50; text: "Release to hide Details"; color: Theme.accent
    }
    Rectangle {
        anchors.bottom: parent.bottom; width: parent.width; height: 80; color: Theme.surface
        Cover { x: 20; y: 12; width: 56; number: win.song }
        Label { x: 90; y: 19; text: win.tracks[win.song]; font.bold: true }
        Label { x: 90; y: 42; text: win.artists[win.song]; color: Theme.dim }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 9; spacing: 16
            IconButton { icon: "prev"; onClicked: win.play(win.song - 1) }
            IconButton { icon: win.playing ? "pause" : "play"; color: Theme.accent; onClicked: win.playing = !win.playing }
            IconButton { icon: "next"; onClicked: win.play(win.song + 1) }
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter; y: 58; width: parent.width * .38; height: 4; color: Theme.raised
            Rectangle { width: parent.width * win.elapsed / 210; height: 4; color: Theme.accent }
            MouseArea { anchors.fill: parent; anchors.margins: -5; onClicked: e => win.elapsed = Math.floor(210 * e.x / width) }
        }
        Label { anchors.right: parent.right; anchors.rightMargin: 20; y: 30; text: "Simulated playback"; color: Theme.dim }
    }
}
