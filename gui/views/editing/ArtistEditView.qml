import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../components/artwork"
import "../../components/dialogs"
import "../../components/editing"

// One artist's identity, as the form of the editor — and the place a badly-formed one is
// taken apart.
//
// The artist counterpart of TrackEditView, and it keeps that form's habits: the
// fields are pushed rather than bound, the edits are staged, and a save that is
// refused leaves the text in place so the one wrong field can be corrected.
//
// A name and whatever ids the enabled plugins declare is all an artist has, so
// most of it is the two things you can only do here: identify the artist
// through a plugin, and split a name that is really several artists.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // See TrackEditView.
    readonly property string title: "Edit artist"
    readonly property string status: artistEditVM.isFetching ? "Fetching…"
                                     : artistEditVM.isDirty ? "Unsaved changes" : artistEditVM.name
    readonly property bool busy: artistEditVM.isSaving || artistEditVM.isFetching
    property bool leaving: false
    signal said(string message, bool error)
    function takeKeys() { nameRow.takeKeys() }

    spacing: theme.metrics.spacing

    // Fields are pushed, not bound — a C.TextField owns its own `text` and
    // typing assigns to it, which would destroy a binding we put there and take
    // Revert with it. Same reasoning as TrackEditView.syncFields().
    function syncFields() {
        nameRow.text = artistEditVM.name
        // The id rows push their own text in — see ExternalIdRows.
        _about = artistEditVM.artistId
    }

    property int _about: -1
    // Names to split into are for one artist and no other, and so is what a dialog asks.
    on_AboutChanged: {
        splitField.text = ""
        overwriteDialog.close()
        splitDialog.close()
    }
    Component.onCompleted: syncFields()

    Connections {
        target: artistEditVM
        function onArtist_changed() { root.syncFields() }
        function onError_occurred(message) { root.said(message, true) }
        function onSaved(artistId) { root.said("Saved", false) }
        function onOverwrite_offered(value) { if (!root.leaving) overwriteDialog.open() }
        function onRefreshed(artistId) {
            root.said("Name and portrait updated from " + artistEditVM.refreshLabel, false)
        }
        function onSplit_completed(count) {
            root.said("Split into " + count + " artists", false)
        }
    }

    // A newly set id is the one field that, once right, can put the name and
    // the portrait right too — so it is the one field that offers.
    ConfirmDialog {
        id: overwriteDialog
        title: "Update from " + artistEditVM.refreshLabel + "?"
        body: "Fetch this artist's name and picture from " + artistEditVM.refreshLabel
              + ", and replace what is stored for them. The artist's tracks are "
              + "not touched."
        confirmText: "Update"
        cancelText: "Keep current"
        onConfirmed: artistEditVM.refreshFromSource()
    }

    // Splitting moves every one of the artist's tracks and then deletes the row,
    // so it asks first and says exactly how many tracks will move. Named as a
    // danger action because the row it removes does not come back.
    ConfirmDialog {
        id: splitDialog
        property var names: []
        title: "Split this artist?"
        body: names.length === 0 ? "" :
              "“" + artistEditVM.name + "” becomes " + names.join(", ")
              + ". All " + artistEditVM.trackCount + " of its tracks are re-credited"
              + " and the original entry is removed. Names that already exist are"
              + " reused rather than duplicated."
        confirmText: "Split"
        danger: true
        onConfirmed: artistEditVM.splitInto(names)
    }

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
                id: portrait
                width: 76
                height: 76
                radius: width / 2
                tier: 128
                hash: artistEditVM.imageHash
                placeholderText: artistEditVM.name
                showPlaceholderGlyph: false
                anchors.verticalCenter: parent.verticalCenter
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - portrait.width - theme.metrics.spacing
                spacing: 4

                C.Label {
                    width: parent.width
                    text: artistEditVM.name
                    elide: Text.ElideRight
                    color: theme.palette.text
                    textStyle: "heading"
                    font.weight: Font.DemiBold
                }
                C.Label {
                    width: parent.width
                    text: Fmt.count(artistEditVM.trackCount, "track")
                    textStyle: "meta"
                }
                C.Label {
                    width: parent.width
                    visible: artistEditVM.externalIdFields.length > 0
                    text: "The picture follows the artist's id — set one "
                          + "and you will be offered the picture that goes with it."
                    wrapMode: Text.WordWrap
                    textStyle: "hint"
                }
            }
        }
    }

    // ------------------------------------------------------ artist

    C.Label { textStyle: "title"; text: "ARTIST" }

    EditFieldRow {
        id: nameRow
        width: parent.width
        label: "Name"
        placeholder: "Required"
        onEdited: function (text) { artistEditVM.name = text }
    }

    ExternalIdRows {
        width: parent.width
        fields: artistEditVM.externalIdFields
        onEdited: function (key, text) { artistEditVM.setExternalId(key, text) }
    }

    // --------------------------------------------- finding the id

    // Nobody knows an artist's catalogue id by heart, and an identity
    // field nobody can fill in is one nobody uses. So the page works it
    // out from a track the artist is on: the library holds an id for
    // every track a plugin identified, and the catalogue behind it says
    // who is credited on that recording without anyone having to
    // recognise one. Only drawn when an enabled plugin can do either.
    Item {
        width: parent.width
        height: lookupRow.implicitHeight
        visible: artistEditVM.canIdentify || artistEditVM.canRefresh

        Flow {
            id: lookupRow
            anchors.left: parent.left
            anchors.leftMargin: nameRow.labelWidth
            anchors.right: parent.right
            spacing: theme.metrics.spacingSmall

            C.Button {
                text: artistEditVM.isFetching
                      ? "Identifying…" : "Identify from a track"
                iconName: "sparkle"
                visible: artistEditVM.canIdentify
                // Dimmed with unsaved edits for its neighbour's reason:
                // this writes and then reloads, which would discard them.
                enabled: !artistEditVM.isFetching
                               && !artistEditVM.isDirty
                               && artistEditVM.trackCount > 0
                onClicked: artistEditVM.identifyFromTracks()
            }
            C.Button {
                text: "Refresh from " + artistEditVM.refreshLabel
                iconName: "repeat"
                flat: true
                visible: artistEditVM.canRefresh && !artistEditVM.isDirty
                enabled: !artistEditVM.isFetching
                onClicked: overwriteDialog.open()
            }
        }
    }

    // ------------------------------------------------------- split

    C.Label { textStyle: "title"; text: "SPLIT" }

    Item {
        width: parent.width
        height: splitBody.implicitHeight

        Column {
            id: splitBody
            anchors.left: parent.left
            anchors.leftMargin: nameRow.labelWidth
            anchors.right: parent.right
            spacing: theme.metrics.spacingSmall

            C.Label {
                width: parent.width
                text: artistEditVM.needsAttention
                      ? "This name looks like several artists run together. "
                        + "Splitting re-credits every track and removes this entry."
                      : "If this entry is really several artists, splitting "
                        + "re-credits every track and removes it. Names that "
                        + "already exist are reused, not duplicated."
                wrapMode: Text.WordWrap
                color: artistEditVM.needsAttention ? Ink.accent2(theme) : theme.palette.textTertiary
                textStyle: "small"
            }

            C.TextField {
                live: true
                id: splitField
                width: Math.min(parent.width, 420)
                placeholderText: "Separate the artists with commas"
            }

            Flow {
                width: parent.width
                spacing: theme.metrics.spacingSmall

                C.Button {
                    text: "Suggest"
                    iconName: "sparkle"
                    flat: true
                    onClicked: {
                        var proposed = artistEditVM.proposedSplit()
                        if (proposed.length === 0) {
                            root.said("That name does not look compound", false)
                            return
                        }
                        splitField.text = proposed.join(", ")
                    }
                }
                C.Button {
                    text: "Split"
                    iconName: "sort"
                    styleName: "dangerButton"
                    enabled: splitField.text.trim() !== ""
                    onClicked: {
                        var parts = splitField.text.split(",")
                            .map(function (p) { return p.trim() })
                            .filter(function (p) { return p !== "" })
                        if (parts.length === 0)
                            return
                        splitDialog.names = parts
                        splitDialog.open()
                    }
                }
            }
        }
    }
}
