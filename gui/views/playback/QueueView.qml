import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/controls"
import "../../components/dialogs"
import "../../components/tracks"

// The play queue, with history behind a toggle. The two keep separate selections
// in the backend, and only one of them is ever mounted — swapping listVM is what
// swaps the selection the table shows.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false
    // In a dock panel of its own, which can be far narrower than a page.
    property bool docked: false
    readonly property bool compact: docked && width < 480
    readonly property int sideMargin: docked ? theme.metrics.spacing : theme.metrics.spacingHuge
    property var columnLayouts: null

    // Forwarded up to the window, which owns navigation.
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)

    readonly property bool showingHistory: toggle.currentIndex === 1
    readonly property var activeVM: showingHistory ? historyVM : queueVM

    // The first row of each part that gets a heading, or 0 for one that does not.
    // *move* is a drag that has not been let go: where they would be if it were.
    // All at once, so that nothing sees one change without the others.
    function headingsFor(move) {
        if (showingHistory)
            return [0, 0, 0]
        return move ? queueVM.partRowsAfterMove(move.rows, move.to) : queueVM.partRows
    }
    readonly property var headings: headingsFor(table.pendingMove)
    // Whether tracks that are put down at a heading are under it then, and not the last ones
    // of the part above.
    function landsUnder(what) {
        const after = what.rows ? queueVM.partRowsAfterMove(what.rows, what.to)
                                : queueVM.partRowsAfterInsert(what.count, what.to)
        const first = after[headings.indexOf(what.row)]
        return first > 0 && first <= what.to
    }

    ViewHeader {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        sideMargin: root.sideMargin
        title: root.showingHistory ? "History" : "Queue"
        subtitle: root.showingHistory
                  ? Fmt.count(table.count, "track") + " played"
                  : (table.count > 0
                     ? Fmt.count(table.count, "track") + " queued"
                       + " · " + Fmt.longDuration(queueVM.totalDuration) + " left"
                     : "Nothing queued")

        C.SegmentedButton {
            id: toggle
            model: ["Queue", "History"]
            // Not a binding: the control goes back to one after every click.
            value: "Queue"
        }

        C.Button {
            id: clearButton
            objectName: "clearQueue"
            text: root.compact ? "" : "Clear"
            iconName: "trash"
            Accessible.role: Accessible.Button
            Accessible.name: "Clear the queue"
            flat: true
            visible: !root.showingHistory && table.count > 0
            // With nothing up next the two would be the same thing.
            onClicked: queueVM.upNextCount > 0 ? clearMenu.open() : confirmClear.open()
        }
    }

    TrackTable {
        id: table
        anchors.top: header.bottom
        anchors.topMargin: theme.metrics.spacingSmall
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        sideMargin: root.sideMargin
        docked: root.docked

        sourceType: root.showingHistory ? "history" : "queue"
        mode: root.showingHistory ? "history" : "queue"
        listVM: root.activeVM
        active: root.active
        // One layout for both: the same rows and the same geometry. Only the
        // row number differs, and that is not part of a column layout.
        columnLayout: root.columnLayouts ? root.columnLayouts.queue : null
        showIndex: !root.showingHistory
        // History is a record of what happened; there is no order in it to
        // change. The queue's numbers double as grab handles.
        reorderable: !root.showingHistory
        emptyText: root.showingHistory
                   ? "Nothing played yet"
                   : "Your queue is empty — find something in Search or Library"
        listFooter: root.showingHistory || count === 0 ? null : ending
        gapsFor: move => root.headingsFor(move).filter(row => row > 0)
        takesTracks: !root.showingHistory
        landsUnderGap: what => root.landsUnder(what)
        // Tracks from elsewhere go to Up next, wherever they are let go.
        insertRowFor: row => queueVM.insertRowFor(row)
        insertHint: "Add to Up next"
        onGenerateBackingRequested: function (ids) { root.generateBackingRequested(ids) }
        onEditTrackRequested: function (id) { root.editTrackRequested(id) }
        onCopied: toast.show("Copied to clipboard", false)
    }

    RowDivider {
        objectName: "upNextDivider"
        table: table
        row: 1
        text: "Up next"
        shown: root.headings[0] > 0
    }

    RowDivider {
        objectName: "restDivider"
        table: table
        row: root.headings[1]
        text: queueVM.collectionName !== "" ? "Next from " + queueVM.collectionName : "Next"
        shown: root.headings[1] > 0
    }

    RowDivider {
        objectName: "similarDivider"
        table: table
        row: root.headings[2]
        text: queueVM.similarTo !== "" ? "Similar to " + queueVM.similarTo : "Similar songs"
        shown: root.headings[2] > 0
    }

    Component {
        id: ending
        Item {
            objectName: "queueEnd"
            width: table.width
            height: Math.max(44, end.height + 2 * theme.metrics.spacingSmall)
            // The list moves this at once, and the rows take a moment to clear
            // the space it moves into.
            readonly property real place: table.footerY
            onPlaceChanged: appear.restart()

            NumberAnimation on opacity {
                id: appear
                from: 0
                to: 1
                duration: theme.motion.duration
                easing.type: Easing.InCubic
            }

            Grid {
                id: end
                anchors.centerIn: parent
                columns: root.compact || !autoplay.visible ? 1 : 2
                columnSpacing: theme.metrics.spacingLarge
                horizontalItemAlignment: Grid.AlignHCenter
                verticalItemAlignment: Grid.AlignVCenter

                C.Label {
                    objectName: "queueEnding"
                    text: ({ stop: playerVM.autoplay ? "No more similar songs" : "Ends here",
                             repeat: "Then starts again",
                             reshuffle: "Then reshuffles and starts again",
                             similar: queueVM.similarCount > 0 ? "Then more similar songs"
                                                               : "Then similar songs" })[queueVM.ending]
                    textStyle: "fine"
                }
                // Here, because this is where the question comes up. Not while
                // repeat is on: that wins, and the switch would do nothing.
                C.Switch {
                    id: autoplay
                    objectName: "queueAutoplay"
                    visible: playerVM.repeatMode === "off"
                    text: "Autoplay"
                    checked: playerVM.autoplay
                    Accessible.name: text
                    Accessible.description: "Plays similar songs from your library when the queue ends"
                    onEdited: value => playerVM.autoplay = value
                }
            }
        }
    }

    // A track finishing takes row 0 out of the queue, and that is a removal the
    // table would otherwise animate like any other. It is not one: nobody threw
    // it out, it simply played. Naming it here is what lets the table leave it
    // alone — see `markAdvanceRemoved`.
    //
    // Bound to queueVM rather than activeVM on purpose. History gains rows as
    // playback advances, it does not lose them, so there is nothing here for it.
    Connections {
        target: queueVM
        function onAdvance_removed(uid) {
            table.markAdvanceRemoved(uid)
        }
    }

    S.Menu {
        id: clearMenu
        objectName: "clearMenu"
        parent: clearButton
        x: parent.width - width
        y: parent.height + theme.metrics.spacingTiny
        transformOrigin: Item.TopRight

        ActionMenuItem {
            text: "Clear Up next"
            iconName: "queue"
            onTriggered: queueVM.clearUpNext()
        }
        ActionMenuItem {
            text: "Clear everything"
            iconName: "trash"
            styleName: "dangerMenuItem"
            onTriggered: confirmClear.open()
        }
    }

    ConfirmDialog {
        id: confirmClear
        title: "Clear the queue?"
        body: "Playback stops and every queued track is removed. "
              + "Your library is not affected."
        confirmText: "Clear queue"
        // One reset, not a row at a time: removing them one by one would have
        // the list animate every departure separately — see TrackTable's
        // `remove` transition.
        onConfirmed: {
            playerVM.stop_player()
            queueVM.clearAll()
        }
    }

    Toast { id: toast }
}
