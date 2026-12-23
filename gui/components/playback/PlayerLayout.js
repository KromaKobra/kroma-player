.pragma library

// Where everything in the player panel goes, for a layout and a width. Each
// item is [x, y, width, height] in the panel, on whole pixels, and has no width
// where there is no room for it. PlayerBar.qml places what it draws from this, and
// tests/test_player_layout.py tries it at every width.

// How far the middle of the seek bar rises above its ends.
const RISE = { none: 0, half: 21, full: 42, compact: 0 }

const NOWHERE = [0, 0, 0, 0]

// Below this an arc's layout is `_narrow`. The main window does not get there.
const NARROW = 940

// Whether the cover can fade out into the panel. In a narrow one with an arc there
// are words at its left end, and it can be white behind them.
function spills(layout, width) {
    return layout === "compact" || width >= NARROW
}

function _clamp(value, least, most) {
    return Math.max(least, Math.min(most, value))
}

// `rise` is given while the arc changes from one layout's to another's. With
// `spilled` the cover fades out under the text, which moves over a little.
function place(layout, width, rise, spilled) {
    const compact = layout === "compact"
    const found = compact ? _compact(width) : (width < NARROW ? _narrow : _arc)(width, rise ?? RISE[layout])
    if (spilled) {
        const [x, y, w, h] = found.text, moved = compact ? 12 : 22
        found.text = [x + moved, y, Math.max(0, w - moved), h]
    }
    return found
}

// The seek bar over a centred row of buttons. Its middle stays where it is and
// its ends move, so the buttons under it never have to.
function _arc(width, rise) {
    const centre = Math.round(width / 2)
    const side = Math.round(_clamp(width * 0.225, 238, 330))
    const y = 25 + rise
    return {
        height: 104,
        cover: [18, 20, 64, 64],
        text: [96, 26, side - 114, 52],
        shuffle: [centre - 126, 46, 36, 36],
        previous: [centre - 79, 45, 38, 38],
        play: [centre - 27, 37, 54, 54],
        next: [centre + 41, 45, 38, 38],
        repeat: [centre + 90, 46, 36, 36],
        seek: { x0: side, x1: width - side, y: y, rise: rise, amp: 21, centred: false, beside: false },
        elapsed: [side, y + 9, 44, 16],
        length: [width - side - 44, y + 9, 44, 16],
        heart: [width - 224, 34, 36, 36],
        backing: [width - 186, 34, 36, 36],
        mute: [width - 148, 34, 36, 36],
        volume: [width - 108, 45, 88, 14],
    }
}

// The same in a window narrower than the main one gets. The line runs from
// side to side with a flatter arc, and the rest is in the row under it: the wider
// the window, the more of it.
function _narrow(width, rise) {
    const centre = Math.round(width / 2)
    const found = _arc(width, rise * 0.25)
    const y = found.seek.y, modes = centre >= 182
    const side = centre - (modes ? 126 : 79) - 8    // what the buttons leave free on each side
    if (!modes)
        found.shuffle = found.repeat = NOWHERE
    found.cover = [12, 46, 36, 36]
    found.text = [58, 44, side >= 146 ? side - 58 : 0, 40]
    Object.assign(found.seek, { x0: 60, x1: width - 60, beside: true })
    found.elapsed = [8, y - 8, 44, 16]
    found.length = [width - 52, y - 8, 44, 16]

    const slider = side >= 220
    const right = width - (slider ? 108 : 8)
    const count = modes ? Math.floor((side - 6 - (slider ? 100 : 0)) / 38) : 1
    const row = count > 2 ? ["heart", "backing", "mute"] : count > 1 ? ["heart", "mute"] : ["heart"]
    found.heart = found.backing = found.mute = NOWHERE
    row.forEach((name, i) => found[name] = [right - 38 * (row.length - i), 46, 36, 36])
    found.volume = slider ? [width - 104, 57, 88, 14] : NOWHERE
    return found
}

// Everything in one row, or as much of it as there is room for with 100 px of line.
function _compact(width) {
    const text = Math.round(_clamp(width * 0.17, 100, 250))
    let room = width - 298
    const fits = {}
    for (const [name, needed] of [["times", 96], ["heart", 32], ["modes", 64], ["text", text + 12],
                                  ["mute", 32], ["backing", 32], ["volume", 80]]) {
        room -= needed
        fits[name] = room >= 0
    }

    let x = 58 + (fits.text ? text + 12 : 0)
    const found = {
        height: 54,
        cover: [9, 8, 38, 38],
        text: [58, 7, fits.text ? text : 0, 40],
        previous: [x, 12, 30, 30],
        play: [x + 36, 8, 38, 38],
        next: [x + 80, 12, 30, 30],
        elapsed: fits.times ? [x + 110, 19, 44, 16] : NOWHERE,
    }
    // From the right end inwards.
    let end = width - 16
    found.volume = fits.volume ? [end -= 78, 20, 78, 14] : NOWHERE
    for (const [name, fit] of [["mute", fits.mute], ["backing", fits.backing], ["heart", fits.heart],
                               ["repeat", fits.modes], ["shuffle", fits.modes]])
        found[name] = fit ? [end -= 32, 12, 30, 30] : NOWHERE
    found.length = fits.times ? [end -= 50, 19, 44, 16] : NOWHERE
    found.seek = { x0: x + (fits.times ? 162 : 124), x1: end - 8, y: 27, rise: 0, amp: 32, centred: true, beside: true }
    return found
}
