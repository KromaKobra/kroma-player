.pragma library

/*
 * How Nocturne words a search filter.
 *
 * The backend decides which fields can be filtered and which comparisons each
 * takes (`app/search/search_query.py`). It says nothing about what any of it is
 * called, on purpose: whether `gt` on a date reads "after" is a decision about
 * this interface, and it lives here with the rest of the wording — the same
 * split as `tracks/TrackColumns.js` and the field catalog.
 *
 * A `.pragma library` file is stateless and cannot see QML singletons, so
 * there are no colours here and nothing is formatted through `Fmt`.
 */

// The fields the picker offers, in the order it offers them. `control` names
// the editor FilterPopup builds; `ops` is the wording for each comparison, in
// the order the editor lists them, and the first is the one it opens on.
var FIELDS = [
    { key: "bpm", label: "BPM", group: "Track", hint: "Tempo", control: "number",
      unit: "BPM", missing: "no BPM",
      ops: [["gt", "is above"], ["lt", "is below"], ["between", "is between"],
            ["eq", "is exactly"], ["unknown", "is unknown"]] },
    { key: "key", label: "Key", group: "Track", hint: "Musical key", control: "values",
      missing: "no key",
      ops: [["anyOf", "is any of"], ["noneOf", "is none of"], ["unknown", "is unknown"]] },
    { key: "date", label: "Released", group: "Track", hint: "Release date", control: "date",
      missing: "no release date",
      ops: [["gt", "after"], ["lt", "before"], ["eq", "in"], ["between", "between"],
            ["unknown", "is unknown"]] },
    { key: "stashedDate", label: "Added", group: "Track", hint: "Date added to your library",
      control: "date",
      ops: [["last", "in the last"], ["gt", "after"], ["lt", "before"], ["between", "between"]] },
    { key: "duration", label: "Length", group: "Track", hint: "Duration", control: "time",
      ops: [["gt", "longer than"], ["lt", "shorter than"], ["between", "between"]] },
    { key: "title", label: "Title", group: "Track", hint: "Words in the title", control: "text",
      ops: [["contains", "contains"], ["notContains", "does not contain"],
            ["startsWith", "starts with"]] },

    { key: "artistId", label: "Artist", group: "Credits", hint: "Who is credited",
      control: "values",
      ops: [["anyOf", "is any of"], ["noneOf", "is none of"]] },
    { key: "albumId", label: "Album", group: "Credits", hint: "Which record it is on",
      control: "values",
      ops: [["anyOf", "is any of"], ["noneOf", "is none of"]] },
    { key: "genres", label: "Genre", group: "Credits", hint: "Genre tags", control: "values",
      missing: "no genre",
      ops: [["anyOf", "is any of"], ["noneOf", "is none of"], ["unknown", "is unknown"]] },

    { key: "playlistId", label: "Playlist", group: "Collections", hint: "Which playlists hold it",
      control: "values",
      ops: [["anyOf", "in any of"], ["noneOf", "in none of"], ["unknown", "in no playlist"]] },

    { key: "hasLyrics", label: "Lyrics", group: "Has", hint: "Whether it has lyrics",
      control: "flag", ops: [["eq", "has"]] },
    { key: "hasArtwork", label: "Artwork", group: "Has", hint: "Whether it has a cover",
      control: "flag", ops: [["eq", "has"]] }
];

// The text-matching twins of the id fields above, which only a typed shortcut
// produces (`artist:daft`). They have no entry in the picker — the picker
// offers the artists themselves — but a chip still has to be able to read.
var EXTRA = {
    artist: { key: "artist", label: "Artist", control: "text",
              ops: [["contains", "contains"], ["notContains", "does not contain"], ["eq", "is"]] },
    album: { key: "album", label: "Album", control: "text",
             ops: [["contains", "contains"], ["notContains", "does not contain"], ["eq", "is"]] },
    isrc: { key: "isrc", label: "ISRC", control: "text",
            ops: [["eq", "is"], ["startsWith", "starts with"], ["contains", "contains"]] }
};

var GROUPS = ["Track", "Credits", "Collections", "Has"];

function field(key) {
    for (var i = 0; i < FIELDS.length; ++i)
        if (FIELDS[i].key === key)
            return FIELDS[i];
    return EXTRA[key] || null;
}

/* The picker's rows for what has been typed into it: fields whose name or
 * hint contains the text, with a header row wherever the group changes. */
function pickerRows(text) {
    var wanted = String(text || "").trim().toLowerCase();
    var rows = [], group = "";
    for (var i = 0; i < FIELDS.length; ++i) {
        var f = FIELDS[i];
        if (wanted !== "" && f.label.toLowerCase().indexOf(wanted) < 0
                && f.hint.toLowerCase().indexOf(wanted) < 0)
            continue;
        if (f.group !== group) {
            group = f.group;
            rows.push({ header: true, label: group });
        }
        rows.push({ header: false, key: f.key, label: f.label, hint: f.hint });
    }
    return rows;
}

function opLabel(fieldKey, op) {
    var f = field(fieldKey);
    if (!f)
        return op;
    for (var i = 0; i < f.ops.length; ++i)
        if (f.ops[i][0] === op)
            return f.ops[i][1];
    // Operators the editor does not offer but a restored filter may carry.
    return ({ gte: "from", lte: "until", known: "is known", ne: "is not", eq: "is" })[op] || op;
}

/* 5555 as "5,555". A `.pragma library` file has no locale to ask. */
function tally(n) {
    return String(Math.round(Number(n) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/* "an artist", "a playlist" — for a prompt that names what it is finding. */
function article(label) {
    var word = String(label || "").toLowerCase();
    return (/^[aeiou]/.test(word) ? "an " : "a ") + word;
}

function clock(seconds) {
    var total = Math.max(0, Math.round(Number(seconds) || 0));
    var s = total % 60;
    return Math.floor(total / 60) + ":" + (s < 10 ? "0" : "") + s;
}

var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/* "2024", "2024-06" or "2024-06-15" the way a person would say it. */
function dateText(value) {
    var parts = String(value || "").split("-");
    if (parts.length === 1)
        return parts[0];
    var month = MONTHS[Number(parts[1]) - 1] || parts[1];
    return parts.length === 2 ? month + " " + parts[0]
                              : Number(parts[2]) + " " + month + " " + parts[0];
}

function spanText(value) {
    if (!value)
        return "";
    var n = Number(value.n) || 0;
    var unit = String(value.unit || "days");
    return n + " " + (n === 1 ? unit.replace(/s$/, "") : unit);
}

function listText(items) {
    if (!items || items.length === 0)
        return "";
    if (items.length <= 2)
        return items.join(", ");
    return items[0] + ", " + items[1] + " +" + (items.length - 2);
}

function valueText(f, value) {
    if (f.control === "time")
        return clock(value);
    if (f.control === "date")
        return dateText(value);
    return String(value);
}

/* A label inside a sentence: "artist", but still "BPM". */
function lower(label) {
    return label === label.toUpperCase() ? label : label.toLowerCase();
}

/* What a field's value is called when a track has or lacks one: "release
 * date" for Released, which is a word for the filter and not for the thing. */
function noun(f) {
    return f.missing ? f.missing.replace(/^no /, "") : lower(f.label);
}

/* What a chip says. Short enough to read at a glance, whole enough that it
 * needs no tooltip: "BPM > 120", "Released after 2024", "Artist: A, B". */
function chipText(filter) {
    var f = field(filter.field);
    if (!f)
        return String(filter.field);
    var op = filter.op, value = filter.value;

    if (op === "unknown")
        return f.key === "playlistId" ? "In no playlist" : "No " + noun(f);
    if (op === "known")
        return f.key === "playlistId" ? "In a playlist" : "Has " + noun(f);
    if (f.control === "flag")
        return (value ? "Has " : "No ") + noun(f);
    if (op === "last")
        return f.label + " in the last " + spanText(value);
    if (op === "between")
        return f.label + " " + valueText(f, value[0]) + "–" + valueText(f, value[1]);

    if (f.control === "values") {
        var names = filter.names && filter.names.length ? filter.names : (value || []);
        if (!Array.isArray(names))
            names = [names];
        var shown = [];
        for (var i = 0; i < names.length; ++i)
            shown.push(String(names[i] || "Unknown"));
        return (op === "noneOf" ? "Not " + lower(f.label) + ": " : f.label + ": ")
               + listText(shown);
    }

    if (f.control === "number" || f.control === "time") {
        var sign = ({ gt: ">", gte: "≥", lt: "<", lte: "≤", eq: "=" })[op] || op;
        return f.label + " " + sign + " " + valueText(f, value);
    }
    if (f.control === "date") {
        if (op === "eq")
            return f.label + " in " + dateText(value);
        return f.label + " " + opLabel(f.key, op) + " " + dateText(value);
    }
    return f.label + " " + opLabel(f.key, op) + " “" + String(value) + "”";
}

/* The sentence under the results when a filter left tracks out for lack of
 * anything to compare. `entry` is one of `searchVM.summary.excluded`. */
function excludedText(filter, entry, countText) {
    var f = field(filter.field);
    if (!f)
        return "";
    if (entry.unknown > 0)
        return countText(entry.unknown) + " " + (entry.unknown === 1 ? "has " : "have ")
               + "no " + noun(f) + " and can't match";
    return countText(entry.imprecise) + " " + (entry.imprecise === 1 ? "has" : "have")
           + " only a release year and can't be placed";
}

// What the Sort menu offers. "" is the natural order, and is worded by the
// page: Relevance with text, Recently added without.
var SORTS = [
    { key: "title", label: "Title", ascending: true },
    { key: "artist", label: "Artist", ascending: true },
    { key: "album", label: "Album", ascending: true },
    { key: "date", label: "Release date", ascending: false },
    { key: "stashedDate", label: "Date added", ascending: false },
    { key: "duration", label: "Length", ascending: false },
    { key: "bpm", label: "BPM", ascending: false },
    { key: "key", label: "Key", ascending: true }
];

function sortLabel(key) {
    for (var i = 0; i < SORTS.length; ++i)
        if (SORTS[i].key === key)
            return SORTS[i].label;
    return "";
}

// A column to show while a filter or a sort is on a field the list would
// otherwise hide — so the value that satisfied "BPM > 120" is on the row.
var COLUMN_FOR = { bpm: "bpm", key: "key", date: "date", stashedDate: "stashedDate",
                   genres: "genres", duration: "duration", albumId: "album", album: "album" };
