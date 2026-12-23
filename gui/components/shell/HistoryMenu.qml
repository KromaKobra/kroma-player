pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S

// The list behind the title bar's Back (`by` is -1) or Forward (1): the pages it goes
// through and the panels it opens or closes, the next first. Choosing one takes every
// step up to it. It is made for one opening, about what there is then, and goes when it
// closes.
S.Menu {
    id: menu
    objectName: "historyMenu"
    required property var routes            // LiveRoutes
    required property int by
    property string windowId: "main"        // whose Back and Forward
    // More than anyone reads, and it still fits a small window.
    readonly property int most: 15
    readonly property Component row: S.MenuItem {
        required property var place
        text: place.does ? place.does + " " + place.label : place.label
        onTriggered: {
            menu.routes.jump(menu.by, place, menu.windowId)
            // A menu gives the keyboard back to the arrow it was opened from.
            const dock = menu.routes.dock, there = menu.windowId
            Qt.callLater(() => dock.takeKeys(false, there))
        }
    }
    Component.onCompleted: routes.ways(by, windowId).slice(0, most)
        .forEach(place => addItem(row.createObject(contentItem, { place: place })))
    onClosed: destroy()
}
