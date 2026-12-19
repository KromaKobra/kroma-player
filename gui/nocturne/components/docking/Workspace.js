.pragma library

// The familiar row, and the panels that can be added to it. An optional panel
// may be missing from a layout saved before there was one, and is then closed.
const required = ["nav", "main", "details"]
const detachable = ["lyrics", "artwork"]
const optional = ["queue", "lyrics", "artwork"]

// Panels made while the window is open, each showing an artist, an album or a
// playlist. The layout says where one is and `state.panels` says what it is.
const kinds = ["artist", "album", "playlist"]
const browseLimit = 8
const selectionLimit = 500

function whole(n) { return Number.isInteger(n) && n >= 0 }

function describes(panel) {
    return !!panel && typeof panel === "object" && /^browse-[1-9]\d{0,8}$/.test(panel.id)
        && kinds.includes(panel.kind) && whole(panel.entity) && whole(panel.scroll)
        && Array.isArray(panel.selected) && panel.selected.length <= selectionLimit
        && panel.selected.every(whole)
}

// Quilt deliberately repairs incomplete layouts. For a known set of panels,
// reject an incompatible snapshot before changing the live tree.
function valid(state) {
    if (!state || state.version !== 1 || typeof state.custom !== "boolean"
            || typeof state.collapsed !== "boolean"
            || !Number.isFinite(state.rail) || state.rail < 200 || state.rail > 360
            || !Number.isFinite(state.details) || state.details < 240 || state.details > 520)
        return false
    const layout = state.layout
    if (!layout || layout.version !== 1 || !Array.isArray(layout.windows) || layout.windows.length > detachable.length
            || !Array.isArray(layout.closed) || layout.closed.includes("main"))
        return false
    const panels = state.panels === undefined ? [] : state.panels
    if (!Array.isArray(panels) || panels.length > browseLimit || !panels.every(describes))
        return false

    // One made by hand is either in the layout or gone, never closed.
    const made = panels.map(panel => panel.id)
    if (made.some(id => layout.closed.includes(id))) return false
    const remaining = required.concat(optional, made)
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
        if (!state.custom || !win || ![win.x, win.y, win.width, win.height].every(Number.isFinite)
                || win.width <= 0 || win.height <= 0 || !visit(win.layout, 0)
                || !panelsIn(win.layout).every(id => detachable.includes(id))) return false
    }
    // Two descriptors of one id leave the second of them unclaimed.
    if (!layout.closed.every(claim) || !visit(layout.main, 0)
            || remaining.some(id => !optional.includes(id)))
        return false
    return state.custom || made.length > 0 || familiar(layout)
}

function familiar(layout) {
    const order = layout.closed.includes("details") ? ["nav", "main"] : required
    const row = layout.main.row
    return !!row && row.length === order.length
        && row.every((child, i) => child.tabs && child.tabs.length === 1 && child.current === order[i])
}

// ------------------------------------------------------------------- placing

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

// The layout with a new panel in it. The first goes to the right of Main, the
// second under it, and any more share the group of the one opened last.
function place(layout, id, open) {
    const next = JSON.parse(JSON.stringify(layout))
    const group = { tabs: [id], current: id }
    const last = open.length ? find(next.main, open[open.length - 1], null) : null
    if (last && open.length > 1) {
        last.group.tabs.push(id)
        last.group.current = id
        return next
    }
    const beside = last || find(next.main, "main", null)
    const old = beside.group
    const moved = { tabs: old.tabs, current: old.current, size: last ? 0.5 : 0.55 }
    group.size = 1 - moved.size
    const split = last ? { column: [moved, group] } : { row: [moved, group] }
    split.size = old.size
    if (!beside.parent) {
        delete split.size
        next.main = split
        return next
    }
    const siblings = beside.parent.row || beside.parent.column
    siblings[siblings.indexOf(old)] = split
    return next
}

// ---------------------------------------------------------- named workspaces
//
// What one keeps: Quilt's layout as Quilt wrote it, what each browse panel
// shows and, for the familiar row, the sidebar sizes its layout has no say in.
// Where a list was scrolled to, what was selected in it and what somebody was
// typing belong to the session and are left out.

function group(size, ...tabs) { return { tabs: tabs, current: tabs[0], size: size } }
function arranged(main, closed) { return { version: 1, windows: [], closed: closed, main: main } }

// The familiar row first. These are never written anywhere, so a later version
// can change them and nothing a user does can.
const builtIn = [
    { id: "default", name: "Default", custom: false,
      layout: arranged({ row: [group(0.2, "nav"), group(0.8, "main")] }, ["details"].concat(optional)) },
    { id: "listening", name: "Listening", custom: true,
      layout: arranged({ row: [
          { column: [group(0.6, "artwork"), group(0.4, "queue")], size: 0.4 },
          group(0.6, "lyrics", "main")] }, ["nav", "details"]) },
    { id: "library", name: "Library Management", custom: true,
      layout: arranged({ row: [
          group(0.18, "nav"), group(0.56, "main"), group(0.26, "details", "queue")] }, ["lyrics", "artwork"]) }
]

function within(value, low, high, otherwise) { return value >= low && value <= high ? value : otherwise }

// Without the panels nobody knows any more, and without the gaps they leave.
function pruned(node, known) {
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

// The session state that opens a workspace. Nothing on screen is touched, and
// valid() still has to agree. `now` has the sidebar sizes for one that keeps
// none. Throws on something that is not a workspace at all.
function stage(workspace, now) {
    const kept = JSON.parse(JSON.stringify(workspace))
    const panels = (kept.panels || []).map(panel => ({
        id: panel.id, kind: panel.kind, entity: panel.entity, scroll: 0, selected: [] }))
    const layout = kept.layout
    if (kept.id === "default" && now.open)
        layout.main = { row: [group(0.2, "nav"), group(0.6, "main"), group(0.2, "details")] }
    const known = id => required.includes(id) || optional.includes(id) || panels.some(panel => panel.id === id)
    layout.main = pruned(layout.main, known)
    const open = panelsIn(layout.main)
    layout.closed = layout.closed.filter(id => known(id) && !(kept.id === "default" && open.includes(id)))
    return { version: 1, preset: kept.id, custom: kept.custom, layout: layout, panels: panels,
             rail: within(kept.rail ?? now.rail, 200, 360, 240),
             collapsed: kept.collapsed ?? now.collapsed === true,
             details: within(kept.details ?? now.details, 240, 520, 320) }
}

function panelsIn(node) {
    return node.tabs ? node.tabs : [].concat(...(node.row || node.column).map(panelsIn))
}

function rename(node, names) {
    if (node.tabs) {
        node.tabs = node.tabs.map(id => names[id] || id)
        node.current = names[node.current] || node.current
    } else (node.row || node.column).forEach(child => rename(child, names))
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
    return state
}

// What a workspace keeps of a session state. Browse panels are numbered by
// their place, so one arrangement is always written the same way.
function define(state) {
    const layout = JSON.parse(JSON.stringify(state.layout))
    const names = {}
    const order = panelsIn(layout.main).filter(id => id.startsWith("browse-"))
    order.forEach((id, i) => names[id] = "browse-" + (i + 1))
    rename(layout.main, names)
    const kept = { custom: state.custom, layout: layout }
    if (order.length) kept.panels = order.map(id => {
        const panel = state.panels.find(one => one.id === id)
        return { id: names[id], kind: panel.kind, entity: panel.entity }
    })
    return state.custom ? kept : Object.assign(kept, {
        rail: state.rail, collapsed: state.collapsed, details: state.details })
}

// Whether a session state is still the workspace it came from. Which tab of a
// group is in front is not a change: that is using it.
function matches(state, workspace) {
    function outline(node) {
        return node.tabs ? [node.size || 1, node.tabs]
            : [node.size || 1, node.row ? "row" : "column", (node.row || node.column).map(outline)]
    }
    function facts(of) {
        const kept = define(of)
        return [kept.custom, outline(kept.layout.main),
                kept.layout.windows.map(win => [win.x, win.y, win.width, win.height, outline(win.layout)]),
                (kept.panels || []).map(panel => [panel.kind, panel.entity]),
                [kept.rail, kept.collapsed, kept.details]]
    }
    function same(a, b) {
        if (Array.isArray(a) && Array.isArray(b))
            return a.length === b.length && a.every((one, i) => same(one, b[i]))
        // Quilt rounds the shares it saves.
        return a === b || Math.abs(a - b) < 0.005
    }
    return same(facts(state), facts(stage(workspace, state)))
}
