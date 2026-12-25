.pragma library
.import "Workspace.js" as Workspace

// The rules for panels: where a page opens, what fills a new one, which layouts
// there are. Nothing here knows a window or changes what it is given, so all of it
// can be tested without either. DockShell holds the state and applies the answers.
//
// A page is named by its key: "queue", "album", or "browse-3" for one more record.
// A panel is a place, named "panel-1", "panel-2" and so on, that shows one page.

// Any page fits any panel, so the minimum is one number and not the page's.
const minimum = 220
const limit = 10

// Two kinds of page. The first is about what is playing. All others are the library.
const nowPlaying = ["queue", "lyrics", "details", "artwork"]
function kind(page) {
    return nowPlaying.includes(page) || Workspace.sectionOf(page) === "Now playing" ? "now" : "library"
}

// How the editor stands in a panel this wide: beside the page, or over all of it.
function sheet(width) {
    const beside = width >= 660
    return { beside: beside, width: !beside ? width : width < 880 ? 360 : 460 }
}

// What goes in a panel nobody chose a page for, in this order. There are more of
// these than there can be panels, so there is always one left. Hidden ones come last.
const fillers = ["queue", "lyrics", "artwork", "details", "songs", "albums",
                 "artists", "playlists", "home", "search", "statistics"]
function filler(shown) {
    const free = fillers.filter(page => !shown.includes(page))
    const left = free.filter(page => !Workspace.isHidden(page)).concat(free.filter(Workspace.isHidden))
    return shown.length && shown.every(page => kind(page) === "now") ? left.find(page => kind(page) === "library") : left[0]
}

// The pages a panel is remembered for. A record is only passing through. One of a plugin's
// is also remembered while that is off.
const remembered = fillers.concat(["import", "settings", "backing", "history"])
function remembers(page) { return remembered.includes(page) || Workspace.isPlugins(page) }

// Where a page opens. `state` is what each panel shows, the panel each page was last
// put in, the panels by how recently their page changed, their areas, `order`, which is
// the panels of the main window, and `here`, those of the window it was asked for in.
// `from` is the panel a link was in, and `there` the one that has the page. A window that
// has nothing like the page leaves it to the main one, and no other is a target.
function target(state, page, from, there) {
    const order = state.order, here = state.here || order, sort = kind(page)
    const alike = id => kind(state.shows[id]) === sort
    if (there) return { panel: there, why: "here" }
    if (from && sort === "library" && alike(from)) return { panel: from, why: "link" }
    for (const ids of here === order ? [order] : [here, order]) {
        if (ids.includes(state.homes[page])) return { panel: state.homes[page], why: "home" }
        const like = state.recent.concat(ids).find(id => ids.includes(id) && alike(id))
        if (like) return { panel: like, why: "kind" }
    }
    return { panel: order.reduce((most, id) => state.areas[id] > state.areas[most] ? id : most), why: "largest" }
}

// Someone chose this panel for a page. It forgets pages of the other kind, so what
// was there before does not try to come back over the new one.
function put(homes, page, panel) {
    const kept = Object.assign({}, homes)
    if (!remembers(page)) return kept
    for (const other in kept)
        if (kept[other] === panel && kind(other) !== kind(page)) delete kept[other]
    kept[page] = panel
    return kept
}
function forget(homes, panel) {
    const kept = Object.assign({}, homes)
    for (const page in kept) if (kept[page] === panel) delete kept[page]
    return kept
}

// Quilt's live tree with two panels in each other's places. Everything else stays,
// ids too, so Quilt moves the two and makes nothing again.
function swap(root, a, b) {
    const other = id => id === a ? b : id === b ? a : id
    function visit(node) {
        return Object.assign({}, node, node.children ? { children: node.children.map(visit) }
            : { panels: node.panels.map(other), current: other(node.current) })
    }
    return visit(root)
}

// The layouts to choose from, in the form Quilt saves.
function leaf(id, size) { return { tabs: [id], current: id, size: size } }
function columns(ids) { return ids.length < 2 ? leaf(ids[0]) : { row: ids.map(id => leaf(id, 1 / ids.length)) } }
const shapes = [
    { id: "one", icon: "layout-one", name: "One panel", count: 1, tree: columns },
    { id: "columns-2", icon: "layout-columns-2", name: "Two columns", count: 2, tree: columns },
    { id: "columns-3", icon: "layout-columns-3", name: "Three columns", count: 3, tree: columns },
    { id: "columns-4", icon: "layout-columns-4", name: "Four columns", count: 4, tree: columns },
    { id: "wide-stack", icon: "layout-wide-stack", name: "One wide, two small", count: 3,
      tree: ids => ({ row: [leaf(ids[0], .62), { column: ids.slice(1).map(id => leaf(id, .5)), size: .38 }] }) },
    // Two rows and not two columns, so panels that were side by side stay that way.
    { id: "grid", icon: "layout-grid", name: "Two by two", count: 4,
      tree: ids => ({ column: [ids.slice(0, 2), ids.slice(2)].map(pair => Object.assign(columns(pair), { size: .5 })) }) }
]
