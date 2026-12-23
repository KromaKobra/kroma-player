.pragma library

// Where everything in the player panel goes, for a layout, a size and a width.
// Each item is [x, y, width, height] in the panel, on whole pixels, and has no width
// where there is no room for it. PlayerBar.qml places what it draws from this, and
// tests/test_player_layout.py tries it at every width.
//
//     deck      the seek bar over a centred row of buttons, flat or in an arc
//     edge      the seek bar on the panel's top edge, from side to side
//     inline    everything in one row, with the seek bar between the buttons
//
// Each also comes `compact`: the same, smaller and closer together.

const NOWHERE = [0, 0, 0, 0]

// Below this deck's layout is `_narrow`. The main window does not get there.
const NARROW = 940

// Buttons, the space between them, and the width of the volume slider.
const NORMAL = { play: 54, key: 38, gap: 14, mode: 36, modeGap: 11, small: 36, volume: 88, end: 20 }
const COMPACT = { play: 38, key: 30, gap: 6, mode: 30, modeGap: 4, small: 30, volume: 78, end: 16 }
const INLINE = { play: 48, key: 36, gap: 8, small: 34, volume: 78, end: 16 }

// Whether the cover can fade out into the panel. In a narrow deck there are words at
// its left end, and it can be white behind them.
function spills(layout, width) {
    return layout !== "deck" || width >= NARROW
}

// `arc` is how far deck's seek bar curves, from 0 to 1. With `spilled` the cover fades
// out under the text, which moves over a little.
function place(layout, compact, width, arc, spilled) {
    const found = layout === "inline" ? _inline(width, compact)
                : layout === "edge" ? _edge(width, compact)
                : (width < NARROW ? _narrow : _deck)(width, compact, arc)
    if (spilled) {
        const [x, y, w, h] = found.text, moved = compact ? 12 : 22
        found.text = [x + moved, y, Math.max(0, w - moved), h]
    }
    return found
}

function _clamp(value, least, most) {
    return Math.max(least, Math.min(most, value))
}

// The middle of the seek bar stays where it is and its ends move, so nothing has to
// make way when the arc changes.
function _deck(width, compact, arc) {
    const s = compact ? COMPACT : NORMAL
    const side = Math.round(_clamp(width * 0.225, 238, 330))
    const rise = (compact ? 25 : 42) * arc, y = (compact ? 17 : 25) + rise
    const found = {
        height: compact ? 72 : 104,
        cover: compact ? [14, 12, 48, 48] : [18, 20, 64, 64],
        text: compact ? [74, 14, side - 90, 44] : [96, 26, side - 114, 52],
        seek: { x0: side, x1: width - side, y: y, rise: rise, amp: compact ? 13 : 21, hang: 0, beside: false },
        elapsed: [side, y + 9, 44, 16],
        length: [width - side - 44, y + 9, 44, 16],
    }
    _transport(found, s, Math.round(width / 2), compact ? 47 : 64)
    _group(found, s, ["volume", "mute", "backing", "heart"], width - s.end, found.height / 2)
    return found
}

// In a window narrower than the main one gets, the line runs from side to side with a
// flatter arc, and the rest is in the row under it.
function _narrow(width, compact, arc) {
    const rise = (compact ? 25 : 42) * 0.25 * arc, y = (compact ? 17 : 25) + rise
    const found = {
        height: compact ? 72 : 104,
        cover: compact ? [10, 32, 30, 30] : [12, 46, 36, 36],
        seek: { x0: 60, x1: width - 60, y: y, rise: rise, amp: compact ? 13 : 21, hang: 0, beside: true },
    }
    _row(found, width, compact, compact ? 47 : 64, ["modes", "mute", "text", "backing", "volume"])
    found.elapsed = [8, y - 8, 44, 16]
    found.length = [width - 52, y - 8, 44, 16]
    return found
}

function _edge(width, compact) {
    const found = {
        height: compact ? 58 : 84,
        cover: compact ? [12, 14, 38, 38] : [16, 17, 56, 56],
        seek: { x0: 0, x1: width, y: 1, rise: 0, amp: compact ? 10 : 13, hang: 1, beside: true },
    }
    _row(found, width, compact, compact ? 33 : 45, ["modes", "mute", "text", "times", "backing", "volume"])
    return found
}

// A centred row of buttons, with the cover and the name left of it and the rest on
// the right: the cover, the heart and the three middle buttons, and as many of `more`
// as there is room for, in that order.
function _row(found, width, compact, middle, more) {
    const s = compact ? COMPACT : NORMAL
    const centre = Math.round(width / 2), half = Math.floor(width / 2)
    const beside = found.cover[0] + found.cover[2]
    const text = beside + (compact ? 12 : 14)

    // What is taken so far: from the centre out, and from each side in.
    let reach = s.play / 2 + s.gap + s.key, left = beside + 8, right = 8 + s.small + 8
    const has = {}
    for (const name of more) {
        let [out, near, far] = [reach, left, right]
        if (name === "modes") out += s.modeGap + s.mode
        else if (name === "times") out += 8 + 44
        else if (name === "text") near = text + 88 + 12
        else if (name === "volume") far += s.volume + 4 + s.end - 8
        else far += s.small + 2
        if (out + Math.max(near, far) > half)
            break
        reach = out
        left = near
        right = far
        has[name] = true
    }

    const tall = compact ? 38 : found.cover[3] < 50 ? 40 : 52
    found.text = [text, middle - tall / 2, has.text ? centre - reach - 12 - text : 0, tall]
    _transport(found, s, centre, middle)
    if (!has.modes)
        found.shuffle = found.repeat = NOWHERE
    found.elapsed = has.times ? [centre - reach, middle - 8, 44, 16] : NOWHERE
    found.length = has.times ? [centre + reach - 44, middle - 8, 44, 16] : NOWHERE
    found.volume = found.mute = found.backing = NOWHERE
    _group(found, s, ["volume", "mute", "backing"].filter(name => has[name]).concat("heart"),
           width - (has.volume ? s.end : 8), middle)
}

// Everything in one row, or as much of it as there is room for with 100 px of line. In
// the narrowest windows there is no room for that much line either.
function _inline(width, compact) {
    const s = compact ? COMPACT : INLINE
    const height = compact ? 54 : 76, middle = height / 2
    const cover = compact ? [9, 8, 38, 38] : [10, 10, 56, 56]
    const start = cover[0] + cover[2] + (compact ? 11 : 12)
    const text = Math.round(_clamp(width * 0.17 - (compact ? 0 : 40), 100, 250))
    const keys = s.key * 2 + s.gap * 2 + s.play
    let room = width - start - keys - 14 - 100 - 8 - s.end
    const has = {}
    for (const [name, needed] of [["times", 38 + 50], ["heart", s.small + 2], ["modes", s.small * 2 + 4], ["text", text + 12],
                                  ["mute", s.small + 2], ["backing", s.small + 2], ["volume", s.volume + 4]]) {
        room -= needed
        has[name] = room >= 0
    }

    const x = start + (has.text ? text + 12 : 0), end = x + keys
    const found = {
        height: height,
        cover: cover,
        text: [start, middle - (compact ? 20 : 26), has.text ? text : 0, compact ? 40 : 52],
        previous: _square(x, middle, s.key),
        play: _square(x + s.key + s.gap, middle, s.play),
        next: _square(end - s.key, middle, s.key),
        elapsed: has.times ? [end, middle - 8, 44, 16] : NOWHERE,
        shuffle: NOWHERE, repeat: NOWHERE, heart: NOWHERE, backing: NOWHERE, mute: NOWHERE, volume: NOWHERE,
    }
    const shown = ["volume", "mute", "backing", "heart", "repeat", "shuffle"].filter(
        name => has[name === "repeat" || name === "shuffle" ? "modes" : name])
    let stop = _group(found, s, shown, width - s.end, middle)
    found.length = has.times ? [stop -= 50, middle - 8, 44, 16] : NOWHERE
    found.seek = { x0: end + (has.times ? 52 : 14), x1: stop - 8, y: middle, rise: 0,
                   amp: compact ? 32 : 48, hang: 0.5, beside: true }
    return found
}

function _square(x, middle, size) {
    return [x, middle - size / 2, size, size]
}

// Shuffle, Previous, Play, Next and Repeat round a centre.
function _transport(found, s, centre, middle) {
    const key = s.play / 2 + s.gap, mode = key + s.key + s.modeGap
    found.play = _square(centre - s.play / 2, middle, s.play)
    found.previous = _square(centre - key - s.key, middle, s.key)
    found.next = _square(centre + key, middle, s.key)
    found.shuffle = _square(centre - mode - s.mode, middle, s.mode)
    found.repeat = _square(centre + mode, middle, s.mode)
}

// The rest, from the right end inwards. Returns where they start.
function _group(found, s, names, end, middle) {
    for (const name of names) {
        if (name === "volume") {
            found.volume = [end - s.volume, middle - 7, s.volume, 14]
            end -= s.volume + 4
        } else {
            found[name] = _square(end - s.small, middle, s.small)
            end -= s.small + 2
        }
    }
    return end + 2
}
