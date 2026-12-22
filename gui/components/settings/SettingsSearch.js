.pragma library

/*
 * Which settings a search leaves on the page, and which letters of them to mark.
 *
 * `match` takes a tree shaped like the page (tabs holding sections holding
 * settings) and says for each node whether it stays. Every word typed has to be
 * found, and a word may be found higher up: "playback device" is a tab and a
 * setting. A node that has every word keeps everything beneath it, so typing a
 * section's name shows the section.
 *
 * The best evidence there is decides, and weaker evidence is only asked when
 * better evidence found nothing at all:
 *
 *   1  a setting's name or its synonyms
 *   2  its explanation as well
 *   3  a word found nowhere is taken for a slip or an abbreviation ("playbck",
 *      "plbk")
 *
 * So a search for something that exists never brings in near misses. A word is
 * matched at the start of a word or, from three letters, inside one. The
 * library's own search goes by the same rules, see app/search/ranking.py.
 *
 * Stateless, and cannot see QML: the colour of a mark is passed in.
 */

var INNER_MIN = 3        // letters before a match inside a word, or in hidden text, counts
var TYPO_MIN = 4         // letters before one wrong letter is forgiven
var TYPO_TWO_MIN = 8     // letters before two are
var ABBREVIATION = 0.4   // the least of a word an abbreviation has to spell

var WORD = /[^\s.,;:!?()"“”&·…—–\/\\+-]+/g

// Text as it is compared: no case, no accents, one apostrophe. As long as the
// text it came from, so a position in one is a position in the other.
function fold(text) {
    var out = ""
    for (var i = 0; i < text.length; ++i) {
        var plain = text[i].normalize("NFD").charAt(0).toLowerCase()
        out += plain.length !== 1 ? text[i] : plain === "’" ? "'" : plain
    }
    return out
}

function words(text) {
    return fold(text).match(WORD) || []
}

// Where `word` is in folded `text`, as [start, length] pairs. Starts of words
// are the better evidence, so where there is one, the rest are left out.
function literal(word, text) {
    var starts = [], inside = []
    for (var at = text.indexOf(word); at >= 0; at = text.indexOf(word, at + word.length)) {
        var before = at === 0 ? " " : text[at - 1]
        if (before.match(WORD)) inside.push([at, word.length])
        else starts.push([at, word.length])
    }
    return starts.length ? starts : word.length >= INNER_MIN ? inside : []
}

// How much of `whole` the slip `word` stands for, or 0. Counts wrong, missing,
// extra and swapped letters against each beginning of `whole`, because a search
// is read while its last word is still being typed.
function slip(word, whole) {
    if (word.length < TYPO_MIN || word[0] !== whole[0])
        return 0
    var allowed = word.length >= TYPO_TWO_MIN ? 2 : 1
    var older = [], old = [], row = []
    for (var j = 0; j <= whole.length; ++j) row.push(j)
    for (var i = 1; i <= word.length; ++i) {
        older = old
        old = row
        row = [i]
        for (j = 1; j <= whole.length; ++j) {
            var cost = Math.min(old[j] + 1, row[j - 1] + 1,
                                old[j - 1] + (word[i - 1] === whole[j - 1] ? 0 : 1))
            if (i > 1 && j > 1 && word[i - 1] === whole[j - 2] && word[i - 2] === whole[j - 1])
                cost = Math.min(cost, older[j - 2] + 1)
            row.push(cost)
        }
    }
    var best = 0
    for (j = 1; j <= whole.length; ++j)
        if (row[j] <= allowed && (best === 0 || row[j] <= row[best])) best = j
    return best
}

// The letters of `whole` that `word` spells in order, or none.
function abbreviation(word, whole) {
    if (word.length < INNER_MIN || word[0] !== whole[0] || word.length < whole.length * ABBREVIATION)
        return []
    var found = [], from = 0
    for (var i = 0; i < word.length; ++i) {
        var at = whole.indexOf(word[i], from)
        if (at < 0) return []
        found.push([at, 1])
        from = at + 1
    }
    return found
}

function fuzzy(word, text) {
    var found = [], each
    WORD.lastIndex = 0
    while ((each = WORD.exec(text)) !== null) {
        var length = slip(word, each[0])
        var here = length ? [[0, length]] : abbreviation(word, each[0])
        for (var i = 0; i < here.length; ++i) found.push([each.index + here[i][0], here[i][1]])
    }
    return found
}

// Sorted, with the ones that touch or overlap joined.
function merge(ranges) {
    var out = []
    ranges.slice().sort(function(a, b) { return a[0] - b[0] }).forEach(function(range) {
        var last = out[out.length - 1]
        if (last && range[0] <= last[0] + last[1])
            last[1] = Math.max(last[1], range[0] + range[1] - last[0])
        else
            out.push(range.slice())
    })
    return out
}

/*
 * Give every node of `roots` a `result` for `query`, and return how many
 * settings stay. A node is { label, keywords, info, children }, and a node with
 * no children is a setting. Its result is
 *
 *   visible   whether it stays on the page
 *   label     the ranges of its label to mark
 *   reason    { text, ranges } when what was typed is in words the page does not
 *             show, the setting's explanation or its synonyms. Otherwise null.
 */
function match(query, roots) {
    var typed = words(query)
    var none = typed.map(function() { return false })
    // Folding is most of the work, and each field is read many times over.
    roots.forEach(function prepare(node) {
        node.folded = { label: fold(node.label || ""), keywords: fold(node.keywords || ""), info: fold(node.info || "") }
        node.children.forEach(prepare)
    })

    var looks = typed.map(function() { return literal })
    var settings = 0
    function ask(prose) {
        settings = 0
        roots.forEach(function(root) { visit(root, none, false, prose) })
        return settings
    }
    function visit(node, above, kept, prose) {
        var label = [], keywords = [], info = []
        var named = above.slice(), found = above.slice()
        typed.forEach(function(word, i) {
            var inLabel = looks[i](word, node.folded.label)
            var inKeywords = looks[i](word, node.folded.keywords)
            // Never a guess: with this many words something is always one letter out.
            var inInfo = prose && word.length >= INNER_MIN ? literal(word, node.folded.info) : []
            label = label.concat(inLabel)
            if (inLabel.length || inKeywords.length) named[i] = found[i] = true
            else if (inInfo.length) found[i] = true
            if (!inLabel.length && !above[i]) {
                if (inKeywords.length) keywords = keywords.concat(inKeywords)
                else info = info.concat(inInfo)
            }
        })
        var own = typed.length > 0 && found.every(function(yes) { return yes })
        var below = 0
        node.children.forEach(function(child) { if (visit(child, named, kept || own, prose)) ++below })

        var visible = kept || own || below > 0
        if (visible && node.children.length === 0) ++settings
        var why = !own || kept ? null
                : info.length ? sentence(node.info, merge(info))
                : keywords.length ? synonyms(node.keywords, merge(keywords)) : null
        node.result = { visible: visible, label: visible ? merge(label) : [], reason: why }
        return visible
    }

    if (ask(false) || ask(true)) return settings
    looks = typed.map(function(word) {
        var known = roots.some(function anywhere(node) {
            return literal(word, node.folded.label).length > 0 || literal(word, node.folded.keywords).length > 0
                || node.children.some(anywhere)
        })
        return known ? literal : fuzzy
    })
    return ask(true)
}

// The sentence of an explanation that the first match is in.
function sentence(text, ranges) {
    var from = 0, to = text.length, each, end = /[.!?](?=\s)|\n/g
    while ((each = end.exec(text)) !== null) {
        if (each.index < ranges[0][0]) from = each.index + 1
        else { to = each.index + 1; break }
    }
    while (/\s/.test(text[from])) ++from
    while (/\s/.test(text[to - 1])) --to
    return { text: text.slice(from, to),
             ranges: ranges.filter(function(r) { return r[0] + r[1] <= to })
                           .map(function(r) { return [r[0] - from, r[1]] }) }
}

// Just the synonyms that were hit, out of the whole list of them.
function synonyms(keywords, ranges) {
    var lead = "Related to ", text = lead, marks = [], each
    WORD.lastIndex = 0
    while ((each = WORD.exec(keywords)) !== null) {
        var from = each.index, to = from + each[0].length
        var here = ranges.filter(function(r) { return r[0] >= from && r[0] < to })
        if (!here.length) continue
        if (text !== lead) text += ", "
        here.forEach(function(r) { marks.push([text.length + r[0] - from, Math.min(r[1], to - r[0])]) })
        text += each[0]
    }
    return { text: text, ranges: marks }
}

function escape(text) {
    return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>")
}

// `text` as rich text, with `ranges` on a background of `color`.
function mark(text, ranges, color) {
    var out = "", at = 0
    ranges.forEach(function(range) {
        out += escape(text.slice(at, range[0]))
             + "<span style=\"background-color:" + color + "\">" + escape(text.substr(range[0], range[1])) + "</span>"
        at = range[0] + range[1]
    })
    return out + escape(text.slice(at))
}
