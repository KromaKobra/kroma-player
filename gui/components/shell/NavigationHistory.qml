import QtQuick

// Where one panel has been. Session-only descriptors, never view instances or
// database rows. Reassign arrays for QML notification; bound both memory and
// history-menu work.
//
// `when` is the number of the step that last went to an entry, or back from it. Back
// and Forward are for the whole window, and that number is how LiveRoutes knows which
// panel's turn it is.
QtObject {
    property var entries: []
    property int cursor: -1
    property int limit: 60
    readonly property bool canGoBack: cursor > 0
    readonly property bool canGoForward: cursor >= 0 && cursor < entries.length - 1
    function update(route) {
        if (cursor < 0) return
        var next = entries.slice()
        next[cursor] = Object.assign({}, route, { when: entries[cursor].when })
        entries = next
    }
    function push(route, when) {
        if (cursor >= 0 && entries[cursor].key === route.key) {
            update(route)
            return
        }
        var next = entries.slice(0, cursor + 1)
        next.push(Object.assign({}, route, { when: when }))
        entries = next.slice(-Math.max(1, limit))
        cursor = entries.length - 1
    }
    // Back or Forward to an entry. The ones passed over on the way are part of the step.
    function go(index, when) {
        const first = Math.min(index, cursor), last = Math.max(index, cursor)
        entries = entries.map((one, i) => i > first && i <= last ? Object.assign({}, one, { when: when }) : one)
        cursor = index
    }
    // Leaves nothing to go forward to.
    function branch() {
        if (canGoForward) entries = entries.slice(0, cursor + 1)
    }
    // Forgets a page that can no longer be gone back to.
    function drop(index) {
        if (index < 0 || index >= entries.length) return
        if (index <= cursor) --cursor
        entries = entries.filter((_, i) => i !== index)
    }
    // Carries on where another view's history is, for one that takes its place.
    function follow(other) {
        entries = other ? other.entries.slice() : []
        cursor = other ? other.cursor : -1
    }
}
