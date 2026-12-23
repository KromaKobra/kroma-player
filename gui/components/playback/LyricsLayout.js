.pragma library

// How large lyrics are drawn in a panel of this size, and how much of its width they
// take. `height` is what the lyrics have, below the panel's heading. The text is in
// whole pixels. tests/test_lyrics_layout.py tries it at every width.
//
//     padding   on each side of the lyrics
//     column    how wide they are
//     size      of the text
//     gap       between two synced lines
function measure(width, height, synced) {
    // Next to nothing in a thin panel, and more as there is room for it.
    const least = _clamp(6 + (width - 240) * 0.1, 6, 64)
    // A line much longer than this is hard to read, so the rest is left empty.
    const column = Math.max(0, Math.min(width - 2 * least, synced ? 820 : 620))
    // Synced lyrics are read from across the room, and a few of them have to fit.
    const size = Math.round(synced ? Math.min(_clamp(column * 0.056, 16, 42), Math.max(16, height * 0.1))
                                   : _clamp(column * 0.036, 15, 22))
    return { padding: (width - column) / 2, column: column, size: size, gap: Math.round(size * 0.62) }
}

function _clamp(value, least, most) {
    return Math.max(least, Math.min(most, value))
}
