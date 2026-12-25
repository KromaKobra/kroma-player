import QtQuick
import QtQuick.Controls
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/controls"
import "../../components/settings"
import "../../components/settings/SettingsSearch.js" as Search
import "tabs"

// The tabs, the navigation between them, and the search across all of them.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    objectName: "settingsView"

    property bool active: false

    // The window owns one backup dialog and the optional return to an update.
    signal backupRequested(bool thenUpdate)

    readonly property var tabLabels:
        ["Appearance", "Playback", "Backing", "Library", "Plugins", "System", "About"]
    readonly property var panes:
        [appearanceTab, playbackTab, backingTab, libraryTab, pluginsTab, systemTab, aboutTab]

    // Show one tab by its label — for a dialog elsewhere whose answer lives
    // here ("Open Settings → Plugins"). Goes the way a click does.
    function openTab(label) {
        var index = tabLabels.indexOf(label)
        if (index >= 0)
            showTab(index)
    }
    function showTab(index) {
        searchField.clear()
        currentTab = index
        Session.settingsTab = index
    }

    // Owned here and nowhere else. SettingsTabBar draws this and asks for
    // changes rather than making them, so a tab restored from preferences
    // arrives by the same route a click does — see the note in that file.
    //
    // Clamped on the way in, the way main.qml clamps navIndex: a hand-edited
    // ini, or a downgrade from a Nocturne with more tabs than this one.
    property int currentTab: Math.max(
        0, Math.min(tabLabels.length - 1, Session.settingsTab))

    // Narrow, the navigation goes above the page and the page gets the width.
    readonly property bool compact: width < 780
    // The same as the heading above has, see PanelChrome.
    readonly property real margin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge

    // ------------------------------------------------------------------ search

    // A search is one more tab: every tab's sections in one column, less the
    // settings that do not match. See SettingsSearch.js for what matches, and
    // SettingsPane for how the sections get there and back.
    readonly property bool searching: searchField.text.trim() !== ""
    property int matchCount: 0

    onSearchingChanged: {
        // The results show the System tab's programs without that tab being up.
        if (searching) dependenciesVM.refresh()
        for (var i = 0; i < panes.length; ++i) {
            if (searching) panes[i].results = places.itemAt(i)
            else panes[i].endSearch()
        }
    }
    function search() {
        if (!searchField.text.trim()) return
        var trees = panes.map(function(pane) { return pane.searchTree() })
        matchCount = Search.match(searchField.text, trees)
        function answer(node) {
            node.item.searchResult = node.result
            node.children.forEach(answer)
        }
        trees.forEach(answer)
    }

    C.TextField {
        id: searchField
        objectName: "settingsSearch"
        x: root.margin
        y: 4
        width: root.compact ? root.width - root.margin * 2 : tabBar.width
        placeholderText: "Search settings"
        Accessible.name: "Search settings"
        search: true
        onTextChanged: { root.search(); resultsFlick.contentY = 0 }
        // On to the first thing it found, ready to change.
        onAccepted: root.panes.some(function(pane) { return pane.searchResult?.visible && pane.focusFirst() })
        Keys.onEscapePressed: clear()
    }

    SettingsTabBar {
        id: tabBar
        objectName: "settingsTabBar"
        x: root.margin
        y: searchField.y + searchField.height + theme.metrics.spacing
        width: root.compact ? root.width - root.margin * 2 : 200
        height: root.compact ? implicitHeight : root.height - y - root.margin
        compact: root.compact
        tabs: root.tabLabels
        currentIndex: root.searching ? -1 : root.currentTab
        onSelected: index => root.showTab(index)
    }

    Item {
        id: pages
        visible: !root.searching
        anchors.top: parent.top
        anchors.topMargin: root.compact ? tabBar.y + tabBar.height + theme.metrics.spacingLarge : searchField.y
        anchors.left: parent.left
        anchors.leftMargin: root.compact ? 0 : tabBar.x + tabBar.width
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        // The waiting tabs sit one page margin off each edge; without this they
        // would be visible sliding out past the scroll bar and under the rail.
        clip: true

        // Every tab stays instantiated, as the top-level views do in main.qml.
        // Each keeps its own scroll position, a tab has to exist to glide in,
        // the Connections declared inside one go on being heard while another
        // is up — and a Loader would put the import switch out of reach of the
        // test that finds it by objectName.
        //
        // anchors.fill is not usable here: the whole point is that x moves.
        AppearanceTab {
            id: appearanceTab
            objectName: "appearanceTab"
            index: 0
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
        }

        PlaybackTab {
            id: playbackTab
            objectName: "playbackTab"
            index: 1
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
        }

        BackingTab {
            id: backingTab
            objectName: "backingTab"
            index: 2
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
        }

        LibraryTab {
            id: libraryTab
            objectName: "libraryTab"
            index: 3
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
            onBackupRequested: root.backupRequested(false)
        }

        PluginsTab {
            id: pluginsTab
            objectName: "pluginsTab"
            index: 4
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
            onContentsChanged: Qt.callLater(root.search)
        }

        SystemTab {
            id: systemTab
            objectName: "systemTab"
            index: 5
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
            onBackupRequested: root.backupRequested(true)
            onContentsChanged: Qt.callLater(root.search)
        }

        AboutTab {
            id: aboutTab
            objectName: "aboutTab"
            index: 6
            width: pages.width
            height: pages.height
            margin: root.margin
            currentIndex: root.currentTab
            viewActive: root.active
            onNotify: function (message, isError) { toast.show(message, isError) }
        }
    }

    Flickable {
        id: resultsFlick
        objectName: "settingsResults"
        visible: root.searching
        anchors.fill: pages
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: resultsFlick }
        contentHeight: found.implicitHeight + theme.metrics.spacingHuge
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: PaneScrollBar {}

        Column {
            id: found
            x: root.margin
            width: resultsFlick.width - x * 2
            spacing: theme.metrics.spacingHuge
            C.Label {
                objectName: "settingsNoMatch"
                visible: root.matchCount === 0
                width: parent.width
                wrapMode: Text.WordWrap
                text: "Nothing matches “" + searchField.text.trim() + "”"
                textStyle: "secondary"
            }
            // Where each tab's sections go, see SettingsPane.results.
            Repeater {
                id: places
                model: root.panes
                delegate: Item {
                    required property Item modelData
                    visible: modelData.searchResult?.visible ?? false
                    width: found.width
                    height: childrenRect.height
                }
            }
        }
    }

    // One for the whole page rather than one per tab: it is chrome for Settings
    // as a whole, it must not be clipped by the container above, and a message
    // raised on the tab you just left should not leave with it.
    Toast { id: toast }
}
