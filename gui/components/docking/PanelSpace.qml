pragma ComponentBehavior: Bound

import QtQuick
import Quilt as Q
// See DockShell.
import "qrc:/qt/qml/Quilt/LayoutTree.js" as LayoutTree

import "Panels.js" as Panels

// The panels of one window: which there are, who is next to whom, and what fits where.
//
// The main window has one of these and so does every other. DockShell asks them where
// things would go and makes the changes itself. Nothing is changed in here: layouts are
// worked out on copies, which keep Quilt's own ids, so that whatever has not moved is not
// made again when a copy is put up.
QtObject {
    id: space

    required property var shell             // the DockShell
    required property var area              // Quilt's DockArea in this window
    property string windowId: "main"
    readonly property bool isMain: windowId === "main"
    // In the order of the layout.
    readonly property var order: { area.revision; return area.root ? LayoutTree.panelIds(area.root) : [] }

    // ---------------------------------------------------------------- the keyboard

    readonly property bool active: area.Window.active
    readonly property Item keyed: area.Window.activeFocusItem
    // The panel the keyboard is in, or null. In a window that is not in front, the one it
    // would be in.
    function holder() {
        let item = keyed
        while (item && item.panelId === undefined) item = item.parent
        return item && shell.panel(item.panelId) === item ? item : null
    }
    // Whether nothing that can be seen has it.
    readonly property bool keyless: !keyed?.visible || keyed === area.Window.contentItem
    onKeyedChanged: shell.follow(space)
    onActiveChanged: if (active) {
        shell.front = windowId
        shell.follow(space)
    }

    // ------------------------------------------------------------- measurements

    // What Quilt's layout functions need to know.
    readonly property var _limits: ({ minimumWidth: Panels.minimum, minimumHeight: Panels.minimum,
                                      maximumWidth: Infinity, maximumHeight: Infinity })
    function limits() {
        const style = area.style
        return { gap: style.gap, margin: style.margin, tabHeight: style.tabHeight,
                 hideSingleTabs: style.hideSingleTabs, constraints: () => _limits }
    }
    // The narrowest it can be with every panel at its minimum.
    readonly property real leastWidth: {
        area.revision
        return area.root ? LayoutTree.minimumSize(area.root, limits()).width : 0
    }
    // Where each part of a layout would be in this window.
    function rectsOf(tree) { return LayoutTree.computeLayout(tree, area.width, area.height, limits()).rects }
    // Where a panel is.
    function rectOf(id) { return area.geometry.rects[shell.panel(id)._stackId] }
    // Quilt's item for the place of a panel, which it moves.
    function stackOf(id) {
        let item = shell.panel(id)
        while (item.parent !== area) item = item.parent
        return item
    }

    function across(side) { return side === "left" || side === "right" }
    function isBefore(side) { return side === "left" || side === "top" }
    function copyOf(tree) { return JSON.parse(JSON.stringify(tree)) }

    // Whether every panel of a layout has its minimum. A layout that is too big for the
    // window already may stay as big as it is.
    function roomy(tree) {
        const least = LayoutTree.minimumSize(tree, limits()), now = LayoutTree.minimumSize(area.root, limits())
        return least.width <= Math.max(area.width, now.width) + 1
            && least.height <= Math.max(area.height, now.height) + 1
    }
    function sameShape(a, b) {
        return a.type === b.type && (a.children?.length === b.children?.length)
            && (a.children ?? []).every((one, i) => sameShape(one, b.children[i]))
    }

    // --------------------------------------------------------------- taking out

    // What it takes to put panels back that are about to go, as `places`: where each was.
    // They are taken out one after the other, so each has its place among the ones that are
    // left, and going through them backwards builds it all up again. `to` is the side their
    // space goes to, or "" for both. `tree` is the layout without them.
    function trace(ids, side) {
        const places = []
        let tree = copyOf(area.root)
        for (const id of ids) {
            const place = placeOf(tree, id, side)
            places.push(place)
            tree = side ? LayoutTree.removePanel(tree, id, place.to) : without(tree, id)
        }
        return { tree: tree, places: places, to: places[places.length - 1].to }
    }
    // Where a panel is in a layout. `beside` has the ones that get its space if it closes:
    // `near`, a panel or a group, and the `side` of them it is on. `extent` is how long it
    // is that way. With a `side` to give its space to there is one of them, and `to` is the
    // side of it that one is on. The only panel of a window has none of those.
    function placeOf(tree, id, side) {
        const place = { panel: id, beside: [], extent: 0, to: "" }
        const stack = LayoutTree.findStackOf(tree, id), split = stack ? LayoutTree.findParent(tree, stack) : null
        if (!split) return place
        const row = split.type === "row", before = row ? "left" : "top", after = row ? "right" : "bottom"
        const at = split.children.indexOf(stack)
        // Not `geometry`, where a panel that was pulled shut has no size left.
        const rect = rectsOf(tree)[stack.id]
        const both = [{ next: split.children[at - 1], side: after }, { next: split.children[at + 1], side: before }]
            .filter(one => one.next)
        // Quilt's rule for one: the one on that side, or else the one before, or the one after.
        const given = side ? [both.find(one => one.side !== side && across(one.side) === across(side)) ?? both[0]] : both
        return Object.assign(place, {
            beside: given.map(one => ({ near: LayoutTree.panelIds(one.next), side: one.side })),
            to: !side ? "" : given[0].side === before ? after : before, extent: row ? rect.width : rect.height })
    }
    // A layout without a panel, or null for one without any. The ones on both sides get half
    // of its space each, or the only one all of it, and no other changes.
    function without(tree, id) {
        const stack = LayoutTree.findStackOf(tree, id), split = stack ? LayoutTree.findParent(tree, stack) : null
        if (!split) return LayoutTree.removePanel(tree, id)
        measure(tree, split)
        const at = split.children.indexOf(stack)
        const beside = [split.children[at - 1], split.children[at + 1]].filter(one => one)
        beside.forEach(one => one.size += stack.size / beside.length)
        split.children.splice(at, 1)
        return LayoutTree.normalize(tree)
    }
    // Gives each part of a row or column the size it has on screen, in pixels. The size it
    // has in the layout is less if that is under its minimum. normalize() makes shares of
    // them again.
    function measure(tree, split) {
        const rects = rectsOf(tree)
        const size = split.type === "row" ? "width" : "height"
        if (split.children.every(one => rects[one.id][size] > 0))
            split.children.forEach(one => one.size = rects[one.id][size])
    }

    // ------------------------------------------------------------- putting back

    // The layout with panels in it again that trace() took out, or null when there is no
    // room for them all. Each goes back to the ones that got its space, or where a new one
    // would.
    function returned(places) {
        const tree = places.reduceRight((tree, place) => tree && putBack(tree, place), copyOf(area.root))
        return tree && roomy(tree) ? tree : null
    }
    function putBack(tree, place) {
        const here = LayoutTree.panelIds(tree)
        const beside = place.beside.map(one => ({ next: groupOf(tree, one.near.filter(id => here.includes(id))),
                                                  side: one.side })).filter(one => one.next)
        if (!beside.length)
            return ["right", "bottom"].map(side => outside(copyOf(tree), place.panel, side)).find(roomy) ?? null
        const [a, b] = beside
        return b && touching(tree, a, b) ? between(tree, place.panel, a.next, b.next, place.extent)
                                         : insert(tree, place.panel, a.next, a.side, place.extent)
    }
    // The layout with panels in it that come from another window, as places like those, or
    // null when there is no room.
    function welcoming(places) {
        const most = (tree, place) => {
            const back = place.beside.length ? putBack(copyOf(tree), place) : null
            return back && roomy(back) ? back : putBack(tree, { panel: place.panel, beside: [], extent: 0 })
        }
        const tree = places.reduce((tree, place) => tree && most(tree, place), copyOf(area.root))
        return tree && roomy(tree) ? tree : null
    }
    // All of some panels, if they are still a group. Otherwise the first, or null for none.
    function groupOf(tree, ids) {
        if (!ids.length) return null
        let next = LayoutTree.findStackOf(tree, ids[0])
        for (let node = next; node; node = LayoutTree.findParent(tree, node))
            if (String(LayoutTree.panelIds(node).sort()) === String(ids.slice().sort())) next = node
        return next
    }
    // Whether two that had a panel between them are next to each other now, the same way round.
    function touching(tree, a, b) {
        const split = LayoutTree.findParent(tree, a.next)
        return split?.type === (across(a.side) ? "row" : "column")
            && split.children[split.children.indexOf(a.next) + 1] === b.next
    }
    // A panel between two others, `extent` long. Each gives half, or what it can spare if
    // that is less, and the other makes up for it.
    function between(tree, id, a, b, extent) {
        const split = LayoutTree.findParent(tree, a), size = split.type === "row" ? "width" : "height"
        measure(tree, split)
        const spare = one => Math.max(0, one.size - LayoutTree.minimumSize(one, limits())[size])
        const fromA = Math.min(spare(a), Math.max(extent / 2, extent - spare(b)))
        const fromB = Math.min(spare(b), extent - fromA)
        a.size -= fromA
        b.size -= fromB
        split.children.splice(split.children.indexOf(b), 0,
                              LayoutTree.makeStack([id], id, Math.max(Panels.minimum, fromA + fromB)))
        return LayoutTree.normalize(tree)
    }
    // A panel beside another or a group, `extent` long, or as near to that as leaves the
    // others their minimum.
    function insert(tree, id, next, side, extent) {
        const size = across(side) ? "width" : "height"
        const length = rectsOf(tree)[next.id][size]
        const most = length - LayoutTree.minimumSize(next, limits())[size]
        const share = Math.min(.9, Math.max(Panels.minimum, Math.min(extent, most)) / length)
        const parent = LayoutTree.findParent(tree, next), added = LayoutTree.makeStack([id], id, share)
        const both = LayoutTree.makeSplit(across(side) ? "row" : "column",
                                          isBefore(side) ? [added, next] : [next, added], next.size)
        if (parent) parent.children[parent.children.indexOf(next)] = both
        next.size = 1 - share
        return LayoutTree.normalize(parent ? tree : both)
    }

    // --------------------------------------------------------------- where it goes

    // Beside another panel, which gives up half its space. In a row or column both are
    // in already it only changes places, and every size stays what it was.
    function beside(tree, id, spot) {
        const next = LayoutTree.findStackOf(tree, spot.panel), moving = LayoutTree.findStackOf(tree, id)
        const split = LayoutTree.findParent(tree, next)
        if (!moving || !split || split.type !== (across(spot.side) ? "row" : "column") || !split.children.includes(moving))
            return LayoutTree.splitAt(LayoutTree.removePanel(tree, id), next.id, id, spot.side, .5)
        const others = split.children.filter(one => one !== moving)
        others.splice(others.indexOf(next) + (isBefore(spot.side) ? 0 : 1), 0, moving)
        split.children = others
        return tree
    }
    // Beside everything. It gets as much as each of the others would have if they were
    // equal, and they keep their proportions in what is left.
    function outside(tree, id, side) {
        const type = across(side) ? "row" : "column"
        const moving = LayoutTree.findStackOf(tree, id)
        if (moving && tree.type === type && tree.children.includes(moving)) {
            const others = tree.children.filter(one => one !== moving)
            tree.children = isBefore(side) ? [moving].concat(others) : others.concat(moving)
            return tree
        }
        const rest = LayoutTree.removePanel(tree, id)
        const others = rest.type === type ? rest.children : [Object.assign(rest, { size: 1 })]
        const added = LayoutTree.makeStack([id], id, 1 / (others.length + 1))
        others.forEach(one => one.size *= 1 - added.size)
        return LayoutTree.normalize(LayoutTree.makeSplit(type, isBefore(side) ? [added].concat(others) : others.concat(added), 1))
    }

    // What putting `what` in a `spot` of this window would do, as {panel, tree, rect, fits,
    // label}, or null when it would change nothing. See DockShell.place() for the two of
    // them. `panel` is the one that moves, or "" for a new one, which is called "new" in the
    // tree. There is no `tree` when all that changes is the page of a panel.
    function trial(what, spot) {
        const id = what.panel || (what.route ? shell.pages.holding(what.route) : "")
        if (spot.panel && (spot.panel === id || !order.includes(spot.panel))) return null
        const at = shell.titleOf(shell.shows[spot.panel])
        const here = order.includes(id)
        if (spot.kind === "middle")
            return { panel: id, tree: id ? Panels.swap(area.root, id, spot.panel) : null, rect: rectOf(spot.panel), fits: true,
                     label: id ? "Swap with " + at : "Show " + (what.route.label || what.route.title || "it") + " here" }
        if (here && order.length < 2) return null
        const name = id || "new"
        const tree = spot.kind === "side" ? beside(copyOf(area.root), name, spot) : outside(copyOf(area.root), name, spot.side)
        if (here && String(LayoutTree.panelIds(tree)) === String(order) && sameShape(tree, area.root)) return null
        const fits = roomy(tree) && shell.hasPlaceFor(id, !here)
        const words = { left: "Left of ", right: "Right of ", top: "Above ", bottom: "Below " }
        return { panel: id, tree: tree, fits: fits, rect: rectsOf(tree)[LayoutTree.findStackOf(tree, name).id],
                 label: !fits ? "No room" : spot.kind === "side" ? words[spot.side] + at
                     : across(spot.side) ? "Full height" : "Full width" }
    }
    // Where a new panel goes when nobody says: the right edge, or else the bottom.
    function spare(what) {
        return ["right", "bottom"].map(side => ({ kind: "edge", side: side }))
            .find(spot => trial(what ?? {}, spot)?.fits) ?? null
    }
    // The spot at a point of the area, or null between two panels.
    function spotAt(x, y) {
        const within = r => x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height
        const edge = Object.keys(fullEdges).find(side => within(fullEdges[side]))
        if (edge) return { kind: "edge", side: edge }
        const id = order.find(id => within(rectOf(id)))
        if (!id) return null
        const r = rectOf(id), dx = (x - r.x) / r.width, dy = (y - r.y) / r.height
        const near = { left: dx, right: 1 - dx, top: dy, bottom: 1 - dy }
        const side = Object.keys(near).reduce((a, b) => near[b] < near[a] ? b : a)
        return near[side] < .25 ? { kind: "side", panel: id, side: side } : { kind: "middle", panel: id }
    }
    // The panel on one side of another: of those that touch it there, the one that does
    // so for the longest stretch. Or "".
    function neighbor(id, side) {
        const own = rectOf(id), wide = across(side)
        const start = wide ? "x" : "y", size = wide ? "width" : "height"
        const along = wide ? "y" : "x", length = wide ? "height" : "width"
        const shared = one => Math.min(own[along] + own[length], one[along] + one[length]) - Math.max(own[along], one[along])
        const gap = one => isBefore(side) ? own[start] - one[start] - one[size] : one[start] - own[start] - own[size]
        return order.filter(one => one !== id && Math.abs(gap(rectOf(one))) <= area.style.gap + 2 && shared(rectOf(one)) > 0)
            .reduce((most, one) => !most || shared(rectOf(one)) > shared(rectOf(most)) ? one : most, "")
    }

    // -------------------------------------------------------------- what is drawn
    //
    // See DropGuides. `fullEdges` are the icons for beside everything, by side, where Quilt
    // puts them, and `placing` is whether they show.
    readonly property bool placing: shell.over === windowId && !!shell.carried
        // The only panel of a window has nowhere to go in it.
        && (order.length > 1 || !order.includes(shell.carriedId))
    readonly property var drop: shell.over === windowId ? shell.drop : null
    readonly property var hint: shell.hint?.window === windowId ? shell.hint : null
    readonly property var fullEdges: LayoutTree.edgeIndicators(area.width, area.height, area.style.dropIndicatorSize, 8)

    readonly property Connections _sized: Connections {
        target: space.area
        function onWidthChanged() { space.shell.settleMotion() }
        function onHeightChanged() { space.shell.settleMotion() }
    }
}
