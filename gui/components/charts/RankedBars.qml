import QtQuick

// A short ranking, the most first. `rows` is a list of
// { title, subtitle, coverHash, share, value, available }.
//
// Each row is a button of its own unless `interactive` is false.
Column {
    id: root
    property var rows: []
    property string rowName: ""     // for tests: each row is called this and its number
    property bool covers: false
    property bool interactive: true
    signal activated(int index)

    // By number, so a row that is only read again keeps the keyboard.
    Repeater {
        model: root.rows.length
        RankedRow {
            required property int index
            readonly property var row: root.rows[index] ?? {}
            objectName: root.rowName + index
            // What shows under the pointer reaches past the words, which line up
            // with everything else in the card.
            x: -horizontalPadding
            width: root.width + 2 * horizontalPadding
            title: row.title ?? ""
            subtitle: row.subtitle ?? ""
            coverHash: row.coverHash ?? ""
            value: row.value ?? ""
            share: row.share ?? 0
            available: row.available ?? true
            covers: root.covers
            interactive: root.interactive
            onClicked: if (interactive) root.activated(index)
        }
    }
}
