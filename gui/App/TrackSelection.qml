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
// in a panel of its own. The editor goes through one row by row, and needs more:
//
//   recordKind         what its rows are about: "track", "artist", "album" or "playlist"
//   count, uidAt(row)  its rows, and -1 for one there is not
//   rowOfUid(uid)      where one is, or -1
//   recordAt(row)      the id of what it is about, or 0 for a row that is no such record
//   choose(uid)        selects just this one, and scrolls to it
//   picked(uid)        a plain click has left just this one selected
//   acted()            the click before was for something else: a double-click or a menu
//   renewed()          all rows may be other ones, as after a search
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

    // The list on screen somewhere inside an item, or null.
    function within(item) {
        return item && tables.find(list => {
            for (let at = list; at; at = at.parent) if (at === item) return true
            return false
        }) || null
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
