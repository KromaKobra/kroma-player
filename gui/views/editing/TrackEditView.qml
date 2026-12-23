import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Dialogs
import App
import "../../components/artwork"
import "../../components/chips"
import "../../components/dialogs"
import "../../components/editing"

// One track's metadata, as the form of the editor. EditSheet draws what is around it, and
// opens it over whichever page Edit was chosen on.
//
// Single-track on purpose. This is where the per-track tools belong, and "detect this
// track's key" or "pitch this track down" have no batch meaning, so the menu entry that
// opens it hides itself on a multi-row selection.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // What every form has for EditSheet: a title, a line under it, whether something is at
    // work on the record, and takeKeys() and said(). `leaving` is true for a save that
    // closes it or goes on to another record. One with text that is not staged as it is
    // typed has commit() for it.
    readonly property string title: "Edit track"
    readonly property string status: editVM.isFetching ? "Fetching from " + editVM.refreshLabel + "…"
                                     : editVM.isDirty ? "Unsaved changes" : editVM.title
    readonly property bool busy: editVM.isSaving || editVM.isFetching
    property bool leaving: false
    signal said(string message, bool error)
    function takeKeys() { titleRow.takeKeys() }
    function commit() {
        artistsRow.commit()
        albumsRow.commit()
    }

    // A chip was pressed. Going places belongs to the window.
    signal openArtistRequested(int artistId)
    signal openAlbumRequested(int albumId)

    spacing: theme.metrics.spacing

    // Fields are pushed, not bound. A C.TextField owns its own `text`, and
    // typing assigns to it — which would blow away a binding put there by us,
    // after which Revert and the post-save re-read would stop showing up. So
    // the view model is the source of truth and the fields are refilled from
    // it whenever it says the track changed.
    function syncFields() {
        _about = editVM.trackId
        titleRow.text = editVM.title
        // Chips take the ids, with the name string as the fallback for a track
        // whose artists could not be resolved to rows.
        artistsRow.setFromIds(editVM.artistIds, editVM.artists)
        // Same bargain as the artists: ids where they resolved, the primary's
        // name as the fallback for a track whose albums did not.
        albumsRow.setFromIds(editVM.albumIds, editVM.album)
        dateRow.text = editVM.releaseDate
        genresRow.text = editVM.genres
        keyRow.text = editVM.musicalKey
        bpmRow.text = editVM.bpm
        gainRow.value = editVM.gainDb
        // The plugin-declared id rows push their own text in — see ExternalIdRows.
        isrcRow.text = editVM.isrc
        copyrightRow.text = editVM.copyrightText
    }

    // The id fields an enabled plugin declares, split by what they name: the
    // recording itself, or where its instrumental came from.
    function idFields(role) {
        return (editVM.externalIdFields || []).filter(function (f) {
            return String(f.role || "") === role
        })
    }
    readonly property var recordingIds: idFields("recording")
    readonly property var instrumentalIds: idFields("instrumental")

    property int _about: -1
    // What a dialog asks is about the track it was opened on, and so is half a name.
    on_AboutChanged: {
        artistsRow.forget()
        albumsRow.forget()
        overwriteDialog.close()
        instrumentalDialog.close()
    }
    Component.onCompleted: syncFields()

    Connections {
        target: editVM
        function onTrack_changed() { root.syncFields() }
        function onError_occurred(message) { root.said(message, true) }
        function onSaved(trackId) { root.said("Saved", false) }
        function onInstrumental_imported(trackId) {
            root.said("Instrumental added", false)
        }
        function onOverwrite_offered(value) { if (!root.leaving) overwriteDialog.open() }
        function onRefreshed(trackId) {
            root.said("Metadata overwritten from " + editVM.refreshLabel, false)
        }
    }

    // A new recording id usually means the old metadata described the wrong
    // recording, so this is the one save that is worth interrupting: the right
    // one's title, artists, album, date, lyrics and artwork are one fetch away.
    ConfirmDialog {
        id: overwriteDialog
        title: "Overwrite metadata from " + editVM.refreshLabel + "?"
        body: "Fetch this recording's title, artists, album, release date, lyrics "
              + "and artwork from " + editVM.refreshLabel + ", and replace what is "
              + "stored for this track. Tempo, key, ISRC and its ids are left "
              + "alone, and the audio file itself is not fetched again."
        confirmText: "Overwrite"
        cancelText: "Keep current"
        onConfirmed: editVM.refreshFromSource()
    }

    FileDialog {
        id: instrumentalDialog
        title: "Choose this track's instrumental"
        nameFilters: ["Audio files (*.aac *.flac *.m4a *.mp3 *.ogg *.opus *.wav)",
                      "All files (*)"]
        onAccepted: editVM.importInstrumental(selectedFile)
    }

    // ------------------------------------------------- identity card

    S.Part {
        name: "card"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        width: parent.width
        height: identity.implicitHeight + theme.metrics.spacing * 2

        Row {
            id: identity
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: theme.metrics.spacing
            anchors.rightMargin: theme.metrics.spacing
            spacing: theme.metrics.spacing

            CoverArt {
                width: 76
                height: 76
                tier: 128
                radius: theme.metrics.controlRadius
                hash: editVM.coverHash
                placeholderText: editVM.title
            }

            Column {
                width: parent.width - 76 - theme.metrics.spacing
                anchors.verticalCenter: parent.verticalCenter
                spacing: 3

                C.Label {
                    width: parent.width
                    text: editVM.title !== "" ? editVM.title : "Untitled"
                    elide: Text.ElideRight
                    color: theme.palette.text
                    textStyle: "subheading"
                    font.weight: Font.DemiBold
                }
                C.Label {
                    width: parent.width
                    text: "Local ID " + editVM.localIdHex
                          + " · " + Fmt.duration(editVM.durationSeconds)
                          + " · added " + Fmt.releaseDate(editVM.dateAdded)
                    elide: Text.ElideRight
                    textStyle: "meta"
                }
                C.Label {
                    width: parent.width
                    text: root.recordingIds.length > 0
                          ? "Length is fixed. Artwork follows the recording's id — "
                            + "change it and you will be offered the new one's."
                          : "Length is fixed."
                    wrapMode: Text.WordWrap
                    textStyle: "hint"
                }
            }
        }
    }

    // ---------------------------------------------------------- track

    C.Label { textStyle: "title"; text: "TRACK" }

    EditFieldRow {
        id: titleRow
        width: parent.width
        label: "Title"
        placeholder: "Required"
        onEdited: function (text) { editVM.title = text }
    }
    // Chips rather than a text box. See ArtistChips for why: an artist
    // committed by id cannot become a near-duplicate of one that already
    // exists, which a name matched by spelling could and regularly did.
    ArtistChips {
        id: artistsRow
        width: parent.width
        onChanged: function (ids, names) {
            // Any chip with no id is a name that does not exist yet, so
            // the id list cannot describe the set on its own — fall back
            // to names and let the service create them. Once saved they
            // have ids and every later edit takes the id path.
            var allKnown = true
            for (var i = 0; i < ids.length; i++)
                if (!ids[i]) allKnown = false
            if (allKnown)
                editVM.setArtistIds(ids)
            else
                editVM.artists = names.join(", ")
        }
        onArtistOpened: function (id) { root.openArtistRequested(id) }
    }
    // Chips too, and for a second reason on top of the artist one: a
    // track can be on its original release and on three compilations,
    // and a single box could only ever name one of them. The head of the
    // list is the record it belongs to — the album whose artwork it
    // carries — so dragging a chip to the front is a real edit, not a
    // preference about ordering.
    AlbumChips {
        id: albumsRow
        width: parent.width
        onChanged: function (ids, names) {
            editVM.setAlbums(albumsRow.stagedRefs())
        }
        onAlbumOpened: function (id) { root.openAlbumRequested(id) }
    }
    EditFieldRow {
        id: dateRow
        width: parent.width
        label: "Released"
        hint: "A year, YYYY-MM, or a full date"
        placeholder: "e.g. 2021-06-04"
        onEdited: function (text) { editVM.releaseDate = text }
    }
    EditFieldRow {
        id: genresRow
        width: parent.width
        label: "Genres"
        hint: "Separate several with commas"
        onEdited: function (text) { editVM.genres = text }
    }

    // ------------------------------------------------------- analysis

    C.Label { textStyle: "title"; text: "ANALYSIS" }

    EditFieldRow {
        id: keyRow
        width: parent.width
        label: "Key"
        hint: "Musical or camelot — “F#m” and “11A” both work"
        onEdited: function (text) { editVM.musicalKey = text }
    }
    EditFieldRow {
        id: bpmRow
        width: parent.width
        label: "Tempo"
        hint: "Beats per minute"
        onEdited: function (text) { editVM.bpm = text }
    }

    // -------------------------------------------------------- playback

    C.Label { textStyle: "title"; text: "PLAYBACK" }

    EditSliderRow {
        id: gainRow
        width: parent.width
        label: "Gain"
        hint: "Playback only — the audio file is never changed"
        minimum: -12
        maximum: 12
        step: 0.5
        suffix: " dB"
        onEdited: function (v) { editVM.gainDb = v }
    }

    // The same caveat the instrumental trim carries, for the same
    // reason: the output has no headroom above full scale, so a boost
    // has nowhere to go once the volume slider is near the top.
    C.Label {
        width: parent.width
        wrapMode: Text.WordWrap
        // The slider's own live value, not the view model's: `gainDb`
        // notifies on track_changed, which a drag deliberately does not
        // fire, and the note is most wanted while the boost is being
        // dialled in rather than after it is saved.
        visible: gainRow.shownValue > 0
        text: "A boost has nowhere to go above full volume, so near "
            + "the top of the volume slider the difference shrinks. "
            + "Turn the volume down a little and it comes back."
        color: theme.palette.textTertiary
        textStyle: "fine"
    }

    // ---------------------------------------------------- identifiers

    C.Label { textStyle: "title"; text: "IDENTIFIERS" }

    ExternalIdRows {
        width: parent.width
        fields: root.recordingIds
        onEdited: function (key, text) { editVM.setExternalId(key, text) }
    }
    // The offer a save makes after a new id, available without one: the
    // stored id's catalogue, read again. Hidden with unsaved edits, since
    // it writes and reloads and would throw them away.
    Item {
        width: parent.width
        height: refreshButton.implicitHeight
        visible: editVM.canRefresh && !editVM.isDirty

        C.Button {
            id: refreshButton
            anchors.left: parent.left
            anchors.leftMargin: titleRow.labelWidth
            text: editVM.isFetching ? "Fetching…" : "Refresh from " + editVM.refreshLabel
            iconName: "repeat"
            flat: true
            enabled: !editVM.isFetching
            onClicked: overwriteDialog.open()
        }
    }
    EditFieldRow {
        id: isrcRow
        width: parent.width
        label: "ISRC"
        onEdited: function (text) { editVM.isrc = text }
    }
    EditFieldRow {
        id: copyrightRow
        width: parent.width
        label: "Copyright"
        onEdited: function (text) { editVM.copyrightText = text }
    }

    // ---------------------------------------------------- instrumental

    C.Label { textStyle: "title"; text: "INSTRUMENTAL" }

    S.Part {
        name: "card"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        width: parent.width
        height: instrumental.implicitHeight + theme.metrics.spacing * 2

        Column {
            id: instrumental
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: theme.metrics.spacing
            anchors.rightMargin: theme.metrics.spacing
            spacing: theme.metrics.spacing

            Grid {
                width: parent.width
                columns: titleRow.stacked ? 1 : 2
                spacing: theme.metrics.spacing
                verticalItemAlignment: Grid.AlignVCenter

                Column {
                    width: parent.width - (titleRow.stacked ? 0 : importInstrumental.width + theme.metrics.spacing)
                    spacing: 3

                    C.Label {
                        width: parent.width
                        text: editVM.hasInstrumental
                              ? "This track has an instrumental"
                              : "No instrumental yet"
                        color: editVM.hasInstrumental ? theme.palette.success : theme.palette.text
                        textStyle: "bodyStrong"
                    }
                    C.Label {
                        width: parent.width
                        // The length rule is the one that gets files
                        // rejected, so it leads. The rest is what the user
                        // does *not* have to do, which is most of it.
                        text: "The same recording without vocals. An imported "
                              + "file has to be exactly the same length as the "
                              + "track, or the mid-playback toggle would not be "
                              + "seamless. Any audio format works — it is "
                              + "converted to Opus and its tags are dropped, "
                              + "since this track already carries them."
                              + (editVM.canFetchInstrumental
                                 ? " One fetched by a plugin is installed whatever "
                                   + "its length, so it may not line up with the mix."
                                 : "")
                        wrapMode: Text.WordWrap
                        textStyle: "meta"
                    }
                }

                C.Button {
                    id: importInstrumental
                    objectName: "importInstrumentalButton"
                    text: editVM.isImportingInstrumental
                          && !editVM.isFetchingInstrumental ? "Importing…"
                        : editVM.hasInstrumental ? "Replace…" : "Import…"
                    iconName: "mic"
                    primary: !editVM.hasInstrumental
                    enabled: !editVM.isImportingInstrumental
                    onClicked: instrumentalDialog.open()
                }
            }

            // The other way to get one: an id a plugin can fetch by,
            // installed into bt/ as it is. The id is recorded against
            // the track once the file is in, so it is still here next
            // time. One row per instrumental kind an enabled plugin
            // declares; the button only where one can fetch it.
            Repeater {
                model: root.instrumentalIds.length

                delegate: Grid {
                    id: fetchRow
                    required property int index
                    readonly property var entry: root.instrumentalIds[index] ?? {}
                    onEntryChanged: instrumentalIdRow.text = String(entry.value || "")
                    width: instrumental.width
                    columns: titleRow.stacked ? 1 : 2
                    spacing: titleRow.stacked ? theme.metrics.spacingSmall : theme.metrics.spacing
                    verticalItemAlignment: Grid.AlignVCenter

                    EditFieldRow {
                        id: instrumentalIdRow
                        objectName: "instrumentalId:" + String(fetchRow.entry.key)
                        width: parent.width
                               - (fetchButton.visible && !titleRow.stacked ? fetchButton.width + theme.metrics.spacing : 0)
                        label: String(fetchRow.entry.sourceLabel
                                      || fetchRow.entry.label || "")
                        hint: String(fetchRow.entry.label || "")
                        readOnly: fetchRow.entry.editable !== true
                        onEdited: function (text) {
                            editVM.setExternalId(String(fetchRow.entry.key), text)
                        }
                    }

                    C.Button {
                        id: fetchButton
                        objectName: "fetchInstrumentalButton"
                        visible: editVM.canFetchInstrumental
                        text: editVM.isFetchingInstrumental ? "Fetching…" : "Fetch"
                        iconName: "download"
                        enabled: !editVM.isImportingInstrumental
                                       && instrumentalIdRow.text.trim() !== ""
                        onClicked: editVM.fetchInstrumental(instrumentalIdRow.text)
                    }
                }
            }
        }
    }

    C.Label {
        width: parent.width
        text: "Saving writes the library database and the audio file's own tags."
        wrapMode: Text.WordWrap
        textStyle: "hint"
    }
}
