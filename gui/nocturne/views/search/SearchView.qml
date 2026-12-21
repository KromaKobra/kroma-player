import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../components/controls"
import "../../components/search"
import "../../components/search/Filters.js" as Filters
import "../../components/tracks"
import "../../components/tracks/TrackColumns.js" as Catalog

// Finding music in your library.
//
// **The search box always searches your library.** That is the whole of the
// rule, and the page is built so that nothing can make it untrue: results
// appear as you type, from the library, wherever you were and whatever was on
// screen before.
//
// A plugin's track source is not a second mode of the box. It is somewhere you
// *take* a search: one button per source, labelled with the source's own name,
// that carries what you typed to the source's own page (SourceView). This page
// knows a source only as an entry in `sourceVM.sources` — a key, a label and
// how short a query it will take.
//
// The page never navigates on its own account. Taking a search to a source,
// and running a recent one, are asked of the window, which owns history — so
// Back and Forward step between them the way they step between pages.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false
    property var columnLayouts: null

    // What is in the search box. The window's field shows this and writes to
    // it through `editQuery`; `searchVM.query` follows a beat behind.
    property string query: ""
    readonly property string searchPlaceholder: "Search your library…"

    // The page as a route: enough to put it back exactly, from history.
    function route() {
        return {
            query: root.query,
            // Copied out. A list read off a view model is a window onto the
            // property, not a value: kept as it is, a route in history would
            // go on showing whatever filters are set *now*.
            filters: JSON.parse(JSON.stringify(searchVM.filters)),
            kind: searchVM.kind,
            sort: searchVM.sortField,
            sortAscending: searchVM.sortAscending
        }
    }

    // Asks the window to show this search: `{query, filters?, kind?, sort?}`.
    signal searchRequested(var route)
    // Asks the window to take what is typed to a plugin's source page.
    signal sourceRequested(string key, string query)

    signal editTrackRequested(int trackId)
    signal openArtistRequested(int artistId)
    signal openAlbumRequested(int albumId)
    signal openPlaylistRequested(int playlistId)
    signal pluginSettingsRequested()

    // ------------------------------------------------------------- the state

    // Where the search on screen stands: idle, results, empty or error.
    readonly property string phase: searchVM.state
    readonly property string typed: query.trim()
    readonly property var filters: searchVM.filters || []
    readonly property bool filtered: filters.length > 0
    readonly property string kind: searchVM.effectiveKind
    readonly property var counts: searchVM.kindCounts || ({})
    readonly property var summary: searchVM.summary || ({})
    readonly property var topMatches: searchVM.topMatches || []
    // Rows that are songs, as opposed to a list of artists or albums.
    readonly property bool showingSongs: kind === "all" || kind === "tracks"
    readonly property bool idle: typed === "" && !filtered

    // Sources that can be searched, and ones that would be if something were
    // not in the way. A plugin its owner turned off is neither: it was put
    // away on purpose, and has nothing to say here.
    readonly property var sources: sourceVM.sources || []
    readonly property var troubledSources:
        (sourceVM.unavailableSources || []).filter(function (s) { return s.enabled !== false })
    // Whether a source would take what is typed: each says how short a query
    // it accepts.
    function _takes(source) { return typed.length >= Math.max(1, Number(source.minQuery || 1)) }
    readonly property var readySources: sources.filter(function (s) { return root._takes(s) })
    readonly property bool canTakeElsewhere: readySources.length > 0

    // The other kinds of answer, offered only while there are some: tabs for
    // nothing are noise.
    readonly property var kindTabs: {
        var tabs = [{ key: "all", label: "All", count: 0 }]
        var names = [["artists", "Artists"], ["albums", "Albums"], ["playlists", "Playlists"]]
        for (var i = 0; i < names.length; ++i) {
            var n = Number(counts[names[i][0]] || 0)
            if (n > 0 || kind === names[i][0])
                tabs.push({ key: names[i][0], label: names[i][1], count: n })
        }
        return tabs
    }
    readonly property bool showKinds: !filtered && typed !== "" && kindTabs.length > 1

    function _conflicted(index) {
        var pairs = summary.conflicts || []
        for (var i = 0; i < pairs.length; ++i)
            if (pairs[i][0] === index || pairs[i][1] === index)
                return true
        return false
    }

    function _quoted(text) { return "“" + text + "”" }

    readonly property string subtitle: {
        if (idle) return "Results appear as you type"
        if (searchVM.count === 0) return "No matches in your library"
        if (!showingSongs)
            return Fmt.count(searchVM.count, kind.slice(0, -1)) + " in your library"
        var line = Fmt.count(searchVM.count, "song") + " in your library · "
                 + Fmt.longDuration(searchVM.totalDuration)
        var from = Number(summary.approximateFrom)
        if (summary.corrected && from === 0)
            line = "Nothing matches exactly — showing " + _quoted(summary.corrected)
        else if (summary.corrected && from > 0)
            line += " · the last " + (searchVM.count - from) + " match "
                  + _quoted(summary.corrected)
        return line
    }

    // -------------------------------------------------------------- the box

    // Typing. Always the library — the window sends the user back here first
    // if a source's page was on screen.
    function editQuery(text) {
        // `bpm>120 ` typed in the box becomes a chip, and leaves the box.
        var rest = searchVM.absorbShortcuts(String(text), false)
        _startOver(rest)
        root.query = rest
        debounce.restart()
    }

    // Enter. The library has already answered, so there is only something to
    // do when it answered with nothing: then Enter is the button the page is
    // showing, and takes the search to the first source that will take it.
    function submitQuery(text) {
        var rest = searchVM.absorbShortcuts(String(text), true)
        root.query = rest
        _flush()
        searchVM.rememberSearch()
        if (root.enterTakesElsewhere)
            root.takeTo(root.readySources[0].key)
    }

    readonly property bool enterTakesElsewhere: canTakeElsewhere && !filtered
        && searchVM.count === 0 && topMatches.length === 0 && phase !== "idle"

    // A different search, rather than more of the same one, starts from the
    // default view: every kind, best match first. Refining what is already
    // typed keeps the tab and the order it was given.
    function _startOver(next) {
        var before = root.typed.toLowerCase()
        var after = String(next).trim().toLowerCase()
        if (before !== "" && after !== ""
                && (after.indexOf(before) === 0 || before.indexOf(after) === 0))
            return
        searchVM.kind = "all"
        searchVM.setSort("", true)
    }

    function _flush() {
        debounce.stop()
        if (searchVM.query !== root.query)
            searchVM.query = root.query
    }

    function takeTo(key) {
        _flush()
        // Taking a search elsewhere is a search somebody meant. Remembered
        // here, so a recent search is always a library search — like every
        // other search that starts in the box.
        searchVM.rememberSearch()
        root.sourceRequested(key, root.query)
    }

    // Put a search on screen, whole: from history, or from a recent search by
    // way of the window.
    function restore(route) {
        debounce.stop()
        root.query = String(route.query || "")
        if (route.filters !== undefined) searchVM.filters = route.filters
        if (route.kind !== undefined) searchVM.kind = route.kind
        if (route.sort !== undefined) searchVM.setSort(route.sort, route.sortAscending === true)
        searchVM.query = root.query
    }

    Timer {
        id: debounce
        interval: 120
        onTriggered: searchVM.query = root.query
    }

    Connections {
        target: searchVM
        // The backend moved the text itself — `reset()` or `applyRecent()`.
        // The box follows.
        function onQuery_changed() {
            if (!debounce.running && searchVM.query !== root.query)
                root.query = searchVM.query
        }
    }

    Shortcut {
        sequences: ["Ctrl+Return", "Ctrl+Enter"]
        enabled: root.active && root.canTakeElsewhere
        onActivated: root.takeTo(root.readySources[0].key)
    }
    Shortcut {
        sequence: "Ctrl+Shift+F"
        enabled: root.active
        onActivated: filterPopup.openToAdd(filterButton)
    }

    // ------------------------------------------------------------------ head

    ViewHeader {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        title: "Search"
        subtitle: root.subtitle

        C.Button {
            objectName: "searchPlayAll"
            text: "Play all"
            iconName: "play"
            visible: root.showingSongs && searchVM.count > 0
            onClicked: {
                searchVM.rememberSearch()
                playerVM.replaceQueueAndPlayEntries(table.entriesFor(searchVM.trackIds()))
            }
        }

        C.IconButton {
            objectName: "searchShuffle"
            anchors.verticalCenter: parent.verticalCenter
            iconName: "shuffle"
            tip: "Shuffle these songs"
            visible: root.showingSongs && searchVM.count > 1
            Accessible.role: Accessible.Button
            Accessible.name: "Shuffle these songs"
            onClicked: {
                var ids = searchVM.trackIds()
                for (var i = ids.length - 1; i > 0; i--) {
                    var j = Math.floor(Math.random() * (i + 1))
                    var t = ids[i]; ids[i] = ids[j]; ids[j] = t
                }
                searchVM.rememberSearch()
                playerVM.replaceQueueAndPlayEntries(table.entriesFor(ids))
            }
        }

        C.Button {
            id: filterButton
            objectName: "searchFilterButton"
            text: "Filter"
            iconName: "filter"
            flat: true
            Accessible.role: Accessible.Button
            Accessible.name: "Add a filter"
            onClicked: filterPopup.openToAdd(filterButton)
        }

        // The way to each plugin source. Always here and always last, so it is
        // in one place whatever the page is showing; and worded as the thing
        // it does, with the source's own name.
        Repeater {
            model: root.sources.concat(root.troubledSources)

            delegate: C.Button {
                id: sourceButton
                required property var modelData
                readonly property bool troubled: modelData.reason !== undefined
                readonly property bool ready: troubled || root._takes(modelData)

                objectName: "searchSourceButton"
                text: "Search " + modelData.label
                iconName: troubled ? "warning" : "search"
                flat: true
                enabled: ready
                Accessible.role: Accessible.Button
                Accessible.name: text
                onClicked: root.takeTo(modelData.key)

                HoverHandler { id: sourceHover }
                S.ToolTip {
                    visible: sourceHover.hovered
                    text: sourceButton.troubled ? sourceButton.modelData.label + " needs attention"
                        : (sourceButton.ready
                           ? "Look up " + root._quoted(root.typed) + " on "
                             + sourceButton.modelData.label + "  ·  Ctrl+Enter"
                           : "Type something to look up on " + sourceButton.modelData.label)
                }
            }
        }
    }

    // ----------------------------------------------- what the list is showing

    // One row, and only when there is something to put in it: the kinds of
    // answer a search found, or the filters in force. Never both — a filter is
    // about songs, so while one is set songs are all there is.
    Flow {
        id: scope
        objectName: "searchScope"
        anchors.top: header.bottom
        anchors.topMargin: visible ? 2 : 0
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: theme.metrics.spacingHuge
        anchors.rightMargin: theme.metrics.spacingHuge
        spacing: theme.metrics.spacingSmall
        visible: root.showKinds || root.filtered
        height: visible ? implicitHeight : 0

        Repeater {
            model: root.showKinds ? root.kindTabs : []
            delegate: SearchChip {
                required property var modelData
                objectName: "searchKind_" + modelData.key
                text: modelData.label
                detail: modelData.key === "all" ? "" : String(modelData.count)
                selected: root.kind === modelData.key
                         || (modelData.key === "all" && root.kind === "tracks")
                onClicked: searchVM.kind = modelData.key
            }
        }

        Repeater {
            model: root.filtered ? root.filters : []
            delegate: SearchChip {
                id: filterChip
                required property var modelData
                required property int index
                objectName: "searchFilterChip"
                text: Filters.chipText(modelData)
                accessibleName: "Filter: " + text
                engaged: true
                removable: true
                warning: root._conflicted(index)
                onClicked: filterPopup.openToEdit(filterChip, index, modelData)
                onRemoved: searchVM.removeFilter(index)
            }
        }

        SearchChip {
            id: addChip
            visible: root.filtered
            iconName: "plus"
            text: "Add"
            accessibleName: "Add another filter"
            onClicked: filterPopup.openToAdd(addChip)
        }

        LinkText {
            visible: root.filters.length > 1
            height: 30
            text: "Clear all"
            onClicked: searchVM.clearFilters()
        }
    }

    // What the filters left out for lack of anything to compare. Said, rather
    // than left to be discovered: in a library where one song in twenty has a
    // tempo, "BPM above 120" quietly dropping the other nineteen reads as a
    // search that does not work.
    Column {
        id: notes
        anchors.top: scope.bottom
        anchors.topMargin: visible ? theme.metrics.spacingSmall : 0
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: theme.metrics.spacingHuge
        anchors.rightMargin: theme.metrics.spacingHuge
        spacing: 4
        visible: root.filtered && noteRepeater.count > 0
        height: visible ? implicitHeight : 0

        Repeater {
            id: noteRepeater
            model: root.filtered ? (root.summary.excluded || []) : []
            delegate: Row {
                id: note
                required property var modelData
                readonly property var filter: root.filters[modelData.index]
                spacing: 6
                visible: filter !== undefined

                S.Icon {
                    theme: S.ThemeScope.instance
                    anchors.verticalCenter: parent.verticalCenter
                    name: "info"
                    size: 14
                    color: theme.palette.textTertiary
                }
                C.Label {
                    anchors.verticalCenter: parent.verticalCenter
                    text: note.filter ? Filters.excludedText(note.filter, note.modelData,
                        function (n) { return Filters.tally(n) + (n === 1 ? " song" : " songs") })
                        : ""
                    textStyle: "meta"
                }
                LinkText {
                    visible: note.modelData.unknown > 0
                    text: "Show them instead"
                    onClicked: searchVM.replaceFilter(note.modelData.index,
                        { field: note.filter.field, op: "unknown" })
                }
            }
        }
    }

    // --------------------------------------------------------------- results

    TrackTable {
        id: table
        objectName: "searchTable"
        anchors.top: notes.bottom
        anchors.topMargin: theme.metrics.spacingSmall
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        sideMargin: theme.metrics.spacingHuge

        sourceType: "search"
        mode: "search"
        listVM: searchVM
        active: root.active
        columnLayout: root.columnLayouts ? root.columnLayouts.search : null
        // The page says what an empty list means; see `message` below.
        emptyText: ""

        listHeader: root.kind === "all" && root.topMatches.length > 0 ? strip : null

        // A column header orders the songs.
        sortDirections: root.showingSongs ? Catalog.sortDirections(libraryVM.fields) : ({})
        sortField: searchVM.sortField
        sortAscending: searchVM.sortAscending
        onSortRequested: (field, ascending) => searchVM.setSort(field, ascending)

        onRowActivated: searchVM.rememberSearch()
        onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        onArtistActivated: function (id) { root._open("artist", id) }
        onAlbumActivated: function (id) { root._open("album", id) }
        onPlaylistActivated: function (id) { root._open("playlist", id) }
        onCopied: toast.show("Copied to clipboard", false)
    }

    function _open(kind, id) {
        searchVM.rememberSearch()
        if (kind === "artist") root.openArtistRequested(id)
        else if (kind === "album") root.openAlbumRequested(id)
        else root.openPlaylistRequested(id)
    }

    Component {
        id: strip
        TopMatches {
            objectName: "searchTopMatches"
            width: table.width
            // The rows below are cards inset 8px from the table's margin.
            sideMargin: theme.metrics.spacingHuge - 8
            matches: root.topMatches
            onOpened: function (kind, id) { root._open(kind, id) }
        }
    }

    // ------------------------------------------------- when there are no rows

    // One message at a time, chosen here, in the middle of where the rows
    // would be. Each says what happened in a sentence and puts the most likely
    // next step under it as a button.
    Item {
        id: message
        anchors.top: notes.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom

        readonly property string which: {
            if (searchVM.count > 0) return ""
            if (root.idle) return "start"
            // Names matched and songs did not: the strip is the answer.
            if (root.kind === "all" && root.topMatches.length > 0) return ""
            return "empty"
        }

        opacity: which !== "" ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

        // Nothing typed yet.
        SearchMessage {
            objectName: "searchStartMessage"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -theme.metrics.spacingLarge
            visible: message.which === "start"
            title: "Search your library"
            description: "Songs, artists, albums and playlists, as you type."
                + (root.sources.length > 0
                   ? "\nAnything you don't have yet, you can look up on "
                     + root.sources[0].label + " from here."
                   : "")

            C.Label {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: recents.count > 0
                topPadding: theme.metrics.spacing
                text: "RECENT"
                color: theme.palette.textTertiary
                textStyle: "micro"
                font.weight: Font.DemiBold
                font.letterSpacing: 0.8
            }
            Repeater {
                id: recents
                model: message.which === "start" ? (searchVM.recentSearches || []).slice(0, 5) : []
                delegate: SearchChip {
                    required property var modelData
                    anchors.horizontalCenter: parent.horizontalCenter
                    objectName: "searchRecent"
                    iconName: "clock"
                    text: {
                        var parts = modelData.text !== "" ? [modelData.text] : []
                        var list = modelData.filters || []
                        for (var i = 0; i < list.length; ++i)
                            parts.push(Filters.chipText(list[i]))
                        return parts.join(" · ")
                    }
                    maxLabelWidth: 320
                    onClicked: root.searchRequested({
                        query: modelData.text,
                        filters: modelData.filters || [], kind: "all", sort: ""
                    })
                }
            }
        }

        // The library has nothing for this.
        SearchMessage {
            id: emptyMessage
            objectName: "searchEmptyMessage"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -theme.metrics.spacingLarge
            visible: message.which === "empty"

            readonly property var conflict: (root.summary.conflicts || [])[0]
            readonly property var broaden: root.summary.broaden || []

            title: !root.showingSongs
                   ? "No " + root.kind + " match " + root._quoted(root.typed)
                   : (root.typed !== ""
                      ? "Nothing in your library matches " + root._quoted(root.typed)
                      : "No songs match these filters")
            description: {
                if (conflict && root.filters[conflict[0]] && root.filters[conflict[1]])
                    return root._quoted(Filters.chipText(root.filters[conflict[0]])) + " and "
                         + root._quoted(Filters.chipText(root.filters[conflict[1]]))
                         + " can't both be true."
                if (root.filtered && root.typed !== "")
                    return "With the filters you have set."
                return ""
            }

            // Looking elsewhere — first, because with nothing here it is the
            // likeliest thing to want, and it is what Enter does. Not while a
            // filter is set: then the filters are the likelier reason for an
            // empty page, and a source would ignore them anyway.
            Repeater {
                model: root.showingSongs && !root.filtered ? root.readySources : []
                delegate: Column {
                    required property var modelData
                    required property int index
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 6

                    C.Button {
                        objectName: "searchEmptySource"
                        anchors.horizontalCenter: parent.horizontalCenter
                        primary: true
                        iconName: "search"
                        text: "Search " + modelData.label + " for " + root._quoted(
                            root.typed.length > 28 ? root.typed.slice(0, 27) + "…" : root.typed)
                        onClicked: root.takeTo(modelData.key)
                    }
                    C.Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        visible: index === 0 && root.enterTakesElsewhere
                        text: "or press Enter"
                        color: theme.palette.textTertiary
                        textStyle: "fine"
                    }
                }
            }

            // Which filter is in the way: what the search would find without
            // each, one press to take it off.
            Repeater {
                model: emptyMessage.conflict ? emptyMessage.conflict
                     : emptyMessage.broaden.slice(0, 3).map(function (b) { return b.index })
                delegate: C.Button {
                    required property var modelData
                    required property int index
                    readonly property var filter: root.filters[modelData]
                    anchors.horizontalCenter: parent.horizontalCenter
                    objectName: "searchBroaden"
                    visible: filter !== undefined
                    flat: true
                    text: !filter ? ""
                        : "Remove " + root._quoted(Filters.chipText(filter))
                          + (emptyMessage.conflict ? ""
                             : "  ·  " + Fmt.count(emptyMessage.broaden[index].count, "song"))
                    onClicked: searchVM.removeFilter(modelData)
                }
            }

            LinkText {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: root.filters.length > 1
                text: "Clear all filters"
                onClicked: searchVM.clearFilters()
            }
        }
    }

    FilterPopup {
        id: filterPopup
        objectName: "searchFilterPopup"
        parent: Overlay.overlay
    }

    Toast { id: toast }

    // A quiet text action: less than a button, more than a label.
    component LinkText: C.Label {
        id: link
        signal clicked()
        verticalAlignment: Text.AlignVCenter
        color: linkHover.containsMouse ? theme.palette.text : theme.palette.textSecondary
        textStyle: "small"
        font.underline: linkHover.containsMouse
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: text
        Accessible.onPressAction: link.clicked()
        Keys.onReturnPressed: link.clicked()
        Keys.onEnterPressed: link.clicked()
        Keys.onSpacePressed: link.clicked()
        MouseArea {
            id: linkHover
            anchors.fill: parent
            anchors.margins: -4
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: link.clicked()
        }
    }
}
