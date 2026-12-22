.pragma library

// Static singleton IDs double as stable route kinds. Record instances use
// browse-N and a separate descriptor. Quilt's tree format stays at v1.
const routes = ["lyrics","queue","search","playlists","songs","settings","backing",
                "trackEditor","import","artist","artistEditor","album","albumEditor",
                "home","source","history","artists","albums","details","artwork","start","statistics"]
const titles = ["Lyrics","Queue","Search","Playlists","Songs","Settings","Backing tracks",
                "Edit track","Import","Artist","Edit artist","Album","Edit album",
                "Home","Source","Listening history","Artists","Albums","Details","Artwork","Library","Statistics"]
const icons = ["stage-mic","nav-queue","nav-search","nav-playlist","nav-song","nav-settings","stage-mic",
               "nav-song","nav-import","nav-artist","nav-artist","nav-album","nav-album",
               "nav-home","nav-search","nav-home","nav-artist","nav-album","info","disc","panel","nav-statistics"]
function iconOf(id, kind) { return icons[routes.indexOf(kind || id)] || (kind === "playlist" ? "nav-playlist" : "panel") }
const detailsView = routes.indexOf("details"), statisticsView = routes.indexOf("statistics")
const detachable = ["lyrics","artwork"]
const modes = ["songs","artists","albums"]
function destination(view, mode) {
    return view === 4 ? modes[mode] || "songs" : routes[view]
}
function viewOf(id) {
    const mode = modes.indexOf(id)
    if (mode >= 0) return { view: 4, libraryMode: mode }
    const view = routes.indexOf(id)
    return view >= 0 && id !== "artwork" ? { view } : null
}
// One tab of the main window is the browsing tab. The sidebar goes to it, and it
// is never closed. `state.mainView` is what it shows, or what showed in it when
// that state was saved. Quilt knows nothing of this: its `layout.main` is all of
// the main window.
//
// Anything with a page can be in it. Left to choose one, these come first.
const browsing = ["home","songs","artists","albums","playlists","artist","album","search","source","history","statistics","start"]
// Older layouts used these as companion panels. Preserve their positions
// when recovering a layout that did not identify a browsing tab.
const editing = ["trackEditor","artistEditor","albumEditor"]
const aside = ["queue", "lyrics", "details"].concat(editing)
function isPage(id) { return !!viewOf(id) || /^browse-/.test(id) }
// Where a page came out of, for one that was opened with nothing behind it and
// for the sidebar entry it lights.
const parents = { artist: "artists", artistEditor: "artists", album: "albums", albumEditor: "albums",
                  trackEditor: "songs", source: "search", history: "statistics", playlist: "playlists" }
function collection(id) { return parents[id] || id }
// The pages that show one record each, and which editor shares its model.
const records = { playlists: 3, trackEditor: 7, artist: 9, artistEditor: 10, album: 11, albumEditor: 12 }
const editors = { artist: "artistEditor", album: "albumEditor" }

// Panels made while the window is open, each showing an artist, an album or a
// playlist. The layout says where one is and `state.panels` says what it is.
const kinds = ["artist", "album", "playlist"]
const views = { artist: 9, album: 11, playlist: 3 }
function kindOf(view) { return kinds.find(kind => views[kind] === view) || "" }
const browseLimit = 8
const selectionLimit = 500

function whole(n) { return Number.isInteger(n) && n >= 0 }

function describes(panel) {
    return !!panel && typeof panel === "object" && /^browse-[1-9]\d{0,8}$/.test(panel.id)
        && kinds.includes(panel.kind) && whole(panel.entity) && whole(panel.scroll)
        && Array.isArray(panel.selected) && panel.selected.length <= selectionLimit
        && panel.selected.every(whole)
}

// What the record pages and the source page were showing. A layout outlives a
// descriptor that makes no sense, so these are dropped one at a time.
function cleanRoutes(kept, main) {
    const result = {}
    if (!kept || typeof kept !== "object" || Array.isArray(kept)) return result
    for (const id of panelsIn(main)) {
        const route = kept[id]
        if (!route || typeof route !== "object") continue
        if (records[id] === route.view && whole(route.entityId) && route.entityId > 0)
            result[id] = { view: route.view, entityId: route.entityId }
        else if (id === "source" && route.view === 14 && typeof route.source === "string" && route.source
                && route.source.length <= 200 && typeof route.query === "string" && route.query.length <= 1000)
            result[id] = { view: 14, source: route.source, query: route.query }
    }
    return result
}

// Quilt deliberately repairs incomplete layouts. For a known set of panels,
// reject an incompatible snapshot before changing the live tree.
function valid(state) {
    if (!state || state.version !== 2
            || typeof state.collapsed !== "boolean"
            || !Number.isFinite(state.rail) || state.rail < 200 || state.rail > 360)
        return false
    const layout = state.layout
    if (!layout || layout.version !== 1 || !Array.isArray(layout.windows) || layout.windows.length > detachable.length
            || !Array.isArray(layout.closed))
        return false
    const panels = state.panels === undefined ? [] : state.panels
    if (!Array.isArray(panels) || panels.length > browseLimit || !panels.every(describes))
        return false

    // One made by hand is either in the layout or gone, never closed.
    const made = panels.map(panel => panel.id)
    if (made.some(id => layout.closed.includes(id))) return false
    const remaining = routes.concat(made)
    const count = remaining.length
    function claim(id) {
        const index = remaining.indexOf(id)
        if (index < 0) return false
        remaining.splice(index, 1)
        return true
    }
    // A split holds at least one panel of its own besides the split inside it,
    // so no tree is deeper than it has panels.
    function visit(node, depth) {
        if (!node || typeof node !== "object" || depth >= count || (depth && (!Number.isFinite(node.size)
                || node.size <= 0 || node.size >= 1))) return false
        const kinds = ["row", "column", "tabs"].filter(key => key in node)
        if (kinds.length !== 1) return false
        const children = node[kinds[0]]
        if (!Array.isArray(children) || children.length > count) return false
        if (node.tabs)
            return children.includes(node.current) && children.every(claim)
        return children.length >= 2 && children.every(child => visit(child, depth + 1))
            && Math.abs(children.reduce((sum, child) => sum + child.size, 0) - 1) < 0.001
    }
    for (const win of layout.windows) {
        if (!win || ![win.x, win.y, win.width, win.height].every(Number.isFinite)
                || win.width <= 0 || win.height <= 0 || !visit(win.layout, 0)
                || !panelsIn(win.layout).every(id => detachable.includes(id))) return false
    }
    // Two descriptors of one id leave the second of them unclaimed.
    return layout.closed.every(claim) && (layout.main === null || visit(layout.main, 0))
        && remaining.every(id => routes.includes(id)) && new Set(made).size === made.length
}

function migrate(state, legacy) {
    if (!state || typeof state !== "object") return state
    // Now Playing and the standalone lyrics editor share a single route.
    // Prefer the existing editor location, including a detached window.
    if (state.version === 2 && state.layout) {
        const layout = state.layout
        delete state.details
        layout.closed = layout.closed.filter(id => id !== "playing")
        if (find(layout.main, "playing")) {
            const detached = layout.windows.some(win => find(win.layout, "lyrics"))
            if (detached || find(layout.main, "lyrics"))
                layout.main = pruned(layout.main, id => id !== "playing")
            else rename(layout.main, { playing: "lyrics" })
            layout.closed = layout.closed.filter(id => id !== "lyrics")
            if (state.mainView === "playing") state.mainView = detached ? "" : "lyrics"
        }
    }
    if (state.version === 2 && valid(state)) state.routes = cleanRoutes(state.routes, state.layout.main)
    if (state.version !== 1) return state
    const layout = state.layout
    const ids = panelsIn(layout.main)
    if (!ids.includes("main") || ids.filter(id => id === "main").length !== 1
            || typeof state.custom !== "boolean") return null
    const all = ids.concat(layout.closed)
    if (!all.includes("nav") || !all.includes("details") || new Set(all).size !== all.length) return null
    function weights(node) {
        if (node.tabs) return true
        const children = node.row || node.column
        return children.length >= 2 && children.every(child => child.size > 0 && child.size < 1 && weights(child))
            && Math.abs(children.reduce((sum,child) => sum + child.size,0)-1) < .001
    }
    if (!weights(layout.main)) return null
    if (!state.custom && state.preset === undefined) state.preset = "default"
    // The main panel of then was the browsing tab. It shows Home if what it was
    // at has a panel of its own already.
    const route = legacy && !ids.includes(legacy) ? legacy : "home"
    if (layout.closed.includes("nav")) state.collapsed = true
    layout.closed = layout.closed.filter(id => id !== "nav" && id !== route)
    layout.main = pruned(layout.main, id => id !== "nav")
    rename(layout.main, {main: route})
    state.mainView = route
    delete state.custom
    state.routes = {}
    state.version = 2
    return state
}
// A named workspace from before v2, as one that says no more than it did. One
// without sidebar sizes still takes those on screen. Null when it cannot open.
function upgraded(item) {
    const state = stage(item, {})
    if (!valid(state)) return null
    const kept = define(state)
    if (!("rail" in item)) delete kept.rail
    if (!("collapsed" in item) && !kept.collapsed) delete kept.collapsed
    return Object.assign(kept, { id: item.id, name: item.name })
}

// The group holding a panel, with the split it sits in.
function find(node, id, parent) {
    if (!node) return null
    if (node.tabs) return node.tabs.includes(id) ? { group: node, parent: parent || null } : null
    for (const child of node.row || node.column) {
        const found = find(child, id, node)
        if (found) return found
    }
    return null
}

function preset(id, name, mainView, main, collapsed) {
    return {id, name, version: 2, collapsed, mainView,
            layout: {version: 1, main, windows: [], closed: routes.filter(id => !panelsIn(main).includes(id))}}
}
function group(size, ...tabs) { return { tabs, current: tabs[0], size } }
const builtIn = [
    preset("default", "Default", "home", {tabs:["home"], current:"home"}, false),
    preset("listening", "Listening", "lyrics", {row:[
        {column:[group(.6,"artwork"), group(.4,"queue")], size:.4},
        group(.6,"lyrics")]}, true),
    preset("library", "Library Management", "songs", {row:[
        group(.68,"songs"), group(.32,"details","queue")]}, false)
]

function within(value, low, high, otherwise) { return value >= low && value <= high ? value : otherwise }

// Without the panels nobody knows any more, and without the gaps they leave.
function pruned(node, known) {
    if (!node) return null
    if (node.tabs) {
        const tabs = node.tabs.filter(known)
        return !tabs.length ? null
            : { tabs: tabs, current: tabs.includes(node.current) ? node.current : tabs[0], size: node.size }
    }
    const kind = node.row ? "row" : "column"
    const children = node[kind].map(child => pruned(child, known)).filter(child => child)
    if (children.length < 2) {
        if (children.length) children[0].size = node.size
        return children[0] || null
    }
    const sum = children.reduce((total, child) => total + child.size, 0)
    children.forEach(child => child.size /= sum)
    return { [kind]: children, size: node.size }
}

// Sees to it that a state has a browsing tab. One that is there stays. One that is
// not, or that a layout from before it never named, is the view most like it. With
// none, Home is added: beside the others if `fits` says there is room for that, or
// with the first of them and behind it.
function anchor(state, fits) {
    const layout = state.layout
    const ids = panelsIn(layout.main)
    if (ids.includes(state.mainView) && isPage(state.mainView)) return state
    const page = ids.find(id => id === "home") || ids.find(id => browsing.includes(id) || /^browse-/.test(id))
        || ids.find(id => isPage(id) && !aside.includes(id))
    state.mainView = page || "home"
    if (page) return state
    layout.closed = layout.closed.filter(id => id !== "home")
    const tab = { tabs: ["home"], current: "home" }
    if (!layout.main) {
        layout.main = tab
        return state
    }
    const half = node => Object.assign({}, node, { size: (node.size || 1) / 2 })
    const beside = { row: [half(tab)].concat(layout.main.row ? layout.main.row.map(half) : half(layout.main)) }
    if (fits(beside, state)) layout.main = beside
    else find(layout.main, ids[0]).group.tabs.unshift("home")
    return state
}

// The session state that opens a workspace. Nothing on screen is touched, and
// valid() still has to agree. `now` has the sidebar sizes for one that keeps
// none. Throws on something that is not a workspace at all.
function stage(workspace, now) {
    const kept = JSON.parse(JSON.stringify(workspace))
    const panels = (kept.panels || []).map(panel => ({
        id: panel.id, kind: panel.kind, entity: panel.entity, scroll: 0, selected: [] }))
    const layout = kept.layout
    if (!kept.version) {
        const known = id => ["nav","main","details","queue","lyrics","artwork"].includes(id)
            || panels.some(panel => panel.id === id)
        if (panelsIn(layout.main).some(id => !known(id))) layout.main = pruned(layout.main,known)
        layout.closed = layout.closed.filter(known)
    }
    return migrate({ version: kept.version ?? 1, preset: kept.id, custom: kept.custom, layout, panels, routes: kept.routes || {},
             mainView: kept.mainView,
             rail: within(kept.rail ?? now.rail, 200, 360, 240),
             collapsed: kept.collapsed ?? now.collapsed === true })
}

function panelsIn(node) {
    if (!node) return []
    return node.tabs ? node.tabs : [].concat(...(node.row || node.column).map(panelsIn))
}

function rename(node, names) {
    if (!node) return
    if (node.tabs) {
        node.tabs = node.tabs.map(id => names[id] || id)
        node.current = names[node.current] || node.current
    } else (node.row || node.column).forEach(child => rename(child, names))
}

// Puts some panels of a state in the places of others. Of two alike the browsing
// tab is kept, or else the first.
function substitute(state, names) {
    if (!Object.keys(names).length) return
    const layout = state.layout
    const main = names[state.mainView] || state.mainView
    rename(layout.main, Object.assign({}, names, { [state.mainView]: "*" }))
    const seen = new Set([main])
    layout.main = pruned(layout.main, id => !seen.has(id) && !!seen.add(id))
    rename(layout.main, { "*": main })
    state.mainView = main
    layout.closed = layout.closed.concat(Object.keys(names)).filter(id => !seen.has(id) && routes.includes(id))
}

// Gives the panels of a state that is about to open ids of their own. One that is
// on screen already, showing the same thing, is used again and stays as it is.
// `live` describes every browse panel there is.
function seat(state, live) {
    const taken = live.map(panel => panel.id)
    const spare = live.slice()
    const names = {}
    ;(state.panels || []).forEach(panel => {
        const at = spare.findIndex(one => one.kind === panel.kind && one.entity === panel.entity)
        let id
        if (at >= 0) id = spare.splice(at, 1)[0].id
        else {
            let number = 1
            while (taken.includes("browse-" + number)) ++number
            id = "browse-" + number
            taken.push(id)
        }
        names[panel.id] = id
        panel.id = id
    })
    rename(state.layout.main, names)
    state.mainView = names[state.mainView] || state.mainView
    return state
}

// What a workspace keeps of a session state. Browse panels are numbered by
// their place, so one arrangement is always written the same way. One in the
// browsing tab comes last, so what is there does not number the others.
function define(state) {
    const layout = JSON.parse(JSON.stringify(state.layout))
    const names = {}
    const order = panelsIn(layout.main).filter(id => id.startsWith("browse-"))
        .sort((a, b) => (a === state.mainView) - (b === state.mainView))
    order.forEach((id, i) => names[id] = "browse-" + (i + 1))
    rename(layout.main, names)
    const kept = { version: 2, layout: layout, mainView: names[state.mainView] || state.mainView,
                   routes: cleanRoutes(state.routes, layout.main) }
    if (order.length) kept.panels = order.map(id => {
        const panel = state.panels.find(one => one.id === id)
        return { id: names[id], kind: panel.kind, entity: panel.entity }
    })
    return Object.assign(kept, {
        rail: state.rail, collapsed: state.collapsed })
}

// The arrangement alone: which panels are where, how big, and the sidebars.
// Which tab of a group is in front is not part of it, nor is what the browsing
// tab shows: that is using it.
function outline(state) {
    function shape(node) {
        if (!node) return null
        return node.tabs ? [node.size || 1, node.tabs.map(id => id === state.mainView ? "*" : id)]
            : [node.size || 1, node.row ? "row" : "column", (node.row || node.column).map(shape)]
    }
    const layout = state.layout
    return [shape(layout.main),
            layout.windows.map(win => [win.x, win.y, win.width, win.height, shape(win.layout)]),
            [state.rail, state.collapsed]]
}
function same(a, b, slack) {
    if (Array.isArray(a) && Array.isArray(b))
        return a.length === b.length && a.every((one, i) => same(one, b[i], slack))
    return a === b || Math.abs(a - b) < slack
}
// Whether nothing has moved between two session states, which is what undo asks.
// Going somewhere else inside a view is that view's own history.
function unmoved(a, b) { return same(outline(a), outline(b), 0.001) }

// Puts the page the browsing tab has got to where another one is in it now, for
// undoing a change that was made before going there. It stays with the one it had
// if what it has got to is somewhere else in the layout that comes back.
function carryOn(next, now) {
    const was = next.mainView, id = now.mainView
    if (was === id || panelsIn(next.layout.main).includes(id)) return
    substitute(next, { [was]: id })
    next.panels = (next.panels || []).filter(one => one.id !== was)
        .concat((now.panels || []).filter(one => one.id === id))
}

// Whether a session state is still the workspace it came from, with the records
// beside the browsing tab.
function matches(state, workspace, fits) {
    function facts(of) {
        const kept = define(of)
        return [outline(kept), (kept.panels || []).filter(panel => panel.id !== kept.mainView)
                    .map(panel => [panel.kind, panel.entity]),
                Object.keys(records).concat("source").map(id => {
                    const route = id !== kept.mainView && kept.routes[id]
                    return route ? [route.entityId || 0, route.source || "", route.query || ""] : 0
                })]
    }
    // Quilt rounds the shares it saves.
    return same(facts(state), facts(anchor(stage(workspace, state), fits)), 0.005)
}
