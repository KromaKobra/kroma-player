import QtQuick
import QtQuick.Controls
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/charts"
import "../../components/controls"
import "../../components/statistics"

// What has been played, over a week, a month, a year or all of it. Everything
// here is worked out by `statsVM`; this only draws it, and says it in words.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property bool active: false
    signal historyRequested()
    signal openArtistRequested(int id)
    signal openAlbumRequested(int id)

    readonly property bool ready: statsVM.state === "ready"
    readonly property bool filled: ready && !statsVM.empty
    // The same as the heading above has, see PanelChrome.
    readonly property real margin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge
    readonly property bool wide: width >= 720
    readonly property var totals: statsVM.totals

    function number(n) { return Number(n ?? 0).toLocaleString(Qt.locale(), "f", 0) }
    function time(ms) { return Fmt.longDuration((ms ?? 0) / 1000) }

    onActiveChanged: statsVM.setActive(active)
    Component.onCompleted: statsVM.setActive(active)
    Connections {
        target: statsVM
        function onOpen_requested(kind, id) {
            if (kind === "artist") root.openArtistRequested(id)
            else if (kind === "album") root.openAlbumRequested(id)
        }
    }

    FocusReveal { flickable: scroll; active: root.active }

    StatsListDialog { }

    ViewHeader {
        id: header
        width: parent.width
        sideMargin: root.margin
        title: "Statistics"
        subtitle: activityVM.trackingSince ? "Listening since " + activityVM.trackingSince : "How you listen, once there is something to show"
        C.Button {
            objectName: "statsHistoryButton"
            text: "Listening history"
            onClicked: root.historyRequested()
        }
    }

    Flickable {
        id: scroll
        objectName: "statsScroll"
        anchors.top: header.bottom; anchors.bottom: parent.bottom
        width: parent.width
        contentHeight: page.implicitHeight + theme.metrics.spacingHuge
        clip: true
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: PaneScrollBar {}
        ScrollGesture { target: scroll }

        Column {
            id: page
            x: root.margin
            width: scroll.width - 2 * x
            spacing: theme.metrics.spacing

            // ------------------------------------------------- which days

            Flow {
                width: parent.width
                spacing: theme.metrics.spacingSmall
                C.SegmentedButton {
                    objectName: "statsRange"
                    width: Math.min(implicitWidth, parent.width)
                    model: [{ text: "Week", value: "week" }, { text: "Month", value: "month" },
                            { text: "Year", value: "year" }, { text: "All time", value: "all" }]
                    value: statsVM.range
                    onEdited: kind => statsVM.setRange(kind)
                    Accessible.name: "Time range"
                }
                Row {
                    spacing: 2
                    C.IconButton {
                        objectName: "statsBack"
                        visible: statsVM.range !== "all"
                        iconName: "chevron-left"
                        tip: "Earlier"
                        focusPolicy: Qt.TabFocus
                        enabled: statsVM.canGoBack
                        onClicked: statsVM.step(-1)
                        S.ToolTip { text: parent.tip; visible: parent.hovered }
                    }
                    C.Label {
                        objectName: "statsTitle"
                        height: theme.metrics.controlHeight
                        leftPadding: statsVM.range === "all" ? 0 : 6; rightPadding: leftPadding
                        verticalAlignment: Text.AlignVCenter
                        text: statsVM.title
                        textStyle: "bodyStrong"
                    }
                    C.IconButton {
                        objectName: "statsForward"
                        visible: statsVM.range !== "all"
                        iconName: "chevron-right"
                        tip: "Later"
                        focusPolicy: Qt.TabFocus
                        enabled: statsVM.canGoForward
                        onClicked: statsVM.step(1)
                        S.ToolTip { text: parent.tip; visible: parent.hovered }
                    }
                }
            }

            // ---------------------------------------- what there is to know first

            C.Label {
                objectName: "statsStatus"
                width: parent.width
                visible: text !== ""
                text: [!activityVM.enabled || activityVM.privateSession || !activityVM.available ? activityVM.status : "",
                       root.ready && statsVM.clearedBefore ? "Details from before " + statsVM.clearedBefore + " were cleared, so they are not in here." : ""]
                    .filter(part => part).join("\n")
                wrapMode: Text.WordWrap
                textStyle: "caption"
            }
            Column {
                objectName: "statsMessage"
                width: parent.width
                visible: statsVM.message !== ""
                spacing: theme.metrics.spacingSmall
                C.Label { width: parent.width; text: statsVM.message; wrapMode: Text.WordWrap; textStyle: "secondary" }
                C.Button {
                    objectName: "statsRefresh"
                    text: "Refresh"
                    visible: statsVM.state === "error"
                    onClicked: statsVM.refresh()
                }
            }
            StatsCard {
                objectName: "statsEmpty"
                width: parent.width
                visible: root.ready && statsVM.empty
                title: statsVM.canGoBack ? "Nothing played in this " + statsVM.range : "Nothing to show yet"
                note: statsVM.canGoBack ? "Earlier listening is one step back."
                    : "Play some music, and what you listen to, when, and how it started will be here."
            }

            // ---------------------------------------------------- how much

            Grid {
                id: tiles
                width: parent.width
                visible: root.filled
                columns: root.wide ? 4 : 2
                spacing: theme.metrics.spacingSmall
                readonly property real tile: Math.floor((width - (columns - 1) * spacing) / columns)
                StatTile {
                    objectName: "statsTime"
                    width: tiles.tile
                    label: "Time listened"
                    value: Fmt.briefDuration((root.totals.listened_ms ?? 0) / 1000)
                    notes: {
                        const change = statsVM.change, lines = []
                        if (root.totals.days > 1) lines.push(root.time(root.totals.listened_ms / root.totals.days) + " a day")
                        if (change.range) lines.push(change.ms === 0 ? "The same as " + change.range
                            : root.time(Math.abs(change.ms)) + (change.ms > 0 ? " more than " : " less than ") + change.range)
                        return lines
                    }
                }
                StatTile {
                    width: tiles.tile
                    label: "Songs played"
                    value: root.number(root.totals.plays)
                    // The first are among them. The second never counted as a play.
                    notes: [root.number(root.totals.left_partway) + " left partway", root.number(root.totals.skipped_early) + " more skipped early"]
                }
                StatTile {
                    width: tiles.tile
                    label: "Different songs"
                    value: root.number(root.totals.different)
                    notes: [root.number(root.totals.once) + " played once"]
                }
                StatTile {
                    width: tiles.tile
                    label: "First plays"
                    value: root.number(root.totals.first_plays)
                    notes: ["No earlier play on record"]
                }
            }
            StatsCard {
                objectName: "statsTimelineCard"
                width: parent.width
                visible: root.filled
                title: "Listening time"
                BarChart {
                    id: timeline
                    objectName: "statsTimeline"
                    width: parent.width
                    title: "Listening time, " + statsVM.title
                    bars: statsVM.timeline
                    selected: statsVM.focus
                    onActivated: index => statsVM.selectBar(index)
                }
                // As tall either way, so the page stays where it is.
                Item {
                    width: parent.width
                    height: clear.implicitHeight
                    C.Label {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width
                        visible: !focused.visible
                        text: "Choose a bar to see one " + statsVM.unit + " on its own."
                        elide: Text.ElideRight
                        textStyle: "meta"
                    }
                    Item {
                        id: focused
                        objectName: "statsFocus"
                        anchors.fill: parent
                        visible: statsVM.focus >= 0
                        C.Label {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, parent.width - clear.width - 8)
                            text: "Only " + statsVM.focusTitle
                            elide: Text.ElideRight
                            textStyle: "bodyStrong"
                        }
                        C.Button {
                            id: clear
                            objectName: "statsClearFocus"
                            anchors.right: parent.right
                            text: "Show all"
                            onClicked: statsVM.clearFocus()
                        }
                    }
                }
            }

            // ------------------------------------------------- what, and how

            Flow {
                id: halves
                width: parent.width
                spacing: theme.metrics.spacing
                // Side by side only while there is something for both sides.
                readonly property real half: root.wide && root.filled ? (width - spacing) / 2 : width
                StatsCard {
                    objectName: "statsRankingCard"
                    width: halves.half
                    visible: root.filled
                    title: "Most played"
                    Flow {
                        width: parent.width
                        spacing: theme.metrics.spacingSmall
                        C.SegmentedButton {
                            objectName: "statsRankedKind"
                            model: [{ text: "Artists", value: "artists" }, { text: "Songs", value: "songs" }, { text: "Albums", value: "albums" }]
                            value: statsVM.rankedKind
                            onEdited: kind => statsVM.rankedKind = kind
                            Accessible.name: "What to rank"
                        }
                        C.SegmentedButton {
                            objectName: "statsRankedBy"
                            model: [{ text: "By time", value: "time" }, { text: "By plays", value: "plays" }]
                            value: statsVM.rankedBy
                            onEdited: by => statsVM.rankedBy = by
                            Accessible.name: "Rank by"
                        }
                    }
                    RankedBars {
                        width: parent.width
                        rowName: "statsRanked_"
                        covers: true
                        rows: statsVM.ranking.map(row => Object.assign({ value: statsVM.rankedBy === "plays"
                            ? Fmt.count(row.plays, "play") : root.time(row.listenedMs) }, row))
                        onActivated: index => statsVM.activateRanked(index)
                    }
                    C.Label {
                        width: parent.width
                        visible: statsVM.rankingCount === 0
                        text: statsVM.rankedKind === "albums" ? "An album is listed once it has three songs in your library." : "Nothing here yet."
                        wrapMode: Text.WordWrap
                        textStyle: "meta"
                    }
                    Row {
                        visible: statsVM.rankingCount > 0
                        spacing: theme.metrics.spacingSmall
                        C.Button { objectName: "statsPlayRanking"; text: "Play these"; iconName: "play"; onClicked: statsVM.playRanking() }
                        C.Button { objectName: "statsShowRanking"; text: "Show all"; flat: true; onClicked: statsVM.showRanking() }
                    }
                }
                Column {
                    width: halves.half
                    spacing: theme.metrics.spacing
                    StatsCard {
                        objectName: "statsStartsCard"
                        width: parent.width
                        visible: root.filled
                        title: "How songs started"
                        note: statsVM.shuffle.known_ms > 0 ? Math.round(100 * statsVM.shuffle.on_ms / statsVM.shuffle.known_ms)
                            + "% of listening from collections and lists was shuffled." : ""
                        RankedBars {
                            width: parent.width
                            interactive: false
                            rows: statsVM.starts.map(start => ({ title: start.name, subtitle: root.time(start.ms),
                                value: start.percent + "%", share: start.percent / 100 }))
                        }
                    }
                    StatsCard {
                        objectName: "statsExploredCard"
                        width: parent.width
                        visible: root.ready && statsVM.explored.total > 0
                        title: "Library explored"
                        note: "You have played " + root.number(statsVM.explored.played) + " of " + root.number(statsVM.explored.total)
                            + " songs since " + (statsVM.explored.since ?? "") + "."
                        C.ProgressBar {
                            width: parent.width
                            height: 8
                            value: statsVM.explored.total > 0 ? statsVM.explored.played / statsVM.explored.total : 0
                            Accessible.name: "Library explored"
                        }
                        C.Button {
                            objectName: "statsPlayUnplayed"
                            visible: statsVM.explored.unplayed > 0
                            text: parent.width < 200 ? "Play unplayed" : "Play something unplayed"
                            iconName: "play"
                            onClicked: statsVM.playUnplayed()
                        }
                    }
                    StatsCard {
                        objectName: "statsSuggestionsCard"
                        width: parent.width
                        visible: root.ready && statsVM.suggestions.length > 0
                        title: "Suggestions"
                        note: "How many of the ones you saw on Home you played from there that day."
                        RankedBars {
                            width: parent.width
                            interactive: false
                            rows: statsVM.suggestions.map(one => ({ title: one.title, value: one.percent + "%", share: one.percent / 100,
                                subtitle: root.number(one.seen) + " seen, " + root.number(one.played) + " played"
                                    + (one.finished >= 0 ? ", " + root.number(one.finished) + " finished" : "") }))
                        }
                    }
                }
            }

            // ------------------------------------------- when, and from when

            StatsCard {
                objectName: "statsHoursCard"
                width: parent.width
                visible: root.filled
                title: "When you listen"
                note: statsVM.busiest ? "Most of all on " + statsVM.busiest + "." : ""
                HourGrid {
                    objectName: "statsHours"
                    width: parent.width
                    title: "When you listen"
                    values: statsVM.hours
                    dayNames: statsVM.dayNames
                    hourNames: statsVM.hourNames
                    onActivated: index => statsVM.showHour(Math.floor(index / 24), index % 24)
                }
            }
            Flow {
                id: origins
                width: parent.width
                visible: root.filled && (years.wanted || genres.wanted)
                spacing: theme.metrics.spacing
                readonly property real half: root.wide && years.wanted && genres.wanted ? (width - spacing) / 2 : width
                StatsCard {
                    id: years
                    objectName: "statsYearsCard"
                    readonly property bool wanted: statsVM.years.length > 0
                    width: origins.half
                    visible: wanted
                    title: "How old your music is"
                    note: statsVM.undatedMs > 0 ? "By release year. " + root.time(statsVM.undatedMs) + " was of songs with no year."
                        : "By release year."
                    BarChart {
                        objectName: "statsYears"
                        width: parent.width
                        title: "Listening time by release year"
                        bars: statsVM.years
                        onActivated: index => statsVM.showYear(index)
                    }
                }
                StatsCard {
                    id: genres
                    objectName: "statsGenresCard"
                    readonly property bool wanted: statsVM.genres.length > 0
                    width: origins.half
                    visible: wanted
                    title: "Genres"
                    RankedBars {
                        width: parent.width
                        rowName: "statsGenre_"
                        rows: statsVM.genres.map(row => Object.assign({ value: root.time(row.listenedMs) }, row, { available: true }))
                        onActivated: index => statsVM.showGenre(index)
                    }
                }
            }
        }
    }
}
