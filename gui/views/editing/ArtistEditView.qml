import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../components/artwork"
import "../../components/controls"
import "../../components/dialogs"
import "../../components/editing"

// One artist's identity, editable — and the place a badly-formed one is taken
// apart.
//
// The artist counterpart of TrackEditView, and it keeps that page's habits: the
// fields are pushed rather than bound, the edits are staged, and a save that is
// refused leaves the text in place so the one wrong field can be corrected.
//
// A name and whatever ids the enabled plugins declare is all an artist has, so
// most of the page is the two things you can only do here: identify the artist
// through a plugin, and split a name that is really several artists.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false

    signal done()

    // Fields are pushed, not bound — a C.TextField owns its own `text` and
    // typing assigns to it, which would destroy a binding we put there and take
    // Revert with it. Same reasoning as TrackEditView.syncFields().
    function syncFields() {
        nameRow.text = artistVM.name
        // The id rows push their own text in as the editor rebuilds them —
        // see ExternalIdRows.
    }

    onActiveChanged: if (active) syncFields()

    Connections {
        target: artistVM
        function onArtist_changed() { root.syncFields() }
        function onError_occurred(message) { toast.show(message, true) }
        function onSaved(artistId) { toast.show("Saved", false) }
        function onOverwrite_offered(value) { overwriteDialog.open() }
        function onRefreshed(artistId) {
            toast.show("Name and portrait updated from " + artistVM.refreshLabel, false)
        }
        function onSplit_completed(count) {
            toast.show("Split into " + count + " artists", false)
            root.done()
        }
    }

    // A newly set id is the one field that, once right, can put the name and
    // the portrait right too — so it is the one field that offers.
    ConfirmDialog {
        id: overwriteDialog
        title: "Update from " + artistVM.refreshLabel + "?"
        body: "Fetch this artist's name and picture from " + artistVM.refreshLabel
              + ", and replace what is stored for them. The artist's tracks are "
              + "not touched."
        confirmText: "Update"
        cancelText: "Keep current"
        onConfirmed: artistVM.refreshFromSource()
    }

    // Splitting moves every one of the artist's tracks and then deletes the row,
    // so it asks first and says exactly how many tracks will move. Named as a
    // danger action because the row it removes does not come back.
    ConfirmDialog {
        id: splitDialog
        property var names: []
        title: "Split this artist?"
        body: names.length === 0 ? "" :
              "“" + artistVM.name + "” becomes " + names.join(", ")
              + ". All " + artistVM.trackCount + " of its tracks are re-credited"
              + " and the original entry is removed. Names that already exist are"
              + " reused rather than duplicated."
        confirmText: "Split"
        danger: true
        onConfirmed: artistVM.splitInto(names)
    }

    // ------------------------------------------------------------------ head

    ViewHeader {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        showBack: true
        backTooltip: "Back to artist"
        onBackRequested: root.done()
        title: "Edit artist"
        subtitle: !artistVM.hasArtist ? "Nothing open"
                  : artistVM.isFetching ? "Fetching…"
                  : artistVM.isDirty ? "Unsaved changes"
                  : artistVM.name

        C.Button {
            text: "Revert"
            flat: true
            visible: artistVM.isDirty
            onClicked: artistVM.revert()
        }
        C.Button {
            text: artistVM.isSaving ? "Saving…" : "Save"
            iconName: "check"
            primary: true
            enabled: artistVM.canSave && !artistVM.isFetching
            onClicked: artistVM.save()
        }
    }

    // ----------------------------------------------------------------- empty

    Column {
        anchors.centerIn: parent
        spacing: theme.metrics.spacingSmall
        visible: !artistVM.hasArtist

        EmptyGlyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "person"
        }
        C.Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Open an artist and choose “Edit” to change their details"
            textStyle: "tertiary"
        }
    }

    // ------------------------------------------------------------------ form

    Flickable {
        id: flick
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: flick }
        anchors.top: header.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: theme.metrics.spacing
        visible: artistVM.hasArtist
        clip: true
        contentHeight: form.implicitHeight + theme.metrics.spacingLarge
        boundsBehavior: Flickable.StopAtBounds

        ScrollBar.vertical: PaneScrollBar {}

        Column {
            id: form
            x: header.sideMargin
            width: flick.width - 2 * x
            spacing: theme.metrics.spacing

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
                        hash: artistVM.imageHash
                        placeholderText: artistVM.name
                        showPlaceholderGlyph: false
                        anchors.verticalCenter: parent.verticalCenter
                    }

                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - portrait.width - theme.metrics.spacing
                        spacing: 4

                        C.Label {
                            width: parent.width
                            text: artistVM.name
                            elide: Text.ElideRight
                            color: theme.palette.text
                            textStyle: "heading"
                            font.weight: Font.DemiBold
                        }
                        C.Label {
                            width: parent.width
                            text: Fmt.count(artistVM.trackCount, "track")
                            textStyle: "meta"
                        }
                        C.Label {
                            width: parent.width
                            visible: artistVM.externalIdFields.length > 0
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
                onEdited: function (text) { artistVM.name = text }
            }

            ExternalIdRows {
                width: parent.width
                fields: artistVM.externalIdFields
                onEdited: function (key, text) { artistVM.setExternalId(key, text) }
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
                visible: artistVM.canIdentify || artistVM.canRefresh

                Flow {
                    id: lookupRow
                    anchors.left: parent.left
                    anchors.leftMargin: nameRow.labelWidth
                    anchors.right: parent.right
                    spacing: theme.metrics.spacingSmall

                    C.Button {
                        text: artistVM.isFetching
                              ? "Identifying…" : "Identify from a track"
                        iconName: "sparkle"
                        visible: artistVM.canIdentify
                        // Dimmed with unsaved edits for its neighbour's reason:
                        // this writes and then reloads, which would discard them.
                        enabled: !artistVM.isFetching
                                       && !artistVM.isDirty
                                       && artistVM.trackCount > 0
                        onClicked: artistVM.identifyFromTracks()
                    }
                    C.Button {
                        text: "Refresh from " + artistVM.refreshLabel
                        iconName: "repeat"
                        flat: true
                        visible: artistVM.canRefresh && !artistVM.isDirty
                        enabled: !artistVM.isFetching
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
                        text: artistVM.needsAttention
                              ? "This name looks like several artists run together. "
                                + "Splitting re-credits every track and removes this entry."
                              : "If this entry is really several artists, splitting "
                                + "re-credits every track and removes it. Names that "
                                + "already exist are reused, not duplicated."
                        wrapMode: Text.WordWrap
                        color: artistVM.needsAttention ? theme.palette.accent2 : theme.palette.textTertiary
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
                                var proposed = artistVM.proposedSplit()
                                if (proposed.length === 0) {
                                    toast.show("That name does not look compound", false)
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
    }

    Toast { id: toast }
}
