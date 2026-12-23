import QtQuick
import App

// What is being edited, and which panel's page the editor is over. There is one editor for
// all windows. It is no page: `DockShell.shows` keeps the page that is underneath, and that
// the editor was open is a part of that page's entry in the history of the panel.
//
// Each kind of record has a view model of its own that holds what was typed. That stays when
// the editor is put away without a question, as when a workspace takes its panel, and is
// there again when the same record is edited next. LiveRoutes.open() shows and hides the
// editor along with pages, and EditSheet draws it.
QtObject {
    id: editing
    required property var routes            // LiveRoutes
    readonly property var dock: routes.dock
    readonly property var sheet: routes.pages?.sheet ?? null

    property string panel: ""               // the panel it is in, or "" when nothing is edited
    property string kind: ""                // one of `kinds`, the last one edited
    readonly property var kinds: ["track", "artist", "album", "playlist"]

    // What the view model of a kind has: {model, id, name}, with an id of 0 for nothing.
    function record(kind) {
        return kind === "track" ? { model: editVM, id: Math.max(0, editVM.trackId), name: editVM.storedName }
            : kind === "artist" ? { model: artistEditVM, id: Math.max(0, artistEditVM.artistId), name: artistEditVM.storedName }
            : kind === "album" ? { model: albumEditVM, id: Math.max(0, albumEditVM.albumId), name: albumEditVM.storedName }
            : kind === "playlist" ? { model: playlistEditVM, id: Math.max(0, playlistEditVM.playlistId), name: playlistEditVM.storedName }
            : { model: null, id: 0, name: "" }
    }
    readonly property var _now: record(kind)
    readonly property var model: _now.model
    readonly property int entity: _now.id
    readonly property string name: _now.name
    readonly property bool dirty: !!panel && !!model?.isDirty
    // Edits of any kind that are not saved, the ones that were left behind too.
    readonly property bool anyDirty: kinds.some(kind => record(kind).model.isDirty)
    readonly property bool covered: dock?.panel(panel)?.covered ?? false
    function has(what) { return record(what.kind).id === what.id }
    // Whether a job runs that writes to the record. It would replace what is saved meanwhile.
    function working(model) { return !!(model.isFetching || model.isBusy) }
    // Stages what is typed in a field that waits for Enter.
    function commit() { if (panel && entity) sheet?.form?.commit?.() }

    // A history entry of the page with the editor over it.
    function over(entry) {
        return Object.assign({}, entry, { editing: { kind: kind, id: entity }, key: entry.base + "|edit:" + kind,
                                          label: "Edit " + kind + (name ? " · " + name : "") })
    }

    // Puts a record in the editor's model. One that is there stays as it is, with what was
    // typed. False if it has gone, and then the model has what it had.
    function load(what) {
        const old = record(what.kind)
        if (old.id === what.id) return true
        old.model.load(what.id)
        if (has(what)) return true
        if (old.id > 0) old.model.load(old.id)
        return false
    }
    function show(id, kind_) {
        if (panel !== id) dock.arranging()
        kind = kind_
        panel = id
        relocate()
    }
    // Hides it. What is staged stays in the model.
    function putAway() {
        if (!panel) return
        commit()
        if (dock.holds(panel)) dock.arranging()
        _pause.stop()
        panel = ""
        Qt.callLater(dock.releaseKeys)
    }

    // Asks about unsaved edits that something is about to take the place of. True when it
    // did, and `proceed` runs if they may go. `id` is the panel something opens in, and
    // `want` the {kind, id} that is edited there then, if any. It is asked in the window
    // of that panel, where the editor may be coming to.
    function asks(id, want, proceed) {
        commit()
        const stays = kind => want?.kind === kind && has(want), at = dock.windowOf(id)
        if (dirty && (id === panel || want) && !stays(kind)) return ask(kind, proceed, at)
        // What was left behind is in the way of another record of its kind.
        if (want && record(want.kind).model.isDirty && !stays(want.kind)) return ask(want.kind, proceed, at)
        return false
    }
    // `proceed` runs once they are saved or thrown away, and not if saving is refused.
    function ask(kind, proceed, windowId) {
        const held = record(kind)
        _pause.stop()
        routes.content.unsavedAsked({
            name: held.name,
            blocked: () => !held.model.canSave || working(held.model),
            save: () => save(kind, proceed, windowId),
            discard: () => {
                held.model.revert()
                proceed()
            },
            keep: reselect
        }, windowId)
        return true
    }

    // Saves what is staged for a kind, once the question about artwork is answered if there
    // is one. `then` is for when nothing is left unsaved.
    function save(kind, then, windowId) {
        _pause.stop()
        if (kind === "track" && editVM.artworkWillChange)
            routes.content.artworkAsked(() => store(kind, then), windowId || dock.windowOf(panel))
        else store(kind, then)
    }
    function store(kind, then) {
        const model = record(kind).model, here = !!panel && kind === editing.kind
        trouble = ""
        storing = model
        leaving = !!then
        try { model.save() } finally { storing = null; leaving = false }
        sheet.refocus()
        if (then && !model.isDirty) then()
        // The form says it too, for as long as it is on screen. Edits that were left behind
        // have none, and a save that worked can still have something to say as it closes.
        if (trouble && !(here && panel)) routes.content.navigationFailed(trouble)
    }
    // Whether the record is left once it is saved. The form offers nothing for it then.
    property bool leaving: false
    property var storing: null              // the model that is saving
    property string trouble: ""             // what it said was wrong
    readonly property Connections _heard: Connections {
        target: editing.storing
        function onError_occurred(message) { editing.trouble = message }
    }
    // A job can end after the editor has closed, or gone on to another kind of record. The
    // window says how, as the form cannot.
    function late(kind, message, error) {
        const model = record(kind).model
        if (storing || !(working(model) || model.isImportingInstrumental)) return
        if (error) routes.content.navigationFailed(message)
        else routes.content.noted(message)
    }
    readonly property Instantiator _absent: Instantiator {
        model: editing.kinds.filter(kind => kind !== editing.kind)
        delegate: Connections {
            required property string modelData
            target: editing.record(modelData).model
            function onError_occurred(message) { editing.late(modelData, message, true) }
        }
    }
    // Whether a record can be edited in a panel without a question, and without taking the
    // editor from another one.
    function free(id, want) {
        commit()
        return (!panel || panel === id) && (has(want) || !record(want.kind).model.isDirty)
    }

    // Back to the page underneath, which is a step that Forward takes back. Asks first if it
    // has to, and `then` is for once it is closed.
    function close(then) {
        const id = panel, own = routes.trail(id), here = own.entries[own.cursor]
        let at = own.cursor
        while (at >= 0 && own.entries[at].base === here.base && own.entries[at].editing) --at
        if (at < 0 || own.entries[at].base !== here.base) at = own.cursor
        return routes.open(id, Object.assign({}, own.entries[at], { editing: null }), { index: at, quiet: true, then: then })
    }

    // ------------------------------------------------------------ going through a list
    //
    // A plain click on another row of the list the editor is over moves it there, and so do
    // its arrows. That is no step of Back: the entry says what is edited by now.

    // The list it goes through: the one on its page, or over Details the one that says what
    // is there. Null where there is none with this kind of record.
    readonly property var list: {
        const found = !panel || !dock ? null : dock.shows[panel] === "details" ? TrackSelection.table
            : TrackSelection.within(dock.panel(panel)?.body)
        return found?.recordKind === kind ? found : null
    }
    // Whether there is one, for the arrows. Like the neighbors it stays as it was once the
    // editor has gone, which can still be seen in a panel that closes.
    property bool through: false
    // While something is at work on the record, the editor stays with it.
    readonly property bool busy: !!panel && !!sheet?.form?.busy
    // The row it is at, and the ones on either side as they were when it got there. A save
    // may sort the row somewhere else, and what was next is still next. -1 for none.
    property var at: -1
    property var before: -1
    property var after: -1

    function beside(row, by) {
        for (let next = row + by; row >= 0 && next >= 0 && next < list.count; next += by)
            if (list.recordAt(next)) return list.uidAt(next)
        return -1
    }
    function arrive(uid) {
        const row = list ? list.rowOfUid(uid) : -1
        at = row < 0 ? -1 : uid
        before = beside(row, -1)
        after = beside(row, 1)
    }
    // Finds the row of a record that was not gone to by its row: the one that is selected,
    // as where Edit was chosen, or else the first.
    function locate() {
        if (!panel) return
        through = !!list
        if (!list) return arrive(-1)
        const chosen = list.selectedIds.size === 1 ? Array.from(list.selectedIds)[0] : -1
        if (chosen !== -1 && list.recordAt(list.rowOfUid(chosen)) === entity) return arrive(chosen)
        for (let row = 0; row < list.count; ++row)
            if (list.recordAt(row) === entity) return arrive(list.uidAt(row))
        arrive(-1)
    }
    function relocate() { Qt.callLater(locate) }
    // Rows came or went. What there was beside it is still beside it, unless that went too,
    // and an end may not be one any more. A list with other rows altogether, as after a
    // search, is a new one.
    function recount() {
        if (!list) return
        const row = list.rowOfUid(at), above = list.rowOfUid(before), below = list.rowOfUid(after)
        if (row < 0 && above < 0 && below < 0) return locate()
        if (above < 0) before = beside(row < 0 ? below : row, -1)
        if (below < 0) after = beside(row < 0 ? above : row, 1)
    }
    onListChanged: {
        _pause.stop()
        if (panel) relocate()
    }
    readonly property Connections _list: Connections {
        target: editing.list
        function onPicked(uid) { editing.follow(uid) }
        function onActed() { editing._pause.stop() }
        function onCountChanged() { Qt.callLater(editing.recount) }
        function onRenewed() { Qt.callLater(editing.recount) }
    }

    // A row was clicked. With unsaved edits there is a question to ask, and it waits until
    // the click cannot be the first of a double-click any more.
    function follow(uid) {
        _pause.stop()
        const id = list.recordAt(list.rowOfUid(uid))
        if (id === entity) arrive(uid)
        if (!id || id === entity || busy) return
        list.choose(uid)
        commit()
        if (!dirty) return move(id, uid)
        _pause.uid = uid
        _pause.restart()
    }
    readonly property Timer _pause: Timer {
        interval: Application.styleHints.mouseDoubleClickInterval
        property var uid: -1
        onTriggered: {
            const id = editing.list?.recordAt(editing.list.rowOfUid(uid)) ?? 0
            if (id) editing.move(id, uid)
        }
    }
    function step(by) {
        if (!list || busy) return
        let row = list.rowOfUid(by < 0 ? before : after)
        // It has gone, so it is the one that is there now.
        if (row < 0) row = list.rowOfUid(beside(list.rowOfUid(at), by))
        if (row >= 0) move(list.recordAt(row), list.uidAt(row))
    }
    // Another record of this kind in the same place, once the edits of this one are seen to.
    // `uid` is its row, if it was gone to by that, and `then` is for once it is there.
    function move(id, uid, then) {
        const want = { kind: kind, id: id }
        if (asks(panel, want, () => move(id, uid, then))) return false
        // Before, for what was typed to be of the old one, and after, for Escape.
        sheet.refocus()
        if (!load(want)) {
            routes.content.navigationFailed("This item is no longer in your library")
            return false
        }
        sheet.refocus()
        routes.keep(panel)
        if (uid === undefined) relocate()
        else {
            arrive(uid)
            list.choose(uid)
        }
        if (then) then()
        return true
    }
    // The question was answered with going on. A click may have selected another row by then.
    function reselect() {
        if (list && at !== -1 && !list.selectedIds.has(at) && list.rowOfUid(at) >= 0) list.choose(at)
    }

    // Its record has been deleted. LiveRoutes closes it once everything that follows a
    // deletion is done. `farewell` is what the form had to say about that.
    readonly property bool orphaned: !!panel && !entity
    onOrphanedChanged: if (orphaned) Qt.callLater(routes.comfort)
    property string farewell: ""

    // For what is in the editor: a link from it is one from the page underneath.
    function invoke(action) {
        const content = routes.content
        content.from(dock.shows[panel], () => action(content))
    }
}
