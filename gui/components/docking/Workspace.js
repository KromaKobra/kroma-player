.pragma library

// The pages there are: names, titles, icons, and which of them show a record. An
// extra artist, album or playlist is "browse-N" and is described by {id, kind, entity,
// scroll, selected}.
//
// The place of a page in this list is its number in a route, which sessions and history
// use, so nothing is taken out or moved. "start" is from before every panel had a page.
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
const detailsView = routes.indexOf("details")
const statisticsView = routes.indexOf("statistics")
// The pages that could have a window of their own in version 2 of a saved layout.
const detachable = ["lyrics","artwork"]
const modes = ["songs","artists","albums"]
function destination(view, mode) {
    return view === 4 ? modes[mode] || "songs" : routes[view]
}
function viewOf(id) {
    const mode = modes.indexOf(id)
    if (mode >= 0) return { view: 4, libraryMode: mode }
    const view = routes.indexOf(id)
    return view >= 0 ? { view } : null
}
// The pages to choose from, in the order and the sections of the sidebar.
const sections = [
    { name: "Library", pages: ["home", "search", "songs", "albums", "artists", "playlists", "statistics"] },
    { name: "Now playing", pages: ["queue", "lyrics", "details", "artwork"] },
    { name: "Tools", pages: ["import", "settings"] }
]
function titleOf(page) { return titles[routes.indexOf(page)] || "" }
// Where the sidebar goes for one: to the collection, and not to the record open in it.
function routeTo(page) { return Object.assign({ entityId: 0, label: titleOf(page) }, viewOf(page)) }
const editing = ["trackEditor", "artistEditor", "albumEditor"]
// Where a page came out of: the sidebar entry it lights, and what takes its place
// when there is nothing before it.
const parents = { artist: "artists", artistEditor: "artists", album: "albums", albumEditor: "albums",
                  trackEditor: "songs", source: "search", history: "statistics", playlist: "playlists" }
function collection(id) { return parents[id] || id }
// The pages that show one record each, and which editor shares its model.
const records = { playlists: 3, trackEditor: 7, artist: 9, artistEditor: 10, album: 11, albumEditor: 12 }
const editors = { artist: "artistEditor", album: "albumEditor" }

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
