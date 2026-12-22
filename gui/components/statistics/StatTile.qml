import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// One number, what it counts, and up to two lines about it. There is always room
// for the two, so nothing below moves when what they say changes.
S.Part {
    id: root
    name: "card"
    kind: S.Part.Panel
    theme: S.ThemeScope.instance
    property string label: ""
    property string value: ""
    property var notes: []

    implicitHeight: column.implicitHeight + 2 * column.y
    Accessible.role: Accessible.StaticText
    Accessible.name: [label + ": " + value].concat(notes).join(", ")

    Column {
        id: column
        x: theme.metrics.spacing; y: theme.metrics.spacing
        width: root.width - 2 * x
        spacing: 2
        C.Label { width: parent.width; text: root.label; elide: Text.ElideRight; textStyle: "caption" }
        C.Label { width: parent.width; text: root.value; elide: Text.ElideRight; textStyle: "pageTitle" }
        Item { width: 1; height: 4 }
        C.Label {
            id: about
            width: parent.width
            height: 2 * lines.lineSpacing + 2
            text: root.notes.join("\n")
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            textStyle: "meta"
            FontMetrics { id: lines; font: about.font }
        }
    }
}
