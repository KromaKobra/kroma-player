pragma Singleton
import QtQuick

// Which list the details panel describes, and what the deselect gestures clear.
//
// Deselecting is a window-level gesture — Escape, or a press on the ambient
// background — but the selection lives in a TrackTable five levels down. Every
// list on screen registers itself here so the window can reach it without each
// view in between having to forward a signal it has no other use for.
//
// A page has one list on screen at a time, but a dock panel can put a second
// one beside it. Each keeps its own selection. The details panel can only
// describe one of them, so `table` names the list that was used last, and only
// that list reports to it. Arriving on a page counts as using its list. A panel
// coming on screen does not, so opening the queue leaves the details alone.
//
// A list offers clearSelection(), reportSelection(), and `docked` when it sits
// in a panel of its own.
QtObject {
    id: root

    // The list in use, or null when the page on screen has none.
    property var table: null
    property var tables: []

    function show(list) {
        if (tables.indexOf(list) < 0)
            tables = tables.concat([list])
        if (!list.docked)
            use(list)
    }

    // The page's own list takes over from a panel that was hidden. With no such
    // list `table` becomes null, and the page says what the details show.
    function hide(list) {
        tables = tables.filter(other => other !== list)
        if (table === list)
            use(tables.find(other => !other.docked) || null)
    }

    function use(list) {
        if (table === list)
            return
        table = list
        if (list)
            list.reportSelection()
    }

    function clear() {
        tables.forEach(list => list.clearSelection())
    }
}
