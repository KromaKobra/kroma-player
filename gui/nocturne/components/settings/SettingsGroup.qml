import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// A named destination for search and a reusable card for related settings.
Column {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property string title: ""
    property string description: ""
    property string keywords: ""
    property bool highlighted: false
    property bool searchAvailable: true
    readonly property string label: title
    readonly property string settingsSearchText: title + " " + description + " " + keywords
    default property alias content: body.data
    spacing: 10
    C.Label {
        width: parent.width
        text: root.title
        color: theme.palette.text
        textStyle: "subheading"
        font.weight: Font.DemiBold
    }
    C.Label {
        width: parent.width
        visible: text !== ""
        text: root.description
        wrapMode: Text.WordWrap
        textStyle: "caption"
        lineHeight: 1.25
    }
    S.Part {
        name: "settingsGroup"
        kind: S.Part.Panel
        theme: root.theme
        checked: root.highlighted
        width: parent.width
        height: body.implicitHeight + 24
        Column {
            id: body
            x: 18
            y: 12
            width: parent.width - 36
            spacing: 8
        }
    }
}
