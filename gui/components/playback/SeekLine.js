.pragma library

// The line a song runs along in the seek bar: straight, or part of a circle
// through its two ends and its middle. Its ends are at (0, 0) and (width, 0) and
// its middle is `rise` above them. Whatever draws it or points at it asks here,
// in pixels along the line.
//
//     length          how long it is
//     radius          of the circle, or 0 for a straight line
//     at(s)           { x, y, nx, ny }: the point at s, and the way out of the line
//     nearest(x, y)   the part of the line, 0 to 1, closest to a point
//     follow(x, y, above, below)  the same, for a pointer that went further than that
//                     from the line: only where it is across counts from there on
//     away(x, y)      how far out of the line that point is, negative below it
function make(width, rise) {
    const w = Math.max(1, width)
    if (rise < 0.01)
        return {
            length: w,
            radius: 0,
            at: s => ({ x: s, y: 0, nx: 0, ny: -1 }),
            nearest: (x, y) => Math.max(0, Math.min(1, x / w)),
            follow: (x, y) => Math.max(0, Math.min(1, x / w)),
            away: (x, y) => -y,
        }
    const half = w / 2
    const radius = (half * half + rise * rise) / (2 * rise)
    // From the circle's centre, angles left and right of straight up.
    const reach = Math.atan2(half, radius - rise)
    const angle = (x, y) => Math.atan2(x - half, radius - rise - y)
    const nearest = (x, y) => (Math.max(-reach, Math.min(reach, angle(x, y))) + reach) / (2 * reach)
    return {
        length: 2 * reach * radius,
        radius: radius,
        at: s => {
            const a = s / radius - reach
            const nx = Math.sin(a), ny = -Math.cos(a)
            return { x: half + radius * nx, y: radius - rise + radius * ny, nx: nx, ny: ny }
        },
        nearest: nearest,
        follow: (x, y, above, below) => {
            const across = Math.max(-half, Math.min(half, x - half))
            const there = radius - rise - Math.sqrt(radius * radius - across * across)
            return nearest(x, Math.max(there - above, Math.min(there + below, y)))
        },
        away: (x, y) => Math.hypot(x - half, radius - rise - y) - radius,
    }
}

// A wave along it: how far from the line it is, on the outside where positive.
const WAVE = 2 * Math.PI * 4.6
const swell = s => 5 * Math.sin(s / 4.6)

// The same, moved on by `slide` and played as far as `reached`. It leaves the line
// where the song starts, and is back on it at the handle.
function wave(s, reached, slide) {
    return ease(s / 16) * ease((reached - s) / 20) * swell(s - slide)
}
function ease(part) {
    const p = Math.max(0, Math.min(1, part))
    return p * p * (3 - 2 * p)
}

// The line between two places along it, as SVG path data, or what is `out(s)` away
// from it. A curve every 48 px is a hundredth of a pixel from the circle. A wave
// needs one every 5.
function path(line, from, to, out, every) {
    const steps = Math.max(1, Math.ceil((to - from) / (every || 48))), step = (to - from) / steps
    const spot = s => {
        const p = line.at(s), away = out ? out(s) : 0
        return [p.x + p.nx * away, p.y + p.ny * away]
    }
    let a = spot(from), data = "M" + _text(a[0], a[1])
    for (let i = 1; i <= steps; ++i) {
        // The control point that puts the middle of the curve where it belongs.
        const b = spot(from + step * i), m = spot(from + step * (i - 0.5))
        data += " Q" + _text(2 * m[0] - (a[0] + b[0]) / 2, 2 * m[1] - (a[1] + b[1]) / 2) + " " + _text(b[0], b[1])
        a = b
    }
    return data
}

// A bar every `step` px, each as tall as the loudest of `levels` (0 to 1) in its part
// of the song and at most `amp`: where its middle line starts and ends. They lean with
// the line. `hang` is how much of a bar is below it: 0 stands on it, 1 hangs from it.
// Drawn 3 px wide with round ends, which are the 3 px that are taken off here.
function bars(line, levels, step, amp, hang) {
    const count = Math.max(1, Math.floor((line.length + 2) / step))
    const first = (line.length - (count - 1) * step) / 2
    const found = []
    for (let i = 0; i < count; ++i) {
        const from = Math.floor(i / count * levels.length)
        const to = Math.max(from + 1, Math.floor((i + 1) / count * levels.length))
        let level = 0
        for (let j = from; j < to; ++j) level = Math.max(level, levels[j])
        const height = Math.max(0.5, level * amp - 3), below = height * hang
        const p = line.at(first + i * step), above = height - below
        found.push([p.x - p.nx * below, p.y - p.ny * below, p.x + p.nx * above, p.y + p.ny * above])
    }
    return found
}

// Bars as SVG path data.
function marks(bars) {
    return bars.map(([x1, y1, x2, y2]) => "M" + _text(x1, y1) + " L" + _text(x2, y2)).join(" ")
}

function _text(x, y) {
    return x.toFixed(2) + "," + y.toFixed(2)
}
