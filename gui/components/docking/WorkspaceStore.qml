import QtQml
import "Layouts.js" as Layouts

// The workspaces there are: the built-in ones, and the ones a user has named.
//
// Named ones are a preference, so they live in settings.json and outlast the
// session. They are one JSON string, {version, items}, where an item is a name,
// an id and what Layouts.define() kept. An item this version cannot open is
// still listed, so it can be deleted, and is written back as it was found.
QtObject {
    id: root
    objectName: "workspaceStore"

    readonly property string key: "workspaces"
    property var settings: null
    property var items: []
    // Something is stored that is not a list of workspaces, most likely one from
    // a later version. The first change puts it aside instead of over it.
    property var unread: null

    readonly property var own: items.filter(item => !!item && typeof item.id === "string"
        && typeof item.name === "string" && !isBuiltIn(item.id))
    readonly property var all: Layouts.builtIn.concat(own)

    function isBuiltIn(id) { return Layouts.builtIn.some(one => one.id === id) }
    function find(id) { return all.find(one => one.id === id) || null }

    function load(from) {
        settings = from
        const raw = settings.value(key, "")
        let stored = null
        try { stored = JSON.parse(raw) } catch (_) {}
        const readable = !!stored && [1,2,Layouts.version].includes(stored.version) && Array.isArray(stored.items)
        items = readable ? stored.items : []
        if (readable && stored.version !== Layouts.version) {
            // Kept as it was, for going back to the version that wrote it.
            const old = key + ".v" + stored.version
            if (!settings.value(old, "")) settings.setValue(old, raw)
            _write(items.map(item => Layouts.upgraded(item) || item))
        }
        unread = raw && !readable ? raw : null
    }

    function _write(next) {
        if (unread) settings.setValue(key + ".unread", unread)
        unread = null
        items = next
        settings.setValue(key, JSON.stringify({ version: Layouts.version, items: next }))
    }
    function _change(id, next) {
        const old = own.find(one => one.id === id)
        if (!old) return false
        _write(items.map(item => item === old ? next(old) : item))
        return true
    }

    // Why a name cannot be used, or nothing. `id` is the one being renamed.
    function problem(name, id) {
        const plain = text => text.trim().normalize().toLowerCase()
        if (!plain(name)) return "Give it a name"
        if (name.trim().length > 60) return "Use 60 characters or fewer"
        const taken = all.find(one => one.id !== id && plain(one.name) === plain(name))
        return taken ? "There is already a workspace called “" + taken.name + "”" : ""
    }
    function copyName(id) {
        const name = find(id).name.slice(0, 50) + " copy"
        let next = name
        for (let number = 2; problem(next); ++number) next = name + " " + number
        return next
    }

    // Each of these answers whether it was done. None of them replaces a
    // workspace except update(), which is told which one.
    function add(name, what) {
        if (problem(name)) return ""
        const last = own.reduce((top, one) => Math.max(top, Number(one.id.replace("own-", "")) || 0), 0)
        const id = "own-" + (last + 1)
        _write(items.concat([Object.assign({}, what, { id: id, name: name.trim() })]))
        return id
    }
    function duplicate(id, name) {
        const from = find(id)
        return from ? add(name, from) : ""
    }
    function update(id, what) {
        return _change(id, old => Object.assign({ id: old.id, name: old.name }, what))
    }
    function rename(id, name) {
        return !problem(name, id) && _change(id, old => Object.assign({}, old, { name: name.trim() }))
    }
    function remove(id) {
        const old = own.find(one => one.id === id)
        if (old) _write(items.filter(item => item !== old))
        return !!old
    }
}
