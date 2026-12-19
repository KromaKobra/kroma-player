.pragma library

// The familiar row, and the panels that can be added to it. An optional panel
// may be missing from a layout saved before there was one, and is then closed.
const required = ["nav", "main", "details"]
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
    if (!layout || layout.version !== 1 || !Array.isArray(layout.windows) || layout.windows.length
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
