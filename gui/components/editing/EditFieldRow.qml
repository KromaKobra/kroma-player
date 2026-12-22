import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import "../controls"

// One labelled row of the track editor: a name on the left, an input on the
// right, and an optional hint under the name for fields that accept more than
// one shape of answer.
//
// It owns its C.TextField rather than taking one, so a form is a list of
// labels and handlers with no per-row plumbing. `text` is assigned into (the
// editor pushes values in on load and revert); `edited` only fires for typing,
// which is what keeps those pushes from looking like user input.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string label: ""
    property string hint: ""
    property alias text: input.text
    property alias placeholder: input.placeholderText
    property alias readOnly: input.readOnly

    signal edited(string text)

    readonly property int labelWidth: 116

    implicitHeight: Math.max(input.implicitHeight, labels.implicitHeight)

    Column {
        id: labels
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        width: root.labelWidth - theme.metrics.spacing
        spacing: 2

        C.Label {
            width: parent.width
            text: root.label
            wrapMode: Text.WordWrap
            textStyle: "caption"
        }
        C.Label {
            width: parent.width
            text: root.hint
            visible: text !== ""
            wrapMode: Text.WordWrap
            textStyle: "hint"
            lineHeight: 1.2
        }
    }

    C.TextField {
        live: true
        id: input
        anchors.left: parent.left
        anchors.leftMargin: root.labelWidth
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        onEdited: function (text) { root.edited(text) }
    }
}
