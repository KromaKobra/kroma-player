.pragma library

// The accent for words and icons. `palette.accent` is for fills, and in light mode
// it is too bright to read on the page. A theme that has no such colour of its own
// gives its accent.
//
// A script and not a singleton: a control works out its colours once more while its
// window closes, and calling a singleton that is already gone crashes.
function accent(theme) {
    return theme.look?.textStyles?.accent?.color ?? theme.palette.accent
}

function accent2(theme) {
    return theme.look?.textStyles?.accent2?.color ?? theme.palette.accent2
}
