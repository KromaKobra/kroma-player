.pragma library
.import "Panels.js" as Panels
.import "Workspace.js" as Workspace

// Saved layouts: what one holds, whether it can be opened, and how those from older
// versions are read. DockShell saves and opens them. Nothing here changes what it is
// given, and nothing on screen is touched.
//
// { version: 3, preset, rail, collapsed,
//   layout: Quilt's own, where each leaf is one panel id,
//   shows:  {panel: page}, for every panel in any window,
//   homes:  {page: panel}, where each page was last put,
//   recent: [panel], the one whose page changed last first,
//   copies: [{id, kind, entity, scroll, selected}], the extra record pages,
//   routes: what the record pages and the source page were showing }

const version = 3

function copy(value) { return JSON.parse(JSON.stringify(value)) }
function isObject(value) { return !!value && typeof value === "object" && !Array.isArray(value) }

// --------------------------------------------------------------------- the tree

function idsIn(node) {
    if (!node) return []
    return node.tabs ? node.tabs : [].concat(...(node.row || node.column).map(idsIn))
}
function idsOf(layout) { return idsIn(layout.main).concat(...layout.windows.map(win => idsIn(win.layout))) }
function groupsIn(node) {
    if (!node) return []
    return node.tabs ? [node] : [].concat(...(node.row || node.column).map(groupsIn))
}
function rename(node, names) {
    if (!node) return
    if (node.tabs) {
        node.tabs = node.tabs.map(id => names[id] || id)
        node.current = names[node.current] || node.current
    } else (node.row || node.column).forEach(child => rename(child, names))
}
// Without the ids nobody knows any more, and without the gaps they leave.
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

// Quilt repairs a layout as it opens one. This turns down a damaged one instead,
// before anything on screen has moved. `claim` takes each id once, and `most` is how
// many there can be: a split has a panel of its own beside the split inside it, so no
// tree is deeper than that.
function sound(layout, most, claim, group) {
    if (!isObject(layout) || layout.version !== 1 || !Array.isArray(layout.closed) || !Array.isArray(layout.windows))
        return false
    function visit(node, depth) {
        if (!isObject(node) || depth >= most || (depth && !(node.size > 0 && node.size < 1))) return false
        const kinds = ["row", "column", "tabs"].filter(key => key in node)
        if (kinds.length !== 1) return false
        const children = node[kinds[0]]
        if (!Array.isArray(children) || children.length > most) return false
        if (node.tabs) return children.includes(node.current) && group(children) && children.every(claim)
        return children.length >= 2 && children.every(child => visit(child, depth + 1))
            && Math.abs(children.reduce((sum, child) => sum + child.size, 0) - 1) < .001
    }
    return (layout.main === null || visit(layout.main, 0))
        && layout.windows.every(win => isObject(win) && [win.x, win.y, win.width, win.height].every(Number.isFinite)
            && win.width > 0 && win.height > 0 && visit(win.layout, 0))
}
function claimer(ids) {
    const left = new Set(ids)
    return id => left.delete(id)
}
function sidebar(state) {
    return typeof state.collapsed === "boolean" && Number.isFinite(state.rail) && state.rail >= 200 && state.rail <= 360
}

// ---------------------------------------------------------------- one that opens

// The tree by itself: 1 to 10 panels over all windows, each in one place, and at least
// one of them in the main window. A window may have an id, which is Quilt's name for it.
function frame(layout) {
    if (!isObject(layout) || !layout.main) return false
    const seen = new Set(), windows = new Set()
    const claim = id => /^panel-[1-9]\d{0,8}$/.test(id) && !seen.has(id) && !!seen.add(id)
    return sound(layout, Panels.limit, claim, tabs => tabs.length === 1) && seen.size <= Panels.limit
        && layout.windows.every(win => (win.maximized === undefined || typeof win.maximized === "boolean")
            && (win.id === undefined || /^window-[1-9]\d{0,8}$/.test(win.id) && !windows.has(win.id) && !!windows.add(win.id)))
}
// Whether a page exists.
function known(page, copies) {
    return /^browse-/.test(page) ? copies.some(one => one.id === page)
        : Workspace.routes.includes(page) && !Workspace.retired.includes(page)
}
function valid(state) {
    if (!isObject(state) || state.version !== version || !sidebar(state) || !frame(state.layout)) return false
    if (!isObject(state.shows) || !isObject(state.homes) || !Array.isArray(state.recent)) return false
    const copies = state.copies
    if (!Array.isArray(copies) || copies.length > Workspace.browseLimit || !copies.every(Workspace.describes)) return false

    const ids = idsOf(state.layout), pages = ids.map(id => state.shows[id])
    return Object.keys(state.shows).length === ids.length && new Set(pages).size === ids.length
        && pages.every(page => known(page, copies))
        && new Set(copies.map(one => one.id)).size === copies.length && copies.every(one => pages.includes(one.id))
        && Object.keys(state.homes).every(page => Panels.remembered.includes(page) && ids.includes(state.homes[page]))
        && state.recent.length === ids.length && ids.every(id => state.recent.includes(id))
}

// Editors were pages of their own. The page each one belonged to takes its place, with its
// record, unless another panel has that already.
function withoutEditors(state, copies) {
    const shows = Object.assign({}, state.shows), routes = Object.assign({}, state.routes)
    const pages = { trackEditor: "songs", artistEditor: "artist", albumEditor: "album" }
    for (const id in shows) {
        const page = pages[shows[id]], entity = routes[shows[id]]?.entityId
        if (!page) continue
        const known = page in Workspace.records && Workspace.whole(entity) && entity > 0
        const instead = page === "songs" || known ? page : Workspace.collection(page)
        const taken = Object.values(shows).includes(instead) || known && Object.values(shows)
            .some(other => copies.some(one => one.id === other && one.kind === page && one.entity === entity))
        if (taken) delete shows[id]
        else {
            shows[id] = instead
            if (known) routes[page] = { view: Workspace.records[page], entityId: entity }
        }
    }
    state.shows = shows
    state.routes = routes
}

// Gives every panel a page this version knows, once. Everything else a layout can do
// without is dropped where it makes no sense. Null when the tree itself is damaged.
function repaired(state) {
    if (!isObject(state.layout) || !Array.isArray(state.layout.closed)) return null
    state.layout.closed = []
    if (!frame(state.layout)) return null
    const ids = idsOf(state.layout)
    const seen = new Set()
    const copies = (Array.isArray(state.copies) ? state.copies : []).filter(one => Workspace.describes(one)
        && !seen.has(one.id) && !!seen.add(one.id)).slice(0, Workspace.browseLimit)
    withoutEditors(state, copies)
    const said = state.shows

    const shows = {}, used = []
    for (const id of ids) {
        const page = said[id]
        if (typeof page !== "string" || used.includes(page) || !known(page, copies)) continue
        shows[id] = page
        used.push(page)
    }
    state.shows = {}
    for (const id of ids) {
        const page = shows[id] || Panels.filler(used)
        state.shows[id] = page
        used.push(page)
    }
    state.copies = copies.filter(one => used.includes(one.id))
    state.routes = cleanRoutes(state.routes, used)

    const homes = isObject(state.homes) ? state.homes : {}
    state.homes = {}
    for (const page in homes)
        if (Panels.remembered.includes(page) && ids.includes(homes[page])) state.homes[page] = homes[page]
    const recent = (Array.isArray(state.recent) ? state.recent : []).filter((id, i, all) => ids.includes(id) && all.indexOf(id) === i)
    state.recent = recent.concat(ids.filter(id => !recent.includes(id)))
    return state
}

// Puts other pages where the ones that are gone would be: `gone` has the page to show
// instead of each. One that is on screen already gives way to the next on the list.
function refill(state, gone) {
    const next = copy(state)
    const used = Object.values(next.shows).filter(page => !(page in gone))
    for (const id of idsOf(next.layout)) {
        const page = next.shows[id]
        if (!(page in gone)) continue
        const instead = used.includes(gone[page]) ? Panels.filler(used) : gone[page]
        next.shows[id] = instead
        used.push(instead)
    }
    next.copies = next.copies.filter(one => used.includes(one.id))
    next.routes = cleanRoutes(next.routes, used)
    return next
}

// What the record pages and the source page were showing. A layout outlives a
// descriptor that makes no sense, so these are dropped one at a time.
function cleanRoutes(kept, pages) {
    const result = {}
    if (!isObject(kept)) return result
    for (const id of pages) {
        const route = kept[id]
        if (!isObject(route)) continue
        if (Workspace.records[id] === route.view && Workspace.whole(route.entityId) && route.entityId > 0)
            result[id] = { view: route.view, entityId: route.entityId }
        else if (id === "source" && route.view === 14 && typeof route.source === "string" && route.source
                && route.source.length <= 200 && typeof route.query === "string" && route.query.length <= 1000)
            result[id] = { view: 14, source: route.source, query: route.query }
    }
    return result
}

// --------------------------------------------------------------- older versions

// Any version there has been as this one, or null. `legacy` is the page the window
// was at, for version 1, which did not say.
function migrate(state, legacy) {
    if (!isObject(state)) return null
    let next = copy(state)
    try {
        if (next.version === 1) next = second(next, legacy)
        if (next?.version === 2) next = third(next)
        next = next?.version === version ? repaired(next) : null
    } catch (_) { return null }         // not a layout at all
    return valid(next) ? next : null
}

// Version 1 to version 2. A panel was a page by then already, apart from one
// called main, which had the page the window was at.
function second(state, legacy) {
    const layout = state.layout
    const ids = idsIn(layout.main)
    if (ids.filter(id => id === "main").length !== 1 || typeof state.custom !== "boolean") return null
    const all = ids.concat(layout.closed)
    if (!all.includes("nav") || !all.includes("details") || new Set(all).size !== all.length) return null
    function weights(node) {
        if (node.tabs) return true
        const children = node.row || node.column
        return children.length >= 2 && children.every(child => child.size > 0 && child.size < 1 && weights(child))
            && Math.abs(children.reduce((sum, child) => sum + child.size, 0) - 1) < .001
    }
    if (!weights(layout.main)) return null
    if (!state.custom && state.preset === undefined) state.preset = "default"
    const route = legacy && !ids.includes(legacy) ? legacy : "home"
    if (layout.closed.includes("nav")) state.collapsed = true
    layout.closed = layout.closed.filter(id => id !== "nav" && id !== route)
    layout.main = pruned(layout.main, id => id !== "nav")
    rename(layout.main, { main: route })
    state.mainView = route
    delete state.custom
    state.routes = {}
    state.version = 2
    return state
}

// Now Playing and the lyrics editor became one page while version 2 was in use. The
// editor's place is the one that is kept, in a window of its own too.
function withoutPlaying(state) {
    const layout = state.layout
    layout.closed = layout.closed.filter(id => id !== "playing")
    if (!idsIn(layout.main).includes("playing")) return
    const detached = layout.windows.some(win => idsIn(win.layout).includes("lyrics"))
    if (detached || idsIn(layout.main).includes("lyrics")) layout.main = pruned(layout.main, id => id !== "playing")
    else rename(layout.main, { playing: "lyrics" })
    layout.closed = layout.closed.filter(id => id !== "lyrics")
    if (state.mainView === "playing") state.mainView = detached ? "" : "lyrics"
}
function wasValid(state) {
    const panels = state.panels === undefined ? [] : state.panels
    if (!sidebar(state) || !Array.isArray(panels) || panels.length > Workspace.browseLimit
            || !panels.every(Workspace.describes)) return false
    const made = panels.map(panel => panel.id)
    const every = Workspace.routes.concat(made), claim = claimer(every)
    return new Set(made).size === made.length && sound(state.layout, every.length, claim, () => true)
        && state.layout.closed.every(claim)
        && made.every(id => idsOf(state.layout).includes(id))
        && state.layout.windows.every(win => idsIn(win.layout).every(id => Workspace.detachable.includes(id)))
}
// Version 2 to version 3. A panel was a page, and a group of them was a place. So
// the group is the panel now, the page in front is what it shows, and the ones
// behind that are what it remembers. The main one is only where the next page goes.
function third(state) {
    withoutPlaying(state)
    if (!wasValid(state)) return null
    const layout = state.layout
    if (!layout.main) layout.main = { tabs: ["start"], current: "start" }
    const apart = [].concat(...layout.windows.map(win => groupsIn(win.layout)))
    const room = Panels.limit - apart.length, first = groupsIn(layout.main)
    if (first.length > room) {
        const kept = [].concat(...first.slice(0, room).map(group => group.tabs))
        layout.main = pruned(layout.main, id => kept.includes(id))
    }
    const shows = {}, homes = {}, order = []
    let last = ""
    const groups = groupsIn(layout.main).concat(apart)
    groups.forEach((group, i) => {
        const id = "panel-" + (i + 1), pages = group.tabs.filter(page => page !== "start")
        order.push(id)
        if (group.tabs.includes(state.mainView)) last = id
        // One with only the start page gets a page of its own from repaired().
        const page = pages.includes(group.current) ? group.current : pages[0]
        if (page) shows[id] = page
        for (const one of pages) if (Panels.remembered.includes(one)) homes[one] = id
        group.tabs = [id]
        group.current = id
    })
    return { version: version, preset: state.preset, rail: state.rail, collapsed: state.collapsed, layout: layout,
             shows: shows, homes: homes, recent: last ? [last].concat(order) : order,
             copies: state.panels || [], routes: state.routes }
}

// ------------------------------------------------------------------- workspaces

function preset(id, name, main, shows, behind, collapsed) {
    const homes = {}
    for (const panel in shows) homes[shows[panel]] = panel
    return { id: id, name: name, version: version, collapsed: collapsed,
             layout: { version: 1, main: main, windows: [], closed: [] },
             shows: shows, homes: Object.assign(homes, behind), recent: idsIn(main), copies: [], routes: {} }
}
const builtIn = [
    preset("default", "Default", Panels.leaf("panel-1"), { "panel-1": "home" }, {}, false),
    preset("listening", "Listening", { row: [
        { column: [Panels.leaf("panel-1", .6), Panels.leaf("panel-2", .4)], size: .4 }, Panels.leaf("panel-3", .6)] },
        { "panel-1": "artwork", "panel-2": "queue", "panel-3": "lyrics" }, {}, true),
    preset("library", "Library Management", { row: [Panels.leaf("panel-1", .68), Panels.leaf("panel-2", .32)] },
        { "panel-1": "songs", "panel-2": "details" }, { queue: "panel-2" }, false)
]

function between(value, low, high, otherwise) { return value >= low && value <= high ? value : otherwise }

// The session state that opens a workspace, or null. `now` has the sidebar sizes for
// one that keeps none.
function stage(workspace, now) {
    const kept = copy(workspace)
    const lists = kept.version === version ? "copies" : "panels"
    kept[lists] = (kept[lists] || []).map(one => ({ id: one.id, kind: one.kind, entity: one.entity, scroll: 0, selected: [] }))
    if (!kept.version) {
        // The first ones could name panels that were gone since.
        const layout = kept.layout
        const known = id => ["nav", "main", "details", "queue", "lyrics", "artwork"].includes(id)
            || kept.panels.some(panel => panel.id === id)
        if (idsIn(layout.main).some(id => !known(id))) layout.main = pruned(layout.main, known)
        layout.closed = layout.closed.filter(known)
        kept.version = 1
    }
    delete kept.name
    kept.preset = kept.id
    delete kept.id
    kept.rail = between(kept.rail ?? now.rail, 200, 360, 240)
    kept.collapsed = kept.collapsed ?? now.collapsed === true
    return migrate(kept, "")
}

// Gives the panels and extra pages of a state that is about to open names of their
// own. One that is on screen already, showing the same, is used again and stays as it
// is. Any other gets a number nothing has had, so history and undo cannot take it for
// one that is gone. `live` is {shows, copies, windows, last}, where `last` is that number
// so far. The windows that are open are used again, and Quilt names any more.
function seat(state, live) {
    const next = copy(state)
    const spare = live.copies.slice()
    const pages = {}, names = {}
    let last = live.last
    for (const one of next.copies) {
        const at = spare.findIndex(other => other.kind === one.kind && other.entity === one.entity)
        const id = at >= 0 ? spare.splice(at, 1)[0].id : "browse-" + (++last)
        pages[one.id] = id
        one.id = id
    }
    for (const id of idsOf(next.layout)) {
        const page = next.shows[id] = pages[next.shows[id]] || next.shows[id]
        names[id] = Object.keys(live.shows).find(one => live.shows[one] === page) || "panel-" + (++last)
    }
    next.layout.windows.forEach((win, i) => win.id = live.windows?.[i])
    return renamed(next, names)
}
function renamed(state, names) {
    rename(state.layout.main, names)
    state.layout.windows.forEach(win => rename(win.layout, names))
    const shows = {}
    for (const id of idsOf(state.layout)) shows[id] = state.shows[Object.keys(names).find(one => names[one] === id)]
    state.shows = shows
    for (const page in state.homes) state.homes[page] = names[state.homes[page]]
    state.recent = state.recent.map(id => names[id])
    return state
}

// The highest number a panel or an extra page of a state has.
function highest(state) {
    return idsOf(state.layout).concat(state.copies.map(one => one.id))
        .reduce((most, id) => Math.max(most, Number(id.slice(id.indexOf("-") + 1))), 0)
}

// What page this is, apart from which of the pages for it is used.
function identity(state, page) {
    const extra = state.copies.find(one => one.id === page), route = state.routes[page]
    const kind = extra ? extra.kind : route ? Workspace.kindOf(route.view) : ""
    return kind ? kind + ":" + (extra ? extra.entity : route.entityId) : page
}
// The state undo goes back to: the arrangement of `then`, with the panels that are still
// here at the pages they have got to. `lost` are the ones that come back to find their
// page on screen elsewhere. They have a page all the same, until they find an older one.
function restored(then, now) {
    const next = copy(then), lost = []
    const ids = idsOf(next.layout), kept = ids.filter(id => id in now.shows)
    const pages = kept.map(id => now.shows[id])
    const seen = pages.concat(pages.map(page => identity(now, page)))
    const copies = now.copies.filter(one => pages.includes(one.id))
    const routes = cleanRoutes(now.routes, pages)
    for (const id of ids) {
        const page = then.shows[id]
        if (kept.includes(id)) next.shows[id] = now.shows[id]
        else if (seen.includes(page) || seen.includes(identity(then, page))) lost.push(id)
        else {
            pages.push(page)
            const extra = then.copies.find(one => one.id === page)
            if (extra) copies.push(extra)
            if (then.routes[page]) routes[page] = then.routes[page]
        }
    }
    for (const id of lost) {
        next.shows[id] = Panels.filler(pages)
        pages.push(next.shows[id])
    }
    next.copies = copies
    next.routes = routes
    const recent = now.recent.filter(id => ids.includes(id))
    next.recent = recent.concat(then.recent.filter(id => !recent.includes(id)))
    return { state: next, lost: lost }
}

// What a workspace keeps of a session state. Panels and extra pages are numbered by
// their place, so one arrangement is always written the same way.
function define(state) {
    const next = copy(state)
    const names = {}, pages = {}
    const ids = idsOf(next.layout)
    ids.forEach((id, i) => names[id] = "panel-" + (i + 1))
    ids.map(id => next.shows[id]).filter(page => /^browse-/.test(page)).forEach((page, i) => pages[page] = "browse-" + (i + 1))
    for (const id of ids) next.shows[id] = pages[next.shows[id]] || next.shows[id]
    renamed(next, names)
    next.layout.windows.forEach(win => delete win.id)
    return { version: version, layout: next.layout, shows: next.shows, homes: next.homes, recent: next.recent,
             copies: next.copies.map(one => ({ id: pages[one.id], kind: one.kind, entity: one.entity })),
             routes: cleanRoutes(next.routes, Object.values(next.shows)), rail: next.rail, collapsed: next.collapsed }
}

// A named workspace from an older version as one of this, that says no more than it
// did. One without sidebar sizes still takes those on screen. Null if it cannot open.
function upgraded(item) {
    let state = null
    try { state = stage(item, {}) } catch (_) {}
    if (!state) return null
    const kept = define(state)
    if (!("rail" in item)) delete kept.rail
    if (!("collapsed" in item) && !kept.collapsed) delete kept.collapsed
    return Object.assign(kept, { id: item.id, name: item.name })
}

// -------------------------------------------------------------------- comparing

// Which panels are where, how big, and the sidebar. Where on the desktop a window is and
// how large is remembered, but moving one changes nothing in it.
function outline(state) {
    function shape(node) {
        if (!node) return null
        return node.tabs ? [node.size || 1, node.tabs]
            : [node.size || 1, node.row ? "row" : "column", (node.row || node.column).map(shape)]
    }
    return [shape(state.layout.main),
            state.layout.windows.map(win => shape(win.layout)),
            [state.rail, state.collapsed]]
}
function same(a, b, slack) {
    if (Array.isArray(a) && Array.isArray(b))
        return a.length === b.length && a.every((one, i) => same(one, b[i], slack))
    return a === b || Math.abs(a - b) < slack
}
// Whether no panel has moved between two session states, which is what undo asks.
// What they show is no part of it.
function unmoved(a, b) { return same(outline(a), outline(b), .001) }

// Whether a session state is still the workspace it came from. Browsing is using it.
// Putting a page somewhere is changing it.
function matches(state, workspace) {
    function facts(of) {
        const kept = define(of)
        return [outline(kept), Panels.remembered.map(page => kept.homes[page] || "")]
    }
    const opened = stage(workspace, state)
    // Quilt rounds the shares it saves.
    return !!opened && same(facts(state), facts(opened), .005)
}
