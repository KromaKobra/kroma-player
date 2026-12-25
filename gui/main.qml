import QtQuick
import QtQuick.Controls
import QtQuick.Window
import App
import Quilt.Controls as C
import Quilt.Style as S
import "components/docking"
import "components/controls"
import "components/dialogs"
import "components/playback"
import "components/shell"
import "components/tracks"

// Nocturne — the official interface for Kroma Player.
//
// Layout: a frameless window with its own title bar, a navigation rail down the
// left, a workspace in the middle, and the transport pinned to the bottom.
// The playing track’s blurred artwork fills the background.
C.ApplicationWindow {
    id: mainWindow

    frameless: true
    S.ThemeScope.spec: Appearance.shell

    width: settingsVM.sessionValue("window.width", 1280)
    height: settingsVM.sessionValue("window.height", 800)
    property bool resetLayout: Qt.application.arguments.includes("--reset-layout")
    // Added panels can ask for more than the screen has. They are squeezed
    // then, which beats a window whose far side cannot be reached.
    minimumWidth: Math.max(940, Math.min(Screen.width, shell.minimumRowWidth))
    minimumHeight: Math.max(600, Math.min(Screen.height, titleBar.height + player.restingHeight
                           + shell.minimumHeight))
    visible: true
    title: "Kroma Player"

    Binding {
        target: artworkPaletteVM
        property: "coverHash"
        value: Appearance.followArtwork || Appearance.playerCoverColours ? playerVM.current_track_cover_hash : ""
    }

    Binding {
        target: Appearance
        property: "artworkPalette"
        value: artworkPaletteVM.palette
    }

    Binding {
        target: Appearance
        property: "customPalette"
        value: artworkPaletteVM.accentPalette(Appearance.customAccent)
    }

    Binding {
        target: Appearance
        property: "artworkPanel"
        value: artworkPaletteVM.panel
    }

    // ------------------------------------------------------------------ state

    readonly property alias workspace: shell
    function railState() {
        return { rail: settingsVM.sessionValue("window.sidebarWidth", 240),
                 collapsed: settingsVM.sessionValue("window.sidebarCollapsed", false) }
    }
    function saveRail() {
        settingsVM.setSessionValue("window.sidebarWidth", Math.round(nav.expandedWidth))
        settingsVM.setSessionValue("window.sidebarCollapsed", nav.collapsed)
    }

    // Window entry points shared by chrome and automation. RouteScope has what they do.
    property alias viewIndex: content.viewIndex
    function go(index) { content.go(index) }
    function goLibrary(mode) { content.goLibrary(mode) }
    function step(by) { content.step(by) }
    function editTrack(id) { content.editTrack(id) }
    function openArtist(id) { content.openArtist(id) }
    function editArtist(id) { content.editArtist(id) }
    function openAlbum(id) { content.openAlbum(id) }
    function editAlbum(id) { content.editAlbum(id) }
    function openPlaylist(id) { content.openPlaylist(id) }

    Toast { id: navigationToast; objectName: "navigationToast" }
    Connections {
        target: pinsVM
        function onError(message) { mainWindow.bring(navigationToast).show(message, true) }
    }
    Connections {
        target: feedbackVM
        function onError(message) { mainWindow.bring(navigationToast).show(message, true) }
    }

    // All of the questions and messages in this file but the one about quitting show in
    // the window they are about. That is the one in use, unless something says another. If
    // it closes under one, that goes on in this window.
    readonly property list<QtObject> travelling: [unsavedDialog, artworkDialog, downloadBlocked, consentDialog,
        pluginNotice, leftOutNotice, upgradeNotice, backupDialog, updateDialog, navigationToast, backupToast]
    function bring(what, windowId) {
        const space = shell.spaceBy(windowId || shell.front) ?? shell.main
        what.parent = space.area.Window.window.contentItem
        return what
    }
    Connections {
        target: shell
        function onSpacesChanged() {
            const there = shell.spaces.map(space => space.area.Window.window?.contentItem)
            for (const one of mainWindow.travelling) {
                if (there.includes(one.parent)) continue
                one.parent = mainWindow.contentItem
                // Escape only closes a dialog that has moved if the keyboard is in it.
                if (one.visible && one.modal) Qt.callLater(() => one.forceActiveFocus(Qt.PopupFocusReason))
            }
        }
    }

    // -------------------------------------------------------------- backdrop

    Binding {
        target: Appearance
        property: "artwork"
        readonly property string hash: playerVM.current_track_cover_hash
        value: hash ? "image://cover/" + hash : ""
    }

    // Pressing the background deselects. Everything the backdrop shows through
    // reads as background, so rather than enumerate those places this sits
    // behind the entire window and picks up whatever nothing in front of it
    // claimed — buttons, scroll bars and track rows all take their own clicks
    // and never reach here.
    //
    // The title bar, transport and Details consume their own background
    // presses so interacting with them preserves the current selection.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onClicked: TrackSelection.clear()
    }

    menuBar: PlayerMenuBar {
        id: titleBar
        objectName: "titleBar"
        leading: NavigationTools {
            id: tools
            objectName: "navigationTools"
            // Up to the layout menu and the window buttons.
            width: titleBar.width - titleBar.trailingWidth - 8
            height: titleBar.height
            sidebarWidth: nav.width
            sidebarToggleControl: nav.headerToggle
            backTo: content.routes.words(content.routes.back)
            forwardTo: content.routes.words(content.routes.forward)
            onStepRequested: by => content.step(by)
            onHistoryRequested: (by, arrow) => historyMenu.createObject(arrow, { by: by }).popup(arrow, 0, arrow.height)
            searchPlaceholder: content.search.searchPlaceholder
            onSearchEdited: function (text) { content.typeSearch(text) }
            onSearchAccepted: function (text) { content.submitSearch(text) }
            onSearchDismissed: shell.takeKeys(false, "main")
        }
        tools: C.IconButton {
            id: workspaceButton
            objectName: "workspacesButton"
            iconName: "panel"
            tip: shell.workspaceName ? "Workspace: " + shell.workspaceName : "Workspaces"
            onClicked: {
                if (!workspaceActions.item)
                    workspaceActions.setSource("components/shell/WorkspaceActions.qml", { workspace: shell })
                workspaceActions.item.open(workspaceButton)
            }
        }
    }
    Loader { id: workspaceActions }
    Component { id: historyMenu; HistoryMenu { routes: content.routes } }

    Binding {
        target: tools
        property: "searchText"
        value: content.search.query
    }

    S.Part {
        objectName: "navigationSurface"
        name: "sidebar"
        kind: S.Part.Panel
        parent: mainWindow.background
        width: nav.width
        height: mainWindow.height - player.height
        Rectangle {
            anchors.right: parent.right
            width: 1; height: parent.height
            color: theme.palette.border
        }
    }

    NavRail {
        id: nav
        objectName: "navRail"
        height: parent.height
        workspace: mainWindow.workspace
        resizeHost: mainWindow.contentItem
        onExpandedWidthChanged: if (mainWindow.workspace) mainWindow.workspace.changed()
        onCollapsedChanged: if (mainWindow.workspace) mainWindow.workspace.changed()
        // An artist lights Artists.
        currentIndex: content.routes.tab
        libraryMode: Session.libraryMode
        reducedMotion: Appearance.reducedMotion
        expandedWidth: mainWindow.resetLayout ? 240 : settingsVM.sessionValue("window.sidebarWidth", 240)
        collapsed: !mainWindow.resetLayout && settingsVM.sessionValue("window.sidebarCollapsed", false)
        maximumWidth: Math.min(360, mainWindow.width - (mainWindow.workspace
            ? mainWindow.workspace.leastWidth : 380))
        onNavigated: function (index) { content.selectTab(index) }
        onLibraryNavigated: function (mode) { content.selectTab(4, mode) }
        pinModel: pinsVM
        activePinType: ({ 3: "playlist", 9: "artist", 11: "album" })[mainWindow.viewIndex] ?? ""
        activePinId: activePinType === "artist" || activePinType === "album" ? content.entityOf(mainWindow.viewIndex)
            : activePinType === "playlist" ? content.playlistId : -1
        onPinActivated: function(kind, id) {
            if (kind === "track") playerVM.playEntries([{id: id}])
            else if (kind === "artist") mainWindow.openArtist(id)
            else if (kind === "album") mainWindow.openAlbum(id)
            else if (kind === "playlist") mainWindow.openPlaylist(id)
        }
        // The sidebar is in this window, and so is what it says.
        onTracksDropped: (id, name, carried) =>
            mainWindow.bring(navigationToast, "main").show(TrackDrag.addTo(id, name, carried), false)
        drawSurface: false
        headerHost: titleBar
        headerHovered: tools.sidebarHovered
    }

    // ------------------------------------------------------------------ views

    UnsavedDialog { id: unsavedDialog; objectName: "unsavedDialog" }
    // A track's artwork belongs to the album it is primary for, so dragging a
    // different album to the front of the chips moves the cover with it — in the
    // library and in the audio file. Worth a question before it happens: the
    // picture is the one thing about a track nobody edits by accident, and the
    // file write is the one part of a save that cannot be undone by saving again.
    //
    // Cancel writes nothing at all. That is the same all-or-nothing rule save()
    // already follows for a value that will not parse or an id that belongs
    // elsewhere, and the staged chips stay exactly as they were dragged.
    ConfirmDialog {
        id: artworkDialog
        objectName: "artworkDialog"
        property var proceed
        title: "Change this track's artwork?"
        body: "“" + editVM.primaryAlbumName + "” is now this track's primary "
              + "album, so its artwork will be replaced with that album's "
              + "cover — in the library and in the audio file itself."
        confirmText: "Save"
        cancelText: "Cancel"
        takesKeys: true
        onConfirmed: proceed()
    }
    RouteScope {
        id: content
        DockShell {
            id: shell
            anchors.fill: parent
            focus: true
            commands: content
            playerHeight: player.height
        }
        anchors.fill: parent
        anchors.leftMargin: nav.displayedWidth
        workspace: mainWindow.workspace
        onUnsavedAsked: (question, windowId) => {
            unsavedDialog.question = question
            mainWindow.bring(unsavedDialog, windowId).open()
            shell.bringForward(windowId)
        }
        onArtworkAsked: (action, windowId) => {
            artworkDialog.proceed = action
            mainWindow.bring(artworkDialog, windowId).open()
            shell.bringForward(windowId)
        }
        onBackupRequested: thenUpdate => mainWindow.openBackup(thenUpdate)
        onNavigationFailed: message => mainWindow.bring(navigationToast).show(message, true)
        onNoted: message => mainWindow.bring(navigationToast).show(message, false)
        onFindRequested: {
            shell.bringForward("main")
            tools.focusSearch()
        }
    }

    Binding {
        target: LiveResize
        property: "active"
        value: nav.moving || shell.moving
    }

    CarriedTracks { }

    // ---------------------------------------------------------------- player

    footer: PlayerBar {
        id: player
        onArtworkClicked: mainWindow.go(0)
        onBackingToggled: playerVM.toggleBackingTrack()
        onBackingGenerateRequested:
            content.generateBackingFor([playerVM.current_track_id])
    }

    // ------------------------------------------------------------- shortcuts

    Shortcut {
        sequence: "Ctrl+B"
        onActivated: nav.toggle()
    }
    WindowKeys { shell: mainWindow.workspace }

    // -------------------------------------------------------- blocked download

    // A download can be refused before anything starts — nothing enabled can
    // fetch the row, the plugin that can is waiting on its terms, or a program
    // it needs is missing — and the backend says which. The answer is nearly
    // always in Settings → Plugins, so the dialog offers to go there. It lives
    // here rather than in a view because both the browser and the import list
    // can raise it, and because a toast is the wrong shape for something with
    // an action attached.
    ConfirmDialog {
        id: downloadBlocked
        objectName: "downloadBlockedDialog"
        title: "This can't be downloaded yet"
        body: ""
        confirmText: "Open plugins"
        cancelText: "Close"
        onConfirmed: content.fromWindow(shell.front, () => content.openSettings("Plugins"))

        function openWith(reason) {
            body = String(reason || "")
                   || "No enabled plugin can fetch this. Install or turn one on in "
                      + "Settings → Plugins."
            open()
        }
    }

    Connections {
        target: sourceVM
        function onDownload_blocked(uid, reason) { mainWindow.bring(downloadBlocked).openWith(reason) }
    }

    Connections {
        target: importVM
        function onDownload_blocked(uid, reason) { mainWindow.bring(downloadBlocked).openWith(reason) }
    }

    // ---------------------------------------------------------------- plugins

    // A plugin's terms, wherever turning it on was asked from. The backend
    // hands over the text it will record agreement to, and only Agree answers.
    ConsentDialog {
        id: consentDialog
        objectName: "consentDialog"
        onAgreed: function (pluginId) { pluginsVM.acceptConsent(pluginId) }
    }

    Connections {
        target: pluginsVM
        function onConsent_required(pluginId, name, text) {
            mainWindow.bring(consentDialog).openFor(pluginId, name, text)
        }
        // As closing the window: with unsaved edits it asks first.
        function onRestart_wanted() {
            mainWindow.restarting = true
            mainWindow.close()
        }
        function onPlugin_crashed(name, reason, startsAgain) {
            pluginNotice.title = name + " stopped"
            pluginNotice.body = String(reason || "") + "\n\n" + (startsAgain
                ? "It will be started again the next time it is needed. If it keeps "
                  + "stopping, it can be turned off in Settings → Plugins."
                : "It stays off until Kroma starts again. It can be turned off for good "
                  + "in Settings → Plugins.")
            mainWindow.bring(pluginNotice).open()
        }
    }

    ConfirmDialog {
        id: pluginNotice
        confirmText: "Open plugins"
        cancelText: "Close"
        onConfirmed: content.fromWindow(shell.front, () => content.openSettings("Plugins"))
    }

    // At every launch until it is decided, because until then the plugins are missing.
    ConfirmDialog {
        id: leftOutNotice
        objectName: "pluginsLeftOutNotice"
        title: "Some plugins were left out"
        body: "Kroma did not finish starting last time, and one of these may be why: "
              + pluginsVM.heldBack.join(", ") + ".\n\nTrying them again restarts Kroma. You can also "
              + "decide later, in Settings → Plugins."
        confirmText: "Try again"
        otherText: "Turn off"
        cancelText: "Not now"
        onConfirmed: pluginsVM.restart()
        onOther: pluginsVM.turnOffHeldBack()
    }

    Timer {
        interval: 1500
        // Not bound, or every change to a plugin would ask again.
        Component.onCompleted: if (pluginsVM.heldBack.length > 0) start()
        onTriggered: mainWindow.bring(leftOutNotice).open()
    }

    // Once, for a library from before plugins: it holds ids that nothing
    // enabled understands, which reads as features having vanished. Nothing
    // has — the ids are all still there — and this says so, and where to go.
    ConfirmDialog {
        id: upgradeNotice
        objectName: "pluginUpgradeNotice"
        title: pluginsVM.notice
        body: pluginsVM.noticeDetail
        confirmText: "Open plugins"
        cancelText: "Not now"
        onConfirmed: {
            pluginsVM.dismissNotice()
            content.fromWindow(shell.front, () => content.openSettings("Plugins"))
        }
        onClosed: if (pluginsVM.notice !== "")
                      pluginsVM.dismissNotice()
    }

    Timer {
        interval: 1500
        running: pluginsVM.notice !== ""
        repeat: false
        onTriggered: mainWindow.bring(upgradeNotice).open()
    }

    // ------------------------------------------------------------- an update

    // Whether the backup dialog was opened on the way to an update, so closing
    // it should bring the update back. Cleared when the backup dialog closes.
    property bool updateAfterBackup: false

    // One shared dialog keeps Settings and update prompts in their own context.
    function openBackup(thenUpdate) {
        updateAfterBackup = !!thenUpdate
        bring(backupDialog).openDialog()
    }

    BackupDialog {
        id: backupDialog
        objectName: "backupDialog"
        onNotify: function (message, isError) { mainWindow.bring(backupToast).show(message, isError) }
        onClosed: {
            if (!mainWindow.updateAfterBackup)
                return
            mainWindow.updateAfterBackup = false
            if (updatesVM.updateAvailable)
                mainWindow.bring(updateDialog).openDialog()
        }
    }

    Toast { id: backupToast }

    // Told once, with the whole decision in one card: what the release is, the
    // advice to back up first, and a button that downloads, installs and
    // restarts. A toast is the wrong shape for something the user is meant to
    // act on, and Settings → System is a page nobody opens to find out their
    // build is old — though it offers the same button for anyone who does.
    UpdateDialog {
        id: updateDialog
        onBackupRequested: mainWindow.openBackup(true)
    }

    Connections {
        target: updatesVM
        function onUpdate_available(version) { mainWindow.bring(updateDialog).openDialog() }
    }

    // An update the previous launch handed to the installer did not take. Said
    // once the window has settled, like the plugin notice above, rather than
    // left for the user to find in Settings.
    Timer {
        interval: 1500
        running: updatesVM.lastUpdateFailed
        repeat: false
        onTriggered: mainWindow.bring(updateDialog).openDialog()
    }

    // Not in Component.onCompleted: the backend decides whether this runs at
    // all — the preference, and a 24 h gate that keeps a shared-IP office
    // inside GitHub's anonymous rate limit — but *when* is the interface's to
    // choose, and it must not be while the window is still drawing its first
    // frame. Four seconds is well past that and long before anyone has read
    // anything.
    Timer {
        interval: 4000
        running: true
        repeat: false
        onTriggered: updatesVM.checkOnStartup()
    }

    // ------------------------------------------------------------------ session

    Component.onCompleted: {
        shell.initialize(settingsVM, mainWindow, nav, resetLayout)
        content.focus = true
        if (settingsVM.sessionValue("window.maximized", false))
            showMaximized()
    }

    // Where the window was, not how the user likes it — so `setSessionValue`,
    // into session.json. Keys are scoped to `gui.nocturne`, so they never
    // collide with the ones kroma writes under the same names.
    property bool quitApproved: false
    // Whether Kroma starts again once this window has closed.
    property bool restarting: false
    ConfirmDialog {
        id: quitGuard
        objectName: "quitGuard"
        property bool restarts: false
        title: "Discard unsaved edits and quit?"
        body: "You have unsaved changes in an editor."
        confirmText: "Discard and quit"
        danger: true
        onConfirmed: {
            mainWindow.quitApproved = true
            mainWindow.restarting = restarts
            mainWindow.close()
        }
    }
    onClosing: function (close) {
        content.routes.editing.commit()
        if (content.dirty && !quitApproved) {
            close.accepted = false
            // To be forgotten if the answer is no.
            quitGuard.restarts = restarting
            restarting = false
            quitGuard.open()
            return
        }
        shell.shutdown()
        var maximized = visibility === Window.Maximized
        settingsVM.setSessionValue("window.maximized", maximized)
        if (!maximized) {
            settingsVM.setSessionValue("window.width", Math.round(width))
            settingsVM.setSessionValue("window.height", Math.round(height))
        }
        settingsVM.sync()
        if (restarting)
            pluginsVM.restartNow()
    }
}
