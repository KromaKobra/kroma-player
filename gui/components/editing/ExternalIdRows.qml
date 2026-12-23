import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// The ids an enabled plugin declares for whatever an editor has open — one
// labelled row each, in the plugin's own words.
//
// `fields` is an editor's `externalIdFields`: `[{key, label, sourceLabel,
// value, saved, url, editable, iconUrl}]`. Which rows exist is the backend's
// answer and nothing here decides it; a plugin turned off takes its rows away,
// and taking a row away never clears what it held.
//
// Text is pushed in, and never bound: a C.TextField owns its `text` and typing
// assigns to it, which would destroy a binding and take Revert with it —
// TrackEditView.syncFields() for the long version. The editor makes the list anew
// on load and on revert, which is when a push is due. The rows stay the same ones,
// so that the keyboard stays in the one it is in.
//
// A kind with no parse rules cannot take typed input — there would be no saying
// what a pasted link means — so its row is read-only rather than missing.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property var fields: []

    // A row was typed into. The editor's `setExternalId(key, text)`.
    signal edited(string key, string text)

    spacing: theme.metrics.spacingSmall

    Repeater {
        model: root.fields.length

        delegate: EditFieldRow {
            required property int index
            readonly property var entry: root.fields[index] ?? {}

            width: root.width
            label: String(entry.sourceLabel || entry.label || "")
            hint: String(entry.label || "")
            readOnly: entry.editable !== true
            objectName: "externalId:" + String(entry.key || "")

            onEntryChanged: text = String(entry.value || "")
            onEdited: function (text) { root.edited(String(entry.key), text) }
        }
    }
}
