import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../components/controls"
import "../../components/search"
import "../../components/tracks"

// A plugin's track source, as a page of its own.
//
// Nothing here knows what is behind a source. A plugin declares one in its
// manifest — a name, an icon, and how it wants to be asked — and this page
// shows what it answered with, marks the rows the library already has, and
// offers to fetch the rest. Everything it reads is `sourceVM`, and everything
// it says about the source is the source's own label.
//
// You arrive from the Search page, carrying what you typed: a source is
// somewhere a search is *taken*, never a mode of the search box. Typing again
// is the library again — the window sees to that — and the arrow in the header
// goes back to the library search this one was taken from.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false
    property var columnLayouts: null

    // The page as a route: enough to put it back exactly, from history.
    function route() {
        return { source: sourceVM.source, query: sourceVM.query }
    }

    // Put a source's page on screen: from the Search page, or from history.
    // Choosing a source with text it has not answered asks it, cache first —
    // so coming back to an answer already given asks nothing.
    function restore(route) {
        sourceVM.query = String(route.query || "")
        if (sourceVM.source !== route.source)
            sourceVM.setSource(String(route.source || ""))
        else if (sourceVM.isDraft && sourceVM.state !== "unavailable")
            sourceVM.runSearch()
    }

    // Put it back with a saved layout, which is nobody asking it anything. The
    // text waits for the button below, or for a source that answers as it is
    // typed, to be typed again.
    function reopen(route) {
        if (sourceVM.source === route.source) return
        sourceVM.query = ""
        sourceVM.setSource(route.source)
        if (!root.policy.searchAsYouType) sourceVM.query = route.query
    }

    signal backRequested()
    signal editTrackRequested(int trackId)
    // A row has been paired with a local file. The import list it landed in
    // lives on the Library page, so the window is asked to go there.
    signal importPageRequested()
    signal pluginSettingsRequested()

    readonly property string phase: sourceVM.state
    readonly property string label: sourceVM.label
    readonly property var policy: {
        var list = sourceVM.sources || []
        for (var i = 0; i < list.length; ++i)
            if (list[i].key === sourceVM.source) return list[i]
        return ({ minQuery: 1 })
    }

    function _quoted(text) { return "“" + text + "”" }

    ViewHeader {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        title: root.label
        subtitle: {
            var asked = root._quoted(sourceVM.answeredQuery || sourceVM.query.trim())
            if (root.phase === "searching") return "Searching for " + asked + "…"
            if (root.phase === "results") return Fmt.count(sourceVM.count, "song") + " for " + asked
            return ""
        }
        showBack: true
        backTooltip: "Back to your library results"
        onBackRequested: root.backRequested()
    }

    TrackTable {
        id: table
        objectName: "sourceTable"
        anchors.top: header.bottom
        anchors.topMargin: theme.metrics.spacingSmall
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        sideMargin: header.sideMargin

        mode: "search"
        listVM: sourceVM
        active: root.active
        sourceMode: true
        // A source's rows carry title, artist, album, duration and an id and
        // nothing else, so the profile offers far less — plus the status cell,
        // which only makes sense for a row that might not be in the library yet.
        columnLayout: root.columnLayouts ? root.columnLayouts.sourceRows : null
        statusMode: "source"
        showArt: width >= 300       // the status needs the room more
        loading: root.phase === "searching"
        // The page says what an empty list means; see `message` below.
        emptyText: ""
        // No sortable headers: a source answers in its own order, and sorting
        // the rows fetched so far would pass for sorting all of it.

        listFooter: sourceVM.count > 0
                    && (sourceVM.canLoadMore || sourceVM.isLoadingMore
                        || sourceVM.loadMoreError !== "")
                    ? more : null

        onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        onImportPageRequested: root.importPageRequested()
        onCopied: toast.show("Copied to clipboard", false)
    }

    // A source hands over a page at a time. The next is asked for at the end
    // of the one before it, which is where anyone wanting it will be.
    Component {
        id: more
        Item {
            width: table.width
            height: 76

            Row {
                anchors.centerIn: parent
                spacing: theme.metrics.spacing

                C.Label {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: sourceVM.isLoadingMore || sourceVM.loadMoreError !== ""
                    text: sourceVM.isLoadingMore ? "Loading more…"
                        : "Couldn't load more. " + sourceVM.loadMoreError
                    textStyle: "meta"
                }
                C.Button {
                    objectName: "sourceLoadMore"
                    visible: !sourceVM.isLoadingMore
                    flat: true
                    text: sourceVM.loadMoreError !== "" ? "Try again" : "Show more results"
                    onClicked: sourceVM.loadMoreError !== "" ? sourceVM.retry()
                                                             : sourceVM.loadMore()
                }
            }
        }
    }

    // One message at a time, in the middle of where the rows would be.
    Item {
        id: message
        anchors.top: header.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom

        readonly property string which: {
            if (sourceVM.count > 0 || root.phase === "searching") return ""
            if (root.phase === "unavailable") return "unavailable"
            if (root.phase === "error") return "error"
            if (root.phase === "empty") return "empty"
            return "idle"
        }

        opacity: which !== "" ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

        // Nothing asked of it: a query shorter than the source takes.
        SearchMessage {
            objectName: "sourceIdleMessage"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -theme.metrics.spacingLarge
            visible: message.which === "idle"
            iconName: "globe"
            readonly property bool waiting: sourceVM.query.trim().length >= Math.max(1, root.policy.minQuery)
            title: waiting ? "Search " + root.label + " for " + root._quoted(sourceVM.query.trim()) + "?"
                   : Number(root.policy.minQuery) > 1
                   ? "Type at least " + root.policy.minQuery + " characters to search " + root.label
                   : "Type something to search " + root.label

            C.Button {
                objectName: "sourceAsk"
                anchors.horizontalCenter: parent.horizontalCenter
                visible: parent.visible && sourceVM.isDraft
                primary: true
                text: "Search"
                onClicked: sourceVM.runSearch()
            }
        }

        SearchMessage {
            objectName: "sourceEmptyMessage"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -theme.metrics.spacingLarge
            visible: message.which === "empty"
            iconName: "globe"
            title: root.label + " found nothing for " + root._quoted(sourceVM.answeredQuery)

            C.Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Back to your library"
                onClicked: root.backRequested()
            }
        }

        // The asking failed, which is not the same as finding nothing — and
        // the library is untouched by it, so that is said too.
        SearchMessage {
            objectName: "sourceErrorMessage"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -theme.metrics.spacingLarge
            visible: message.which === "error"
            iconName: "warning"
            title: "Couldn't search " + root.label
            description: sourceVM.error

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: theme.metrics.spacingSmall
                C.Button {
                    objectName: "sourceRetry"
                    primary: true
                    text: "Try again"
                    onClicked: sourceVM.retry()
                }
                C.Button {
                    flat: true
                    text: "Back to your library"
                    onClicked: root.backRequested()
                }
            }
        }

        // The source's plugin cannot be used right now. The host's own reason,
        // and the one place it can be put right.
        SearchMessage {
            objectName: "sourceUnavailableMessage"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -theme.metrics.spacingLarge
            visible: message.which === "unavailable"
            iconName: "warning"
            title: root.label + " isn't available right now"
            description: sourceVM.error

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: theme.metrics.spacingSmall
                C.Button {
                    primary: true
                    text: "Open plugin settings"
                    onClicked: root.pluginSettingsRequested()
                }
                C.Button {
                    flat: true
                    text: "Back to your library"
                    onClicked: root.backRequested()
                }
            }
        }
    }

    Connections {
        target: sourceVM
        function onDownload_completed(uid, trackId) {
            toast.show("Added to your library", false)
        }
        function onDownload_failed(uid, error) {
            toast.show("Download failed: " + error, true)
        }
        // Not an error: downloads run one at a time and one is already going.
        // The button that asked is dimmed, so this is the rare route in — a
        // click that beat the binding.
        function onDownload_busy(uid) {
            toast.show("One download at a time — this one is still going", false)
        }
    }

    Toast { id: toast }
}
