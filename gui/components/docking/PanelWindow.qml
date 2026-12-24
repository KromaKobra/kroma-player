pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Window
import App
import Kroma.Library 1.0
import Quilt as Q
import Quilt.Controls as C
import Quilt.Style as S

import "../playback"
import "../shell"
import "../tracks"

// A window that panels have been taken out into. It is drawn like the main one, without the
// sidebar and the search box, which there is one of each of. The player is a choice.
//
// Quilt makes these and closes one when its last panel leaves. What is in it is DockShell's
// to say, as in the main window.
Q.DockWindow {
    id: window
    objectName: "panelWindow"

    required property var shell                     // the DockShell
    readonly property PanelSpace space: PanelSpace {
        shell: window.shell
        area: window.dockArea
        windowId: window.windowId
    }
    // Pages look for this to leave out their own headings, as in the main window.
    readonly property var workspace: shell
    readonly property var routes: shell.pages

    // Quilt keeps the panels in the theme they have in the main window.
    S.ThemeScope.spec: Appearance.shell
    flags: Qt.Window | Qt.FramelessWindowHint
    // Quilt's own is opaque without that flag, which native_window.py takes off on Windows.
    // The corners can only be rounded in a see-through window.
    color: "transparent"
    background: Rectangle {
        color: window.theme.palette.canvas
        S.Part { anchors.fill: parent; kind: S.Part.Canvas; theme: window.theme }
    }
    // Quilt has this for its own windows, but not for one a DockArea makes.
    Component.onCompleted: Overlay.overlay.modal = scrim
    Component { id: scrim; Rectangle { color: window.theme.palette.scrim } }

    // The panels say what is in it. This is for the taskbar.
    title: dockArea.title + " — Kroma Player"
    minimumWidth: Math.min(Screen.width - 16, Math.max(320, dockArea.minimumWidth))
    minimumHeight: Math.min(Screen.height - 48, Math.max(240, titleBar.height + player.height + dockArea.minimumHeight))

    menuBar: PlayerMenuBar {
        id: titleBar
        leading: [
            Item {
                width: 58
                height: titleBar.height
                Image {
                    objectName: "appLogo"
                    anchors.centerIn: parent
                    width: 26; height: 26
                    source: "../../assets/icon.png"
                    sourceSize: Qt.size(52, 52)
                }
            },
            HistoryArrows {
                anchors.verticalCenter: parent.verticalCenter
                backTo: window.routes.words(window.routes.turn(-1, window.windowId))
                forwardTo: window.routes.words(window.routes.turn(1, window.windowId))
                onStepRequested: by => window.routes.step(by, window.windowId)
                onHistoryRequested: (by, arrow) => historyMenu.createObject(arrow, { by: by }).popup(arrow, 0, arrow.height)
            }
        ]
        tools: C.IconButton {
            objectName: "returnButton"
            iconName: "window-return"
            tip: "Return to main window"
            onClicked: window.shell.sendBack(window.windowId)
        }
    }
    Component { id: historyMenu; HistoryMenu { routes: window.routes; windowId: window.windowId } }

    footer: Loader {
        id: player
        active: Appearance.playerInWindows
        height: active ? implicitHeight : 0
        sourceComponent: PlayerBar {
            onArtworkClicked: window.command(commands => commands.go(0))
            onBackingToggled: playerVM.toggleBackingTrack()
            onBackingGenerateRequested:
                window.command(commands => commands.generateBackingFor([playerVM.current_track_id]))
        }
    }
    // It opens pages as a panel of this window would.
    function command(action) { shell.commands.fromWindow(windowId, () => action(shell.commands)) }

    // Whatever nothing in front of it has claimed is background. See main.qml.
    MouseArea {
        anchors.fill: parent
        z: -1
        onClicked: TrackSelection.clear()
    }
    WindowKeys {
        shell: window.shell
        windowId: window.windowId
    }
    dockArea.Keys.forwardTo: shell.commands ? [shell.commands] : []
    onActiveChanged: if (active) Qt.callLater(shell.releaseKeys)

    DropGuides {
        parent: window.dockArea
        anchors.fill: parent
        z: 100
        shell: window.shell
        space: window.space
    }
    PanelDrop { shell: window.shell; space: window.space }
    CarriedTracks { }

    // ------------------------------------------------------------- where it is

    // Keeps it on a screen that is there, all of it.
    function fit() {
        if (!visible || visibility !== Window.Windowed || !Qt.application.screens.length) return
        const place = !Qt.platform.pluginName.startsWith("wayland")
        let target = screen
        if (place) {
            target = Qt.application.screens[0]
            for (const s of Qt.application.screens) {
                if (x >= s.virtualX && x < s.virtualX + s.width && y >= s.virtualY && y < s.virtualY + s.height) {
                    target = s
                    break
                }
            }
        }
        const w = Math.min(target.width, target.desktopAvailableWidth)
        const h = Math.min(target.height, target.desktopAvailableHeight)
        width = Math.min(width, w - 16)
        height = Math.min(height, h - 48)
        if (place) {
            x = Math.max(target.virtualX + 8, Math.min(x, target.virtualX + w - width - 8))
            y = Math.max(target.virtualY + 40, Math.min(y, target.virtualY + h - height - 8))
        }
    }
    onVisibleChanged: if (visible) Qt.callLater(settle)
    function settle() {
        frame.adopt(window)
        fit()
    }
    // Windows only snaps and maximizes a window it thinks has a frame. See native_window.py.
    NativeFrame { id: frame }
    onScreenChanged: Qt.callLater(fit)
    Connections {
        target: Qt.application
        function onScreensChanged() { Qt.callLater(window.fit) }
    }
    Connections {
        target: window.screen
        function onDesktopGeometryChanged() { Qt.callLater(window.fit) }
    }
    // It is remembered, but it is no part of the arrangement: nothing to undo.
    onXChanged: shell.schedule()
    onYChanged: shell.schedule()
    onWidthChanged: shell.schedule()
    onHeightChanged: shell.schedule()
    onVisibilityChanged: shell.schedule()
}
