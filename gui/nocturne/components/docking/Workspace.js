.pragma library

// Quilt deliberately repairs incomplete layouts. For a single known set of
// panels, reject an incompatible snapshot before changing the live tree.
function valid(state) {
    if (!state || state.version !== 1 || typeof state.custom !== "boolean"
            || typeof state.collapsed !== "boolean"
            || !Number.isFinite(state.rail) || state.rail < 200 || state.rail > 360
            || !Number.isFinite(state.details) || state.details < 240 || state.details > 520)
        return false
    const layout = state.layout
    if (!layout || layout.version !== 1 || !Array.isArray(layout.windows) || layout.windows.length
            || !Array.isArray(layout.closed) || layout.closed.length > 2
            || layout.closed.includes("main"))
        return false

    const remaining = ["nav", "main", "details"]
    function claim(id) {
        const index = remaining.indexOf(id)
        if (index < 0) return false
        remaining.splice(index, 1)
        return true
    }
    function visit(node, depth) {
        if (!node || typeof node !== "object" || depth > 2 || (depth && (!Number.isFinite(node.size)
                || node.size <= 0 || node.size >= 1))) return false
        const kinds = ["row", "column", "tabs"].filter(key => key in node)
        if (kinds.length !== 1) return false
        const children = node[kinds[0]]
        if (!Array.isArray(children) || children.length > 3) return false
        if (node.tabs)
            return children.includes(node.current) && children.every(claim)
        return children.length >= 2 && children.every(child => visit(child, depth + 1))
            && Math.abs(children.reduce((sum, child) => sum + child.size, 0) - 1) < 0.001
    }
    if (!layout.closed.every(claim) || !visit(layout.main, 0) || remaining.length)
        return false
    if (state.custom) return true
    const order = layout.closed.includes("details") ? ["nav", "main"] : ["nav", "main", "details"]
    const row = layout.main.row
    return row && row.length === order.length
        && row.every((child, i) => child.tabs && child.tabs.length === 1 && child.current === order[i])
}
