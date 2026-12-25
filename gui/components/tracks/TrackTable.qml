import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import QtQuick.Dialogs
import App
import "TrackColumns.js" as Catalog
import "../artwork"
import "../controls"
import "../dialogs"
import "../library"
import "../playback"

// The workhorse: one track list used by the queue, history, search results,
// playlists, and the library browser.
//
// Selection is keyed on `uid` (the per-row instance id), never `trackId` — the
// same track can legitimately appear twice in a queue. Row identity is read
// through the model's uidAt/trackIdAt slots so no Qt role numbers appear here.
//
// Columns come from `columnLayout`, a TrackColumnLayout profile. The row is
// three regions and only the middle one is column-managed:
//
//   |<-side->|  LEAD  |             FLEX              | TRAIL |<-side->|
//   |        |[num]art| title | col | col | …         | more  |        |
//
// `leadWidth` and `trailWidth` below are the single definition of the two fixed
// regions. The header reads the same two properties, which is what keeps its
// cells over the row's cells — neither computes its own geometry.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // "queue" | "history" | "search" | "playlist" | "library"
    property string mode: "library"
    property var listVM: null
    property bool active: false
    // Set when the list is in a dock panel of its own. See TrackSelection.
    property bool docked: false
    property bool gridMode: false
    property bool gridAvailable: false
    property int tileSize: 200
    readonly property var songGrid: songGridLoader.item
    readonly property int artworkSize: Math.min(42, Math.max(24, rowHeight - 12))

    property bool showIndex: false
    // Rows can be dragged by their number: up and down to reorder the list,
    // right to throw them out of it. The queue and playlists — the two lists
    // with an order worth changing, which a search result is not. The model has
    // to expose moveRows(rows, to) and removeAtRows(rows); both are looked for
    // by name before the gesture commits, so a list that offers only the first
    // reorders and quietly declines to remove.
    property bool reorderable: false
    // Whether rows carry their track's artwork. An album page turns it off: it
    // is one record under one cover, and repeating that cover down every row
    // says nothing the hero has not already said. Turning it off also takes the
    // row's play button with it, since that button *is* the artwork — so the
    // number slot grows one in its place. See `numberSlot.playAction`.
    property bool showArt: true
    property bool sourceMode: false
    property int rowHeight: 58
    property int sideMargin: theme.metrics.spacingLarge

    // The column profile this list draws with. Without one the list still
    // works — it just shows title and artist and no header.
    property var columnLayout: null

    // Click-to-sort on the column header. Handed straight to it — see
    // TrackColumnHeader. Left empty, the headers do not sort: most lists here
    // have an order of their own (the queue, a playlist) or one decided
    // elsewhere (search relevance).
    property var sortDirections: ({})
    property string sortField: ""
    property bool sortAscending: false
    signal sortRequested(string field, bool ascending)

    // Which action the STATUS column offers, if the profile has one:
    // "source" (download a row a plugin source answered with) | "import" (stash or download a
    // candidate) | "" (no status column here).
    property string statusMode: ""

    // Optional content that scrolls above the first row rather than sitting in
    // a separate pane above the list. The Library page puts its whole overview
    // in here, so reading down the tracks reclaims the space it occupies.
    property Component listHeader: null

    // And content that scrolls below the last row: the place for "there is
    // more where this came from", which only means something once the rows
    // above it have been read. A plugin source's page asks for its next page
    // of rows from here.
    property Component listFooter: null

    property alias selectedIds: selection.selectedIds
    // uid -> selected (1), joined above (2), joined below (4). Built alongside
    // the sidebar's existing selection walk, only on selection/order changes.
    // Delegates read one cached value; scrolling makes no neighbour queries.
    property var _selectionShapes: ({})
    property alias selectionAnchor: selection.anchor
    readonly property var deselectTimer: selection.deselectTimer
    property string activationAction: "play"
    // Whether playing a row plays this list from there on. For a list somebody
    // plays through, such as an album. A search result is played by itself.
    property bool playsAsCollection: false
    property string sourceType: ""
    property int sourceId: -1

    LibrarySelection { id: selection; model: root.listVM }
    // Snapshots taken at popup time, so a menu item acts on what was selected
    // when it opened rather than on whatever the list looks like by the time
    // it is triggered.
    property var _menuTrackIds: []
    property var _menuRows: []
    property int _menuUid: -1
    property int _menuTrackId: -1
    property int _menuRow: -1
    property string _menuTitle: ""
    // The whole source row behind the right-clicked row, fetched when
    // Import local file… is chosen and held for as long as its file dialog is
    // up — which outlives the menu, and outlives `_menuUid` pointing at it.
    property var _importMeta: null

    // Rows that just arrived, wearing the flash — see `revealAdded`. Keyed by
    // uid for the same reason `selectedIds` is: a row taken out of the list
    // mid-flash must not hand its wash to whatever slides up into its index.
    // Reassigned rather than mutated, because QML does not see a Set change
    // under it (see `clearSelection`).
    property var _flashUids: new Set()
    // How bright the flash is right now, for every flashing row at once. One
    // animation rather than one per delegate, so a row recycled into view
    // halfway through picks up the level already in force instead of starting
    // its own fade from full.
    property real _flashLevel: 0

    // Rows leaving because playback moved past them rather than because anyone
    // took them out — see `markAdvanceRemoved` and the `remove` transition.
    // Keyed by uid for the reason `_flashUids` is, and for one more: the row is
    // named before it goes, so by the time the transition asks, its index means
    // someone else.
    property var _advanceUids: new Set()

    /* uid -> how far right the hand had pulled it, for rows that have just been
     * thrown out by their grip and are riding their exit.
     *
     * The exit throws a row off the right-hand edge from wherever it happens to
     * be, so holding the offset is the whole of what makes a pulled row carry
     * on from the hand rather than snapping back to the left to start again.
     * Keyed by uid for the reason `_advanceUids` is — the row is out of the
     * model by the time anything reads this, so its index means someone else.
     *
     * See `_flingOff`, which fills it, and `dismissForget`, which empties it.
     */
    property var _dismissedShift: ({})

    signal rowActivated(int row, int trackId)

    // Raised by the context menu. The page decides where that goes — this
    // component knows about track lists, not about navigation.
    signal generateBackingRequested(var trackIds)
    signal editTrackRequested(int trackId)
    // A row has been queued for import and the import list is worth looking at.
    // Where that list lives is the page's business, not this component's.
    signal importPageRequested()
    // A copy happened and it left no visible trace. This component has no Toast,
    // so the page it sits on owns the confirmation. `text` is what was copied.
    signal copied(string text)
    // An artist row was activated. Only a search in "best" or "artists" mode
    // ever produces one; every other list is tracks throughout and never raises
    // this. Where it goes is the page's business — see the note on
    // generateBackingRequested.
    signal artistActivated(int artistId)

    // And an album row, which only a search for albums produces.
    signal albumActivated(int albumId)

    // And a playlist row, likewise.
    signal playlistActivated(int playlistId)

    // Read the active presentation: Qt reports no ListView items while its
    // delegate is disabled. Both counts notify without walking the model.
    readonly property int count: gridMode && songGrid ? songGrid.count : list.count

    // ------------------------------------------------------------- geometry

    // The two fixed regions either side of the columns. Read by the header as
    // well as the rows, so they cannot disagree.
    //
    // Too narrow for all of it, a list keeps what tells its rows apart. Numbers beside
    // artwork go, unless they are what a row is dragged by, and so does the room for the
    // button that opens a row's menu, which a right click does too.
    readonly property bool narrow: list.width < 300
    readonly property bool numbered: showIndex && (!narrow || reorderable || !showArt)
    readonly property int leadWidth: (numbered ? Catalog.NUM_W + theme.metrics.spacing : 0)
                                     + (showArt ? artworkSize + theme.metrics.spacing : 0)
    readonly property int trailWidth: narrow ? 0 : Catalog.MORE_W + theme.metrics.spacing

    // What is left for the columns and the gaps between them. The gaps depend
    // on how many columns end up rendered, which is what the layout is
    // deciding, so it subtracts those itself.
    readonly property real _rawBudget:
        list.width - 2 * sideMargin - leadWidth - trailWidth

    function _pushBudget() {
        if (columnLayout)
            columnLayout.setBudget(_rawBudget, theme.metrics.spacing);
    }

    // Width alone is not enough to drive this: the queue flips `showIndex`
    // between queue and history, and Browse swaps the whole layout object
    // between the library search and a source page — both change the budget without the list
    // ever changing width.
    on_RawBudgetChanged: _pushBudget()
    onColumnLayoutChanged: _pushBudget()

    readonly property int columnHeaderHeight: !gridMode && columnLayout && list.count > 0 ? 24 : 0

    // The Library puts its whole overview in `listHeader`, and a column header
    // pinned above that would sit on top of a hero panel. There it rides the
    // overview down and sticks at the top instead; everywhere else there is
    // nothing to ride and it simply docks.
    readonly property bool _sticky: listHeader !== null

    // Viewport y of the band reserved for the header. A ListView header lives
    // at negative content coordinates — that is what originY records — so its
    // bottom edge is at originY + height - contentY, and the reserved band
    // starts one header-height above that. Clamped at 0, it pins.
    readonly property real _headerY: _sticky && list.headerItem
        ? Math.max(0, list.originY + list.headerItem.height
                      - columnHeaderHeight - list.contentY)
        : 0

    // ------------------------------------------------------------ reordering
    //
    // Dragging a row by its grip does not touch the model. Every row offsets
    // itself from the slot the view gave it, so the whole gesture is arithmetic
    // on a few numbers, and one moveRows() commits at the end — by which point
    // the rows are already sitting where the model is about to put them, so the
    // handover is invisible.
    //
    // Committing as the pointer crossed each row would be the obvious
    // alternative and is the wrong trade: every move runs a queue mutation and
    // a full re-read of the id vector, so passing ten rows with three selected
    // would be thirty of them.

    // Source rows, ascending. Empty when nothing is being dragged.
    property var _dragRows: []
    // The row whose grip was grabbed, and where that row sits inside _dragRows.
    property int _dragAnchor: -1
    property int _anchorK: 0
    // The pointer, in screen coordinates. The grip's MouseArea rides the row it
    // is shifting, so a local delta would feed back into itself: move the row
    // down by d and a stationary pointer reports mouse.y - d, which reads as
    // the drag stalling. Global coordinates are the fixed frame it needs — and
    // they cost nothing, because mouse.y compensates for the shift exactly, so
    // mapToGlobal of it is stable.
    property real _dragPressY: 0
    property real _dragPointerY: 0
    property real _dragContentY0: 0
    // The same pair on the other axis, for the dismiss gesture below. Global
    // for the same reason, and now doubly so: the grip rides `rowCard`, which
    // is the item the horizontal offset is applied to.
    property real _dragPressX: 0
    property real _dragPointerX: 0

    /* Which of the two things this drag turned out to be.
     *
     * The grip does two jobs and a drag may only ever be doing one of them. The
     * choice is read off the first few pixels of movement and then fixed for as
     * long as the button is down: a drag reorders or it removes, never both and
     * never one after the other. Letting go and grabbing again is what changes
     * its mind.
     *
     * Everything downstream keys off this rather than off the two axes, so a
     * reorder carries no sideways offset at all and a removal displaces nothing
     * — neither has to be talked out of the other's half of the gesture.
     */
    property string _dragMode: ""            // "reorder" | "dismiss" | ""
    readonly property bool _reordering: _dragMode === "reorder"
    readonly property bool _dismissing: _dragMode === "dismiss"

    // The release glide is in flight: the block animates to its slot rather
    // than following a pointer that has let go.
    property bool _dropping: false
    // The other one: a pull that did not go far enough, returning to its row.
    property bool _springing: false
    // Either. The pointer is gone and the gesture is finishing itself.
    readonly property bool _releasing: _dropping || _springing
    // The window in which the model takes over from the offsets. Every Behavior
    // is off inside it, and the view's own move transitions are held to zero, so
    // the swap does not animate a move that has already visually happened.
    property bool _committing: false

    readonly property bool _dragging: _dragRows.length > 0

    // How far the anchor has travelled from its own slot. Scrolling moves the
    // slot rather than the offset, so folding contentY in here is what lets the
    // edge auto-scroll below work without anyone writing to _dragPointerY.
    readonly property real _dragY:
        (_dragPointerY - _dragPressY) + (list.contentY - _dragContentY0)

    /* The first row this list will let anything be moved to, or picked up from.
     *
     * The playing track is queue row 0, and "queue[0] is what is playing" is an
     * invariant the backend and the player bar both read
     * off the same index. So it is not a drop target and nothing may land on it.
     *
     * That is a rule about the queue and no other list. A playlist row has no
     * positional invariant to protect — playing a playlist copies its ids into
     * the queue, and the two go their own way from there — so every row of one
     * is fair game, including whichever happens to be playing.
     *
     * `numberSlot.canDrag` reads this too, so the row that may not be landed on
     * is exactly the row that offers no grip. One rule, asked twice.
     */
    readonly property int _minDropRow:
        (mode === "queue" && playerVM.has_current_track) ? 1 : 0
    readonly property int _maxDropRow:
        Math.max(_minDropRow, list.count - _dragRows.length)

    // Where the anchor was drawn when it was grabbed. The anchor and not the head
    // of the block, because it is the row under the hand: a gap inside the block
    // closes once it is moved, and that must not pull the anchor away.
    readonly property real _dragHome:
        _dragAnchor * rowHeight + _gapsAbove(_gaps, _dragAnchor)

    // And where it would come to rest with the head of the block let go at *to*.
    function _landing(to) {
        var gaps = gapsFor ? gapsFor({ rows: _dragRows, to: to }) : []
        return (to + _anchorK) * rowHeight + _gapsAbove(gaps, to + _anchorK)
    }

    // _dragY, bounded to the travel that keeps the block inside the list, so it
    // meets resistance at either end instead of sliding off one.
    readonly property real _dragYClamped: {
        if (!_dragging)
            return 0
        return Math.max(_landing(_minDropRow) - _dragHome,
                        Math.min(_landing(_maxDropRow) - _dragHome, _dragY))
    }

    // Where the head of the block lands, indexed against the list with the
    // block already taken out — the space moveRows() reads its argument in, and
    // the only one that stays unambiguous when the selection straddles the drop
    // point.
    //
    // Math.round is what moves the neighbours: crossing a row's midpoint bumps
    // this by one, and every row it passed flips its offset by a whole rowHeight.
    // Gaps only ever push a landing further down, so the nearest one is that row
    // or one shortly before it.
    readonly property int _dropDest: {
        if (!_dragging)
            return -1
        var top = _dragHome + _dragYClamped
        var to = Math.max(_minDropRow, Math.min(_maxDropRow,
                     Math.round(top / rowHeight) - _anchorK))
        while (to > _minDropRow && top - _landing(to - 1) < _landing(to) - top)
            to--
        return to
    }

    // ------------------------------------------------------ between the rows
    //
    // Gaps, for headings to lie in. This table draws no heading itself: see
    // RowDivider.qml.
    //
    // The list underneath knows nothing about them. To the ListView, and to all
    // the arithmetic in this file, row n is n row heights below startOf(list).
    // Each row is then drawn lower by the gaps above it, through the same offset
    // that a drag moves it with. Rows of different heights would be the obvious
    // alternative, but a ListView only guesses where those are while they are off
    // screen, and it has no transition for a gap that opens or closes.

    // Which rows have a gap above them, in ascending order. A function, because a
    // drag has to know it for places the block has not been put down in: it is
    // given what moveRows() would be, or null for the list as it stands. Unset in
    // a list without gaps, which is every list but the queue.
    property var gapsFor: null
    property int gapHeight: 40

    readonly property var _gaps: gapsFor ? gapsFor(null) : []
    readonly property var _shownGaps: gapsFor && pendingMove ? gapsFor(pendingMove) : _gaps

    function _gapsAbove(gaps, row) {
        var above = 0
        while (above < gaps.length && gaps[above] <= row)
            above++
        return above * gapHeight
    }
    // How much lower than its place in the list a row is drawn, for whatever has
    // to line up with it.
    function gapsAbove(row) { return _gapsAbove(_shownGaps, row) }
    // All of them together. Never less than before a drag while it lasts: the end
    // of the list must not move while a hand is reaching for it.
    readonly property real gapSpace: Math.max(_gaps.length, _shownGaps.length) * gapHeight
    // Where the footer is, for one that wants to know when it moves.
    readonly property real footerY: list.footerItem ? list.footerItem.y + gapSpace : 0

    // The rows' own coordinates. Anything in here scrolls with them.
    readonly property Item rowLayer: list.contentItem
    // The object drawing a row, or null when it is too far off screen for one.
    function rowItem(row) { return list.itemAtIndex(row) }
    // Those objects may now be drawing other rows.
    signal scrolled()
    // Rows came, went or moved, and the rest are on their way to where they go.
    signal arranged()
    // The reorder in progress, as moveRows() would be given it if the hand let
    // go now, and null while there is none.
    readonly property var pendingMove:
        _reordering ? ({ rows: _dragRows, to: _dropDest }) : null

    // --------------------------------------------------------------- dismiss
    //
    // The same grip, pulled the other way. A block pulled to the right is thrown
    // out of the queue rather than moved within it, which puts a second removal
    // on the gesture the hand is already making — the only other one is a
    // context menu.
    //
    // Nothing here displaces a row, because a drag in this mode is not a
    // reorder: the block slides out of its own slots and the rest of the list
    // sits still. That is what lets the release be an ordinary removal rather
    // than a handover — see `_flingOff`.
    //
    // The pull has two regimes and one boundary between them. Short of the
    // boundary the card meets a resistance that grows until it will not come
    // any further; past it the card snaps across and tracks the pointer
    // exactly, which is the gesture saying it has changed meaning. The boundary
    // is symmetric: coming back over it puts the resistance back, from wherever
    // the pointer now is, and a release there removes nothing.

    // A pull is never perfectly horizontal either, and the first few pixels of
    // one should not have the card twitching out of its row.
    readonly property real _dismissSlack: 6
    // The furthest a resisted pull ever reaches.
    readonly property real _dismissTravel: 44
    // The pointer travel that snaps it over. The gap between this and the
    // travel above is the size of the snap, and the snap is what has to be
    // unmistakable — it is the whole of the warning that a release now removes.
    readonly property real _dismissThreshold: 110

    readonly property real _dragX: _dismissing
        ? Math.max(0, (_dragPointerX - _dragPressX) - _dismissSlack)
        : 0

    // A quadratic that arrives at `_dismissTravel` with zero slope exactly at
    // the threshold: the card starts out following the pointer at about 0.8 of
    // its speed, is progressively held back, and stops dead where the snap is.
    readonly property real _dragXResisted: {
        var u = Math.min(1, _dragX / _dismissThreshold)
        return _dismissTravel * u * (2 - u)
    }

    readonly property bool _dismissArmed: _dismissing && _dragX >= _dismissThreshold

    /* How far across the two regimes the card currently is, and the reason the
     * snap can be eased without the tracking that follows it being eased too.
     *
     * A Behavior on the card's own offset would smooth every pointer move, and
     * "follows the mouse exactly" is the requirement. So the easing lives here,
     * on one number, and the offset below is an unbuffered function of it: at 1
     * the resisted term is pinned at its maximum and the offset is `_dragX`
     * itself, with nothing between the hand and the card.
     */
    property real _snap: _dismissArmed ? 1 : 0
    Behavior on _snap {
        NumberAnimation { duration: theme.motion.durationFast; easing.type: theme.motion.easing }
    }

    readonly property real _dragXOffset:
        _dragXResisted + _snap * (_dragX - _dragXResisted)

    /* The spring back from a pull that did not go far enough.
     *
     * An explicit animation rather than a Behavior on the card, and that is the
     * whole point of it. A Behavior would have to be switched on at the moment
     * the target changes, and both would be reading the same flag in the same
     * change propagation — QML does not order those two, so the card would
     * sometimes be written before the Behavior was armed and blink home instead
     * of gliding. Driving one number here leaves nothing to race.
     */
    property real _springX: 0
    NumberAnimation {
        id: springBack
        target: root
        property: "_springX"
        to: 0
        duration: theme.motion.duration
        easing.type: theme.motion.easing
        // The drag is not over until the card is home. Clearing it any earlier
        // would drop `_dragRows` out from under `_cardShiftFor` mid-glide.
        onFinished: {
            root._springing = false
            root._clearDrag()
        }
    }

    // The horizontal offset for one row. Pointer-driven while the pull is on,
    // animation-driven while it springs back, and nothing at all in the other
    // mode — a reorder never moves a card sideways.
    function _cardShiftFor(index) {
        if (!_dismissing || _dragRows.indexOf(index) < 0)
            return 0
        return _springing ? _springX : _dragXOffset
    }

    // The row number a row would have if the hand let go now, and its own when
    // there is no reorder.
    function _slotOf(index) {
        // A removal is not a reorder, so it moves nothing vertically: the block
        // stays on its own rows and the rest of the list sits still.
        if (!_reordering)
            return index

        var m = _dragRows.length
        var k = _dragRows.indexOf(index)
        if (k >= 0)
            return _dropDest + k

        // Everything else is displaced by wherever it ends up once the block is
        // lifted out and put back. Counting the block rows above it first is
        // what gets a straddling selection right — without that, rows on the
        // far side of the drop point land one out.
        var above = 0
        for (var i = 0; i < m; i++)
            if (_dragRows[i] < index)
                above++
        var rest = index - above
        return rest < _dropDest ? rest : rest + m
    }

    // How far a row is drawn from the place the view gave it: the gaps above it,
    // and mid-drag the rows it has made way for. A plain function rather than a
    // property because it is per-row; called from a binding it still captures
    // what it reads, the same way cellText() does.
    function _shiftFor(index) {
        // A member of the block. On the way down it heads for its final slot;
        // under the pointer it stacks around the anchor and travels with it, and
        // that gathering is what makes three scattered rows read as one object
        // rather than three.
        var slot = _slotOf(index)
        if (_reordering && !_dropping && _dragRows.indexOf(index) >= 0) {
            var anchor = _slotOf(_dragAnchor)
            return _dragHome + _dragYClamped - index * rowHeight
                 + (slot - anchor) * rowHeight + gapsAbove(slot) - gapsAbove(anchor)
        }
        return (slot - index) * rowHeight + gapsAbove(slot)
    }

    // A row's selection shape as it is drawn. The two sides of a gap are not
    // joined, whatever is selected: each has round corners of its own.
    function _shapeOf(uid, index) {
        var shape = sweep ? _sweptShape(index) : _selectionShapes[uid] || 0
        if (shape > 1 && _shownGaps.length > 0) {
            var slot = _slotOf(index)
            if (_shownGaps.indexOf(slot) >= 0)
                shape &= ~2
            if (_shownGaps.indexOf(slot + 1) >= 0)
                shape &= ~4
        }
        return shape
    }

    // -------------------------------------------------------------- sweeping
    //
    // Dragging up or down over the rows selects them. See TrackGestures, which has the
    // hand. The table draws what is swept, and the model is told once it is let go:
    // writing a selection takes longer the longer the list is, and far too long to do
    // for every row that is crossed.

    // The rows from the one the drag began on to the one it has come to, and with Ctrl
    // the rows that were selected before. Null when nothing is being swept.
    property var sweep: null                // { from, to, kept }

    // Where the first row of a view is, in the view's own coordinates. At 0 until a row
    // above the ones on screen comes or goes: a ListView leaves those where they are then,
    // and lets the list begin somewhere else. A header is above the first row.
    function startOf(view) { return view.originY + (view.headerItem ? view.headerItem.height : 0) }

    // Where the first row can be on screen, below a header that is pinned there.
    readonly property real rowsTop: _sticky ? _headerY + columnHeaderHeight : 0

    // The row drawn at *y* of the list on screen. -1 on a heading and off either end.
    function rowAt(y) {
        const at = y + list.contentY - startOf(list)
        let above = 0
        while (above < _shownGaps.length
               && at >= _shownGaps[above] * rowHeight + (above + 1) * gapHeight)
            above++
        const row = Math.floor((at - above * gapHeight) / rowHeight)
        return row < 0 || row >= list.count || row >= _shownGaps[above] ? -1 : row
    }

    function startSweep(row, adds) {
        sweep = { from: row, to: row, kept: adds ? new Set(selectedRows()) : null }
    }
    // Off the rows it is the nearest one, and on a heading the last one before it.
    function sweepTo(y) {
        const down = y + list.contentY - startOf(list) >= sweep.from * rowHeight + gapsAbove(sweep.from)
        let row = rowAt(y)
        if (row < 0) {
            const near = rowAt(down ? y - gapHeight : y + gapHeight)
            row = near >= 0 ? near : down ? list.count - 1 : 0
        }
        if (row !== sweep.to) sweep = { from: sweep.from, to: row, kept: sweep.kept }
    }
    function finishSweep() {
        selection.selectRows(sweep.from, sweep.to, !!sweep.kept)
        if (active) TrackSelection.use(root)
        // Only now, so that no row is drawn without either.
        sweep = null
    }
    function _sweptShape(index) {
        const first = Math.min(sweep.from, sweep.to), last = Math.max(sweep.from, sweep.to)
        const has = row => row >= first && row <= last || !!sweep.kept && sweep.kept.has(row)
        return has(index) ? 1 | (has(index - 1) ? 2 : 0) | (has(index + 1) ? 4 : 0) : 0
    }

    // -------------------------------------------------------------- carrying
    //
    // Dragging sideways picks tracks up, to be put down in the queue or a playlist. See
    // TrackDrag, which has them. The list they are from dims them.

    // A hand has begun to sweep or to carry. What was about to happen here no longer is.
    function takeHold() {
        revealScroll.stop()
        deselectTimer.stop()
    }
    function isSelected(row) { return selectedIds.has(listVM.uidAt(row)) }

    // What a drag from *row* picks up, in the order of the list: the selection if that row
    // is in it. Only what is in the library, and null when nothing is.
    function carryFrom(row) {
        const rows = (isSelected(row) ? selectedRows() : [row]).filter(at => listVM.trackIdAt(at) > 0)
        if (rows.length === 0) return null
        const ids = rows.map(at => listVM.trackIdAt(at))
        // The one in the hand and those nearest to it, which are likely to be on screen. A
        // row that is not has nothing to read these from.
        const near = rows.slice().sort((a, b) => Math.abs(a - row) - Math.abs(b - row)).slice(0, 3)
        return {
            table: root, order: _order,
            uids: rows.map(at => listVM.uidAt(at)), trackIds: ids, entries: entriesFor(ids),
            covers: near.map(at => {
                const drawn = (gridMode ? songGrid : list).itemAtIndex(at)
                return { hash: String(drawn?.coverHash || ""), title: String(drawn?.title || "") }
            })
        }
    }
    readonly property var _carried: TrackDrag.carried?.table === root ? new Set(TrackDrag.carried.uids) : null
    // How faint a track is drawn while it is in the hand.
    function presence(uid) { return _carried?.has(uid) ? 0.45 : 1 }

    // --------------------------------------------------------- putting them down
    //
    // Between the rows, where a line shows it. Tracks that are from this very list move, and
    // any others are added.

    // Whether tracks can be put down here. The model has insertEntriesAt(entries, to) and
    // moveRows(rows, to) then.
    property bool takesTracks: false
    // For a list with gaps. Where tracks go to a row that has one above it, they can go under
    // its heading or above that, and this says whether it is under. It is given
    // { row, rows, to } for ones that move and { row, count, to } for others, with `rows`,
    // `count` and `to` as the model's partRowsAfterMove() and partRowsAfterInsert() have them.
    property var landsUnderGap: null
    // For a list that does not take tracks from elsewhere at every row: a function from the row
    // they are held at to the one they go to, which is that one or one further up. The part
    // they go to is tinted then. Once the place is out of view, a label says insertHint.
    property var insertRowFor: null
    property string insertHint: ""
    // Some of them were in the list already. A track counts once.
    signal tracksSkipped(int added, int asked)

    // Which order of tracks this is, in whatever panel, or "" for one that is nobody's to
    // change. Known by this and not by the table, which can show another by the time that
    // tracks from it are put down.
    readonly property string _order: mode === "queue" ? "queue"
                                   : mode === "playlist" && sourceId >= 0 ? "playlist " + sourceId : ""
    // Goes up when rows come, go or move.
    property int _revision: 0
    // The rows of what is carried, if they are this list's own. Only those that can move, and
    // that are still here. Null for tracks from anywhere else.
    readonly property var _ownRows: {
        const what = takesTracks ? TrackDrag.carried : null
        if (!what || !_order || what.order !== _order) return null
        _revision
        const uids = new Set(what.uids), rows = [], count = listVM.rowCount()
        for (let row = _minDropRow; row < count; row++)
            if (uids.has(listVM.uidAt(row))) rows.push(row)
        return rows
    }

    // The row they are held at, which is the count for the end. -1 while they are not above
    // this list.
    readonly property int _heldRow: {
        _revision
        if (!dropPlace.over) return -1
        // The first row whose middle is further down.
        const at = dropPlace.at.y - list.y + list.contentY - startOf(list)
        let above = 0, row = Math.floor(at / rowHeight + 0.5)
        while (above < _gaps.length && row >= _gaps[above]) {
            above++
            row = Math.max(_gaps[above - 1], Math.floor((at - above * gapHeight) / rowHeight + 0.5))
        }
        return Math.max(_minDropRow, Math.min(row, list.count))
    }
    // The row they would be put down before.
    readonly property int dropRow: {
        _revision
        return _heldRow < 0 || _ownRows || !insertRowFor ? _heldRow : insertRowFor(_heldRow)
    }
    readonly property bool _diverted: dropRow < _heldRow
    // Whether that is so far up that it cannot be seen.
    readonly property bool _dropAbove: _diverted && _dropY < list.contentY
    // moveRows() counts without the rows that move.
    readonly property int _moveTo: dropRow - (_ownRows ?? []).filter(row => row < dropRow).length
    // Where in the view the line is.
    readonly property real _dropY: {
        _revision
        if (dropRow < 0) return 0
        const under = !landsUnderGap || _gaps.indexOf(dropRow) < 0 || landsUnderGap(
            _ownRows ? { row: dropRow, rows: _ownRows, to: _moveTo }
                     : { row: dropRow, count: TrackDrag.carried.uids.length, to: dropRow })
        return startOf(list) + dropRow * rowHeight + _gapsAbove(_gaps, under ? dropRow : dropRow - 1)
    }
    function _putDown(carried) {
        if (_ownRows) {
            listVM.moveRows(_ownRows, _moveTo)
            return
        }
        const asked = new Set(carried.trackIds).size
        const added = listVM.insertEntriesAt(carried.entries, dropRow)
        if (added < asked) tracksSkipped(added, asked)
    }

    // The rows a drag by the number of `row` moves: the whole selection when `row`
    // is part of a multi-row one, otherwise just `row`. The playing track is
    // filtered out, so selecting everything and dragging moves what it can
    // rather than refusing.
    function _blockFor(row) {
        if (selectedIds.size <= 1 || !listVM || !selectedIds.has(listVM.uidAt(row)))
            return [row]
        var rows = selectedRows().filter(function (r) { return r >= root._minDropRow })
        return rows.indexOf(row) >= 0 ? rows : [row]
    }

    // `mode` is fixed for the life of the drag — see `_dragMode`. It is decided
    // by the grip, which is the only thing that can see which way the hand went
    // first.
    function _beginDrag(row, globalY, globalX, mode) {
        var block = _blockFor(row)
        _dragMode = mode
        _dragRows = block
        _dragAnchor = row
        _anchorK = block.indexOf(row)
        _dragPressY = globalY
        _dragPointerY = globalY
        _dragPressX = globalX
        _dragPointerX = globalX
        _dragContentY0 = list.contentY
    }

    function _clearDrag() {
        // Stopping the timer is what makes this safe to call while a drop is
        // still gliding: an abandoned drag takes the commit down with it rather
        // than leaving one queued against state that has since been cleared.
        dropTimer.stop()
        springBack.stop()
        _dropping = false
        _springing = false
        _dragMode = ""
        _dragRows = []
        _dragAnchor = -1
        _anchorK = 0
    }

    function _endDrag(commit) {
        if (!_dragging)
            return

        if (_dismissing) {
            // Let go past the boundary, so the gesture was a removal. Below it,
            // the card goes home and nothing else happens — there is no reorder
            // waiting to be committed, because this drag was never one.
            if (commit && _dismissArmed)
                _flingOff()
            else
                _springHome()
            return
        }

        if (!commit) {
            // Offsets fall back to zero with their Behaviors live, so an
            // abandoned drag springs back rather than blinking back.
            _clearDrag()
            return
        }
        _dropping = true
        dropTimer.restart()
    }

    /* Throw the block out, and let the ordinary exit carry it.
     *
     * The removal is sent here and now, exactly as the context menu sends it, so
     * the rows leave through `remove` and the list closes up through
     * `removeDisplaced` — the same departure, from the same two transitions.
     *
     * The one thing the gesture adds is where the rows start from. They are
     * already out to the right, under the hand that threw them, and the exit
     * animates the delegate's own `x` on top of whatever offset they are
     * holding — so it carries on from there instead of yanking them back to the
     * left edge to begin. `_dismissedShift` is what holds that offset once the
     * drag state behind it is gone.
     */
    function _flingOff() {
        var rows = _dragRows
        if (!listVM || typeof listVM.removeAtRows !== "function") {
            _springHome()
            return
        }

        // Read the uids out before the rows go: afterwards there is no row left
        // to read one off. Same reason `advance_removed` is emitted first.
        //
        // Merged rather than replaced, and keyed by uid rather than by row,
        // because both of those stop meaning anything the moment the model
        // changes — and a second throw inside the forget window must not strand
        // the first one mid-flight.
        var held = {}
        for (var key in _dismissedShift)
            held[key] = _dismissedShift[key]
        for (var i = 0; i < rows.length; i++)
            held[listVM.uidAt(rows[i])] = _dragXOffset
        _dismissedShift = held

        _clearDrag()
        listVM.removeAtRows(rows)
        dismissForget.restart()
    }

    // A pull that did not go far enough. The card returns to its row under
    // `springBack`, which clears the drag when it lands.
    function _springHome() {
        // Nothing to glide: a pull inside the dead zone never left the row.
        if (_dragXOffset < 0.5) {
            _clearDrag()
            return
        }
        // Assigned before the flag that makes anything read it, so there is no
        // frame in which the card sees a stale zero and blinks home.
        _springX = _dragXOffset
        _springing = true
        springBack.from = _springX
        springBack.start()
    }

    // The block glides to its slot, and then the model takes over. The two have
    // to be the same picture at the instant of the swap, which is what
    // _committing buys: offsets go to zero and the rows take their real
    // positions with every Behavior off, so nothing animates the same move
    // twice.
    Timer {
        id: dropTimer
        interval: theme.motion.duration
        onTriggered: {
            // Read both out before clearing — they are derived from the drag
            // state and go undefined with it.
            var rows = root._dragRows
            var dest = root._dropDest
            root._committing = true
            root._clearDrag()
            if (root.listVM && typeof root.listVM.moveRows === "function")
                root.listVM.moveRows(rows, dest)
            commitSilence.restart()
        }
    }

    /* How long `_committing` outlives the commit itself.
     *
     * Clearing it on the next line would be enough for the Behaviors, which
     * fire the instant a property changes. It is not enough for the view's
     * `move` transition: the model change is queued and the transition is not
     * built until the next polish, by which point a flag cleared synchronously —
     * or from Qt.callLater, or from a zero-interval Timer, all of which run
     * first — reads false, and the block would spring back to its old slots and
     * glide the same move a second time.
     *
     * So it is measured in frames rather than taste: three at 60Hz, and still
     * far shorter than the gap between a drop and anything else that could
     * reorder this list, since the only other thing that reorders it is a
     * double-click the user has not had time to make.
     */
    Timer {
        id: commitSilence
        interval: 50
        onTriggered: root._committing = false
    }

    // The counterpart of `advanceForget`, and housekeeping for the same reason:
    // a uid is never reused, so a stale entry cannot match a later row. The
    // interval only has to outlast the exit it is holding an offset for.
    Timer {
        id: dismissForget
        interval: theme.motion.durationSlow
        onTriggered: root._dismissedShift = ({})
    }

    // Reaching past the viewport. A queue longer than the window is the normal
    // case, so a drag that cannot leave the visible rows cannot do the job.
    // _dragY already folds contentY in, so the block stays under the cursor
    // while the list moves beneath it.
    //
    // Reordering, sweeping, and tracks that can be put down here. A removal
    // travels sideways and has nowhere further down the list to reach for, so
    // scrolling under one would only drag the queue about while the hand was busy
    // elsewhere.
    Timer {
        id: edgeScroll
        interval: 16
        repeat: true
        running: (root._reordering && !root._releasing || gestures.mode === "sweep" || dropPlace.over)
                 && list.contentHeight > list.height
        onTriggered: {
            var y = root._reordering ? list.mapFromGlobal(0, root._dragPointerY).y
                  : dropPlace.over ? dropPlace.at.y - list.y
                                   : gestures.handY
            var zone = root.rowHeight
            var step = 0
            if (y < zone)
                step = -Math.max(2, (zone - y) / 4)
            else if (y > list.height - zone)
                step = Math.max(2, (y - (list.height - zone)) / 4)
            // The gestures hear nothing of a hand that the desktop has.
            if (step === 0) gestures.startEdge = 0
            if (step === 0 || gestures.mode !== "" && step * gestures.startEdge > 0)
                return
            // Where they go is not further down.
            if (dropPlace.over && root._diverted && step > 0)
                return
            var span = Math.max(0, list.contentHeight - list.height)
            list.contentY = Math.max(list.originY,
                                     Math.min(list.originY + span,
                                              list.contentY + step))
        }
    }

    // ------------------------------------------------------------- selection

    function _syncFromModel() { selection.sync(true) }
    function _resyncSelection() { selection.sync(false) }

    Connections {
        target: root.listVM
        // Not every list is a TrackListModel: the import candidates model has
        // no such signal.
        ignoreUnknownSignals: true
        function onSelectionChanged() { root._resyncSelection() }
        function onModelReset() {
            root._changed()
            root.renewed()
        }
        function onRowsInserted() { root._changed() }
        function onRowsRemoved() { root._changed() }
        // Many at once are as many steps, and reading all rows again takes a while.
        function onRowsMoved() { Qt.callLater(root._changed) }
        function onLayoutChanged() { root.reportSelection() }
    }

    function _changed() {
        _revision++
        reportSelection()
        if (dropPlace.over) Qt.callLater(_lookAgain)
    }
    // The list lays its rows out later than that, and does not always say that it begins
    // somewhere else then. Tracks that are held over it may not move either.
    function _lookAgain() {
        list.forceLayout()
        _revision++
    }

    function selectedTrackIds() {
        if (!listVM)
            return []
        var ids = []
        for (var i = 0; i < listVM.rowCount(); i++) {
            if (selectedIds.has(listVM.uidAt(i))) {
                var tid = listVM.trackIdAt(i)
                if (tid !== undefined && tid !== null && tid > 0)
                    ids.push(tid)
            }
        }
        return ids
    }

    // Row indices of the selection, ascending. The model answers this in one
    // call when it can; ImportViewModel is not a TrackListModel and cannot, so
    // fall back to walking.
    function selectedRows() {
        if (!listVM)
            return []
        if (typeof listVM.selectedRows === "function")
            return listVM.selectedRows()
        var rows = []
        for (var i = 0; i < listVM.rowCount(); i++)
            if (selectedIds.has(listVM.uidAt(i)))
                rows.push(i)
        return rows
    }

    function reportSelection() {
        var shapes = ({})
        var ids = []
        var report = active && TrackSelection.table === root && listVM
        if (listVM && selectedIds.size > 0) {
            var previousRow = -2
            var previousUid = -1
            var n = listVM.rowCount()
            for (var i = 0; i < n; i++) {
                var uid = listVM.uidAt(i)
                if (!selectedIds.has(uid))
                    continue
                var shape = 1
                if (previousRow === i - 1) {
                    shape |= 2
                    shapes[previousUid] |= 4
                }
                shapes[uid] = shape
                previousRow = i
                previousUid = uid
                if (report) {
                    var tid = listVM.trackIdAt(i)
                    if (tid !== undefined && tid !== null && tid > 0)
                        ids.push(tid)
                }
            }
        }
        _selectionShapes = shapes
        if (report)
            sidebarVM.setSelection(ids)
    }

    function _rowOfUid(uid) { return selection.rowOf(uid) }
    function _selectRange(fromUid, toUid) { selection.selectRange(fromUid, toUid) }
    // The click lands first, so taking over the details reports it only once.
    function handleClick(uid, ctrl, shift) {
        selection.click(uid, ctrl, shift)
        if (active) TrackSelection.use(root)
        if (!ctrl && !shift && selectedIds.size === 1) picked(uid)
    }
    function clearSelection() { selection.clear() }
    function prepareActivation(uid) {
        selection.activate(uid)
        if (active) TrackSelection.use(root)
        acted()
    }
    // For going through it row by row. See TrackSelection.
    readonly property string recordKind: "track"
    signal picked(var uid)
    signal acted()
    signal renewed()
    function uidAt(row) { return listVM?.uidAt(row) ?? -1 }
    function rowOfUid(uid) { return _rowOfUid(uid) }
    function recordAt(row) { return Math.max(0, Number(listVM?.trackIdAt(row)) || 0) }
    function choose(uid) {
        const row = _rowOfUid(uid)
        takeHold()
        selection.choose(uid)
        if (active) TrackSelection.use(root)
        if (gridMode && songGrid) return songGrid.positionViewAtIndex(row, GridView.Contain)
        const top = startOf(list) + row * rowHeight + gapsAbove(row)
        const pinned = _sticky ? columnHeaderHeight : 0
        list.contentY = Math.max(top + rowHeight - list.height, Math.min(top - pinned, list.contentY))
    }
    function activateRow(uid, row, trackId) {
        prepareActivation(uid)
        if (activationAction === "edit" && trackId > 0) editTrackRequested(trackId)
        else playRow(row, trackId)
    }
    function entriesFor(ids) {
        return ids.map(function(id) {
            if (root.sourceType === "") return { id: id }
            if (root.sourceId >= 0)
                return { id: id, sourceType: root.sourceType, sourceId: root.sourceId }
            if (["search", "library", "queue", "history", "home"].indexOf(root.sourceType) >= 0)
                return { id: id, sourceType: root.sourceType }
            return { id: id }
        })
    }

    // --------------------------------------------------------------- actions

    // Play these rows and nothing else. In the queue, position is the identity —
    // the same track can sit in it twice — so queue rows go by index and
    // everything else by track id. Either way the tracks move to the front of the
    // queue in the order given; nothing they were sitting behind is disturbed.
    function playRows(rows, trackIds) {
        // Playing is never a deselect, whichever way it was asked for — this
        // also covers the artwork button, which takes its own click and never
        // reaches handleClick.
        deselectTimer.stop()
        if (mode === "queue")
            playerVM.play_queue_rows(rows)
        else if (trackIds.length > 0)
            playerVM.playEntries(root.entriesFor(trackIds))
        rowActivated(rows.length > 0 ? rows[0] : -1,
                     trackIds.length > 0 ? trackIds[0] : -1)
    }

    // The whole list, as the collection being played: a page's own Play and
    // Shuffle buttons. Each names an order, so each sets the shuffle switch.
    function playAll(shuffled) {
        playerVM.playCollection(entriesFor(listVM.trackIds()), -1, shuffled)
    }

    // This list from one of its rows on. It names no order, so it leaves the
    // shuffle switch alone. Every row has to be a track in the library, because
    // trackIds() leaves out one that is not and the rows would no longer match.
    function playFrom(row) {
        deselectTimer.stop()
        playerVM.playCollection(entriesFor(listVM.trackIds()), row, null)
        rowActivated(row, listVM.trackIdAt(row))
    }

    // What a double-click or a row's own play button does.
    function playRow(row, trackId) {
        if (playsAsCollection) playFrom(row)
        else playRows([row], trackId > 0 ? [trackId] : [])
    }

    property string _menuContentType: "track"
    property int _menuContentId: -1

    function openTrackMenu(uid, trackId, row, title, contentType, contentId) {
        deselectTimer.stop()
        prepareActivation(uid)
        _menuUid = uid
        _menuTrackId = trackId
        _menuRow = row
        _menuTitle = title
        _menuContentType = contentType || "track"
        _menuContentId = contentId === undefined ? trackId : contentId
        _menuTrackIds = selectedTrackIds()
        _menuRows = selectedRows()
        _menuActions = listVM && _rowsForMenu().length <= 1
                       ? pluginsVM.actionsFor("track", listVM, uid) : []
        rowMenu.popup()
    }

    // Every menu item acts on the whole selection. Right-clicking outside the
    // selection collapses it to that row first (see openMenu), so the snapshot
    // is already the right answer in both cases; the fallbacks only cover a
    // model that cannot report a selection at all.
    function _idsForMenu() {
        return _menuTrackIds.length > 0 ? _menuTrackIds
                                        : (_menuTrackId > 0 ? [_menuTrackId] : [])
    }

    function _rowsForMenu() {
        return _menuRows.length > 0 ? _menuRows
                                    : (_menuRow >= 0 ? [_menuRow] : [])
    }

    // Where the right-clicked row is by now, or -1 if it has gone. An import can
    // put songs above it while the menu is open.
    function _rowForMenu() {
        return listVM && listVM.uidAt(_menuRow) === _menuUid ? _menuRow : _rowOfUid(_menuUid)
    }

    // Only rows that are actually in the library. Import candidates carry no id
    // until they are stashed, and there is nothing to hang an instrumental on
    // until they are.
    function _libraryIdsForMenu() {
        return _idsForMenu().filter(function (id) { return Number(id) > 0 })
    }

    onListVMChanged: {
        gestures.cancel()
        _syncFromModel()
        list.positionViewAtBeginning()
        _pushVisibleRange()
    }
    // Registering here is what lets Escape and a press on the ambient
    // background reach this list without every view in between forwarding a
    // signal for it. A view change re-evaluates both tables' `active` bindings
    // in no particular order, which TrackSelection allows for.
    onActiveChanged: {
        if (active) TrackSelection.show(root)
        else TrackSelection.hide(root)
    }
    Component.onDestruction: TrackSelection.hide(root)

    onSelectedIdsChanged: {
        reportSelection()
        if (keepPlace) placeMoved()
    }

    // ------------------------------------------------------------ its place
    //
    // Where this list is, for an owner that has to bring it back: a browse
    // panel stepping through its own history, or returning after a restart.
    // Such a list also stays put when its model starts over. Any other view of
    // a model that resets is sent to the top, which is right for a page that
    // was just handed a different artist.

    property bool keepPlace: false
    signal placeMoved()
    property var _wanted: null

    // Positions in track ids, which outlive the rows. Every list that keeps its
    // place holds a track once, so an id says which row.
    function place() {
        return {
            scroll: Math.max(0, Math.round(_wanted ? _wanted.scroll || 0 : list.contentY - list.originY)),
            selected: _wanted && _wanted.selected || selectedTrackIds()
        }
    }
    function returnTo(where) {
        _wanted = where || null
        _settle()
    }
    // The rows may not have been read yet, nor the panel given its size.
    function _settle() {
        if (!_wanted || !listVM || list.count === 0 || list.height <= 0) return
        var where = _wanted
        _wanted = null
        if (where.selected && where.selected.length > 0) {
            var ids = new Set(where.selected)
            var uids = []
            for (var i = 0; i < listVM.rowCount(); i++)
                if (ids.has(listVM.trackIdAt(i))) uids.push(listVM.uidAt(i))
            listVM.setSelectedMultiple(uids)
        }
        list.forceLayout()
        list.contentY = list.originY + Math.max(0,
            Math.min(where.scroll || 0, list.contentHeight - list.height))
    }
    Connections {
        target: root.keepPlace ? root.listVM : null
        ignoreUnknownSignals: true
        function onModelAboutToBeReset() {
            if (!root._wanted && list.count > 0) root._wanted = { scroll: list.contentY - list.originY }
        }
        // The view has its own reset to finish first.
        function onModelReset() { Qt.callLater(root._settle) }
    }

    // Tell the backend which rows are on screen so it can fill in the fields
    // those rows need. Without this, columns stay blank while scrolling — and
    // the backend has no other way to tell the rows the user has landed on from
    // the thousands a scrollbar drag went past, so it reads all of them.
    //
    // Called on every contentY change, and deliberately not throttled. The
    // backend decides "swept past" versus "being read" from how far the range
    // moved between two reports, so dropping samples would make ordinary
    // scrolling look like a jump and defer its data for no reason. Each call is
    // one slot invocation doing set arithmetic — `list.count` is a C++ property
    // read rather than a call into Python, which is what keeps it that cheap.
    function _pushVisibleRange() {
        if (!listVM || typeof listVM.setVisibleRange !== "function")
            return
        var n = root.count
        if (n <= 0)
            return
        // Gaps need no adjusting for. They come to less than the four spare rows it
        // reports at either end.
        var view = gridMode ? songGrid : list
        if (!view)
            return
        var stride = gridMode ? songGrid.cellHeight : rowHeight
        var columns = gridMode ? songGrid.columns : 1
        var top = view.contentY - startOf(view)
        var first = Math.max(0, (Math.floor(top / stride) - 4) * columns)
        var last = Math.min(n - 1, (Math.ceil((top + view.height) / stride) + 4) * columns)
        listVM.setVisibleRange(first, last)
    }

    // Keep the first visible song in view when changing presentation. Only the
    // current presentation creates delegates; selection stays on this owner.
    onGridModeChanged: {
        var row = gridMode ? Math.max(0, Math.floor((list.contentY - startOf(list)) / rowHeight))
                           : songGrid ? Math.max(0, Math.floor((songGrid.contentY - startOf(songGrid)) / songGrid.cellHeight) * songGrid.columns) : 0
        Qt.callLater(function() {
            var view = root.gridMode ? songGrid : list
            if (view && view.count > 0)
                view.positionViewAtIndex(Math.min(row, view.count - 1), GridView.Beginning)
            root._pushVisibleRange()
        })
    }
    onRowHeightChanged: _pushVisibleRange()

    Component.onCompleted: {
        _syncFromModel()
        _pushVisibleRange()
        _settle()
    }

    // ---------------------------------------------------------------- reveal

    /* Point at rows that have just been added to the end of the list.
     *
     * A list that accumulates keeps its scroll position when rows arrive, which
     * is what makes the arrival invisible: the new rows land below the fold and
     * nothing says so. This raises them to the top and washes them in the
     * accent for a moment, so what just came in — and how much of it — is
     * legible without counting.
     *
     * Opt-in. Every other list this component draws either replaces its
     * contents outright or is reordered by the user, and neither wants this;
     * only the caller that knows an append happened calls it.
     */
    function revealAdded(firstRow, count) {
        if (!listVM || count <= 0 || firstRow < 0)
            return
        revealTimer.firstRow = firstRow
        revealTimer.count = count
        revealTimer.restart()
    }

    /* Where the list has to sit for row *firstRow* to read as the top of what
     * just arrived.
     *
     * One row of lead-in, so the last of the old rows stays on screen above the
     * first of the new ones and the seam between them reads.
     *
     * The clamp is what handles a tail too short to lift: when there are not
     * enough rows below to raise these to the top, no scroll position puts them
     * there, so the list goes as far as it can and they stay where they are, at
     * the bottom.
     */
    function _revealTargetY(firstRow) {
        var minY = list.originY
        var maxY = list.originY + list.contentHeight - list.height
        return Math.max(minY, Math.min(root.startOf(list) + (firstRow - 1) * root.rowHeight,
                                       Math.max(minY, maxY)))
    }

    // The work, one frame late. Twice over: `count` is updated the instant the
    // rows are inserted but the ListView does not recompute contentHeight until
    // it next lays out, and the pairing flow raises `importPageRequested` in
    // the same breath as the insert, so the page this list is on may still be
    // fading in when the call arrives.
    Timer {
        id: revealTimer
        interval: 16
        property int firstRow: 0
        property int count: 0
        onTriggered: {
            var last = Math.min(firstRow + count, list.count) - 1
            if (last < firstRow)
                return

            // By uid, not by row: see `_flashUids`.
            var next = new Set()
            for (var row = firstRow; row <= last; row++)
                next.add(root.listVM.uidAt(row))
            root._flashUids = next

            var target = root._revealTargetY(firstRow)

            revealScroll.stop()
            if (Math.abs(target - list.contentY) > 0.5) {
                revealScroll.from = list.contentY
                revealScroll.to = target
                revealScroll.start()
            }

            flashAnim.restart()
        }
    }

    // Glides rather than jumps: the point is to show the user where the list
    // went, which an instant reposition does not. Writing contentY directly is
    // how this file scrolls (see the edge-scroll timer and the origin pin).
    NumberAnimation {
        id: revealScroll
        target: list
        property: "contentY"
        duration: theme.motion.durationSlow
        easing.type: theme.motion.easing
    }

    // Up fast, hold, then a long fade back to nothing. No `from` on either leg:
    // a second import arriving while the first is still fading picks up from
    // wherever the level is rather than snapping to full.
    SequentialAnimation {
        id: flashAnim
        NumberAnimation {
            target: root; property: "_flashLevel"
            to: 1; duration: theme.motion.durationFast
        }
        PauseAnimation { duration: theme.motion.durationSlow }
        NumberAnimation {
            target: root; property: "_flashLevel"
            to: 0; duration: 900
            easing.type: theme.motion.easing
        }
        onFinished: root._flashUids = new Set()
    }

    // --------------------------------------------------- changes out of sight
    //
    // What happens above the rows on screen leaves those where they are. The
    // ListView sees to that itself, but for the two things below.

    /* Rows put down among the ones it keeps ready above the view leave a blank
     * space of their own height behind: it moves the rows before them twice.
     * Adding to the queue does that to anyone who has scrolled past Up next.
     * Without those spare rows it has only to count the new ones, so they are let
     * go until it has.
     */
    property bool _unbuffered: false

    // Whether *row* is on screen, or below. If it is above, the way is clear now.
    function _clearWayTo(row) {
        var there = list.itemAtIndex(row)
        if (!there)
            return false
        if (there.y + rowHeight > list.contentY)
            return true
        _unbuffered = true
        list.forceLayout()
        Qt.callLater(_afterChange)
        return false
    }

    /* And it knows nothing of the gaps. One that opens or closes up there would
     * push every row on screen along by its height. If they would all go the same
     * way, the list is scrolled by that much instead.
     *
     * These are the rows on screen before the change, and where. Null between
     * changes, and empty for one that is not to be hidden.
     */
    property var _onScreen: null

    // Where on screen a row is, or will be once the gaps have opened and closed.
    function _topOf(row) { return row.y + gapsAbove(row.index) - list.contentY }

    function _beforeChange() {
        if (!gapsFor)
            return
        Qt.callLater(_afterChange)
        if (_onScreen)
            return
        _onScreen = []
        // A row that is let go of has been put where it belongs by hand.
        if (_dragging || _committing)
            return
        var rows = list.contentItem.children
        for (var i = 0; i < rows.length; i++) {
            var row = rows[i]
            if (row.rowUid === undefined || row.index < 0 || row._pooled)
                continue
            var top = _topOf(row)
            if (top > -rowHeight && top < list.height)
                _onScreen.push({ row: row, uid: row.rowUid, top: top, gaps: gapsAbove(row.index) })
        }
    }

    function _afterChange() {
        list.forceLayout()
        _unbuffered = false
        _keepStill()
        _onScreen = null
        arranged()
    }

    function _keepStill() {
        var rows = (_onScreen || []).filter(function (was) {
            return was.row.index >= 0 && !was.row._pooled && was.row.rowUid === was.uid
        })
        if (list.moving || rows.every(function (was) {
                return gapsAbove(was.row.index) === was.gaps }))
            return
        var by = _topOf(rows[0].row) - rows[0].top
        var to = list.contentY + by
        if (to < list.originY || to > list.originY + list.contentHeight - list.height
                || rows.some(function (was) {
                    return Math.abs(_topOf(was.row) - was.top - by) > 0.5 }))
            return
        list.contentY = to
        var all = list.contentItem.children
        for (var i = 0; i < all.length; i++)
            if (all[i].rowUid !== undefined)
                all[i].snap()
    }

    Connections {
        target: root.listVM
        ignoreUnknownSignals: true
        function onModelAboutToBeReset() { gestures.settle() }
        function onRowsAboutToBeInserted(parent, first) {
            gestures.settle()
            root._beforeChange()
            // On screen, everything after it is pushed down for all to see.
            if (root._clearWayTo(first))
                root._onScreen = []
        }
        function onRowsAboutToBeRemoved() {
            gestures.settle()
            root._beforeChange()
        }
        function onRowsAboutToBeMoved(parent, first, last, to, row) {
            gestures.settle()
            root._beforeChange()
            root._clearWayTo(row)
        }
    }

    // ------------------------------------------------------------- departure

    /* Name a row that is about to leave under its own steam.
     *
     * Removal normally means the user removed something, and the list says so
     * by throwing the row off the right-hand edge. A track that simply finished
     * did not go anywhere the user sent it, so it fades where it sits instead —
     * see the `remove` transition, which is where that decision is spent.
     *
     * Must be called *before* the row goes: it is named by uid, and once it is
     * out of the model there is no row left to read one off.
     */
    function markAdvanceRemoved(uid) {
        // Reassigned rather than mutated — QML does not see a Set change under
        // it (see `clearSelection`).
        var next = new Set(_advanceUids)
        next.add(uid)
        _advanceUids = next
        advanceForget.restart()
    }

    // A uid is a per-row instance id and is never reused, so a stale entry
    // cannot match a later row — forgetting is housekeeping, not correctness.
    // The one thing the interval must do is outlast the exit it guards, so a
    // row is never forgotten while still on its way out.
    Timer {
        id: advanceForget
        interval: theme.motion.durationSlow
        onTriggered: root._advanceUids = new Set()
    }

    // One corner mask for every row. Per-row masks leave a random handful of
    // rows with no artwork while scrolling — see CoverArt.qml.
    readonly property var rowArtMask: list.artMask

    // The same, but round, for artist rows. A second mask rather than a
    // parameterised one because a mask is a rendered texture, not a value: the
    // whole point of sharing is that one texture is built and handed out, so a
    // radius that varied per row would mean a texture per row and the blank-art
    // problem back again.
    CornerMask {
        id: rowPortraitMask
        width: root.artworkSize; height: root.artworkSize
        radius: 21
    }

    // ----------------------------------------------------------------- list

    // In sticky mode the caller's header is wrapped so that a band the height
    // of the column header is reserved *inside* the scrolling content. The real
    // header then floats over that band, so it reads as part of the overview
    // until it pins.
    Component {
        id: _headerShell
        Column {
            width: list.width
            Loader {
                width: list.width
                sourceComponent: root.listHeader
            }
            Item {
                width: 1
                height: root.columnHeaderHeight
            }
        }
    }

    // The footer belongs under the last row as it is drawn, which the gaps have
    // pushed down past where the list believes it ends.
    Component {
        id: _footerShell
        Item {
            width: list.width
            height: root.gapSpace + ending.height
            Loader {
                id: ending
                y: root.gapSpace
                width: parent.width
                sourceComponent: root.listFooter
            }
        }
    }

    LibraryList {
        id: list
        // Named so a test can find the row list itself rather than one of the
        // menus, which are ListViews too.
        objectName: "trackList"
        controller: root
        visible: !root.gridMode
        anchors.fill: parent
        // Docked mode reserves the header's height here instead; sticky mode
        // reserves it inside the header component above.
        anchors.topMargin: root._sticky ? 0 : root.columnHeaderHeight
        rowHeight: root.rowHeight
        artSize: root.artworkSize
        artworkRadius: 7

        // The column header collapses when the last row goes — and `count`
        // reaches zero while that row is still on its way out, which would
        // re-anchor the list from under it mid-glide. Eased, it travels with it.
        Behavior on anchors.topMargin {
            NumberAnimation { duration: theme.motion.duration; easing.type: theme.motion.easing }
        }
        model: root.listVM
        header: root._sticky ? _headerShell : null
        footer: root.gapsFor ? _footerShell : root.listFooter
        /* Rows are pooled by LibraryList rather than rebuilt.
         *
         * This delegate is expensive — on the order of fifty QObjects, among
         * them a MultiEffect, which is an offscreen render pass of its own, and
         * a Repeater building a cell per visible column. Without pooling every
         * row that crosses the viewport edge is constructed from nothing and
         * the one leaving is destroyed, which is affordable at a wheel notch a
         * time and is not affordable when a scrollbar drag sweeps the whole
         * list past in a second.
         *
         * The cost of pooling is that a row's state is no longer guaranteed
         * fresh: anything written to a delegate imperatively, rather than
         * bound, survives into whichever row next takes that object. The exit
         * transition above writes three such things. See `ListView.onReused`.
         */
        // Widened while a row is being dragged. The dragged row's *slot* stays
        // where it was in content coordinates while the edge auto-scroll runs,
        // so a long drag can carry it outside the ordinary buffer — and if the
        // view recycles the delegate holding the mouse grab, the gesture dies
        // mid-air. Two screens either side covers any reasonable drag; the
        // ListView.onPooled below catches the rest.
        //
        // Twelve rows rather than six now that rows are pooled: the buffer's
        // cost used to be paid in construction, so it was kept tight, and with
        // pooling it is a handful of already-built objects held in reserve.
        cacheBuffer: root._unbuffered ? 0
                   : root._dragging ? Math.round(root.rowHeight * 12 + height * 2)
                                    : root.rowHeight * 12
        // Rows the view believes have scrolled off the top, and hides, can still
        // be on screen: the gaps draw them lower than it thinks.
        displayMarginBeginning: root._unbuffered ? 0 : root.gapSpace

        // A Flickable must not spend the gesture on scrolling while a row is
        // being dragged out of it.
        interactive: !root._dragging
        // Nor may the mouse, which selects by dragging. The wheel and a finger do.
        acceptedButtons: Qt.NoButton

        /* A removed row goes, and the list closes up behind it.
         *
         * Taking a row out of a list of near-identical rows is otherwise silent
         * — the row is simply not there any more, and on a long list it is easy
         * to lose which one went, or how many.
         *
         * Every departing row fades. What differs is whether it also travels,
         * and that is the difference between being got rid of and being over. A
         * row the user removed is thrown off the right-hand edge: `list.width`
         * clears it exactly, because the delegate is exactly that wide, and
         * `clip` cuts it off on the way rather than letting it draw over the
         * rest of the page. A track that played through was sent nowhere, so it
         * has no direction to leave in — it stays put and only fades.
         *
         * A row pulled off the edge by its grip needs nothing of its own here.
         * It is a removal like the context menu's and leaves through this same
         * animation — it simply starts further along, because the delegate is
         * still holding the offset the hand let go at. See `_dismissedShift`.
         *
         * `ViewTransition.item` is this row — the view instantiates the
         * transition once per departing row, so the test is per row and not per
         * pass.
         */
        remove: Transition {
            id: rowExit

            // Read here on the transition rather than down on an animation: the
            // view fills the ViewTransition values in immediately before it
            // builds each row's animations, so a binding at this level is
            // per-row and is read at the one moment it is right. `rowUid` and
            // not `uid`, because by now the row is out of the model and the
            // role behind `uid` has nothing left to answer with.
            readonly property bool underOwnSteam: {
                var it = rowExit.ViewTransition.item
                return !!it && root._advanceUids.has(it.rowUid)
            }

            // Over the rows closing up beneath it. A row fading in place is
            // overlapped for the whole transition by the one rising into its
            // slot, and underneath that it reads as being swallowed rather than
            // as fading. Clobbering the delegate's own `z` costs nothing: that
            // binding is on `inDragBlock`, which is reading an index of -1 by
            // now, and the row is on its way to being destroyed. 3 clears the
            // 2 a dragged row floats at.
            PropertyAction { property: "z"; value: 3 }

            ParallelAnimation {
                NumberAnimation {
                    property: "x"
                    to: rowExit.underOwnSteam ? 0 : list.width
                    // Zero is the view's way of saying "do not move this".
                    duration: rowExit.underOwnSteam ? 0 : theme.motion.duration
                    // Away, not into place. theme.motion.easing decelerates, which
                    // reads as arriving somewhere; leaving accelerates.
                    easing.type: Easing.InCubic
                }
                // Spent before a travelling row reaches the edge, so the clip
                // never has to cut a solid card in half — and the whole of the
                // exit for one that stays.
                NumberAnimation {
                    property: "opacity"
                    to: 0
                    duration: theme.motion.duration
                    easing.type: theme.motion.easing
                }
            }
        }

        // The rows below glide up together into the space, in unison with the
        // fade above. `removeDisplaced` rather than the blanket `displaced`: a
        // reorder displaces rows too, and that one is already animated by hand —
        // the delegate's Translate and the `_committing` window around
        // `moveRows` exist precisely so nothing animates that move twice. This
        // fires on removal only, so the drag machinery keeps its own timing.
        removeDisplaced: Transition {
            NumberAnimation {
                properties: "x,y"
                duration: theme.motion.duration
                easing.type: theme.motion.easing
            }
        }

        /* A row that arrives fades in where it lands, and the rows below it
         * glide down to make room.
         *
         * The other half of the departure above, and just as silent without it:
         * the list is one row longer and nothing said so, or where. Opacity
         * only — the row was inserted at a position, and the position is the
         * information, so travelling in from an edge would only argue with it.
         *
         * This is what makes Previous legible on the queue tab, and it serves
         * Play next, Add to queue, and a track reaching the top of History. A
         * list that replaces its contents outright — search, library, playlists,
         * all of which go through `set_ids` — resets rather than inserts, and Qt
         * routes a reset to `populate`, so none of them fade a page of rows in.
         */
        add: Transition {
            NumberAnimation {
                property: "opacity"
                from: 0
                to: 1
                duration: theme.motion.duration
                easing.type: theme.motion.easing
            }
        }

        // `addDisplaced`, never `displaced` — the same reason as above. An
        // append displaces nothing, so the import list pays for none of this.
        addDisplaced: Transition {
            NumberAnimation {
                properties: "x,y"
                duration: theme.motion.duration
                easing.type: theme.motion.easing
            }
        }

        /* A row travels to the front, and the rows it passes close up behind it.
         *
         * Playing a track from partway down the queue is the case this is for.
         * It used to reach the view as a reset — every row rebuilt, and no way
         * to tell that the track now at the top is the one that was at row 7.
         * Watching it travel is the whole of the explanation.
         *
         * Whatever was playing goes at the same time: fading out of row 0 if it
         * was listened to and has gone to history, or gliding down a slot if it
         * was not, in which case it never left and there is nothing to fade.
         * Both are handled by the transitions above — this pair only has to
         * carry the rows that are staying.
         *
         * Zero while `_committing`, which is a drag being handed over to the
         * model. The block is already sitting where it is going, put there by
         * the delegate's own Translate offsets; animating the model's version of
         * the same move would take it back to where it started and re-fly it.
         * See the `commitSilence` Timer for why that flag has to outlast the
         * commit by a few frames.
         */
        move: Transition {
            NumberAnimation {
                properties: "x,y"
                duration: root._committing ? 0 : theme.motion.duration
                easing.type: theme.motion.easing
            }
        }

        moveDisplaced: Transition {
            NumberAnimation {
                properties: "x,y"
                duration: root._committing ? 0 : theme.motion.duration
                easing.type: theme.motion.easing
            }
        }

        // Clicking a row while the list is still moving picks it, rather than
        // being spent stopping the list.
        //
        // A Flickable with speed on filters the next press away from its
        // children and keeps it — the touch gesture for halting a flick. On a
        // mouse that just loses the click you meant, and after a wheel scroll,
        // which leaves the view coasting, that is most of them. A press delay
        // makes the Flickable hold the press instead of eating it: if no drag
        // follows, it replays it to the row on release, so the click lands
        // after all. `preventStealing` on the row does not help — the capture
        // happens before that is consulted.
        //
        // Only while the list is moving, and only a millisecond of it. A press
        // delay that is always on costs double click: the replayed press
        // arrives after its own release, and the double click that should
        // follow never reaches the row, so double clicking a track stops
        // playing it. A still list does not need the delay — nothing is
        // filtering presses away from the rows — so it does not pay for one.
        pressDelay: moving ? 1 : 0
        boundsBehavior: Flickable.StopAtBounds
        currentIndex: -1
        highlightFollowsCurrentItem: false

        onContentYChanged: {
            root.scrolled()
            root._pushVisibleRange()
            if (root.keepPlace && !root._wanted) root.placeMoved()
        }
        onHeightChanged: {
            root.scrolled()
            root._pushVisibleRange()
            root._settle()
        }

        // A hand on the list outranks the reveal. `dragging` is true only for a
        // real grab — a programmatic scroll moves the view without it — so this
        // cannot cancel the animation on its own movement. The flash is left to
        // run: it is what says which rows are new, and the user taking over the
        // scrolling does not make that less worth saying.
        onDraggingChanged: {
            if (dragging)
                revealScroll.stop()
        }
        onCountChanged: {
            // The queue can move on under a drag — a track ends, next() fires,
            // and every index the gesture is holding means something else.
            // There is nothing sensible to salvage, so abandon it.
            root._endDrag(false)
            root._pushVisibleRange()
            if (root._wanted) Qt.callLater(root._settle)
        }

        // Keep the top the top while the header settles.
        //
        // A header lives at negative content coordinates, so originY is exactly
        // minus its height — and the Library's overview does not reach its full
        // height until its own children have laid out, well after the view has
        // settled at the top of a header that was still empty. The view holds
        // contentY through that, which leaves it a whole overview below the top
        // with the column header clipping the first row.
        //
        // Sitting at the old originY is what "at the top" means, so a view that
        // was follows the change. One the user has scrolled is somewhere else
        // by definition and is left where they put it.
        property real _lastOriginY: 0
        onOriginYChanged: {
            if (Math.abs(contentY - _lastOriginY) < 0.5)
                contentY = originY
            _lastOriginY = originY
            root._pushVisibleRange()
        }

        delegate: root.gridMode ? null : trackRowDelegate

        property Component trackRowDelegate: Item {
            id: rowItem
            property bool mouseFocus: false
            onActiveFocusChanged: if (!activeFocus) mouseFocus = false
            activeFocusOnTab: root.activationAction === "edit" && isTrackRow
            Accessible.role: Accessible.ListItem
            Accessible.name: titleText + ", " + artistText
            Accessible.selected: selected
            Accessible.onPressAction: root.handleClick(uid, false, false)
            Keys.onReturnPressed: function(event) {
                if (root.activationAction === "edit") root.activateRow(uid, index, Number(trackId))
                else event.accepted = false
            }
            Keys.onEnterPressed: function(event) {
                if (root.activationAction === "edit") root.activateRow(uid, index, Number(trackId))
                else event.accepted = false
            }
            Keys.onSpacePressed: function(event) {
                mouseFocus = false
                if (root.activationAction === "edit")
                    root.handleClick(uid, Boolean(event.modifiers & Qt.ControlModifier), Boolean(event.modifiers & Qt.ShiftModifier))
                else event.accepted = false
            }
            Keys.onMenuPressed: rowItem.openMenu()

            required property int index
            required property var uid
            required property var trackId
            required property var title
            required property var artist
            required property var album
            required property var duration
            required property var coverHash
            required property var coverUrl
            // Where this row's own id points, worked out by the backend from
            // whichever enabled plugin declares it — "" when nothing does.
            required property var externalUrl
            // What that id is called, for the SOURCE column of a download row.
            required property var sourceLabel
            // `notFound` is deliberately absent. It is the raw fact — this row
            // matched nothing — and the row no longer draws from raw facts: two
            // states share it and need opposite treatment. `importState` is the
            // backend's reading of it, and reading it twice is what this change
            // was about.
            required property var isDownload
            required property var importState
            required property var sourceFormat

            // What kind of thing this row is. Only search in a mixed mode ever
            // answers anything but "track", and every other list leaves it null
            // — which `isArtist` and `isAlbum` both read as false, so nothing
            // else changes.
            //
            // Branched on rather than inferred from a missing trackId: a row a
            // plugin source answered with has no trackId either, and it is
            // emphatically a track.
            //
            // This is the *only* artist or album field declared here. The others
            // are read from `model` inside ArtistRow and AlbumRow, which exist
            // only on rows that are one. The distinction is not tidiness: the
            // model is Python, so every required property is a call across that
            // boundary for every row the view paints, and eight of them would be
            // paid by every queue, playlist and library row forever to serve a
            // list shape none of them can have.
            required property var rowKind

            readonly property bool isArtist: String(rowKind || "") === "artist"
            readonly property bool isAlbum: String(rowKind || "") === "album"
            readonly property bool isPlaylist: String(rowKind || "") === "playlist"
            // None of them: the ordinary case, and what the columns draw for.
            readonly property bool isTrackRow: !isArtist && !isAlbum && !isPlaylist

            // The whole row, for cells whose field is only known at runtime.
            // Reading model[key] this way still registers demand with the
            // backend and still updates when the fetch lands, so a column
            // switched on in the menu fills itself in.
            required property var model

            width: ListView.view.width
            height: root.rowHeight

            /* What this row was, kept for as long as it is still on screen.
             *
             * The view drops a removed row's `index` to -1 and then holds the
             * row alive for the length of its exit transition — so for those few
             * frames the row is still being drawn while everything it knows
             * about itself has gone wrong at once. Its `index` names nothing,
             * and its role-backed properties are reading a model row that is no
             * longer there. Left alone, a row would renumber itself to 0 and
             * shed its playing accent on the way out.
             *
             * `rowIndex` is the last index it really held. `rowUid` is the same
             * for its uid, and is a plain int taken at birth rather than the
             * role — the exit transition has to ask which row this is *after*
             * the model has let go of it, which is exactly when the role has
             * stopped answering.
             */
            property int _lastIndex: -1
            property int rowUid: -1
            // And where it was drawn, which its index no longer says either.
            property real _lastShift: 0
            onIndexChanged: {
                if (index >= 0)
                    _lastIndex = index
                else
                    _lastShift = rowShift.y
            }
            onUidChanged: if (uid !== undefined && uid !== null) rowUid = Number(uid)

            // Take on the identity of whatever row this object is now serving.
            // Called from both ends of the delegate's life because a pooled row
            // has two: it is completed once and reused any number of times, and
            // only the first of those fires Component.onCompleted.
            function _adopt() {
                _lastIndex = index
                rowUid = Number(uid)
            }

            Component.onCompleted: _adopt()

            /* The row is being handed a different track, so nothing about it
             * should animate.
             *
             * Every binding that reads the row's identity re-evaluates at once
             * when a pooled delegate is reused, and a Behavior turns each of
             * those into an animation *from the value the previous track left*.
             * A selected row's accent drains out of an unselected one; the
             * playing row's title colour bleeds off a track that is not
             * playing. Once per recycled row, which during the fast scroll this
             * pooling exists to make possible is every row on screen.
             *
             * Raised as the row goes into the pool, because it has its new index
             * before it is told that it came out. Held for one turn of the event
             * loop after that, which is long enough for the new values to land as
             * facts rather than as transitions. `Qt.callLater` coalesces on the function it is given, and this one
             * is the same object every time for a given row, so a reuse storm
             * still queues at most one call per delegate.
             */
            property bool _settling: false
            property bool _pooled: false
            function _endSettle() { _settling = _pooled }
            readonly property bool leaving: index < 0
            readonly property int rowIndex: index >= 0 ? index : _lastIndex

            // A row on its way out must not take a click. Its uid is already out
            // of the model and its index is gone, so every handler on it would
            // act either on nothing or on whichever row inherited the slot.
            // `enabled` is input only — it costs the departing row no paint.
            enabled: !leaving

            // This row is one of the ones currently being dragged, so it floats
            // over its neighbours instead of under them.
            readonly property bool inDragBlock: root._dragRows.indexOf(index) >= 0
            z: inDragBlock ? 2 : 0

            // This row has been thrown off the edge and is riding its exit. It
            // is out of the model, so `index` names nothing and the live offset
            // has let go of it — the one it was thrown from is held by uid
            // instead, and the exit animates on top of it.
            readonly property bool dismissed:
                root._dismissedShift.hasOwnProperty(rowUid)

            // How far off to the right the card is. On `rowCard` rather than on
            // the Translate below, because the bed it is pulled off has to stay
            // where it is while it goes.
            readonly property real cardShift:
                dismissed ? root._dismissedShift[rowUid]
                          : root._cardShiftFor(index)

            function _shift() { return index < 0 ? _lastShift : root._shiftFor(index) }
            // There at once, for a row that was on its way.
            function snap() {
                _settling = true
                rowShift.y = Qt.binding(_shift)
                _settling = _pooled
            }

            // The offset for gaps and for a reorder. A Translate rather than a y:
            // a vertical ListView positions its delegates itself and would
            // overwrite one — and this has to carry the playing row's accent bar
            // along with the card, which a shift applied to either alone would
            // not.
            transform: Translate {
                id: rowShift
                y: rowItem._shift()
                Behavior on y {
                    // The anchor row is the one under the cursor and must not
                    // lag it, so it is exempt until the pointer lets go.
                    // Everything else glides — including all of them on the way
                    // back from an abandoned drag, which is what the !_dragging
                    // term is for. Nothing animates during the commit frame, and
                    // nothing animates on the frame a pooled row is handed a new
                    // index: its shift changes to that row's, which is a fact
                    // about where it now is rather than a move it just made.
                    enabled: !root._committing
                             && !rowItem._settling
                             && (!root._dragging || root._releasing
                                 || rowItem.index !== root._dragAnchor)
                    NumberAnimation {
                        duration: theme.motion.duration
                        easing.type: theme.motion.easing
                    }
                }
            }

            // If the view recycles the row the gesture is holding, the drag has
            // lost its grip; leaving it live would leave the list frozen with
            // interactive false and nothing able to release it. Harmless during
            // a commit — that clears the drag before the model moves anything.
            //
            // Both endings, because a pooled row has two and they are not
            // interchangeable: a recycled row is never destroyed, so with
            // `reuseItems` on, Component.onDestruction alone would mean this
            // check quietly stopped running in the exact case it names.
            function _retire() {
                _pooled = _settling = true
                if (root._dragging && root._dragAnchor === rowItem.index)
                    root._endDrag(false)
            }

            Component.onDestruction: _retire()
            ListView.onPooled: _retire()

            /* Undo what the exit transition wrote, before this object is some
             * other row.
             *
             * A pooled delegate keeps every property that was assigned to it
             * rather than bound, and `remove` assigns three: opacity to 0, x to
             * `list.width` for a row thrown off the edge, and z to 3. Left as
             * they are, the next row to be handed this object arrives invisible,
             * or parked off the right-hand edge, or drawn over all its
             * neighbours — and permanently, because nothing later puts them
             * back.
             *
             * `z` is the one that needs care. It is set by a PropertyAction,
             * which does not merely change the value but *destroys the binding*
             * underneath it, so assigning 0 here would fix this row and leave
             * the next drag unable to raise it. It has to be given the binding
             * back, not a number.
             */
            ListView.onReused: {
                _pooled = false
                _settling = true
                opacity = 1
                x = 0
                z = Qt.binding(function () { return rowItem.inDragBlock ? 2 : 0 })
                gripMouse.armed = false
                gripMouse.pressY = 0
                gripMouse.pressX = 0
                _adopt()
                Qt.callLater(_endSettle)
            }

            readonly property int selectionShape: root._shapeOf(uid, index)
            readonly property bool selected: selectionShape !== 0
            // This row is one of the ones that just arrived — see `revealAdded`.
            readonly property bool justAdded: root._flashUids.has(uid)
            readonly property bool isPlaying: playerVM.has_current_track
                && (root.mode === "queue"
                    ? rowIndex === 0
                    : (Number(trackId) > 0 && Number(trackId) === playerVM.current_track_id))
            readonly property bool inLibrary: Number(trackId) > 0
            readonly property string titleText: String(title || "Unknown title")
            readonly property string artistText: String(artist || "")

            /* An import candidate that wants the user's attention, and can
             * receive it.
             *
             * Marked, not disabled. `tagsOnly` will import, it will just arrive
             * with the title and artist read off its own tags and none of the
             * album, artwork or release date a match would have brought.
             * `needsMetadata` will not import at all until it is paired with a
             * search result. Both are worth noticing before pressing Import
             * all, and invisible otherwise — the rows look exactly like matched
             * ones.
             *
             * Deliberately not every unmatched row. `unavailable` matched
             * nothing either, but there is nothing the user can do with it
             * except take it out of the list, and amber that cannot be answered
             * is a demand for attention rather than a use of it. Those fade
             * instead — see `stateOpacity`.
             *
             * `importState` is only ever served by the import model, so this
             * needs no mode check of its own; every other list leaves it
             * undefined.
             */
            readonly property bool needsAttention:
                importState === "tagsOnly" || importState === "needsMetadata"

            /* Rows with nothing left to ask of the user recede.
             *
             * Both ends of the list: `inLibrary` is finished with, `unavailable`
             * can never start. Neither should compete with the rows the Import
             * button is actually about. The same idiom the backing-track
             * workbench uses for its finished jobs. */
            readonly property real stateOpacity:
                  importState === "unavailable" ? 0.5
                : importState === "inLibrary" ? 0.65
                : 1.0

            // What clicking the artwork does, which is also which glyph the
            // hover overlay shows. A library row plays; a row that is not in
            // the library but has a link — most rows a plugin source answered
            // with, and an import
            // candidate a plugin identified — opens it instead; a row that is
            // neither, like an unmatched import candidate, offers nothing at
            // all rather than a button that would silently fail.
            //
            // The playing row is excluded because its overlay would sit over
            // the artwork of the track already running.
            readonly property string artAction:
                  isPlaying ? ""
                : inLibrary ? "play"
                : (String(externalUrl || "") !== "" ? "external" : "")

            function triggerArtAction() {
                if (artAction === "play")
                    root.playRow(rowItem.index, Number(rowItem.trackId) || -1)
                else if (artAction === "external")
                    Qt.openUrlExternally(String(rowItem.externalUrl))
            }

            // On a list with no number column the playing row grows one, and
            // artwork and title shift right to make room. The title column
            // gives back exactly what the slot takes, so every column to its
            // right lands on the same x as on every other row — and the header,
            // which never shifts, stays aligned with all of them.
            readonly property int meterShift:
                (!root.numbered && isPlaying) ? (Catalog.NUM_W + theme.metrics.spacing) : 0

            // Render a cell's value. This lives here rather than in the catalog
            // because a .pragma library file cannot see the Fmt singleton.
            function cellText(col) {
                var v = rowItem.model[col.field];
                if (col.renderer === "duration")
                    return Number(v) > 0 ? Fmt.duration(v) : "--:--";
                // Where this row's audio comes from, and what it costs to take
                // it in. The backend hands over the bare container format and
                // nothing else — the catalog holds no presentation — so the
                // words and the arrow are decided here.
                //
                // The arrow is the point: a row that will be transcoded is the
                // one thing in this list the user cannot otherwise find out
                // before pressing Import, and it is now the only cell in the
                // column with two names in it.
                if (col.renderer === "source") {
                    // A row with nothing to fetch has no source to name.
                    // Naming one for a track nothing can fetch would be the
                    // one cell on that row still claiming it will work.
                    if (rowItem.importState === "unavailable")
                        return "";
                    if (rowItem.isDownload === true)
                        return String(rowItem.sourceLabel || "Online");
                    if (v === undefined || v === null || v === "")
                        return "";
                    return String(v) === "opus"
                           ? "Opus"
                           : String(v).toUpperCase() + " → Opus";
                }
                if (v === undefined || v === null || v === "")
                    return "";
                if (col.renderer === "date")
                    return Fmt.releaseDate(v);
                return String(v);
            }

            // Declared here rather than in the cell so it is compiled once per
            // row instead of once per column, and so its bindings can still see
            // `rowItem`.
            Component {
                id: statusCell
                TrackStatusCell {
                    statusMode: root.statusMode
                    trackId: rowItem.trackId
                    uid: rowItem.uid
                    // The backend's own classification of this row, which is the
                    // same one the saving code acts on. Handed straight through
                    // rather than worked out here: what the cell offers and what
                    // Import all will do are one rule, and two copies of a rule
                    // is one copy too many.
                    importState: String(rowItem.importState || "")
                    sourceFormat: String(rowItem.sourceFormat || "")
                }
            }

            function openMenu() {
                root.openTrackMenu(rowItem.uid, Number(rowItem.trackId) || -1,
                                   rowItem.index, rowItem.titleText,
                                   rowItem.isArtist ? "artist" : rowItem.isAlbum ? "album" : "track",
                                   rowItem.isArtist ? Number(rowItem.model.artistId)
                                       : rowItem.isAlbum ? Number(rowItem.model.albumId)
                                       : Number(rowItem.trackId))
            }

            /* The bed the row is pulled off, in the hole it left.
             *
             * Only the strip the card has uncovered is drawn. An unselected
             * row's backdrop is `transparent`, so a full-width panel sitting
             * behind it would show straight through and turn the row red from
             * the first pixel of a pull — including one that was only ever a
             * reorder with a little sideways wobble in it.
             *
             * Which means the reveal is the whole of the staging, and it comes
             * out in the right order for free: the trash clears the clip while
             * the pull is still being resisted, and the word finishes at the
             * moment the card snaps across. So nothing here fades.
             *
             * A sibling of `rowCard` rather than a child, because it must not
             * take the horizontal offset. It does take the delegate's vertical
             * one, which is right — it belongs to the block and follows it up
             * and down the list.
             */
            Item {
                id: dismissBed
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.leftMargin: root.sideMargin - 8
                width: Math.min(rowItem.cardShift, rowCard.width)
                visible: width > 0.5 && opacity > 0
                clip: true

                // Gone the moment the hand lets go. The bed's whole job is
                // saying what a release would do, and once the release has
                // happened it is answering a question nobody is asking — while
                // sitting in the slot the row below is gliding up into. Quicker
                // than the row's own exit, so it clears rather than smears.
                opacity: rowItem.dismissed ? 0 : 1
                Behavior on opacity {
                    enabled: !rowItem._settling
                    NumberAnimation { duration: theme.motion.durationFast; easing.type: theme.motion.easing }
                }

                S.Part {
                    name: "removeBed"
                    kind: S.Part.Item
                    theme: S.ThemeScope.instance
                    id: removal
                    width: rowCard.width
                    height: parent.height

                    Row {
                        anchors.left: parent.left
                        anchors.leftMargin: theme.metrics.spacing
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: theme.metrics.spacingSmall

                        S.Icon {
                            theme: S.ThemeScope.instance
                            anchors.verticalCenter: parent.verticalCenter
                            name: "trash"
                            size: 18
                            // Heavier than the 1.7 every other icon draws at.
                            // This one is read at a glance, mid-gesture, over a
                            // filled panel rather than the page — a hairline
                            // that is right in a toolbar goes thin there.
                            strokeWidth: 1.1
                            color: removal.ink
                        }
                        C.Label {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "REMOVE"
                            color: removal.ink
                            // Bigger and heavier than the small-caps labels this
                            // used to borrow from. Those name a section you are
                            // reading past; this one has to land while the strip
                            // it is written on is still growing.
                            textStyle: "body"
                            font.weight: Font.Bold
                            font.letterSpacing: 1.0
                        }
                    }
                }
            }

            // Everything the row paints, and everything it answers to. The
            // delegate spans the full width of the list so rows tile without
            // gaps, but only this inset card is drawn — so hover, clicks and
            // the context menu are scoped to it, and the strip either side is
            // background like anywhere else: clicking it falls through to the
            // list, which deselects.
            //
            // The inset lives here rather than on the delegate because a
            // vertical ListView positions its delegates itself and would
            // overwrite their x.
            Item {
                id: rowCard
                anchors.fill: parent
                anchors.leftMargin: root.sideMargin - 8
                anchors.rightMargin: root.sideMargin - 8

                // The dismiss offset, on the card alone so the bed behind it
                // stays put and is uncovered rather than carried along.
                //
                // Deliberately without a Behavior. Every value this takes is
                // already either the pointer's or an animation's: the pull
                // follows the hand and must not lag it, the spring home is
                // `springBack`, and the throw is the exit transition animating
                // the delegate's own `x` on top of a held offset. A Behavior
                // here would have nothing left to smooth and one more thing to
                // race — see `_springX`.
                transform: Translate { x: rowItem.cardShift }

                opacity: root.presence(rowItem.uid)
                Behavior on opacity {
                    enabled: !rowItem._settling
                    NumberAnimation { duration: theme.motion.duration }
                }

                // Hover is tracked by a handler on the card itself, not by rowMouse:
                // it has to stay true while the pointer is over one of the row's
                // buttons, and a sibling MouseArea would report a leave there.
                // Not while tracks are carried over it: they do not go to a row.
                HoverHandler { id: rowHover; enabled: !TrackDrag.carried }

                // ------------------------------------------------------ backdrop

                Rectangle {
                    objectName: "entrySelectionBackground"
                    anchors.fill: parent
                    // Interior rows are plain rectangles, including Qt's
                    // automatic antialiasing choice: no rounded geometry.
                    radius: rowItem.selectionShape === 7 ? 0 : theme.metrics.radius
                    topLeftRadius: (rowItem.selectionShape & 2) ? 0 : radius
                    topRightRadius: topLeftRadius
                    bottomLeftRadius: (rowItem.selectionShape & 4) ? 0 : radius
                    bottomRightRadius: bottomLeftRadius
                    // Selection still wins: a marked row has to be selectable,
                    // and a tint the selection could not overpower would make it
                    // impossible to see what is picked. Below that the amber sits
                    // where "transparent" would, and brightens on hover the same
                    // way an ordinary row does.
                    // Joined selections need independently squared corners.
                    color: rowFace.fill
                    S.Part {
                        id: rowFace
                        name: rowItem.needsAttention ? "attentionRow" : "row"
                        kind: S.Part.Item
                        theme: root.theme
                        showFace: false
                        checked: rowItem.selected
                        pressed: rowMouse.pressed
                        focused: rowItem.activeFocus && !rowItem.mouseFocus
                        hovered: rowHover.hovered
                    }
                    // Unselected marked rows carry a hairline. Against the ambient
                    // backdrop a low-alpha wash can wash out on a bright frame;
                    // an edge does not, and it is what makes the band read as a
                    // deliberate marking rather than a gradient artefact.
                    border.width: !rowItem.selected && rowItem.needsAttention ? 1 : 0
                    border.color: theme.alpha(theme.palette.warning, 0.38)

                    Behavior on color {
                        enabled: !rowItem._settling && !rowMouse.pressed
                        ColorAnimation { duration: theme.motion.durationFast }
                    }
                }

                // The flash on a row that just arrived. Over the backdrop
                // rather than part of it, so hover, selection and the amber
                // marking carry on underneath and are simply revealed again as
                // this fades — a row selected before the import is still
                // selected, and looks it, the moment the wash is gone.
                //
                // A bare wash at nearly three times the selection's strength,
                // which reads as a different thing — and it is gone inside
                // two seconds either way.
                Rectangle {
                    anchors.fill: parent
                    radius: rowItem.selectionShape === 7 ? 0 : theme.metrics.radius
                    topLeftRadius: (rowItem.selectionShape & 2) ? 0 : radius
                    topRightRadius: topLeftRadius
                    bottomLeftRadius: (rowItem.selectionShape & 4) ? 0 : radius
                    bottomRightRadius: bottomLeftRadius
                    color: theme.alpha(theme.palette.accent, 0.28)
                    opacity: rowItem.justAdded ? root._flashLevel : 0
                    // Out of the scene graph when there is nothing to draw:
                    // every list in the app builds these, and only the import
                    // list ever flashes one. No Behavior either — `flashAnim`
                    // drives the level, and a Behavior on top would fight it.
                    visible: opacity > 0
                }

                // An artist is not a track and has no columns worth drawing: no
                // album, no duration, no key. Rather than blanking a dozen cells
                // it gets its own line — a round portrait and a name — which is
                // also what makes it recognisable as a different kind of result
                // at a glance while scrolling past.
                //
                // Overlaid on the same card as the track content and swapped for
                // it, so hover, selection and the context menu all keep working
                // without knowing which kind of row they are on.
                //
                // Behind a Loader rather than merely hidden: every list except a
                // mixed search is tracks throughout, and an invisible item still
                // costs a creation and a layout pass in every one of thousands of
                // delegates. Inactive, this is a few bytes.
                Loader {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    active: rowItem.isArtist
                    visible: active
                    opacity: rowItem.stateOpacity

                    // Declared here rather than once at the top of the file,
                    // even though that would build one Component instead of one
                    // per delegate. A Component resolves ids in the scope it is
                    // *written* in, not the scope it is loaded into, so one
                    // declared beside the mask would find no `rowItem` and every
                    // artist row would come out blank.
                    sourceComponent: ArtistRow {
                        // Read off `model` rather than through required
                        // properties on the delegate, so these four roles are
                        // fetched only for rows that are actually artists.
                        artName: String(rowItem.model.artistName || "")
                        imageHash: String(rowItem.model.artistImageHash || "")
                        trackCount: Number(rowItem.model.artistTrackCount || 0)
                        artMask: rowPortraitMask
                    }
                }

                // The album face, on the same terms as the artist one above —
                // inactive in every list that is not an album search, and its
                // Component declared here so it can see `rowItem`.
                Loader {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    active: rowItem.isAlbum
                    visible: active
                    opacity: rowItem.stateOpacity

                    sourceComponent: AlbumRow {
                        albumName: String(rowItem.model.albumName || "")
                        coverHash: String(rowItem.model.albumCoverHash || "")
                        trackCount: Number(rowItem.model.albumTrackCount || 0)
                        isComplete: Boolean(rowItem.model.albumIsComplete)
                        // The square mask, the one every cover already shares.
                        artMask: root.rowArtMask
                    }
                }

                // A playlist, which only a search asking for playlists
                // produces. It is drawn as a record is — a square sleeve, a
                // name and a count — because that is how the Playlists page
                // draws one, and a row has no room to say more.
                Loader {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    active: rowItem.isPlaylist
                    visible: active
                    opacity: rowItem.stateOpacity

                    sourceComponent: AlbumRow {
                        albumName: String(rowItem.model.playlistName || "")
                        coverHash: String(rowItem.model.playlistCoverHash || "")
                        trackCount: Number(rowItem.model.playlistTrackCount || 0)
                        kindLabel: "Playlist"
                        artMask: root.rowArtMask
                    }
                }

                // The 8px the card was inset by, given back — so the columns sit at
                // `sideMargin` from the edge of the list, where the header puts its
                // own cells.
                Row {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    spacing: theme.metrics.spacing
                    visible: rowItem.isTrackRow

                    // The content fades, not the card: a receded row still has
                    // to show clearly when it is selected, and a selection wash
                    // dimmed along with everything on top of it would make
                    // picking out the dead rows to remove them harder than
                    // picking out any others.
                    opacity: rowItem.stateOpacity
                    Behavior on opacity {
                        enabled: !rowItem._settling
                        NumberAnimation { duration: theme.motion.duration }
                    }

                    // ------------------------------------------- index / meter
                    //
                    // A Row skips invisible children entirely, adding no spacing
                    // for them — which is what lets this slot vanish on lists with
                    // no numbers and reappear, gap and all, on the playing row.
                    Item {
                        id: numberSlot
                        width: root.numbered || rowItem.isPlaying ? Catalog.NUM_W : 0
                        height: parent.height
                        visible: width > 0

                        // On a reorderable list the number doubles as the grab
                        // handle, and hovering the row fades it into a grip —
                        // the row, not the 26px slot, so the handle announces
                        // itself rather than waiting to be found.
                        //
                        // A row that cannot be landed on cannot be picked up
                        // either, which on the queue is slot 0: it is what is
                        // playing and it is staying there, so it keeps its meter
                        // and offers nothing to pull on. `_minDropRow` is where
                        // that rule lives, and it is a queue rule — on a
                        // playlist it is 0 and every row has a handle.
                        readonly property bool canDrag:
                            root.reorderable && rowItem.rowIndex >= root._minDropRow
                        readonly property bool gripShown:
                            canDrag && (rowHover.hovered || rowItem.inDragBlock)

                        /* With the artwork gone, its button moves here.
                         *
                         * The artwork is what a row is played from — hovering it
                         * raises a scrim and a glyph, and clicking it runs
                         * `triggerArtAction`. A list that hides the artwork would
                         * otherwise have no visible way to play a row at all, so
                         * the slot that was showing a number shows the action
                         * instead, and hands the click to the very same function.
                         *
                         * `artAction` is reused rather than re-derived, so the
                         * two placements can never disagree about what a row
                         * offers: it already excludes the playing row and already
                         * knows the difference between a row in the library and a
                         * source row that can only be opened where it came from.
                         *
                         * The grip wins when both could show. Reordering is a mode
                         * the user turned on deliberately, and a handle that a
                         * play button could displace would be a handle that moves
                         * under the hand reaching for it.
                         */
                        readonly property string playAction:
                            root.showArt ? "" : rowItem.artAction
                        readonly property bool playShown:
                            playAction !== "" && !gripShown && rowHover.hovered

                        C.Label {
                            anchors.centerIn: parent
                            visible: !rowItem.isPlaying && root.numbered
                            opacity: numberSlot.gripShown || numberSlot.playShown ? 0 : 1
                            text: rowItem.rowIndex + 1
                            color: rowItem.selected ? theme.palette.text : theme.palette.textTertiary
                            textStyle: "small"
                            font.features: ({ "tnum": 1 })
                            Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }
                        }

                        S.Icon {
                            theme: S.ThemeScope.instance
                            anchors.centerIn: parent
                            name: "grip"
                            size: 16
                            color: rowItem.inDragBlock ? Ink.accent(theme)
                                 : rowItem.selected ? theme.palette.text : theme.palette.textSecondary
                            opacity: numberSlot.gripShown ? 1 : 0
                            visible: opacity > 0
                            Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }
                        }

                        // The artwork's hover glyph, in the number's place. Same
                        // two names the overlay picks between, so a row reads the
                        // same either way round.
                        S.Icon {
                            theme: S.ThemeScope.instance
                            anchors.centerIn: parent
                            name: numberSlot.playAction === "external" ? "external"
                                                                      : "play"
                            size: 16
                            color: rowItem.selected ? theme.palette.text : theme.palette.textSecondary
                            opacity: numberSlot.playShown ? 1 : 0
                            visible: opacity > 0
                            Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }
                        }

                        EqualizerBars {
                            anchors.centerIn: parent
                            // Yields to the grip rather than drawing under it.
                            // Only a playlist ever asks: on the queue the
                            // playing row has no handle, so `gripShown` is
                            // false there and the meter is never displaced.
                            visible: rowItem.isPlaying && !numberSlot.gripShown
                            playing: playerVM.is_playing
                            color: Ink.accent(theme)
                            maxHeight: 13
                        }

                        /* The play button's click, and only when there is one.
                         *
                         * Declared *before* gripMouse so it sits underneath it,
                         * which is the only order that works: the two are never
                         * live together — `playAction` is empty whenever the
                         * artwork is drawing its own button, and `canDrag`
                         * excludes it besides — but a disabled MouseArea still
                         * refuses events without swallowing them, so a press on a
                         * disabled gripMouse falls straight through to here.
                         *
                         * It carries no `cursorShape` on purpose. Qt takes the
                         * cursor from the topmost item under the pointer that
                         * declares one and does not skip disabled items, so an
                         * area on top of gripMouse that named any shape at all
                         * would speak over the handle's open hand. gripMouse names
                         * the shape for the whole slot instead — see below.
                         *
                         * Covers the 26px slot and nothing more, so the rest of
                         * the row still falls through to rowMouse and still
                         * selects. Pressing play is not a selection, which is the
                         * same bargain the artwork button strikes.
                         */
                        MouseArea {
                            anchors.fill: parent
                            enabled: numberSlot.playAction !== "" && !numberSlot.canDrag
                            acceptedButtons: Qt.LeftButton
                            onClicked: rowItem.triggerArtAction()
                        }

                        // The grab handle. It sits above the content Row while
                        // rowMouse is at z: -1, so a press here never reaches
                        // handleClick — grabbing a row neither selects it nor
                        // arms the deselect timer, which is exactly what lets a
                        // drag carry a selection without disturbing it.
                        MouseArea {
                            id: gripMouse
                            anchors.fill: parent
                            // Not while a release glide is still running:
                            // grabbing a second row inside those few frames
                            // would take the drag state over, and the move or
                            // the removal it was finishing would never happen.
                            enabled: numberSlot.canDrag && !root._releasing
                            acceptedButtons: Qt.LeftButton
                            // These rows live in a Flickable that would
                            // otherwise take the gesture and spend it scrolling.
                            preventStealing: true

                            /* The hand that says this is a handle.
                             *
                             * Deliberately *not* `visible: enabled`, which is
                             * what this used to carry. Qt finds the cursor by
                             * walking down to the topmost item under the
                             * pointer that has one, and it does not descend
                             * into hidden items — so a handle that hides itself
                             * whenever it is briefly disabled keeps dropping
                             * out of that walk. `enabled: false` already
                             * refuses the press, which is all hiding was ever
                             * buying; the shape below turns the cursor back to
                             * an arrow so a row with no grip still reads as
                             * having none.
                             *
                             * Read off `canDrag` rather than `enabled`, so the
                             * few frames of a release glide do not blink the
                             * cursor on a row that is plainly still a handle.
                             *
                             * And emphatically without `hoverEnabled`, which
                             * `cursorShape` does not need: Qt sets the cursor
                             * from the item under the pointer, not from hover
                             * events. Switching it on makes `positionChanged`
                             * fire for a mouse that is merely passing over —
                             * see the guard on it below.
                             *
                             * Being the topmost area over the slot, it answers
                             * for the whole of it and not just for itself — so
                             * the no-handle branch asks whether the play button
                             * underneath is showing before settling for an arrow.
                             * A pointing hand there is the same promise the
                             * artwork's own button makes when it is the one
                             * carrying the action.
                             */
                            cursorShape: numberSlot.canDrag
                                       ? (rowItem.inDragBlock ? Qt.ClosedHandCursor
                                                              : Qt.OpenHandCursor)
                                       : (numberSlot.playAction !== ""
                                          ? Qt.PointingHandCursor
                                          : Qt.ArrowCursor)

                            property real pressY: 0
                            property real pressX: 0
                            property bool armed: false

                            // Screen coordinates throughout. This area rides the
                            // row it is shifting — on both axes now, since the
                            // dismiss offset is applied to `rowCard` above it —
                            // so a local delta would cancel itself out. But
                            // mouse.x and mouse.y compensate for the shift
                            // exactly, which makes mapToGlobal of them stable.
                            onPressed: function (mouse) {
                                var g = mapToGlobal(mouse.x, mouse.y)
                                pressX = g.x
                                pressY = g.y
                                armed = false
                            }

                            onPositionChanged: function (mouse) {
                                /* A drag begins with a press, and nothing else.
                                 *
                                 * This handler reads its deltas from `pressX`
                                 * and `pressY`, which only mean anything once
                                 * `onPressed` has set them. Reached without a
                                 * button down — which is what `hoverEnabled`
                                 * above would cause — it measures the pointer
                                 * against a press that never happened, arms
                                 * instantly on the nonsense distance, and
                                 * reorders the queue under a hand that was only
                                 * passing over the handle.
                                 *
                                 * Cheaper than remembering not to turn hover on.
                                 */
                                if (!pressed)
                                    return

                                var g = mapToGlobal(mouse.x, mouse.y)
                                if (!armed) {
                                    var dx = g.x - pressX
                                    var dy = g.y - pressY
                                    // The same 5px the column header waits for,
                                    // so a press that was only ever a click
                                    // stays one. Either axis arms it: pulling a
                                    // row straight off the edge is a gesture in
                                    // its own right and must not need a wobble
                                    // to get going.
                                    if (Math.abs(dy) < 5 && Math.abs(dx) < 5)
                                        return
                                    armed = true
                                    /* And the same 5px decides which of the two
                                     * things this drag is, once and for good.
                                     *
                                     * Whichever way the hand went first.
                                     * Rightward and more sideways than vertical
                                     * is a pull off the list; everything else
                                     * reorders — including leftward, which has
                                     * nowhere to go as a removal and would be a
                                     * gesture that could not finish.
                                     */
                                    root._beginDrag(
                                        rowItem.index, pressY, pressX,
                                        (dx > 0 && dx > Math.abs(dy))
                                            ? "dismiss" : "reorder")
                                }
                                root._dragPointerY = g.y
                                root._dragPointerX = g.x
                            }

                            onReleased: {
                                if (armed)
                                    root._endDrag(true)
                                armed = false
                            }

                            onCanceled: {
                                if (armed)
                                    root._endDrag(false)
                                armed = false
                            }
                        }
                    }

                    // ------------------------------------------------- artwork
                    //
                    // Collapses the same way numberSlot does, and for the same
                    // reason it can: a Row skips invisible children entirely and
                    // adds no spacing for them, so the slot takes its gap with it
                    // rather than leaving a hole where the sleeve was. The badge
                    // and the hover overlay are children of it and go too.
                    Item {
                        width: root.showArt ? root.artworkSize : 0
                        height: parent.height
                        visible: width > 0

                        CoverArt {
                            id: rowArt
                            anchors.centerIn: parent
                            width: root.artworkSize
                            height: width
                            radius: 7
                            tier: 128
                            maskSource: root.rowArtMask
                            hash: String(rowItem.coverHash || "")
                            url: String(rowItem.coverUrl || "")
                            placeholderText: rowItem.titleText
                            showPlaceholderGlyph: false
                        }

                        // Attention badge, pinned to the artwork's corner.
                        //
                        // Over the art rather than beside it because the art is the
                        // first thing read on a row and, on a row that matched
                        // nothing, the least trustworthy: what it shows is whatever
                        // was embedded in the user's own file, not a match Kroma
                        // stands behind.
                        //
                        // It carries the same glyph the status cell does, so the
                        // two ends of a wide row agree rather than each telling
                        // half the story: the badge is what is legible while
                        // scanning down the artwork, the cell is what is legible
                        // when reaching for the button.
                        //
                        // Below the hover overlay in z, so hovering to play or open
                        // a row still darkens the badge with everything else rather
                        // than leaving it floating over a dimmed thumbnail.
                        S.Part {
                            name: "warningBadge"
                            kind: S.Part.Item
                            theme: S.ThemeScope.instance
                            objectName: "unmatchedBadge"
                            visible: rowItem.needsAttention
                            x: rowArt.x + rowArt.width - width + 4
                            y: rowArt.y - 4
                            width: 18
                            height: 18

                            S.Icon {
                                theme: S.ThemeScope.instance
                                anchors.centerIn: parent
                                name: rowItem.importState === "needsMetadata"
                                      ? "search" : "warning"
                                size: 12
                                // `strokeWidth` is in grid units, so it scales with
                                // `size` — the default 1.7 comes out at well under a
                                // pixel this small and the glyph collapses into a
                                // smudge. 2.8 lands back on a visible line.
                                strokeWidth: 1.4
                                color: parent.ink
                            }
                        }

                        LibraryPlayButton {
                            objectName: "songArtworkPlayButton"
                            anchors.fill: rowArt
                            artworkOverlay: true
                            artworkRadius: rowArt.radius
                            displayTitle: rowItem.titleText
                            iconName: rowItem.artAction === "external" ? "external" : "play"
                            actionName: rowItem.artAction === "external" ? "Open " : "Play "
                            enabled: rowItem.artAction !== ""
                            opacity: enabled && (rowHover.hovered || rowItem.activeFocus || hovered || visualFocus) ? 1 : 0
                            onClicked: rowItem.triggerArtAction()
                        }
                    }

                    // ------------------------------------------ title / artist
                    //
                    // The elastic column: it has no stored width and takes whatever
                    // the data columns leave. On the playing row of a numberless
                    // list it also gives back the width of the meter slot, so
                    // everything to its right stays put.
                    Column {
                        width: root.columnLayout
                               ? Math.max(20, root.columnLayout.titleWidth - rowItem.meterShift)
                               : parent.width - x - trailing.width - theme.metrics.spacing
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 3

                        C.Label {
                            width: parent.width
                            text: rowItem.titleText
                            elide: Text.ElideRight
                            color: rowItem.isPlaying ? Ink.accent(theme) : theme.palette.text
                            textStyle: "subheading"
                            font.weight: Font.DemiBold
                            Behavior on color {
                                enabled: !rowItem._settling
                                ColorAnimation { duration: theme.motion.durationFast }
                            }
                        }

                        C.Label {
                            width: parent.width
                            text: rowItem.artistText
                            elide: Text.ElideRight
                            visible: text !== ""
                            textStyle: "caption"
                        }
                    }

                    // -------------------------------------------- the columns
                    //
                    // Structure and widths are deliberately separate: the Repeater's
                    // model changes only when a column is switched on, reordered or
                    // dropped, while widths are a map that is reassigned freely. A
                    // resize drag therefore re-evaluates width bindings and rebuilds
                    // no delegates at all.
                    Repeater {
                        id: cells
                        model: root.columnLayout ? root.columnLayout.renderedColumns : []

                        delegate: Item {
                            id: cell

                            required property var modelData
                            readonly property var colDef: modelData

                            width: {
                                var w = root.columnLayout.renderedWidths[colDef.key];
                                return (w !== undefined && w > 0) ? w : colDef.pref;
                            }
                            height: parent.height

                            C.Label {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                visible: cell.colDef.renderer !== "status"
                                text: cell.colDef.renderer === "status"
                                      ? "" : rowItem.cellText(cell.colDef)
                                elide: Text.ElideRight
                                horizontalAlignment:
                                      cell.colDef.align === "right" ? Text.AlignRight
                                    : cell.colDef.align === "centre" ? Text.AlignHCenter
                                    : Text.AlignLeft
                                textStyle: "meta"
                                font.features: cell.colDef.numeric ? ({ "tnum": 1 }) : ({})
                            }

                            // Only the status column pays for this; every other cell
                            // is the single Text above.
                            Loader {
                                anchors.fill: parent
                                active: cell.colDef.renderer === "status"
                                        && root.statusMode !== ""
                                sourceComponent: statusCell
                            }
                        }
                    }

                    // ------------------------------------------------ trailing
                    Item {
                        id: trailing
                        visible: !root.narrow
                        width: Catalog.MORE_W
                        height: parent.height

                        C.IconButton {
                            anchors.centerIn: parent
                            iconName: "more"
                            implicitWidth: Catalog.MORE_W
                            implicitHeight: implicitWidth
                            opacity: rowHover.hovered ? 1 : 0
                            enabled: rowHover.hovered
                            tip: ""
                            onClicked: rowItem.openMenu()
                            Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }
                        }
                    }
                }

                // Below the content Row (z: -1) so the download and overflow
                // buttons receive their own clicks instead of this swallowing them.
                MouseArea {
                    id: rowMouse
                    anchors.fill: parent
                    z: -1
                    acceptedButtons: Qt.LeftButton | Qt.RightButton

                    onClicked: function (event) {
                        if (event.button === Qt.RightButton) {
                            rowItem.openMenu()
                            return
                        }
                        // One press opens an artist or an album, where a track
                        // needs two. The asymmetry is the point: selecting a
                        // track is a step towards playing or editing several,
                        // but there is nothing a *set* of artists or records
                        // does, so a click that only selected one would be a
                        // click that did nothing.
                        if (rowItem.isArtist) {
                            deselectTimer.stop()
                            root.artistActivated(Number(rowItem.model.artistId) || -1)
                            return
                        }
                        if (rowItem.isAlbum) {
                            deselectTimer.stop()
                            root.albumActivated(Number(rowItem.model.albumId) || -1)
                            return
                        }
                        if (rowItem.isPlaylist) {
                            deselectTimer.stop()
                            root.playlistActivated(Number(rowItem.model.playlistId) || -1)
                            return
                        }
                        if (root.activationAction === "edit") {
                            rowItem.forceActiveFocus(Qt.MouseFocusReason)
                            rowItem.mouseFocus = true
                        }
                        root.handleClick(rowItem.uid,
                                         event.modifiers & Qt.ControlModifier,
                                         event.modifiers & Qt.ShiftModifier)
                    }
                    onDoubleClicked: function (event) {
                        if (event.button !== Qt.LeftButton)
                            return
                        // A double click slower than the pause will have dropped
                        // the selection between the two presses. The second press
                        // says the row was the target all along, so put it back —
                        // which is what lets the pause be short.
                        deselectTimer.stop()
                        if (!rowItem.selected)
                            root.handleClick(rowItem.uid, false, false)
                        // No artist or album branch here, deliberately: the first
                        // of the two clicks has already opened the page through
                        // onClicked and this row is no longer on screen.
                        // Anything written for either here would be unreachable.
                        if (root.sourceMode && !rowItem.inLibrary)
                            return
                        root.activateRow(rowItem.uid, rowItem.index, Number(rowItem.trackId) || -1)
                    }
                }
            }

            // Left accent bar on the playing row.
            Rectangle {
                opacity: rowCard.opacity
                anchors.left: rowCard.left
                anchors.verticalCenter: parent.verticalCenter
                width: 3
                height: rowItem.isPlaying ? 26 : 0
                radius: 2
                color: theme.palette.accent
                Behavior on height { NumberAnimation { duration: theme.motion.duration; easing.type: theme.motion.easing } }
            }
        }
    }

    Loader {
        id: songGridLoader
        anchors.fill: parent
        anchors.leftMargin: root.sideMargin
        anchors.rightMargin: root.sideMargin
        active: root.gridAvailable || root.gridMode
        onLoaded: root._pushVisibleRange()
        sourceComponent: LibraryGrid {
            objectName: "songGridView"
            scrollBarInset: root.sideMargin
            controller: root
            labelHeight: 54
            delegate: SongTile { table: root }
            tileSize: root.tileSize
            model: root.gridMode ? root.listVM : null
            visible: root.gridMode
            // As in the list. A tile is picked up any way it is dragged.
            acceptedButtons: Qt.NoButton
            onViewportChanged: if (root.gridMode && root.songGrid) root._pushVisibleRange()
        }
    }

    TrackGestures {
        id: gestures
        table: root
        view: root.gridMode && root.songGrid ? root.songGrid : list
        anchors.fill: root.gridMode ? songGridLoader : list
        // Under the rows, which take their clicks first. Over them it would lose them.
        z: -1
    }

    // All of the list, its column header included, so that the first row is easy to go above.
    TrackDrop {
        id: dropPlace
        anchors.fill: parent
        takes: root.takesTracks && (!root._ownRows || root._ownRows.length > 0)
        outlined: list.count === 0
        onDropped: carried => root._putDown(carried)
    }
    // The part they would go to, heading included, while they are held somewhere else.
    Rectangle {
        // The first row of it. A list that has just the one part, or none there yet, has no tint.
        readonly property int row: root._gaps.filter(gap => gap < root.dropRow).pop() ?? -1
        objectName: "dropSection"
        parent: list.contentItem
        z: 4
        visible: root._diverted && !root._dropAbove && row >= 0
        x: root.sideMargin - 8
        y: root.startOf(list) + row * root.rowHeight + root._gapsAbove(root._gaps, row - 1)
        width: list.width - 2 * x
        height: root._dropY - y
        radius: root.theme.metrics.radius
        color: root.theme.alpha(root.theme.palette.accent, 0.1)
    }
    // Where they would go. All of it in view, also above the first row.
    Rectangle {
        objectName: "dropLine"
        parent: list.contentItem
        z: 4
        visible: root.dropRow >= 0 && list.count > 0 && !root._dropAbove
        x: root.sideMargin - 8
        y: Math.max(list.contentY, Math.min(root._dropY - 1, list.contentY + list.height - height))
        width: list.width - 2 * x
        height: 2
        radius: 1
        color: root.theme.palette.accent
    }

    // Says it instead, when that is further up than the view goes.
    Rectangle {
        readonly property alias text: hintLabel.text
        objectName: "dropHint"
        visible: root._dropAbove && text !== ""
        z: 4
        anchors.horizontalCenter: parent.horizontalCenter
        y: list.y + root.theme.metrics.spacingSmall
        width: hintLabel.implicitWidth + 2 * root.theme.metrics.spacing
        height: hintLabel.implicitHeight + root.theme.metrics.spacingSmall
        radius: height / 2
        color: root.theme.palette.accent
        C.Label {
            id: hintLabel
            anchors.centerIn: parent
            text: root.insertHint
            color: root.theme.palette.accentInk
            textStyle: "fine"
            font.weight: Font.DemiBold
        }
    }

    // ---------------------------------------------------------- column header

    TrackColumnHeader {
        id: columnHeader
        visible: root.columnLayout !== null && root.columnHeaderHeight > 0
        y: root._headerY
        anchors.left: parent.left
        anchors.right: parent.right
        height: root.columnHeaderHeight
        z: 3

        layout: root.columnLayout
        sideMargin: root.sideMargin
        leadWidth: root.leadWidth
        trailWidth: root.trailWidth
        // Only paint a background once it is actually over the rows.
        pinned: root._sticky && root._headerY <= 0.5
        target: list

        sortDirections: root.sortDirections
        sortField: root.sortField
        sortAscending: root.sortAscending
        onSortRequested: (field, ascending) => root.sortRequested(field, ascending)
    }

    // ------------------------------------------------------------ empty state
    //
    // A sibling of the list, not a child: items declared inside a Flickable are
    // parented to its contentItem, which with no rows is zero-high — so an
    // empty state in there has nothing to centre itself in. Sitting out here it
    // centres in the viewport, minus whatever the header has not yet scrolled
    // out of the way.
    //
    // `_headerY` already carries the sticky arithmetic; adding the reserved
    // band gives the first y below the column header in both modes, and both
    // terms are zero when there is no header at all.
    Item {
        anchors.fill: parent
        anchors.topMargin: root._headerY + root.columnHeaderHeight
        // Faded in rather than switched on. `count` reaches zero the moment the
        // model lets go of the last row, which is while that row is still
        // gliding out — an empty state arriving at full strength underneath it
        // reads as two lists at once.
        //
        // Nothing to say and nothing to draw: a caller that sets `emptyText` to
        // "" wants silence, and the glyph alone used to go on speaking. That is
        // how a `disc` sat in the middle of the import panel through every scan.
        objectName: "trackEmptyState"
        opacity: root.count === 0 && root.emptyText !== "" && !root.loading
                 ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }

        Column {
            anchors.centerIn: parent
            spacing: theme.metrics.spacingSmall

            EmptyGlyph {
                anchors.horizontalCenter: parent.horizontalCenter
                name: root.mode === "search" ? "search" : "disc"
            }
            C.Label {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.emptyText
                textStyle: "tertiary"
            }
        }
    }

    property string emptyText: "Nothing here yet"

    // ------------------------------------------------------- loading state
    //
    // The other thing an empty list can mean. `emptyText` answers "there is
    // nothing"; this answers "there is nothing *yet*", which wants the opposite
    // treatment — not a sentence in the middle of a void, but the void filled
    // with the shape of what is coming.
    //
    // A sibling of the list for the same reason the empty state is one, and
    // sharing its offset so the bars start where the rows will. Gated on
    // `count` as well as on the flag: a caller that leaves `loading` set while
    // rows land would otherwise draw placeholders behind real content.
    // Deliberately unnamed. Six tables live in the one window, so an objectName
    // here would be six objects answering to it and `findChild` returning
    // whichever was built first — which is how this was caught. A test asking
    // about one table's loading state asks that table, through `loading`.
    SkeletonRows {
        anchors.fill: parent
        anchors.topMargin: root._headerY + root.columnHeaderHeight
        rowHeight: root.rowHeight
        sideMargin: root.sideMargin
        maxRows: root.loadingCount
        active: root.loading && root.count === 0
    }

    // How many rows the work in flight is going to produce, when that is known.
    // 0 while it is not — a scan has not counted the folder yet — and the
    // placeholders fill the panel instead.
    property int loadingCount: 0

    // Whether the list is waiting on work rather than genuinely empty. Off by
    // default: a list with nothing in it and nothing coming is the common case,
    // and it already has `emptyText` to say so.
    property bool loading: false

    // ------------------------------------------------------------ row menu

    S.Menu {
        id: rowMenu
        objectName: "trackContextMenu"

        ActionMenuItem {
            text: "Play from here"
            iconName: "play"
            visible: root._offersList
            height: visible ? implicitHeight : 0
            onTriggered: {
                var row = root._rowForMenu()
                if (row >= 0) root.playFrom(row)
            }
        }

        ActionMenuItem {
            text: root._idsForMenu().length > 1
                  ? "Play " + root._idsForMenu().length + " tracks"
                  : root._offersList ? "Play only this song"
                  : root.mode === "queue" ? "Play" : "Play now"
            iconName: root._offersList ? "note" : "play"
            enabled: root._menuTrackId > 0 || root.mode === "queue"
            onTriggered: root.playRows(root._rowsForMenu(), root._idsForMenu())
        }

        ActionMenuItem {
            text: "Play next"
            iconName: "next"
            visible: root.mode !== "queue"
            height: visible ? implicitHeight : 0
            enabled: root._idsForMenu().length > 0
            // The whole selection, in display order: rows 4 and 8 land in
            // queue slots 1 and 2.
            onTriggered: queueVM.insertNextEntries(root.entriesFor(root._idsForMenu()))
        }

        ActionMenuItem {
            text: root._idsForMenu().length > 1 ? "Add all to queue" : "Add to queue"
            iconName: "plus"
            visible: root.mode !== "queue"
            height: visible ? implicitHeight : 0
            enabled: root._idsForMenu().length > 0
            onTriggered: queueVM.appendEntries(root.entriesFor(root._idsForMenu()))
        }

        PinMenuRow {
            contentType: root._menuContentType
            contentId: root._menuContentId
            eligible: root._rowsForMenu().length <= 1
                && (contentType !== "track" || root._idsForMenu().length === 1)
        }
        PanelMenuRow {
            contentType: root._menuContentType
            contentId: root._menuContentId
            eligible: root._rowsForMenu().length <= 1
        }

        MenuSeparator {
            padding: 0
            topPadding: 4
            bottomPadding: 4
            contentItem: Rectangle { implicitHeight: 1; color: theme.palette.border }
        }

        ActionMenuItem {
            text: "Add to playlist…"
            iconName: "playlist"
            enabled: root._idsForMenu().length > 0
            onTriggered: addToPlaylist.openFor(root._idsForMenu())
        }
        OpinionMenuRow { objectName: "favoriteRow"; songs: root._libraryIdsForMenu() }
        OpinionMenuRow { objectName: "suggestLessRow"; opinion: "less"; songs: root._libraryIdsForMenu() }

        ActionMenuItem {
            objectName: "generateBackingRow"
            text: root._libraryIdsForMenu().length > 1
                  ? "Generate backing tracks" : "Generate backing track"
            iconName: "mic"
            // Source rows are not in the library and import candidates are not
            // in it yet, so neither has anything to attach an instrumental to.
            // And nothing is offered unless an enabled plugin makes them.
            readonly property bool offered: root.mode !== "search"
                                            && root._libraryIdsForMenu().length > 0
                                            && backingVM.available
            visible: offered
            height: visible ? implicitHeight : 0
            onTriggered: root.generateBackingRequested(root._libraryIdsForMenu())
        }

        MenuSeparator {
            padding: 0
            topPadding: 4
            bottomPadding: 4
            contentItem: Rectangle { implicitHeight: 1; color: theme.palette.border }
        }

        ActionMenuItem {
            // The playing row stays in the queue, so it is not counted, and on
            // its own there is nothing here to offer.
            readonly property int removable: root._rowsForMenu().filter(
                function (row) { return row >= root._minDropRow }).length
            objectName: "removeFromQueueRow"
            text: removable > 1 ? "Remove " + removable + " from queue"
                                : "Remove from queue"
            iconName: "x"
            visible: root.mode === "queue" && removable > 0
            height: visible ? implicitHeight : 0
            onTriggered: queueVM.removeSelected()
        }

        ActionMenuItem {
            text: "Remove from playlist"
            iconName: "x"
            visible: root.mode === "playlist"
            height: visible ? implicitHeight : 0
            onTriggered: root.listVM.removeSelectedFromPlaylist()
        }

        // Off the album, not out of the library — the same distinction the
        // playlist row above makes, and the reason both say "remove from"
        // rather than "delete".
        ActionMenuItem {
            text: "Remove from this album"
            iconName: "x"
            visible: root.mode === "album"
            height: visible ? implicitHeight : 0
            onTriggered: root.listVM.removeSelectedFromAlbum()
        }

        ActionMenuItem {
            text: root._importRemovable > 1
                  ? "Remove " + root._importRemovable + " from list"
                  : "Remove from list"
            iconName: "x"
            // The import tab is the one view with no `mode` of its own — it
            // borrows "library" — so it is the status column that names it.
            //
            // Nothing is deleted here: these rows are candidates that have not
            // been saved, so this is the same kind of taking-out-of-a-list as
            // the two above, and wears the same icon rather than the trash.
            visible: root.statusMode === "import"
            height: visible ? implicitHeight : 0
            // Disabled, not hidden, when the only row selected is the one being
            // written: the item is still the answer to "how do I get rid of
            // this", and vanishing would read as the tab not offering it.
            enabled: root._importRemovable > 0
            onTriggered: {
                importVM.removeSelected()
                // The import model is not a TrackListModel and emits no
                // selectionChanged, so `_resyncSelection` never runs for it and
                // the table would keep uids for rows that are gone — leaving
                // the details panel showing one of them. Same reason
                // confirmDelete clears below.
                root.clearSelection()
            }
        }

        ActionMenuItem {
            text: "Edit"
            iconName: "edit"
            // One track only. The editor holds a single track's data, and the
            // per-track tools it exists to grow into have no batch meaning —
            // so a multi-row selection gets no offer rather than a bad one.
            // The id check also drops source rows and import candidates, which
            // have no library row behind them yet.
            visible: root._idsForMenu().length === 1 && root._menuTrackId > 0
            height: visible ? implicitHeight : 0
            onTriggered: root.editTrackRequested(root._menuTrackId)
        }

        ActionMenuItem {
            id: importLocalRow
            text: "Import local file…"
            iconName: "stash"
            // For the case where you already have the audio and Kroma has the
            // name for it: an untagged file plus the result you just found.
            //
            // Source rows only, and only ones that are not in the library
            // already — a row with a green tick has both halves and nothing to
            // join. One row at a time, because one file gets one track's
            // metadata; `_menuRows` rather than `_idsForMenu()` because such a
            // row has no library id to be counted by.
            visible: root.sourceMode
                     && root._menuTrackId <= 0
                     && root._menuRows.length <= 1
            height: visible ? implicitHeight : 0
            onTriggered: {
                // Taken now rather than when the dialog is accepted: the picker
                // outlives the menu, and by the time it closes `_menuUid` may
                // belong to whatever was right-clicked next.
                root._importMeta =
                    (root.listVM && typeof root.listVM.sourceRow === "function")
                    ? root.listVM.sourceRow(root._menuUid) : null
                if (root._importMeta)
                    importFileDialog.open()
            }
        }

        ActionMenuItem {
            text: "Delete from library"
            iconName: "trash"
            styleName: "dangerMenuItem"
            // Deliberately unavailable on a multi-row selection. Deleting from
            // the library erases the audio file too, and offering that behind
            // one click for a selection the user may not have fully checked is
            // how libraries get destroyed by accident.
            visible: root._idsForMenu().length === 1
            height: visible ? implicitHeight : 0
            enabled: root._menuTrackId > 0
            onTriggered: confirmDelete.open()
        }
    }

    /* What the enabled plugins offer for the right-clicked row — open it where
     * it came from, copy its id, run something of their own — resolved by
     * `pluginsVM.actionsFor`, which leaves out what is not for this row. Each becomes a menu row,
     * inserted just above Import local file…: a Menu has no Repeater, so an
     * Instantiator makes the rows and `insertItem` places them. */
    property var _menuActions: []

    Instantiator {
        model: root._menuActions
        delegate: ActionMenuItem {
            required property var modelData
            text: String(modelData.label || "")
            iconName: String(modelData.iconName || "")
            iconSource: String(modelData.iconUrl || "")
            onTriggered: root._runAction(modelData)
        }
        onObjectAdded: (index, object) => {
            var at = rowMenu.count;
            for (var i = 0; i < rowMenu.count; ++i) {
                if (rowMenu.itemAt(i) === importLocalRow) { at = i; break; }
            }
            rowMenu.insertItem(at, object);
        }
        onObjectRemoved: (index, object) => rowMenu.removeItem(object)
    }

    function _runAction(action) {
        if (!action)
            return;
        if (action.kind === "run") {
            pluginsVM.runAction(action.id, "track", action.value);
        } else if (action.kind === "openUrl") {
            Qt.openUrlExternally(String(action.value));
        } else if (action.kind === "copy") {
            clipboardProxy.text = String(action.value);
            clipboardProxy.selectAll();
            clipboardProxy.copy();
            clipboardProxy.deselect();
            root.copied(String(action.value));
        }
    }

    // Whether the menu has to tell the list from the song. A selection is played
    // as it is, without the rest.
    readonly property bool _offersList:
        playsAsCollection && _menuTrackId > 0 && _idsForMenu().length === 1

    // How many selected rows the import list would actually give up — the
    // selection, less the row being written right now, which Remove leaves
    // alone. Zero anywhere that is not the import tab.
    //
    // Hoisted out of the menu row because `text` and `enabled`
    // bindings are evaluated for every TrackTable in the app, not only the one
    // on screen, and only one of them has an import list behind it.
    readonly property int _importRemovable:
        root.statusMode === "import" ? importVM.removableSelectedCount : 0

    AddToPlaylistDialog {
        id: addToPlaylist
    }

    // QML has no clipboard API; a read-only TextInput's own copy() is the
    // standard way to reach one. Nothing to see here — it exists for that call
    // alone, which works whether or not the item is drawn.
    TextInput {
        id: clipboardProxy
        visible: false
        readOnly: true
    }

    // The audio for a source row, off the user's own disk. Same filters as the
    // Library page's importer, so both doors into the import list accept the
    // same files; the authoritative set is MEDIA_EXTENSIONS in the backend.
    FileDialog {
        id: importFileDialog
        title: "Choose the audio file for “" + root._menuTitle + "”"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Audio files (*.aac *.flac *.m4a *.mp3 *.ogg *.opus *.wav)",
                      "All files (*)"]
        onAccepted: {
            importVM.importFileAs(selectedFile, root._importMeta)
            root.importPageRequested()
        }
    }

    // Only ever reached with a single row selected — the menu item that opens
    // it is hidden otherwise.
    ConfirmDialog {
        id: confirmDelete
        title: "Delete from library?"
        body: "“" + root._menuTitle + "” will be permanently removed "
              + "from your library, along with its audio file."
        confirmText: "Delete"
        danger: true
        onConfirmed: {
            playerVM.deleteTrack(root._menuTrackId)
            root.clearSelection()
        }
    }
}
