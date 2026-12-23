import QtQuick
import Quilt.Controls as C

// A row of an editor with a text input, and an optional hint for fields that
// accept more than one shape of answer.
//
// It owns its C.TextField rather than taking one, so a form is a list of
// labels and handlers with no per-row plumbing. `text` is assigned into (the
// editor pushes values in on load and revert); `edited` only fires for typing,
// which is what keeps those pushes from looking like user input.
EditRow {
    id: root

    property alias text: input.text
    property alias placeholder: input.placeholderText
    property alias readOnly: input.readOnly

    signal edited(string text)
    function takeKeys() { input.forceActiveFocus(Qt.OtherFocusReason) }

    C.TextField {
        live: true
        id: input
        width: parent.width
        onEdited: function (text) { root.edited(text) }
    }
}
