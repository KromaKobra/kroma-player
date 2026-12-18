.pragma library

// The familiar row, and the panels that can be added to it. An optional panel
// may be missing from a layout saved before there was one, and is then closed.
const required = ["nav", "main", "details"]
const optional = ["queue", "lyrics", "artwork"]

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

    const remaining = required.concat(optional)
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
    if (!layout.closed.every(claim) || !visit(layout.main, 0)
            || remaining.some(id => required.includes(id)))
        return false
    if (state.custom) return true
    const order = layout.closed.includes("details") ? ["nav", "main"] : required
    const row = layout.main.row
    return row && row.length === order.length
        && row.every((child, i) => child.tabs && child.tabs.length === 1 && child.current === order[i])
}
