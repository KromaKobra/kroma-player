import QtQuick
import QtQuick.Controls
import QtQuick.Window
import Nocturne
import App
import "components/artwork"
import "components/controls"
import "components/dialogs"
import "components/playback"
import "components/shell"

// Nocturne — the official interface for Kroma Player.
//
// Layout: a frameless window with its own title bar, a navigation rail down the
// left, a workspace in the middle, and the transport pinned to the bottom.
// The playing track’s blurred artwork fills the background.
Window {
    id: mainWindow

    // Frameless so the title bar can be part of the design. TitleBar and
    // ResizeGrips restore dragging and resizing.
    flags: Qt.Window | Qt.FramelessWindowHint

    width: settingsVM.sessionValue("window.width", 1280)
    height: settingsVM.sessionValue("window.height", 780)
    // Quilt is the default. Keep the deprecated row for recovery.
    property bool quiltWindows: Qt.application.arguments.includes("--quilt-windows")
    property bool quiltShell: !Qt.application.arguments.includes("--fixed-shell")
    // Added panels can ask for more than the screen has. They are squeezed
    // then, which beats a window whose far side cannot be reached.
    minimumWidth: Math.max(940, Math.min(Screen.width, shell.item ? shell.item.minimumRowWidth : 0))
    minimumHeight: Math.max(600, Math.min(Screen.height, titleBar.height + player.height
                           + (shell.item ? shell.item.minimumHeight : 0)))
    visible: true
    color: Theme.bg
    title: "Kroma Player"

    Binding {
        target: typeof artworkPaletteVM !== "undefined" ? artworkPaletteVM : null
        property: "coverHash"
        value: Appearance.followArtwork ? playerVM.current_track_cover_hash : ""
    }

    Binding {
        target: Appearance
        property: "artworkPalette"
        value: typeof artworkPaletteVM !== "undefined" ? artworkPaletteVM.palette : ({})
    }

    // ------------------------------------------------------------------ state

    readonly property var workspace: quiltShell && shell.status === Loader.Ready ? shell.item : null
    // The default workspace shares its navigation width with the recovery shell.
    function railState() {
        return { rail: settingsVM.sessionValue("window.sidebarWidth", 240),
                 collapsed: settingsVM.sessionValue("window.sidebarCollapsed", false) }
    }
    function saveRail() {
        settingsVM.setSessionValue("window.sidebarWidth", Math.round(nav.expandedWidth))
        settingsVM.setSessionValue("window.sidebarCollapsed", nav.collapsed)
    }

    // Window entry points shared by chrome and automation. The panel owns
    // each route and keeps editor state across all navigation paths.
    property alias viewIndex: content.viewIndex
    function go(index) { content.go(index) }
    function goLibrary(mode) { content.goLibrary(mode) }
    function visitHistory(index) { content.visitHistory(index) }
    function editTrack(id) { content.editTrack(id) }
    function openArtist(id) { content.openArtist(id) }
    function editArtist(id) { content.editArtist(id) }
    function openAlbum(id) { content.openAlbum(id) }
    function editAlbum(id) { content.editAlbum(id) }
    function openPlaylist(id) { content.openPlaylist(id) }

    ConfirmDialog {
        id: replaceEditor
        objectName: "replaceEditorDialog"
        property var proceed
        title: "Discard unsaved edits?"
        body: "Opening another item replaces the edits staged for the current item."
        confirmText: "Discard edits"
        danger: true
        onConfirmed: proceed()
    }
    ConfirmDialog {
        id: discardEdits
        objectName: "discardEditsDialog"
        property var proceed
        title: "Discard unsaved edits?"
        body: "Your changes haven't been saved. Going back throws them away."
        confirmText: "Discard"
        cancelText: "Keep editing"
        danger: true
        onConfirmed: proceed()
    }
    Toast { id: navigationToast }
    Connections {
        target: pinsVM
        function onError(message) { navigationToast.show(message, true) }
    }

    // -------------------------------------------------------------- backdrop

    Binding {
        target: Appearance
        property: "artwork"
        readonly property string hash: playerVM.current_track_cover_hash
        value: hash ? "image://cover/" + hash : ""
    }

    AmbientBackdrop {
        anchors.fill: parent
        hash: playerVM.current_track_cover_hash
        intensity: Appearance.ambient ? 1.0 : 0.0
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

    // One material per sidebar, reaching the top of the window. The controls
    // below start below the toolbar; the toolbar's drag region remains above.
    SidebarSurface {
        objectName: "navigationSurface"
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: player.top
        width: nav.width
        Rectangle {
            anchors.right: parent.right
            width: 1; height: parent.height
            color: Theme.panelLine
        }
    }
    // ------------------------------------------------------------------ chrome

    TitleBar {
        id: titleBar
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        objectName: "titleBar"
        z: 10
        targetWindow: mainWindow
        workspace: mainWindow.workspace
        sidebarWidth: nav.width
        sidebarToggleControl: nav.headerToggle
        historyOf: workspace?.panel(workspace.mainViewId)?.title ?? ""
        canGoBack: content.history.canGoBack
        canGoForward: content.history.canGoForward
        historyEntries: content.history.entries
        historyCursor: content.history.cursor
        searchPlaceholder: content.search.searchPlaceholder
        onBackRequested: content.step(-1)
        onForwardRequested: content.step(1)
        onHistoryRequested: function (index) { mainWindow.visitHistory(index) }
        onHistoryOpened: content.routes.remember()
        onSearchEdited: function (text) { content.typeSearch(text) }
        onSearchAccepted: function (text) { content.submitSearch(text) }
        onSearchDismissed: {
            if (workspace) workspace.takeKeys()
            else content.forceActiveFocus()
        }
    }

    Binding {
        target: titleBar
        property: "searchText"
        value: content.search.query
    }

    Item {
        id: canvas
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: titleBar.bottom
        anchors.bottom: player.top
    }
    Loader {
        id: shell
        parent: mainWindow.quiltShell ? content : canvas
        anchors.fill: parent
        focus: true
        source: mainWindow.quiltShell ? "components/docking/DockShell.qml" : "components/shell/FixedShell.qml"
        onLoaded: {
            if (mainWindow.quiltShell) return
            item.railWidth = Qt.binding(() => nav.displayedWidth)
        }
        onStatusChanged: {
            if (status === Loader.Error && mainWindow.quiltShell) {
                console.warn("Cannot load the Quilt shell. Run scripts/build-quilt. Using the fixed shell.")
                mainWindow.quiltShell = false
            }
        }
    }

    NavRail {
        id: nav
        objectName: "navRail"
        parent: mainWindow.quiltShell ? canvas : shell.item?.navHost || null
        height: canvas.height
        workspace: mainWindow.workspace
        resizeHost: canvas
        onExpandedWidthChanged: if (mainWindow.workspace) mainWindow.workspace.changed()
        onCollapsedChanged: if (mainWindow.workspace) mainWindow.workspace.changed()
        // The tab, not the page: an artist lights Artists, an editor its tab.
        currentIndex: content.routes.tab
        libraryMode: Session.libraryMode
        reducedMotion: Appearance.reducedMotion
        expandedWidth: settingsVM.sessionValue("window.sidebarWidth", 240)
        collapsed: settingsVM.sessionValue("window.sidebarCollapsed", false)
        maximumWidth: Math.min(360, mainWindow.width - (mainWindow.workspace
            ? mainWindow.workspace.leastWidth : 380))
        onNavigated: function (index) { content.selectTab(index) }
        onLibraryNavigated: function (mode) { content.selectTab(4, mode) }
        pinModel: pinsVM
        activePinType: mainWindow.viewIndex === 9 || mainWindow.viewIndex === 10 ? "artist"
            : mainWindow.viewIndex === 11 || mainWindow.viewIndex === 12 ? "album"
            : mainWindow.viewIndex === 3 ? "playlist" : ""
        activePinId: activePinType === "artist" ? artistVM.artistId
            : activePinType === "album" ? albumVM.albumId
            : activePinType === "playlist" ? content.playlistId : -1
        onPinActivated: function(kind, id) {
            if (kind === "track") playerVM.playEntries([{id: id}])
            else if (kind === "artist") mainWindow.openArtist(id)
            else if (kind === "album") mainWindow.openAlbum(id)
            else if (kind === "playlist") mainWindow.openPlaylist(id)
        }
        drawSurface: false
        headerHost: titleBar
        headerHovered: titleBar.sidebarHovered
    }

    // ------------------------------------------------------------------ views

    ConfirmDialog {
        id: closeGuard
        property var proceed
        title: "Discard unsaved edits?"
        body: "Closing this view will discard your changes."
        confirmText: "Discard"
        danger: true
        onConfirmed: proceed()
    }
    RouteScope {
        id: content
        parent: mainWindow.quiltShell ? canvas : shell.item?.mainHost || null
        anchors.fill: parent
        anchors.leftMargin: mainWindow.quiltShell ? nav.displayedWidth : 0
        workspace: mainWindow.workspace
        onConfirmDiscard: action => { closeGuard.proceed = action; closeGuard.open() }
        onBackupRequested: thenUpdate => mainWindow.openBackup(thenUpdate)
        onNavigationFailed: message => navigationToast.show(message, true)
        onDiscardRequested: action => { discardEdits.proceed = action; discardEdits.open() }
        onReplaceRequested: action => { replaceEditor.proceed = action; replaceEditor.open() }
    }

    Binding {
        target: LiveResize
        property: "active"
        value: nav.moving || (shell.item && shell.item.resizing)
    }

    // ---------------------------------------------------------------- player

    PlayerBar {
        id: player
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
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
    Shortcut {
        sequence: "Escape"
        enabled: !!mainWindow.workspace?.pending || !!mainWindow.workspace?.carried
        onActivated: {
            if (mainWindow.workspace) mainWindow.workspace.cancelPlacement()
        }
    }
    Shortcut {
        sequence: "Ctrl+F"
        onActivated: titleBar.focusSearch()
    }
    TapHandler {
        acceptedButtons: Qt.BackButton | Qt.ForwardButton
        onTapped: (point, button) => content.step(button === Qt.BackButton ? -1 : 1)
    }
    Shortcut { sequence: "Alt+Left"; onActivated: content.step(-1) }
    Shortcut { sequence: "Alt+Right"; onActivated: content.step(1) }
    Shortcut { sequence: "Ctrl+1"; onActivated: content.selectTab(0) }
    Shortcut { sequence: "Ctrl+2"; onActivated: content.selectTab(1) }
    Shortcut { sequence: "Ctrl+3"; onActivated: content.selectTab(2) }
    Shortcut { sequence: "Ctrl+4"; onActivated: content.selectTab(3) }
    Shortcut { sequence: "Ctrl+5"; onActivated: content.selectTab(4) }
    Shortcut { sequence: "Ctrl+6"; onActivated: content.selectTab(5) }
    Shortcut { sequence: "Ctrl+I"; onActivated: content.openDetails() }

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
        title: "This can't be downloaded yet"
        body: ""
        confirmText: "Open plugins"
        cancelText: "Close"
        onConfirmed: content.openSettings("Plugins")

        function openWith(reason) {
            body = String(reason || "")
                   || "No enabled plugin can fetch this. Install or turn one on in "
                      + "Settings → Plugins."
            open()
        }
    }

    Connections {
        target: typeof sourceVM !== "undefined" ? sourceVM : null
        function onDownload_blocked(uid, reason) { downloadBlocked.openWith(reason) }
    }

    Connections {
        target: typeof importVM !== "undefined" ? importVM : null
        function onDownload_blocked(uid, reason) { downloadBlocked.openWith(reason) }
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
        target: typeof pluginsVM !== "undefined" ? pluginsVM : null
        function onConsent_required(pluginId, name, text) {
            consentDialog.openFor(pluginId, name, text)
        }
        function onPlugin_crashed(name, reason) {
            pluginNotice.title = name + " stopped"
            pluginNotice.body = String(reason || "") + "\n\nIt will be started again "
                + "the next time it is needed. If it keeps stopping, it can be "
                + "turned off in Settings → Plugins."
            pluginNotice.open()
        }
    }

    ConfirmDialog {
        id: pluginNotice
        confirmText: "Open plugins"
        cancelText: "Close"
        onConfirmed: content.openSettings("Plugins")
    }

    // Once, for a library from before plugins: it holds ids that nothing
    // enabled understands, which reads as features having vanished. Nothing
    // has — the ids are all still there — and this says so, and where to go.
    ConfirmDialog {
        id: upgradeNotice
        objectName: "pluginUpgradeNotice"
        title: typeof pluginsVM !== "undefined" ? pluginsVM.notice : ""
        body: typeof pluginsVM !== "undefined" ? pluginsVM.noticeDetail : ""
        confirmText: "Open plugins"
        cancelText: "Not now"
        onConfirmed: {
            pluginsVM.dismissNotice()
            content.openSettings("Plugins")
        }
        onClosed: if (typeof pluginsVM !== "undefined" && pluginsVM.notice !== "")
                      pluginsVM.dismissNotice()
    }

    Timer {
        interval: 1500
        running: typeof pluginsVM !== "undefined" && pluginsVM.notice !== ""
        repeat: false
        onTriggered: upgradeNotice.open()
    }

    // ------------------------------------------------------------- an update

    // Whether the backup dialog was opened on the way to an update, so closing
    // it should bring the update back. Cleared when the backup dialog closes.
    property bool updateAfterBackup: false

    // One shared dialog keeps Settings and update prompts in their own context.
    function openBackup(thenUpdate) {
        updateAfterBackup = !!thenUpdate
        backupDialog.openDialog()
    }

    BackupDialog {
        id: backupDialog
        objectName: "backupDialog"
        onNotify: function (message, isError) { backupToast.show(message, isError) }
        onClosed: {
            if (!mainWindow.updateAfterBackup)
                return
            mainWindow.updateAfterBackup = false
            if (typeof updatesVM !== "undefined" && updatesVM.updateAvailable)
                updateDialog.openDialog()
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
        target: typeof updatesVM !== "undefined" ? updatesVM : null
        function onUpdate_available(version) { updateDialog.openDialog() }
    }

    // An update the previous launch handed to the installer did not take. Said
    // once the window has settled, like the plugin notice above, rather than
    // left for the user to find in Settings.
    Timer {
        interval: 1500
        running: typeof updatesVM !== "undefined" && updatesVM.lastUpdateFailed
        repeat: false
        onTriggered: updateDialog.openDialog()
    }

    // Not in Component.onCompleted: the backend decides whether this runs at
    // all — the preference, and a 24 h gate that keeps a shared-IP office
    // inside GitHub's anonymous rate limit — but *when* is the interface's to
    // choose, and it must not be while the window is still drawing its first
    // frame. Four seconds is well past that and long before anyone has read
    // anything.
    Timer {
        interval: 4000
        running: typeof updatesVM !== "undefined"
        repeat: false
        onTriggered: updatesVM.checkOnStartup()
    }

    // ------------------------------------------------------------ window edges

    ResizeGrips {
        targetWindow: mainWindow
    }

    // ------------------------------------------------------------------ session

    Component.onCompleted: {
        // `ToolTip.text` on a control shows one stock tooltip that the whole
        // engine shares. It does not inherit the control's font, so it gets
        // Nocturne's here, once, for every control that uses it.
        ToolTip.toolTip.font.family = Theme.fontFamily
        // Loader establishes its own focus scope while it creates the row.
        // Select the page scope once both the hosts and their children exist.
        if (workspace) {
            workspace.commands = content
            workspace.initialize(settingsVM, mainWindow, nav)
        }
        content.focus = true
        if (settingsVM.sessionValue("window.maximized", false))
            showMaximized()
    }

    // Where the window was, not how the user likes it — so `setSessionValue`,
    // into session.json. Keys are scoped to this GUI package, so they never
    // collide with the ones kroma writes under the same names.
    property bool quitApproved: false
    ConfirmDialog {
        id: quitGuard
        objectName: "quitGuard"
        title: "Discard unsaved edits and quit?"
        body: "You have unsaved changes in an editor."
        confirmText: "Discard and quit"
        danger: true
        onConfirmed: {
            mainWindow.quitApproved = true
            mainWindow.close()
        }
    }
    onClosing: function (close) {
        if (workspace && content.dirty && !quitApproved) {
            close.accepted = false
            quitGuard.open()
            return
        }
        if (workspace) workspace.shutdown()
        else saveRail()
        var maximized = visibility === Window.Maximized
        settingsVM.setSessionValue("window.maximized", maximized)
        if (!maximized) {
            settingsVM.setSessionValue("window.width", Math.round(width))
            settingsVM.setSessionValue("window.height", Math.round(height))
        }
        settingsVM.sync()
    }
}
