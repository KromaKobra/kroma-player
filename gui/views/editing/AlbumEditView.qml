import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/artwork"
import "../../components/controls"
import "../../components/dialogs"
import "../../components/editing"

// One album's identity, as the form of the editor — and the place a record whose artwork
// disagrees is put right.
//
// The album counterpart of ArtistEditView, and it keeps that form's habits: the
// fields are pushed rather than bound, the edits are staged, and a save that is
// refused leaves the text in place so the one wrong field can be corrected.
//
// A name and whatever ids the enabled plugins declare is all an album has, so
// most of it is the three things you can only do here: identify the album
// through a plugin, unify its artwork, and split it in two.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // See TrackEditView.
    readonly property string title: "Edit album"
    readonly property string status: albumEditVM.unifyTotal > 0 && albumEditVM.isBusy
                                       ? "Rewriting " + albumEditVM.unifyDone + " of " + albumEditVM.unifyTotal + "…"
                                     : albumEditVM.isBusy ? "Working…"
                                     : albumEditVM.isDirty ? "Unsaved changes" : albumEditVM.name
    readonly property bool busy: albumEditVM.isSaving || albumEditVM.isBusy
    property bool leaving: false
    signal said(string message, bool error)
    function takeKeys() { nameRow.takeKeys() }

    spacing: theme.metrics.spacing

    // Fields are pushed, not bound — a C.TextField owns its own `text` and
    // typing assigns to it, which would destroy a binding we put there and take
    // Revert with it. Same reasoning as ArtistEditView.syncFields().
    function syncFields() {
        nameRow.text = albumEditVM.name
        // The id rows push their own text in — see ExternalIdRows.
        _about = albumEditVM.albumId
    }

    property int _about: -1
    // What a dialog asks is about the album it was opened on.
    on_AboutChanged: {
        overwriteDialog.close()
        unifyDialog.close()
        splitDialog.close()
    }
    Component.onCompleted: syncFields()

    Connections {
        target: albumEditVM
        function onAlbum_changed() { root.syncFields() }
        function onError_occurred(message) { root.said(message, true) }
        function onSaved(albumId) { root.said("Saved", false) }
        function onOverwrite_offered(value) { if (!root.leaving) overwriteDialog.open() }
        function onRefreshed(albumId) {
            root.said("Name and cover updated from " + albumEditVM.refreshLabel, false)
        }
        // Zero is not a failure here: it is the run where every track already
        // agreed and only the album's own sleeve moved. "0 tracks now share one
        // cover" would report that as nothing having happened.
        function onUnify_completed(count) {
            root.said(count > 0
                       ? Fmt.count(count, "track") + " now share one cover"
                       : "Album cover updated", false)
        }
        function onSplit_completed(albumId) {
            root.said("Split into a second album of the same name", false)
        }
    }

    // A newly set id is the one field that, once right, can put the name and
    // the cover right too — so it is the one field that offers.
    ConfirmDialog {
        id: overwriteDialog
        title: "Update from " + albumEditVM.refreshLabel + "?"
        body: "Fetch this release's name and cover from " + albumEditVM.refreshLabel
              + ", and replace what is stored for this album. The album's "
              + "tracks are not touched."
        confirmText: "Update"
        cancelText: "Keep current"
        onConfirmed: albumEditVM.refreshFromSource()
    }

    AlbumUnifyDialog { id: unifyDialog; vm: albumEditVM }
    AlbumSplitDialog { id: splitDialog; vm: albumEditVM }

    // ------------------------------------------- identity card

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
                id: sleeve
                width: 76
                height: 76
                radius: theme.metrics.radius
                tier: 128
                hash: albumEditVM.coverHash
                placeholderText: albumEditVM.name
                anchors.verticalCenter: parent.verticalCenter
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - sleeve.width - theme.metrics.spacing
                spacing: 4

                C.Label {
                    width: parent.width
                    text: albumEditVM.name
                    elide: Text.ElideRight
                    color: theme.palette.text
                    textStyle: "heading"
                    font.weight: Font.DemiBold
                }
                C.Label {
                    width: parent.width
                    text: Fmt.count(albumEditVM.trackCount, "track")
                          + (albumEditVM.identifiedLabel !== ""
                             ? "  ·  Identified on " + albumEditVM.identifiedLabel : "")
                    textStyle: "meta"
                }
            }
        }
    }

    // ------------------------------------------------------- album

    C.Label { textStyle: "title"; text: "ALBUM" }

    EditFieldRow {
        id: nameRow
        width: parent.width
        label: "Name"
        placeholder: "Required"
        hint: "Two albums may share a name — they are told apart by id"
        onEdited: function (text) { albumEditVM.name = text }
    }

    ExternalIdRows {
        width: parent.width
        fields: albumEditVM.externalIdFields
        onEdited: function (key, text) { albumEditVM.setExternalId(key, text) }
    }

    // Staged like the two fields above it, so this saves with them and
    // Revert takes it back. Bound rather than pushed, unlike them: a
    // C.TextField owns its text because a binding would fight the
    // cursor, and a tick box has no cursor to fight.
    //
    // Usually the application works this out — "Find tracks" and
    // "Reorder" both set it from the release. This is for the record it
    // cannot check: local rips, a release no plugin's catalogue
    // carries, an album the user knows is finished.
    Item {
        width: parent.width
        height: completeRow.implicitHeight

        CheckRow {
            id: completeRow
            anchors.left: parent.left
            anchors.leftMargin: nameRow.labelWidth
            anchors.right: parent.right
            label: "Complete"
            hint: "This album holds every track on the release. "
                  + "Cleared automatically if a track is added or removed"
            checked: albumEditVM.isComplete
            onToggled: function (value) { albumEditVM.isComplete = value }
            // CheckRow fades itself when unticked, which is right on the
            // import card — an unticked row there is a bucket being left
            // out. Here an unticked box is the ordinary state of most
            // albums, and fading it would read as "disabled".
            opacity: 1
        }
    }

    // --------------------------------------------- finding the album

    // Nobody knows a release id by heart, so the page works it out from
    // a track on the record: the library holds an id for every track a
    // plugin identified, and the catalogue behind it will say which
    // release it files that recording under. Only drawn when an enabled
    // plugin can do either.
    Item {
        width: parent.width
        height: lookupRow.implicitHeight
        visible: albumEditVM.canIdentify || albumEditVM.canRefresh

        Flow {
            id: lookupRow
            anchors.left: parent.left
            anchors.leftMargin: nameRow.labelWidth
            anchors.right: parent.right
            spacing: theme.metrics.spacingSmall

            C.Button {
                text: albumEditVM.isBusy ? "Identifying…" : "Identify from a track"
                iconName: "sparkle"
                visible: albumEditVM.canIdentify
                // Dimmed with unsaved edits for its neighbour's reason:
                // this writes and then reloads, which would discard them.
                enabled: !albumEditVM.isBusy
                               && !albumEditVM.isDirty
                               && albumEditVM.trackCount > 0
                onClicked: albumEditVM.identifyFromTracks()
            }
            C.Button {
                text: "Refresh from " + albumEditVM.refreshLabel
                iconName: "repeat"
                flat: true
                visible: albumEditVM.canRefresh && !albumEditVM.isDirty
                enabled: !albumEditVM.isBusy
                onClicked: overwriteDialog.open()
            }
        }
    }

    // ----------------------------------------------------- artwork

    C.Label { textStyle: "title"; text: "ARTWORK" }

    Item {
        width: parent.width
        height: artworkBody.implicitHeight

        Column {
            id: artworkBody
            anchors.left: parent.left
            anchors.leftMargin: nameRow.labelWidth
            anchors.right: parent.right
            spacing: theme.metrics.spacingSmall

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                // The rule stated where the user can see it, because it
                // is the thing that makes the two buttons below make
                // sense: an identified album's cover comes from the
                // release itself, and otherwise from its own tracks.
                text: albumEditVM.identifiedLabel !== ""
                      ? "This album's cover comes from " + albumEditVM.identifiedLabel + "."
                      : albumEditVM.isIdentified
                      ? "This album's cover comes from the release it is identified as."
                      : "This album's cover comes from the first of its "
                        + "tracks that has one."
                textStyle: "meta"
            }

            Row {
                spacing: theme.metrics.spacingSmall

                C.Button {
                    text: nameRow.stacked ? "From the first track" : "Use the first track's artwork"
                    iconName: "disc"
                    flat: true
                    // Refused while identified, because the stored cover
                    // is the release's own and a file's tag should not
                    // overrule it. The service refuses too; this just
                    // says so before the click.
                    enabled: !albumEditVM.isBusy && !albumEditVM.isIdentified
                    onClicked: albumEditVM.useFirstTrackArtwork()
                }
            }
        }
    }

    // ------------------------------------------------------ repair

    C.Label { textStyle: "title"; text: "REPAIR" }

    Item {
        width: parent.width
        height: repairBody.implicitHeight

        Column {
            id: repairBody
            anchors.left: parent.left
            anchors.leftMargin: nameRow.labelWidth
            anchors.right: parent.right
            spacing: theme.metrics.spacingSmall

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                // Two answers to one symptom, and the page says which
                // question each answers rather than picking for the user
                // — nothing in the data can tell one record with bad
                // tags from two records filed together.
                // The sleeve above is one of the pictures that has to
                // agree, not the arbiter of the others: an album whose
                // cover no track carries is a disagreement too, and the
                // one Unify's default keeper is aimed at.
                text: albumEditVM.needsAttention
                      ? "This album's tracks and cover do not all agree. "
                        + "Unify if this is one record whose files "
                        + "disagree; split if these are two records "
                        + "filed as one."
                      : "This album's tracks and cover all agree."
                color: albumEditVM.needsAttention ? Ink.accent2(theme) : theme.palette.textTertiary
                textStyle: "small"
            }

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                visible: albumEditVM.visitingTrackIds().length > 0
                // The explanation for why an album can hold different
                // covers and be perfectly correct. Without it the user
                // sees a mixed album and no warning and assumes the
                // check is broken.
                text: Fmt.count(albumEditVM.visitingTrackIds().length, "track")
                      + " here belong to another album, so their artwork "
                      + "is theirs to keep and is not counted."
                textStyle: "meta"
            }

            Flow {
                width: parent.width
                spacing: theme.metrics.spacingSmall

                C.Button {
                    text: "Unify artwork…"
                    iconName: "disc"
                    enabled: !albumEditVM.isBusy && albumEditVM.trackCount > 0
                    onClicked: unifyDialog.openForAlbum()
                }
                C.Button {
                    text: "Split album…"
                    iconName: "target"
                    flat: true
                    styleName: "dangerButton"
                    enabled: !albumEditVM.isBusy && albumEditVM.trackCount > 1
                    onClicked: splitDialog.openForAlbum()
                }
            }
        }
    }
}
