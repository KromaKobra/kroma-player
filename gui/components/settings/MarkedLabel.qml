import QtQuick
import Quilt.Controls as C
import "SettingsSearch.js" as Search

// A label with the letters a search matched on a highlight.
C.Label {
    id: root
    property string plain: ""
    property var ranges: []

    textFormat: ranges.length ? Text.RichText : Text.PlainText
    text: ranges.length ? Search.mark(plain, ranges, String(theme.palette.textSelection)) : plain
    wrapMode: Text.WordWrap
    Accessible.name: plain
}
