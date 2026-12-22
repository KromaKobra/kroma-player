import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// One subject on the Statistics page: a title, a line about it, and what is
// declared inside, one under the other.
S.Part {
    id: root
    name: "card"
    kind: S.Part.Panel
    theme: S.ThemeScope.instance
    property string title: ""
    property string note: ""
    default property alias content: body.data

    implicitHeight: body.implicitHeight + 2 * body.y

    Column {
        id: body
        x: theme.metrics.spacing; y: theme.metrics.spacing
        width: root.width - 2 * x
        spacing: theme.metrics.spacing
        Column {
            width: parent.width
            spacing: 2
            C.Label {
                width: parent.width
                text: root.title
                elide: Text.ElideRight
                textStyle: "subheading"
                Accessible.role: Accessible.Heading
            }
            C.Label {
                width: parent.width
                visible: text !== ""
                text: root.note
                wrapMode: Text.WordWrap
                textStyle: "caption"
            }
        }
    }
}
