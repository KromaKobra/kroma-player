import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Dialogs
import App
import "../controls"
import "../dialogs"

/*
 * The playing track's lyrics: to read, or open in one of two editors. Which of those it
 * is, is chosen in the panel's heading. See LyricsHeading.
 *
 * What is being edited belongs to the track it was opened on. It stays open while the
 * queue moves on, the panel is moved or another page is shown in it, and it is stored for
 * that track. The words are kept by their editor and the timings by `lyricTimingVM`.
 */
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Where the heading of the panel this is on has room for its buttons.
    property Item headingHost: null

    readonly property bool hasLyrics: lyricVM.has_lyrics
    property bool writing: false
    readonly property bool timing: lyricTimingVM.is_open
    readonly property bool editing: writing || timing
    onEditingChanged: if (!editing) lyricVM.endEdit()
    readonly property bool occupied: hasLyrics || editing
    // Whether there is anything to lose. The window asks before it closes then.
    readonly property bool dirty: writing && words.changed || timing && lyricTimingVM.changed
    // Whether the keyboard is on what is edited here. Ctrl+S is for that then.
    readonly property bool holdsKeys: writing && words.holdsKeys || timing && timings.activeFocus

    // Whose lyrics are being edited.
    property int draftTrackId: -1
    property string draftTitle: ""
    property real draftDuration: 0
    readonly property bool draftPlaying: draftTrackId === playerVM.current_track_id
    // Whether they had no timings to edit yet.
    property bool _adding: false

    // Opens the lyrics on screen: "words" or "timings".
    function open(mode) {
        _begin(mode, playerVM.current_track_id, playerVM.current_track_title, playerVM.duration)
        // Without timings there is nothing to do but to play the song.
        if (timing && _adding) lyricTimingVM.beginTap(-1)
    }
    function _begin(mode, trackId, title, duration) {
        if (mode === "timings" && !lyricTimingVM.open(trackId)) return
        const sheet = lyricVM.beginEdit(trackId)
        toast.dismiss()
        draftTrackId = trackId
        draftTitle = title
        draftDuration = duration
        if (timing) {
            _adding = !lyricTimingVM.complete
            timings.open()
        } else {
            writing = true
            words.open(sheet)
        }
    }

    // Both undo with the window's own keys. The page of words itself waits for a click, so
    // that nothing is typed into it by accident.
    function takeKeys() { (timing ? timings : words).forceActiveFocus(Qt.OtherFocusReason) }

    function save() {
        if (timing) return lyricTimingVM.save()
        if (!words.changed) return _close()
        const what = lyricVM.checkWords(draftTrackId, words.text)
        if (what.deletes) deleteDialog.open()
        else if (what.losesTimings) otherWordsDialog.open()
        else _store(what.estimated)
    }
    function _store(estimated) {
        _refused = false
        lyricVM.saveWordsFor(draftTrackId, words.text)
        if (_refused) return
        _close()
        if (!estimated) return
        const id = draftTrackId, title = draftTitle, duration = draftDuration
        toast.show(estimated === 1 ? "1 timing estimated" : estimated + " timings estimated", false,
                   "Check", () => _begin("timings", id, title, duration))
    }
    // Set by onEdit_failed, before saveWordsFor returns.
    property bool _refused: false

    function cancel() {
        if (dirty) discardDialog.open()
        else _close()
    }
    function _close() {
        writing = false
        lyricTimingVM.close()
    }

    ConfirmDialog {
        id: discardDialog
        objectName: "discardLyricsDialog"
        title: "Discard unsaved edits?"
        body: "Your changes to these lyrics haven't been saved. Closing them throws them away."
        confirmText: "Discard"
        cancelText: "Keep editing"
        danger: true
        onConfirmed: root._close()
    }
    ConfirmDialog {
        id: otherWordsDialog
        objectName: "otherWordsDialog"
        title: "Save without timings?"
        body: "These look like the words of another song, so the timings there are don't fit them. You can add new ones after saving."
        confirmText: "Save without timings"
        cancelText: "Keep editing"
        danger: true
        onConfirmed: root._store(0)
    }
    ConfirmDialog {
        id: deleteDialog
        objectName: "deleteLyricsDialog"
        title: "Delete these lyrics?"
        body: "There are no words left on the page. Saving it removes the lyrics of this track."
        confirmText: "Delete"
        cancelText: "Keep editing"
        danger: true
        onConfirmed: root._store(0)
    }

    // Everything about the track is settled as a dialog opens, because playback can move
    // on to another one while it is up.
    function beginExport(synced) {
        exportPicker.trackId = playerVM.current_track_id
        exportPicker.synced = synced
        exportPicker.nameFilters = synced ? ["Synced lyrics (*.lrc)"] : ["Text files (*.txt)"]
        exportPicker.defaultSuffix = synced ? "lrc" : "txt"
        exportPicker.selectedFile = lyricVM.suggestedExportFile(synced)
        exportPicker.open()
    }

    FileDialog {
        id: exportPicker
        objectName: "lyricsExportPicker"
        property int trackId: -1
        property bool synced: false
        title: "Export lyrics"
        fileMode: FileDialog.SaveFile
        onAccepted: lyricVM.exportLyricsFor(trackId, selectedFile.toString(), synced)
    }

    function searchAgain() {
        if (!lyricVM.edited_by_hand) return lyricVM.fetchLyrics()
        replaceDialog.trackId = playerVM.current_track_id
        replaceDialog.open()
    }
    ConfirmDialog {
        id: replaceDialog
        objectName: "replaceLyricsDialog"
        property int trackId: -1
        title: "Replace your lyrics?"
        body: "You wrote or changed these lyrics. If the search finds others, yours are replaced."
        confirmText: "Search"
        cancelText: "Keep mine"
        danger: true
        onConfirmed: if (trackId === playerVM.current_track_id) lyricVM.fetchLyrics()
    }

    LyricsHeading {
        parent: root.headingHost
        visible: root.visible && root.occupied
        title: root.timing ? (root._adding ? "Add timings" : "Edit timings") : root.writing ? "Edit words" : ""
        synced: lyricVM.is_synced
        searching: lyricVM.is_fetching
        savable: !root.timing || lyricTimingVM.complete
        narrow: root.width < 300
        song: playerVM.current_track_id
        onEditRequested: mode => root.open(mode)
        onSearchRequested: root.searchAgain()
        onExportRequested: synced => root.beginExport(synced)
        onSaveRequested: root.save()
        onCancelRequested: root.cancel()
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
                onClicked: root.open("words")
            }
        }
    }

    // ------------------------------------------------------------------ words

    Item {
        objectName: "lyricsPane"
        anchors.fill: parent
        visible: root.occupied

        // To the panel's edges, because how much of it the words take is the reader's to say.
        LyricsReader {
            anchors.fill: parent
            visible: root.hasLyrics && !root.editing
            synced: lyricVM.is_synced
            lines: lyricVM.synced_lines
            times: lyricVM.synced_timestamps
            text: lyricVM.plain_text
            current: lyricVM.current_line_index
            song: playerVM.current_track_id
            onSeekRequested: seconds => playerVM.seek(seconds)
        }

        // Everything else in the window is about another track by now.
        C.Label {
            id: notice
            objectName: "draftNotice"
            anchors { left: parent.left; right: parent.right; top: parent.top }
            leftPadding: theme.metrics.spacing
            rightPadding: theme.metrics.spacing
            bottomPadding: theme.metrics.spacingSmall
            visible: root.editing && !root.draftPlaying
            elide: Text.ElideRight
            text: "For “" + root.draftTitle + "”, which is not playing"
            textStyle: "caption"
        }

        // Neither is enabled while it is closed, so that it lets go of the keyboard.
        LyricsWordsEditor {
            id: words
            anchors { left: parent.left; right: parent.right; top: notice.visible ? notice.bottom : parent.top; bottom: parent.bottom }
            visible: root.writing
            enabled: root.writing
            onSaveRequested: root.save()
            onCancelRequested: root.cancel()
        }
        LyricsTimingEditor {
            id: timings
            anchors { left: parent.left; right: parent.right; top: notice.visible ? notice.bottom : parent.top; bottom: parent.bottom }
            visible: root.timing
            enabled: root.timing
            songLength: root.draftPlaying ? playerVM.duration : root.draftDuration
            onSaveRequested: root.save()
            onCancelRequested: root.cancel()
        }
    }

    // "No lyrics found" is an ordinary answer, not a failure, so this shows as a
    // plain toast rather than an error one.
    Connections {
        target: lyricVM
        function onFetch_failed(message) { toast.show(message, false) }
        function onLyrics_exported(path) {
            toast.show("Exported " + path.split(/[\\/]/).pop(), false)
        }
        function onExport_failed(message) { toast.show(message, true) }
        // The page stays open on top of what could not be stored.
        function onEdit_failed(message) {
            root._refused = true
            toast.show(message, true)
        }
    }
    Connections {
        target: lyricTimingVM
        function onFailed(message) { toast.show(message, true) }
    }

    Toast { id: toast; objectName: "lyricsToast" }
}
