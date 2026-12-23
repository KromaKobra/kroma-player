import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import QtQuick.Dialogs
import App
import "../controls"

// The playing track's words: reading them, editing them, retiming them.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    readonly property bool hasLyrics: lyricVM.has_lyrics
    readonly property bool occupied: hasLyrics || editing

    // Edit mode is GUI-local state on purpose. The backend holds the stored
    // document and hears from the editor exactly once, on save — a per-keystroke
    // conversation would mean rewriting the list the fields are reading from,
    // and Qt drops a text field's binding the moment somebody types into it.
    // Same rule docs/VIEWMODELS.md states for editVM.
    //
    // A retime is the opposite: the session lives in the view model, because it
    // drives playback and a GUI holds no playback logic.
    property bool editing: false
    readonly property bool retiming: lyricVM.is_retiming

    // Set by the edit_failed handler below, read back synchronously by
    // saveDraft(). saveLyricsFor() is a direct call, so a refusal has already
    // arrived by the time it returns.
    property bool editRefused: false

    // Which editor the draft gets, and whether it has the choice. A document
    // with no timings has nothing to lay out in proportion, so it only ever
    // gets the rows; one that has them opens on the timeline and can be
    // switched back — the rows are still the faster way to retype a batch of
    // words, and the two edit the same draft.
    //
    // Both are decided in beginEdit() rather than bound to `lyricVM.is_synced`,
    // so a document cannot change editor underneath somebody as they type
    // times into it.
    property bool canUseTimeline: false
    property bool timelineDraft: false
    // Too narrow for the words beside their times, the timeline waits and the rows show.
    readonly property bool timelineFits: lyricsMeasure.width >= 260
    readonly property bool timelineShown: timelineDraft && timelineFits

    function toggleEditorMode() {
        if (root.canUseTimeline)
            root.timelineDraft = !root.timelineDraft
    }

    // Whose words the draft holds. Playback moves on underneath an open editor,
    // and a draft can be left and come back to, so the playing track is not the
    // answer by the time it is saved.
    property int draftTrackId: -1
    property string draftTitle: ""
    property real draftDuration: 0
    readonly property bool draftPlaying: draftTrackId === playerVM.current_track_id

    // Seed the editor from whatever is on screen. Pushed once, never bound —
    // from here the local model is the draft and the view model knows nothing
    // about it until saveDraft().
    function beginEdit() {
        draftModel.clear()
        if (lyricVM.is_synced) {
            var lines = lyricVM.synced_lines
            var times = lyricVM.synced_timestamps
            for (var i = 0; i < lines.length; i++)
                draftModel.append({ time: Fmt.timecode(times[i]), words: String(lines[i]) })
        } else {
            var plain = String(lyricVM.plain_text).split("\n")
            for (var j = 0; j < plain.length; j++)
                draftModel.append({ time: "", words: plain[j] })
        }
        if (draftModel.count === 0)
            draftModel.append({ time: "", words: "" })
        root.draftTrackId = playerVM.current_track_id
        root.draftTitle = playerVM.current_track_title
        root.draftDuration = playerVM.duration
        root.canUseTimeline = lyricVM.is_synced
        root.timelineDraft = root.canUseTimeline
        root.refreshSeconds()
        root.editing = true
    }

    function saveDraft() {
        root.editRefused = false
        // Handed over as the raw field text. The view model parses it, so a
        // typo is refused with the line number rather than silently becoming
        // zero.
        lyricVM.saveLyricsFor(root.draftTrackId, root.draftTimes(), root.draftWords())
        if (!root.editRefused)
            root.editing = false
    }

    // Everything about the track is settled as the dialog opens, because
    // playback can move on to another one while it is up.
    function beginExport() {
        exportPicker.trackId = playerVM.current_track_id
        exportPicker.nameFilters = lyricVM.is_synced ? ["Synced lyrics (*.lrc)"]
                                                     : ["Text files (*.txt)"]
        exportPicker.defaultSuffix = lyricVM.is_synced ? "lrc" : "txt"
        exportPicker.selectedFile = lyricVM.suggestedExportFile()
        exportPicker.open()
    }

    FileDialog {
        id: exportPicker
        objectName: "lyricsExportPicker"
        property int trackId: -1
        title: "Export lyrics"
        fileMode: FileDialog.SaveFile
        onAccepted: lyricVM.exportLyricsFor(trackId, selectedFile.toString())
    }

    // ---------------------------------------------------------- the draft
    //
    // Structural edits — insert, remove, move, split a paste — all end up
    // asking the view model what timecodes the affected rows should carry, so
    // that rule lives in one place and a GUI is not carrying its own copy of
    // it. Text edits stay entirely local; see saveDraft().

    ListModel { id: draftModel; objectName: "lyricsDraft" }

    // The draft's two columns, as plain arrays. Everything that reads the
    // whole draft — the save, the insertion rule, the re-sort — goes through
    // these rather than walking the model itself, so `ListModel.get()` is
    // called in one place.
    function draftTimes() {
        var out = []
        for (var i = 0; i < draftModel.count; i++)
            out.push(String(draftModel.get(i).time))
        return out
    }

    function draftWords() {
        var out = []
        for (var i = 0; i < draftModel.count; i++)
            out.push(String(draftModel.get(i).words))
        return out
    }

    // ------------------------------------------------- the numeric column
    //
    // A timeline lays its lines out in proportion, so it needs the draft's
    // timings as numbers rather than as the raw text of a field. Parsed by the
    // view model, like every other question the draft asks, so the GUI carries
    // no copy of the timecode parser — see lyricVM.parseTimes().
    //
    // Refreshed wherever the draft changes *structurally*, and never on a
    // keystroke: `0` on its way to becoming `01:30` would collapse the layout
    // under the cursor, which is the same reason resortLine() waits for a
    // commit.

    property var draftSeconds: []

    function refreshSeconds() {
        root.draftSeconds = lyricVM.parseTimes(root.draftTimes())
    }

    // The last moment the draft knows about. The timeline needs somewhere to
    // end even for a track whose duration the backend has not got — a file
    // with no audio reports 0, and dividing a layout by that is a warning at
    // best.
    readonly property real lastDraftTime: {
        var last = 0
        for (var i = 0; i < root.draftSeconds.length; i++) {
            var t = Number(root.draftSeconds[i])
            if (isFinite(t) && t > last)
                last = t
        }
        return last
    }

    // A boundary was dragged. Both columns move together, live: the numbers so
    // the two blocks either side resize under the pointer, and the text so the
    // gutter counts as it goes and the save path sees it. The array is
    // replaced rather than written into — a `var` property announces an
    // assignment and not a mutation.
    function moveBoundary(index, seconds) {
        if (index < 0 || index >= draftModel.count)
            return
        var next = root.draftSeconds.slice()
        next[index] = seconds
        root.draftSeconds = next
        draftModel.setProperty(index, "time", Fmt.timecode(seconds))
    }

    // A boundary was Ctrl+dragged: the line at `index` goes to `seconds` and
    // everything below it comes along, keeping the gap it had. Which is the
    // whole of "the song drifts from here on" — the timings are right relative
    // to each other and wrong relative to the track, so the fix is one number
    // applied to all of them rather than a line-by-line pass.
    //
    // Stated as the new absolute time of `index` rather than as a delta, the
    // same currency moveBoundary() takes, so a cancelled drag puts everything
    // back by asking for the time it started at.
    //
    // Lines with no time are left alone. There is nothing to offset, and
    // giving them one would quietly sync a document nobody asked to sync.
    function shiftBoundary(index, seconds) {
        if (index < 0 || index >= draftModel.count)
            return
        var next = root.draftSeconds.slice()
        var from = Number(next[index])
        if (!isFinite(from) || from < 0)
            return
        var delta = seconds - from
        if (delta === 0)
            return
        for (var i = index; i < next.length; i++) {
            var t = Number(next[i])
            if (!isFinite(t) || t < 0)
                continue
            next[i] = Math.max(0, t + delta)
            draftModel.setProperty(i, "time", Fmt.timecode(next[i]))
        }
        root.draftSeconds = next
    }

    // Insert `words` (an array) at `at`, timed by the backend's rule. The one
    // path every structural insert goes through — the plus button hands it one
    // empty string, a paste hands it the rest of the block.
    function insertLines(at, words) {
        if (!words || words.length === 0)
            return
        var times = lyricVM.insertionTimes(root.draftTimes(), at, words.length)
        for (var i = 0; i < words.length; i++)
            draftModel.insert(at + i, {
                time: Fmt.timecode(times[i]),
                words: String(words[i])
            })
        root.refreshSeconds()
    }

    function removeLine(index) {
        draftModel.remove(index)
        // The list is never empty: an editor with no rows has no way back to
        // having one, and clearing the last row's text and saving is already
        // how lyrics get deleted.
        if (draftModel.count === 0)
            draftModel.append({ time: "", words: "" })
        root.refreshSeconds()
    }

    // Commit a drag. The row has already been moved in the model so the list
    // could show where it would land; this is what re-times it once it is
    // there. Its own time is blanked first, or it would be its own neighbour.
    function retimeMoved(index) {
        draftModel.setProperty(index, "time", "")
        var times = lyricVM.insertionTimes(root.draftTimes(), index, 1)
        draftModel.setProperty(index, "time", Fmt.timecode(times[0]))
        root.refreshSeconds()
    }

    // A timecode was typed and committed. Only the one row moves — a typed
    // time is a statement about a single line, not a request to reflow.
    function resortLine(index) {
        var to = lyricVM.sortedIndex(root.draftTimes(), index)
        if (to !== index)
            draftModel.move(index, to, 1)
        root.refreshSeconds()
    }

    // ------------------------------------------------------- dragging a row
    //
    // The row index being dragged, -1 for none, and how far past its current
    // slot the pointer has travelled. The model is moved *live* as the pointer
    // crosses each row boundary — so the list shows where the row would land
    // rather than describing it — and only the timecode waits for the release.

    property int dragRow: -1
    property real dragOffset: 0
    property int dragOrigin: -1

    // One row plus the list's spacing. Rows are a fixed height, which is what
    // makes this a division rather than TrackTable's arithmetic.
    readonly property real dragRowPitch: editRowHeight + 4
    // Too narrow for both of a line's fields side by side, the words go underneath.
    readonly property bool narrowRows: lyricsMeasure.width < 300
    readonly property real editRowHeight: narrowRows ? 78 : 40

    function dragTo(delta) {
        if (root.dragRow < 0)
            return
        if (root.dragOrigin < 0)
            root.dragOrigin = root.dragRow

        var steps = Math.round(delta / root.dragRowPitch)
        var target = Math.max(0, Math.min(draftModel.count - 1,
                                          root.dragOrigin + steps))
        if (target !== root.dragRow) {
            draftModel.move(root.dragRow, target, 1)
            root.dragRow = target
        }
        // Whatever is left over after the whole-row moves, so the row tracks
        // the pointer between crossings instead of jumping a row at a time.
        root.dragOffset = delta - (root.dragRow - root.dragOrigin) * root.dragRowPitch
    }

    function endDrag(commit) {
        var row = root.dragRow
        var origin = root.dragOrigin
        root.dragRow = -1
        root.dragOffset = 0
        root.dragOrigin = -1
        if (row < 0)
            return
        if (!commit) {
            if (origin >= 0 && origin !== row)
                draftModel.move(row, origin, 1)
            return
        }
        if (row !== origin)
            root.retimeMoved(row)
    }

    // A multi-line paste landed in row `index`. The text before the cursor
    // keeps the row along with the first pasted line; the rest become rows
    // beneath it, and whatever was after the cursor rides on the last one —
    // which is what any text editor does with a paste, spread over rows
    // instead of over lines.
    function splitPaste(index, before, after, lines) {
        var parts = lyricVM.splitPastedLines(lines.join("\n"))
        if (parts.length === 0)
            return
        draftModel.setProperty(index, "words", before + String(parts[0]))
        if (parts.length === 1) {
            draftModel.setProperty(index, "words",
                                   before + String(parts[0]) + after)
            root.refreshSeconds()
            return
        }
        var rest = []
        for (var i = 1; i < parts.length; i++)
            rest.push(String(parts[i]))
        rest[rest.length - 1] = rest[rest.length - 1] + after
        root.insertLines(index + 1, rest)
    }

    // ---------------------------------------------------------------- nothing

    Column {
        objectName: "lyricsEmptyState"
        anchors.centerIn: parent
        width: parent.width - theme.metrics.spacingLarge * 2
        spacing: theme.metrics.spacing
        visible: !root.occupied

        C.Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: playerVM.has_current_track ? "No lyrics for this track" : "Nothing playing"
            textStyle: "tertiary"
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: theme.metrics.spacingSmall
            visible: playerVM.has_current_track

            C.Button {
                text: lyricVM.is_fetching ? "Searching…" : "Search"
                iconName: "stage-mic"
                enabled: !lyricVM.is_fetching
                onClicked: lyricVM.fetchLyrics()
            }
            C.Button {
                text: "Write"
                iconName: "edit"
                flat: true
                onClicked: root.beginEdit()
            }
        }
    }

    // ------------------------------------------------------------------ words

    Item {
        objectName: "lyricsPane"
        anchors.fill: parent
        anchors.margins: theme.metrics.spacing
        visible: root.occupied

        // The column is honestly half the window; the *text* is not.
        // Long lyric lines are unreadable at full width, so the lyrics
        // keep a readable measure and sit centred in the space. Up Next
        // is deliberately not wrapped — a queue row wants it all.
        Item {
            id: lyricsMeasure
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            // Wider than it was, because the reading type is larger:
            // the measure is a line-length budget, not a pixel one.
            width: Math.min(parent.width, 680)

            Item {
                id: lyricsHeader
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                height: draftNotice.visible ? 30 + draftNotice.height : 30

                C.Label {
                    id: lyricsTitle
                    anchors.left: parent.left
                    anchors.right: lyricsActions.left
                    anchors.rightMargin: theme.metrics.spacingSmall
                    anchors.verticalCenter: lyricsActions.verticalCenter
                    visible: width > 40
                    elide: Text.ElideRight
                    text: root.editing ? "EDITING LYRICS"
                        : (root.retiming ? "RETIMING" : "LYRICS")
                    color: root.editing || root.retiming ? Ink.accent(theme) : theme.palette.textTertiary
                    textStyle: "fine"
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.4
                }

                // Everything else in the window is about another track by now.
                C.Label {
                    id: draftNotice
                    objectName: "draftNotice"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 26
                    visible: root.editing && !root.draftPlaying
                    elide: Text.ElideRight
                    text: "For “" + root.draftTitle + "”, which is not playing"
                    textStyle: "caption"
                }

                // One row, three sets of buttons. Which set is showing
                // is the whole of the mode indicator, so nothing else
                // has to switch on the mode.
                Row {
                    id: lyricsActions
                    anchors.right: parent.right
                    y: (30 - height) / 2
                    spacing: 2

                    // -- reading
                    C.IconButton {
                        visible: !root.editing && !root.retiming
                        iconName: "stage-mic"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        enabled: !lyricVM.is_fetching && playerVM.has_current_track
                        tip: lyricVM.is_fetching ? "Searching…"
                                                     : "Search again for lyrics"
                        onClicked: lyricVM.fetchLyrics()
                    }
                    C.IconButton {
                        objectName: "lyricsEditButton"
                        visible: !root.editing && !root.retiming
                        iconName: "edit"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        tip: "Edit the words and their timings"
                        onClicked: root.beginEdit()
                    }
                    C.IconButton {
                        objectName: "lyricsRetimeButton"
                        visible: !root.editing && !root.retiming
                        iconName: "clock"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        enabled: playerVM.has_current_track
                        tip: "Retime: play the track and tap space on each line"
                        onClicked: lyricVM.beginRetime()
                    }
                    C.IconButton {
                        objectName: "lyricsExportButton"
                        visible: !root.editing && !root.retiming
                        iconName: "download"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        enabled: root.hasLyrics
                        tip: lyricVM.is_synced ? "Export lyrics as a synced .lrc file"
                                               : "Export lyrics as a .txt file"
                        onClicked: root.beginExport()
                    }

                    // -- editing a timeline
                    //
                    // Height is time, so the zoom is the only control
                    // the timeline needs that a row editor does not:
                    // it is how a half-second line becomes big enough
                    // to type into. Ctrl+wheel does the same thing
                    // anchored under the pointer.
                    C.IconButton {
                        visible: root.editing && root.timelineShown
                        iconName: "minus"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        enabled: editTimeline.pxPerSec > editTimeline.minPxPerSec
                        tip: "Zoom out"
                        onClicked: editTimeline.zoomOut()
                    }
                    C.Label {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: root.editing && root.timelineShown
                        text: Math.round(editTimeline.pxPerSec) + " px/s"
                        color: theme.palette.textTertiary
                        textStyle: "fine"
                        font.features: ({ "tnum": 1 })
                    }
                    C.IconButton {
                        visible: root.editing && root.timelineShown
                        iconName: "plus"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        enabled: editTimeline.pxPerSec < editTimeline.maxPxPerSec
                        tip: "Zoom in"
                        onClicked: editTimeline.zoomIn()
                    }
                    C.IconButton {
                        visible: root.editing && root.timelineShown
                        iconName: "target"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        checked: editTimeline.follow
                        styleName: "transportButton"    // its ink reads on the page in both modes
                        tip: editTimeline.follow
                                 ? "Following the playhead"
                                 : "Follow the playhead again"
                        onClicked: editTimeline.follow = true
                    }

                    // The two editors over one draft. Only offered
                    // where there is a choice — a document with no
                    // timings has no timeline to switch to.
                    C.IconButton {
                        objectName: "lyricsModeButton"
                        visible: root.editing && root.canUseTimeline && root.timelineFits
                        iconName: root.timelineDraft ? "rows" : "timeline"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        tip: root.timelineDraft
                                 ? "Edit as a list of lines"
                                 : "Edit on the timeline"
                        onClicked: root.toggleEditorMode()
                    }

                    // -- editing
                    //
                    // No "add a line" here: every row carries its own
                    // plus, which puts the new line where it is wanted
                    // rather than at the end.
                    C.IconButton {
                        visible: root.editing
                        iconName: "check"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        color: Ink.accent(theme)
                        tip: "Save"
                        onClicked: root.saveDraft()
                    }

                    // -- retiming
                    C.IconButton {
                        visible: root.retiming
                        iconName: "check"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        color: Ink.accent(theme)
                        enabled: lyricVM.can_finish_retime
                        tip: lyricVM.can_finish_retime
                                 ? "Finish and save the new timings"
                                 : "Keep going — some lines still have no time"
                        onClicked: lyricVM.finishRetime()
                    }

                    // -- both
                    C.IconButton {
                        visible: root.editing || root.retiming
                        iconName: "x"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        tip: "Cancel"
                        onClicked: {
                            root.editing = false
                            lyricVM.cancelRetime()
                        }
                    }
                }
            }

            // The hint takes its own height from its text, and the
            // panes below step down by that much rather than anchoring
            // to it: a wrapping Text whose `height` is written from its
            // own `implicitHeight` is a binding loop, because the
            // implicit height is what the height is derived from.
            C.Label {
                id: retimeHint
                anchors.top: lyricsHeader.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                visible: root.retiming
                wrapMode: Text.WordWrap
                text: "Space marks where the next line starts "
                      + "· Backspace steps back · Enter finishes · Esc cancels"
                color: theme.palette.textTertiary
                textStyle: "fine"
            }

            // What every pane below anchors to, so none of them has to
            // know whether the hint is showing.
            QtObject {
                id: paneTop
                readonly property real margin:
                    theme.metrics.spacing + (retimeHint.visible ? retimeHint.height + 6 : 0)
            }

            // Synced, and the retime session: one line per row, the
            // active line lifted and coloured. During a retime the
            // lines come from the session rather than the stored
            // document, because an unsynced document being given
            // timings has no `synced_lines` at all.
            ListView {
                id: lyricsList
                maximumFlickVelocity: 6000
                flickDeceleration: 3000
                ScrollGesture { target: lyricsList }
                anchors.top: lyricsHeader.bottom
                anchors.topMargin: paneTop.margin
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                visible: !root.editing && (lyricVM.is_synced || root.retiming)
                clip: true
                model: root.retiming ? lyricVM.retime_lines : lyricVM.synced_lines
                readonly property var timestamps: lyricVM.synced_timestamps
                spacing: 14
                currentIndex: lyricVM.current_line_index
                preferredHighlightBegin: height * 0.36
                preferredHighlightEnd: height * 0.52
                highlightRangeMode: ListView.ApplyRange
                highlightMoveDuration: theme.motion.durationSlow
                highlightMoveVelocity: -1

                ScrollBar.vertical: PaneScrollBar {}

                delegate: Item {
                    id: lyricRow
                    required property int index
                    required property var modelData

                    readonly property bool isCurrent: index === lyricVM.current_line_index
                    readonly property bool isPast: index < lyricVM.current_line_index

                    width: ListView.view.width
                    implicitHeight: Math.max(lyricText.implicitHeight,
                                             stampText.visible ? stampText.implicitHeight : 0)
                    height: implicitHeight

                    AbstractButton {
                        id: seekLine
                        anchors.fill: parent
                        visible: !root.retiming && lyricRow.index >= 0
                                 && lyricRow.index < lyricsList.timestamps.length
                        text: lyricRow.modelData
                        hoverEnabled: true
                        onClicked: playerVM.seek(lyricsList.timestamps[lyricRow.index])

                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        background: S.Part {
                            name: "lyricLine"
                            kind: S.Part.Item
                            theme: S.ThemeScope.instance
                            hovered: seekLine.hovered
                            focused: seekLine.visualFocus
                            pressed: seekLine.down
                        }
                    }

                    // The timings as they stand, shown only while a
                    // retime is running. A line already stamped shows
                    // its new time; one not yet reached shows the time
                    // it arrived with, dimmed, so the difference the
                    // session is making is visible as it happens.
                    C.Label {
                        id: stampText
                        anchors.left: parent.left
                        anchors.top: parent.top
                        width: 66
                        visible: root.retiming
                        readonly property real stamped:
                            root.retiming && lyricRow.index < lyricVM.retime_times.length
                            ? lyricVM.retime_times[lyricRow.index] : -1
                        readonly property real original:
                            lyricRow.index < lyricVM.synced_timestamps.length
                            ? lyricVM.synced_timestamps[lyricRow.index] : -1
                        text: Fmt.timecode(stamped >= 0 ? stamped : original)
                        color: stamped >= 0 ? Ink.accent(theme) : theme.alpha(theme.palette.text, 0.22)
                        textStyle: "small"
                        font.features: ({ "tnum": 1 })
                    }

                    C.Label {
                        id: lyricText
                        anchors.left: parent.left
                        anchors.leftMargin: stampText.visible ? stampText.width + theme.metrics.spacingSmall : 0
                        anchors.right: parent.right
                        anchors.top: parent.top
                        text: lyricRow.modelData
                        wrapMode: Text.WordWrap
                        // Three states, pulled well apart: the line
                        // being sung carries the eye, what is coming is
                        // legible, and what has gone is nearly out of
                        // the way.
                        color: seekLine.visible && (seekLine.hovered || seekLine.down || seekLine.visualFocus)
                               ? Ink.accent(theme) : lyricRow.isCurrent ? theme.palette.text
                             : (lyricRow.isPast ? theme.alpha(theme.palette.text, 0.16)
                                                : theme.alpha(theme.palette.text, 0.55))
                        textStyle: lyricRow.isCurrent ? "pageTitle" : "heading"
                        font.weight: lyricRow.isCurrent ? Font.Bold
                                   : (lyricRow.isPast ? Font.Normal : Font.DemiBold)
                        font.letterSpacing: lyricRow.isCurrent ? -0.3 : 0
                        lineHeight: 1.3

                        Behavior on color { ColorAnimation { duration: theme.motion.duration } }
                        Behavior on font.pixelSize { NumberAnimation { duration: theme.motion.duration } }
                    }
                }
            }

            // Unsynced: plain scrolling text.
            Flickable {
                id: plainLyricsFlick
                maximumFlickVelocity: 6000
                flickDeceleration: 3000
                ScrollGesture { target: plainLyricsFlick }
                anchors.top: lyricsHeader.bottom
                anchors.topMargin: paneTop.margin
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                visible: !root.editing && !root.retiming && !lyricVM.is_synced
                contentHeight: plainLyrics.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                ScrollBar.vertical: PaneScrollBar {}

                C.Label {
                    id: plainLyrics
                    width: parent.width
                    text: lyricVM.plain_text
                    wrapMode: Text.WordWrap
                    // Unsynced lyrics have no current line, so all of them sit a little
                    // below full strength, between a synced line to come and the one sung.
                    color: theme.alpha(theme.palette.text, 0.8)
                    textStyle: "heading"
                    lineHeight: 1.5
                }
            }

            // A document with no timings has nothing to lay out in
            // proportion, so it never leaves the row editor — and this
            // says where its timings come from, because a retime pass
            // is the tool for giving it a first set. A synced document
            // switched to the rows on purpose needs no such notice.
            C.Label {
                id: retimeNotice
                anchors.top: lyricsHeader.bottom
                anchors.topMargin: paneTop.margin
                anchors.left: parent.left
                anchors.right: parent.right
                visible: root.editing && !root.canUseTimeline
                wrapMode: Text.WordWrap
                text: "No timings yet — save these words, then use "
                      + "Retime to add them by ear."
                color: theme.palette.textTertiary
                textStyle: "fine"
            }

            // The editor. A timecode and the words per row, over a
            // local model — see beginEdit()/saveDraft() above for why
            // the draft lives here and not in the view model.
            ListView {
                id: editList
                maximumFlickVelocity: 6000
                flickDeceleration: 3000
                ScrollGesture { target: editList }
                objectName: "lyricsEditList"
                // Steps down past the notice rather than anchoring to
                // it, for the reason paneTop exists: the notice is only
                // sometimes there, and an invisible item still has a
                // height to anchor to.
                anchors.top: lyricsHeader.bottom
                anchors.topMargin: paneTop.margin
                                   + (retimeNotice.visible
                                      ? retimeNotice.height + 6 : 0)
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                visible: root.editing && !root.timelineShown
                clip: true
                model: draftModel
                spacing: 4

                ScrollBar.vertical: PaneScrollBar {}

                // A row lifted out of the list sits above the rest and
                // does not animate — it is under the cursor, and
                // easing it would put it behind the pointer.
                moveDisplaced: Transition {
                    NumberAnimation { properties: "y"; duration: theme.motion.durationFast }
                }

                delegate: Item {
                    id: editRow
                    required property int index
                    required property string time
                    required property string words

                    readonly property bool lifted: root.dragRow === index

                    width: ListView.view.width
                    height: root.editRowHeight
                    z: lifted ? 2 : 0

                    // Sub-row travel only: the model has already been
                    // moved for anything past half a row, so this is
                    // the remainder that keeps the row under the
                    // pointer between crossings. `y` belongs to the
                    // ListView, hence a transform.
                    transform: Translate {
                        y: editRow.lifted ? root.dragOffset : 0
                    }

                    S.Icon {
                        theme: S.ThemeScope.instance
                        id: grip
                        anchors.left: parent.left
                        anchors.leftMargin: 2
                        anchors.verticalCenter: parent.verticalCenter
                        name: "grip"
                        size: 16
                        color: editRow.lifted ? Ink.accent(theme)
                             : (gripMouse.containsMouse ? theme.palette.text : theme.palette.textTertiary)
                        Behavior on color { ColorAnimation { duration: theme.motion.durationFast } }
                    }

                    // Hand-rolled, like every other drag in this GUI —
                    // there is no DropArea or DelegateModel anywhere in
                    // the package. ArtistChips is the model to follow
                    // rather than TrackTable: a short list that moves
                    // its own model live so the row can show where it
                    // would land, with nothing committed until release.
                    MouseArea {
                        id: gripMouse
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: 24
                        hoverEnabled: true
                        acceptedButtons: Qt.LeftButton
                        // The row lives in a ListView that would
                        // otherwise spend this gesture scrolling.
                        preventStealing: true
                        cursorShape: editRow.lifted ? Qt.ClosedHandCursor
                                                    : Qt.OpenHandCursor

                        property real pressY: 0
                        property bool armed: false

                        onPressed: function (mouse) {
                            pressY = mapToGlobal(mouse.x, mouse.y).y
                            armed = false
                        }

                        onPositionChanged: function (mouse) {
                            if (!pressed)
                                return
                            var y = mapToGlobal(mouse.x, mouse.y).y
                            if (!armed) {
                                // The same 5px the column header and
                                // the artist chips wait for.
                                if (Math.abs(y - pressY) < 5)
                                    return
                                if (draftModel.count < 2)
                                    return
                                armed = true
                                root.dragRow = editRow.index
                            }
                            root.dragTo(y - pressY)
                        }

                        onReleased: {
                            if (armed)
                                root.endDrag(true)
                            armed = false
                        }

                        onCanceled: {
                            if (armed)
                                root.endDrag(false)
                            armed = false
                        }
                    }

                    C.TextField {
                        live: true
                        id: timeField
                        anchors.left: grip.right
                        anchors.leftMargin: theme.metrics.spacingSmall
                        y: (40 - height) / 2
                        // Same as the timeline's gutter less its
                        // margin, and for the same reason: narrower
                        // than this and the field scrolls a whole
                        // stamp down to its tail, which in a column of
                        // timecodes reads as a different time rather
                        // than as a clipped one.
                        width: 100
                        placeholderText: "--:--.--"
                        // Pushed, never bound. Typing assigns to
                        // `text` and would blow away a binding — the
                        // same rule TrackEditView.qml's syncFields()
                        // obeys. Pushed again whenever the *model*
                        // moves underneath it, which a drop and a
                        // paste both do, but never while it has focus.
                        Component.onCompleted: text = editRow.time
                        onEdited: function (value) {
                            draftModel.setProperty(editRow.index, "time", value)
                        }
                        // On commit, not on every keystroke: `0` on its
                        // way to becoming `01:30` would otherwise fling
                        // the row out from under the cursor.
                        onAccepted: root.resortLine(editRow.index)
                        onActiveFocusChanged: {
                            if (!activeFocus)
                                root.resortLine(editRow.index)
                        }
                    }

                    C.TextField {
                        live: true
                        id: wordsField
                        x: root.narrowRows ? timeField.x : timeField.x + timeField.width + theme.metrics.spacingSmall
                        y: root.narrowRows ? 40 : (40 - height) / 2
                        width: (root.narrowRows ? parent.width : insertButton.x - theme.metrics.spacingTiny) - x
                        placeholderText: "…"

                        // A long line in a narrow panel reads from its beginning.
                        Component.onCompleted: { text = editRow.words; cursorPosition = 0 }
                        onEdited: function (value) {
                            draftModel.setProperty(editRow.index, "words", value)
                        }
                        Keys.onPressed: function (event) {
                            if (!event.matches(StandardKey.Paste)) return
                            const lines = Clipboard.lines()
                            if (lines.length < 2) return
                            event.accepted = true
                            var at = cursorPosition
                            root.splitPaste(editRow.index,
                                            text.slice(0, at),
                                            text.slice(at),
                                            lines)
                        }
                    }

                    C.IconButton {
                        id: insertButton
                        anchors.right: removeButton.left
                        y: (40 - height) / 2
                        iconName: "plus"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        tip: "Add a line beneath this one"
                        onClicked: root.insertLines(editRow.index + 1, [""])
                    }

                    C.IconButton {
                        id: removeButton
                        anchors.right: parent.right
                        y: (40 - height) / 2
                        iconName: "trash"
                        implicitWidth: 28
                        implicitHeight: implicitWidth
                        tip: "Remove this line"
                        onClicked: root.removeLine(editRow.index)
                    }

                    // The model moving under a delegate is the one case
                    // the push-once rule does not cover, and both of
                    // these are ways it happens: a drop re-times a row,
                    // a paste rewrites one. Skipped while the field has
                    // focus, so nothing is ever taken out from under
                    // somebody's hands.
                    onTimeChanged: if (!timeField.activeFocus) timeField.text = editRow.time
                    onWordsChanged: if (!wordsField.activeFocus) {
                        wordsField.text = editRow.words
                        wordsField.cursorPosition = 0
                    }
                }
            }

            // The same draft, laid out in proportion. A synced
            // document goes here instead of into the rows above: the
            // geometry *is* the timing, so judging one is looking at
            // it. The component owns geometry and gesture only —
            // every mutation comes back through a signal and is
            // applied by the draft functions at the top of this file,
            // so the rules stay in one place.
            LyricsTimeline {
                id: editTimeline
                objectName: "lyricsTimeline"
                anchors.top: lyricsHeader.bottom
                anchors.topMargin: paneTop.margin
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                visible: root.editing && root.timelineShown

                model: draftModel
                seconds: root.draftSeconds
                // Only the draft's own track has a playhead to show or to move.
                live: root.draftPlaying
                position: playerVM.position
                // The guard is not decoration: a track whose audio the
                // backend has not read reports a duration of 0, and
                // there is no timeline to draw over no seconds.
                extent: Math.max(root.draftPlaying ? playerVM.duration : root.draftDuration,
                                 root.lastDraftTime + 5, 1)

                onSeekRequested: function (seconds) {
                    if (root.draftPlaying) playerVM.seek(seconds)
                }
                onBoundaryMoved: function (index, seconds) {
                    root.moveBoundary(index, seconds)
                }
                onBoundaryShifted: function (index, seconds) {
                    root.shiftBoundary(index, seconds)
                }
                onInsertRequested: function (index) { root.insertLines(index, [""]) }
                onRemoveRequested: function (index) { root.removeLine(index) }
                onWordsEdited: function (index, text) {
                    draftModel.setProperty(index, "words", text)
                }
                onWordsPasted: function (index, before, after, lines) {
                    root.splitPaste(index, before, after, lines)
                }
                onTimeEdited: function (index, text) {
                    draftModel.setProperty(index, "time", text)
                }
                onTimeCommitted: function (index) { root.resortLine(index) }
            }
        }
    }

    // "No lyrics found" is an ordinary answer, not a failure, so this shows as a
    // plain toast rather than an error one — the same wiring TrackEditView uses
    // for its own view model's messages.
    Connections {
        target: lyricVM
        function onFetch_failed(message) { toast.show(message, false) }
        function onLyrics_exported(path) {
            toast.show("Exported " + path.split(/[\\/]/).pop(), false)
        }
        function onExport_failed(message) { toast.show(message, true) }

        // A refused save *is* an error — the user typed something that cannot
        // be stored, and the editor stays open on top of it rather than
        // throwing it away. See saveDraft().
        function onEdit_failed(message) {
            root.editRefused = true
            toast.show(message, true)
        }
    }

    // A seek is a jump, and the timeline's playhead interpolates between the
    // few position updates a second the backend sends — so without this it
    // would glide across the whole gap instead of arriving. Jumping is also a
    // statement about where you want to be looking, which is why it puts
    // following back on.
    Connections {
        target: playerVM
        function onSeeked(seconds) { editTimeline.snap() }
    }

    Toast { id: toast }
}
