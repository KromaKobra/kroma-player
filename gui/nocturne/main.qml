import QtQuick
import QtQuick.Controls
import QtQuick.Window
import Nocturne
import "components/artwork"
import "components/controls"
import "components/dialogs"
import "components/playback"
import "components/shell"

// Nocturne — the official interface for Kroma Player.
//
// Layout: a frameless window with its own title bar, a navigation rail down the
// left, the active view in the middle, an optional details panel on the right,
// and the transport pinned to the bottom. Behind all of it sits the playing
// track's artwork, blurred.
Window {
    id: mainWindow

    // Frameless so the title bar can be part of the design. TitleBar and
    // ResizeGrips restore dragging and resizing.
    flags: Qt.Window | Qt.FramelessWindowHint

    width: settingsVM.sessionValue("window.width", 1280)
    height: settingsVM.sessionValue("window.height", 780)
    // Temporary launch switch. A normal launch needs no native Quilt modules.
    property bool quiltWindows: Qt.application.arguments.includes("--quilt-windows")
    property bool quiltShell: Qt.application.arguments.includes("--quilt-shell")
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
        value: Theme.prefs.followArtwork ? playerVM.current_track_cover_hash : ""
    }

    Binding {
        target: Theme
        property: "artworkPalette"
        value: typeof artworkPaletteVM !== "undefined" ? artworkPaletteVM.palette : ({})
    }

    // ------------------------------------------------------------------ state

    // Restored from session.json alongside the geometry it belongs with. It
    // used to be stored twice — here and as a Theme pref — and only the Theme
    // copy was ever read back, so the two could disagree without anything
    // noticing.
    property bool infoOpen: settingsVM.sessionValue("window.infoOpen", false)
    property real infoWidth: settingsVM.sessionValue("window.infoWidth", 320)

    readonly property real infoEffectiveWidth:
        infoResize.targetWidth

    readonly property var workspace: quiltShell && shell.status === Loader.Ready ? shell.item : null
    readonly property bool freeLayout: !!workspace && workspace.freeLayout

    // Open is not the same as on screen once the details can share a tab group.
    readonly property bool detailsShown: infoOpen
        && (!freeLayout || workspace.detailsHost.visible)

    function showDetails(show) {
        if (freeLayout) {
            if (show) workspace.openPanel("details")
            else workspace.closePanel("details")
        } else infoOpen = show
    }

    onInfoWidthChanged: if (workspace) workspace.schedule()

    // The familiar row's sidebars, as either shell last left them. Another
    // workspace has sizes of its own and leaves these alone.
    function sidebars() {
        return { rail: settingsVM.sessionValue("window.sidebarWidth", 240),
                 collapsed: settingsVM.sessionValue("window.sidebarCollapsed", false),
                 details: settingsVM.sessionValue("window.infoWidth", 320),
                 open: settingsVM.sessionValue("window.infoOpen", false) }
    }
    function saveSidebars() {
        settingsVM.setSessionValue("window.infoOpen", infoOpen)
        settingsVM.setSessionValue("window.infoWidth", Math.round(infoWidth))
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
        property var pendingRoute: null
        property int pendingIndex: -1
        title: "Discard unsaved edits?"
        body: "Opening another item replaces the edits staged for the current item."
        confirmText: "Discard edits"
        danger: true
        onConfirmed: content.navigate(pendingRoute, pendingIndex, true)
    }
    ConfirmDialog {
        id: discardEdits
        objectName: "discardEditsDialog"
        property int pendingView: -1
        title: "Discard unsaved edits?"
        body: "Your changes haven't been saved. Going back throws them away."
        confirmText: "Discard"
        cancelText: "Keep editing"
        danger: true
        onConfirmed: {
            if (pendingView === 7) editVM.revert()
            else if (pendingView === 10) artistVM.revert()
            else if (pendingView === 12) albumVM.revert()
            content.goUp(pendingView)
        }
    }
    Toast { id: navigationToast }
    Connections {
        target: pinsVM
        function onError(message) { navigationToast.show(message, true) }
    }

    // -------------------------------------------------------------- backdrop

    AmbientBackdrop {
        anchors.fill: parent
        hash: playerVM.current_track_cover_hash
        intensity: Theme.prefs.ambient ? 1.0 : 0.0
    }

    // Pressing the background deselects. Everything the backdrop shows through
    // reads as background, so rather than enumerate those places this sits
    // behind the entire window and picks up whatever nothing in front of it
    // claimed — buttons, scroll bars and track rows all take their own clicks
    // and never reach here.
    //
    // The three regions that are chrome rather than background — the title bar,
    // the transport and the details panel — consume background presses and
    // swallow their own strays, each with a sink of its own at the bottom of
    // its stack. The navigation rail deliberately has none: it is background
    // like the rest.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onClicked: TrackSelection.clear()
    }

    // One material per sidebar, reaching the top of the window. The controls
    // below start below the toolbar; the toolbar's drag region remains above.
    SidebarSurface {
        objectName: "navigationSurface"
        visible: !mainWindow.freeLayout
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
    SidebarSurface {
        objectName: "detailsSurface"
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: player.top
        width: infoPanel.width
        visible: !mainWindow.freeLayout && width > 0
        Rectangle {
            anchors.left: parent.left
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
        sidebarWidth: mainWindow.freeLayout ? 160 : nav.width
        sidebarToggleControl: mainWindow.freeLayout ? null : nav.headerToggle
        canGoBack: content.history.canGoBack
        canGoForward: content.history.canGoForward
        historyEntries: content.history.entries
        historyCursor: content.history.cursor
        searchPlaceholder: content.search.searchPlaceholder
        onBackRequested: mainWindow.visitHistory(content.history.cursor - 1)
        onForwardRequested: mainWindow.visitHistory(content.history.cursor + 1)
        onHistoryRequested: function (index) { mainWindow.visitHistory(index) }
        onHistoryOpened: content.history.update(content.currentRoute())
        onSearchEdited: function (text) { content.typeSearch(text) }
        onSearchAccepted: function (text) {
            // Enter on a source's page, with the text it already answers:
            // nothing was asked, so nothing moves. Only typing leaves it.
            if (mainWindow.viewIndex === 14 && text.trim() === sourceVM.query.trim())
                return
            content.typeSearch(text)
            content.search.submitQuery(text)
        }
        onSearchDismissed: content.forceActiveFocus()
    }

    Binding {
        target: titleBar
        property: "searchText"
        value: content.search.query
    }

    // The loader owns geometry only. Pages, editors and session state have
    // the same lifetime in either shell. Load exactly one set of hosts.
    Loader {
        id: shell
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: titleBar.bottom
        anchors.bottom: player.top
        focus: true
        source: mainWindow.quiltShell ? "components/docking/DockShell.qml" : "components/shell/FixedShell.qml"
        onLoaded: {
            item.railWidth = Qt.binding(() => nav.displayedWidth)
            item.detailsWidth = Qt.binding(() => infoResize.displayedWidth)
            item.detailsNeeded = Qt.binding(() => mainWindow.infoOpen
                || infoResize.displayedWidth > 0 || infoResize.dragging)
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
        parent: shell.item ? shell.item.navHost : null
        anchors.fill: parent
        resizeHost: shell
        fixedSidebar: !mainWindow.freeLayout
        onExpandedWidthChanged: if (mainWindow.workspace) mainWindow.workspace.schedule()
        onCollapsedChanged: if (mainWindow.workspace) mainWindow.workspace.schedule()
        // The tab, not the page: an artist lights Artists, an editor its tab.
        currentIndex: content.tabRootOf(mainWindow.viewIndex)
        queueDocked: content.queueHost !== null
        libraryMode: Theme.prefs.libraryMode
        reducedMotion: Theme.prefs.reducedMotion
        expandedWidth: settingsVM.sessionValue("window.sidebarWidth", 240)
        collapsed: settingsVM.sessionValue("window.sidebarCollapsed", false)
        maximumWidth: Math.min(360, mainWindow.width - 380
            - (mainWindow.infoOpen ? 240 : 0))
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

    MainPanel {
        id: content
        parent: shell.item ? shell.item.mainHost : null
        anchors.fill: parent
        queueHost: mainWindow.workspace && mainWindow.workspace.queueHost.isOpen
            ? mainWindow.workspace.queueHost : null
        lyricsHost: mainWindow.workspace && mainWindow.workspace.lyricsHost.isOpen
            ? mainWindow.workspace.lyricsHost : null
        onPanelRequested: panelId => mainWindow.workspace.openPanel(panelId)
        onPageRequested: {
            if (mainWindow.freeLayout && !visible) mainWindow.workspace.openPanel("main")
        }
        onDetailsRequested: mainWindow.showDetails(true)
        onBackupRequested: thenUpdate => mainWindow.openBackup(thenUpdate)
        onNavigationFailed: message => navigationToast.show(message, true)
        onDiscardRequested: view => {
            discardEdits.pendingView = view
            discardEdits.open()
        }
        onReplaceRequested: (route, historyIndex) => {
            replaceEditor.pendingRoute = route
            replaceEditor.pendingIndex = historyIndex
            replaceEditor.open()
        }
    }

    // ------------------------------------------------------------ info panel

    InfoPanel {
        id: infoPanel
        objectName: "infoPanel"
        parent: shell.item ? shell.item.detailsHost : null
        anchors.fill: parent
        open: mainWindow.detailsShown
        drawSurface: false
        clip: true
        visible: width > 0
        onEditRequested: function (id) { mainWindow.editTrack(id) }
    }

    // Same direct manipulation and spring as the left sidebar, mirrored.
    SidebarResizeHandle {
        id: infoResize
        objectName: "infoResizeHandle"
        visible: !mainWindow.freeLayout
        x: Math.min(mainWindow.width - infoPanel.width - width / 2, mainWindow.width - width)
        anchors.top: shell.top
        anchors.bottom: shell.bottom
        expandedWidth: mainWindow.infoWidth
        collapsed: !mainWindow.infoOpen
        collapsedWidth: 0
        minimumExpandedWidth: 240
        // Use the requested rail extent. Reading Quilt's output width here
        // would feed the result of a layout back into its own constraints.
        maximumWidth: Math.min(520, mainWindow.width - nav.displayedWidth - 380)
        collapseThreshold: 156
        rightSidebar: true
        reducedMotion: Theme.prefs.reducedMotion
        onResizeCommitted: function (preferredWidth, collapse) {
            mainWindow.infoWidth = preferredWidth
            mainWindow.infoOpen = !collapse
        }
    }

    // Either edge moving, for anything that should hold its size until it
    // stops rather than rebuild on every frame of the drag.
    Binding {
        target: LiveResize
        property: "active"
        value: nav.moving || infoResize.dragging || infoResize.animating
               || (shell.item && shell.item.resizing)
    }

    // ---------------------------------------------------------------- player

    PlayerBar {
        id: player
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        infoOpen: mainWindow.detailsShown
        onInfoToggled: mainWindow.showDetails(!mainWindow.detailsShown)
        onArtworkClicked: mainWindow.go(0)
        onBackingToggled: playerVM.toggleBackingTrack()
        onBackingGenerateRequested:
            content.generateBackingFor([playerVM.current_track_id])
    }

    // ------------------------------------------------------------- shortcuts

    Shortcut {
        sequence: "Ctrl+B"
        onActivated: {
            if (!mainWindow.freeLayout) nav.toggle()
            else if (nav.visible) mainWindow.workspace.closePanel("nav")
            else mainWindow.workspace.openPanel("nav")
        }
    }

    Shortcut {
        sequence: "Ctrl+F"
        onActivated: titleBar.focusSearch()
    }
    // A browse panel with the keyboard has been somewhere of its own. The title
    // bar's arrows are always Main's.
    function stepHistory(by) {
        const browser = workspace ? workspace.focusedBrowser : null
        if (browser) browser.step(by)
        else visitHistory(content.history.cursor + by)
    }
    Shortcut { sequence: "Alt+Left"; onActivated: mainWindow.stepHistory(-1) }
    Shortcut { sequence: "Alt+Right"; onActivated: mainWindow.stepHistory(1) }
    Shortcut { sequence: "Ctrl+1"; onActivated: content.selectTab(0) }
    Shortcut { sequence: "Ctrl+2"; onActivated: content.selectTab(1) }
    Shortcut { sequence: "Ctrl+3"; onActivated: content.selectTab(2) }
    Shortcut { sequence: "Ctrl+4"; onActivated: content.selectTab(3) }
    Shortcut { sequence: "Ctrl+5"; onActivated: content.selectTab(4) }
    Shortcut { sequence: "Ctrl+6"; onActivated: content.selectTab(5) }
    Shortcut { sequence: "Ctrl+I"; onActivated: mainWindow.showDetails(!mainWindow.detailsShown) }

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
        // Loader establishes its own focus scope while it creates the row.
        // Select the page scope once both the hosts and their children exist.
        if (workspace) {
            workspace.keyTarget = content
            workspace.initialize(settingsVM, mainWindow, nav)
        }
        content.focus = true
        if (settingsVM.sessionValue("window.maximized", false))
            showMaximized()
    }

    // Where the window was, not how the user likes it — so `setSessionValue`,
    // into session.json. Keys are scoped to this GUI package, so they never
    // collide with the ones kroma writes under the same names.
    onClosing: function (close) {
        if (workspace) workspace.shutdown()
        else saveSidebars()
        var maximized = visibility === Window.Maximized
        settingsVM.setSessionValue("window.maximized", maximized)
        if (!maximized) {
            settingsVM.setSessionValue("window.width", Math.round(width))
            settingsVM.setSessionValue("window.height", Math.round(height))
        }
        settingsVM.sync()
    }
}
