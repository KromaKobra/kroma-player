# Search — `app/search/`

Read this if you are changing what a library search matches, how its results
are ordered, or what a filter means.

**Prerequisites:** [Components](README.md) · [data-access](data-access.md).
A plugin's track source — searching something other than the library — is not
this package's: see [plugins](plugins.md#track-sources).

---

## Responsibility

**Library search** — turn what was typed, the filters that were built and the
order that was asked for into an ordered vector of library track ids, plus the
few artists, albums and playlists whose *name* was typed.

That is all. Asking a plugin's track source is `TrackSourceViewModel`'s, with
its worker in `app/plugins/`, and the two are never one list: they rank on different
scales, arrive seconds apart, and only the library can honour a filter.

---

## What it owns

```mermaid
flowchart TB
  page["Search page<br/><i>GUI</i>"]
  vm["SearchViewModel<br/><i>query · filters · sort · kind</i>"]

  subgraph pkg["app/search/"]
    sc["shortcuts.py<br/><i>bpm&gt;120 → a clause</i>"]
    sq["search_query.py<br/><i>the clause vocabulary</i>"]
    ls["library_search.py<br/><i>LibrarySearch — filters, then text, then order</i>"]
    idx["index.py<br/><i>SearchIndex — folded, in memory</i>"]
    rank["ranking.py<br/><i>tiers · typo fallback</i>"]
    norm["normalize.py<br/><i>fold()</i>"]
  end

  filters["track_filters.py<br/><i>clause → SQL</i>"]
  repo["TrackRepository"]

  page --> vm
  vm --> sc --> sq
  vm --> ls
  ls --> idx --> rank
  idx --> norm
  ls --> repo --> filters
```

| Module | Owns |
|---|---|
| `normalize.py` | `fold()` — the one spelling the library and the query are compared in — plus `tokens()` and `core_title()` |
| `index.py` | `SearchIndex`: every track's folded title, artists, albums and genre, and every artist, album and playlist name. Answers ids; holds no rows |
| `ranking.py` | The relevance tiers (`track_key()`, `name_key()`, `rank_names()`) and the bounded edit distance behind "did you mean" (`closest_words()`) |
| `search_query.py` | `Clause`, `parse_clause()`, `find_conflicts()`, `DateSpan` — what a filter may say, and when two cannot both hold |
| `shortcuts.py` | `parse()` — typed `field:value` tokens as the clauses they stand for |
| `library_search.py` | `LibrarySearch` — where filters and text meet, plus the questions asked *about* filters (`excluded()`, `broaden()`, `preview_count()`) and keeping the index current |

What a clause selects in SQL lives beside the repository, in
`app/repositories/track_filters.py` — see
[data-access](data-access.md#the-filter-and-sort-compiler).

---

## Matching: one fold, in Python

SQLite's `lower` and `LIKE` fold ASCII and nothing else, and FTS5's
diacritic removal stops at letters that decompose, which `ø`, `æ` and `ß` do
not. So `dont wake` could never find *Don’t Wake Me Up* in SQL, nor `browns`
find *BRØWNS*. The text is read out once (`TrackRepository.search_corpus()`,
four selects whatever the library's size), folded in Python, and searched there.

`fold()` is NFKD, drop the combining marks, case-fold, map the letters NFKD
leaves alone (`ø→o æ→ae ß→ss ł→l` …), delete apostrophes, `&` → `and`, and
every other non-word character becomes a space. Each field is also kept with
its spaces closed up, so `acdc` finds *AC/DC*. A title's **core** is the text
before its first ` (`, ` [` or ` - `, so *Work It Out (Pink Panda Remix)* is,
to someone typing it, a song called *Work It Out*.

A track matches when **every word** of the query matches somewhere in its
title, artist names, album names (any album it is on) or genre — as a whole
word, the start of one, or, for three letters or more, inside one. There is no
`LIKE`, so `%` and `_` are not wildcards: `%` folds away and asks nothing.

### The index

`SearchIndex` holds the handful of folded strings the matcher reads and the few
facts a tie-break needs — not the row. It is a mirror, never a store: built
lazily on the first search, never at startup, and thrown away whenever it is
simpler to read the library again.

| Library event | What happens to the index |
|---|---|
| `track.added`, `track.updated` | That track is re-read on the next search — `search_corpus(ids)`, at most four statements |
| `track.deleted` | Its entry is dropped at once; nothing is read |
| `artist.*`, `album.*` | Every track is re-read on the next search: a rename reaches tracks nothing names without asking |
| `playlist.*` | Only the playlist names are re-read; a playlist's name is in no track |

The handlers only mark things stale. Bus handlers can run on worker threads,
so `SearchViewModel` bounces each event through a Qt signal before touching
the index — the same pattern as `TrackQuery`. `generation` moves on every
change, and `LibrarySearch` keeps the last eight results keyed by it, so
backspacing to a query already answered, or coming Back to a search, costs
nothing.

---

## Ranking: coarse tiers, then a fixed tie-break

A track is in the first tier it qualifies for:

| Tier | Rule | Example |
|---|---|---|
| 1 | The query is the core title, or an artist and the core title with nothing left over | `kyoto`, `skrillex kyoto` → *Kyoto* |
| 2 | The title starts with the query | `kyoto` → *Kyoto Nights* |
| 3 | Every word is a word or word-start in the title | `wake dont` → *Don’t Wake Me Up* |
| 4 | The words are split between the title and the artists | `skrillex banga` → *Bangarang* |
| 5 | Every word is in the artists — that artist's catalogue | `skrillex` → *Bangarang*, *Kyoto* |
| 6 | An album name was needed | `bangarang ep` → the EP, in running order |
| 7 | A word matched only inside a longer word | `mau` → *deadmau5* |
| 8 | A genre was needed | `tropical` |
| 9 | Nothing matched as typed — corrected to the library's own words | `skrilex` → *Showing results for "skrillex"* |

Inside a tier: more whole words than word-starts → fewer version qualifiers,
then the shorter core title (the original before its remix) → for tier 5 the
artist named exactly, then the lead credit before a feature; for tier 6 the
album's running order → *a reserved slot for listening history* → newest
release first, unknown last → title → id. Fully deterministic.

The scale is coarse on purpose. What someone typing three letters wants is a
specific thing, and the useful distinctions are all of the shape "this is the
song called that", "this one starts with it", "this is by them"; a finer
metric reorders results on edits that should not have moved anything.

**The reserved slot** is for play counts when there are any. It sits below
every textual signal, so no amount of listening can move a row across a tier.

**Typos** are tried only when tiers 1–8 return fewer than five rows: each word
nothing matches is replaced by the nearest word the library actually has
(Damerau–Levenshtein, one edit for four to seven letters, two from eight).
Those rows are appended after the real ones and reported apart
(`LibraryResult.approximate_from`, `corrected`), never mixed into an explicit
sort.

**Names** — the artists, albums and playlists in the strip and the other kinds
— use the same fold: the name exactly → starting with the query → every word
present → a word found only inside another; ties by how much of the library
is behind the name. The strip takes only the first three bands: it has room
for six names and none for a guess, so under `avo` it offers *AVØ* and not
*Veronica Bravo*. The editors' typeahead (`ArtistRepository.search()`,
`AlbumRepository.search()`) ranks with the same `rank_names()`, so a chip
input and the search box cannot disagree about what a name matches.

---

## Filters: one vocabulary, hard constraints

A GUI sends filters as plain dicts — the same shape the Search page and
`TrackQuery` use:

```qml
filters: [
  { field: "bpm",  op: "gt", value: 120 },
  { field: "date", op: "gt", value: "2024" },          // released after 2024
  { field: "artistId", op: "anyOf", value: [12, 55] }
]
```

The operators are one set for every field: `eq ne gt gte lt lte between
contains notContains startsWith anyOf noneOf known unknown last`. Which a field
takes is in `FIELDS` in `app/search/search_query.py`, and `field_catalog()` is
what a GUI reads to build an editor. `parse_clause()` validates one and says
why when it cannot — *BPM is a whole number between 1 and 999*, *Use a year
like 2024, or a date like 2024-06-15*.

**The algebra is a flat AND.** Clauses AND; the values inside one `anyOf` OR.
No grouping and no "match any": they need a tree editor, serve a sliver of use,
and make every state harder to read.

**Filters first, as a hard constraint.** `LibrarySearch` resolves every clause
to a set of ids — title, artist and album text on the folded index, so a filter
folds exactly as the box does; everything else in SQL — intersects them, and
only then scores the text inside what is left. Ranking orders what the filters
allowed and can never let anything else back in.

**Unknown is not a value.** A comparison never matches a track with no value
for the field; an exclusion (`noneOf`, `notContains`) is satisfied by absence.
Every nullable field offers `known` / `unknown`. With tempo known on one track
in twenty, `BPM > 120` silently hiding the rest would read as a broken search,
so `excluded()` counts, per clause, the tracks it left out for want of a value,
and the page says so.

**A date is a span.** A release date is stored `yyyymmdd` with zeros for what
the source did not know, so `20240000` is some day in 2024. A track matches
only when it is *certain* to:

| Operator | Matches when |
|---|---|
| `gt` V (after) | first day of the track > last day of V — *after 2024* is 2025 onwards |
| `gte` V (from) | first day of the track ≥ first day of V |
| `lt` V (before) | last day of the track < first day of V |
| `lte` V (until) | last day of the track ≤ last day of V |
| `eq` V (in) | the track lies wholly inside V — *in 2024* matches every precision |
| `between` A, B | first day ≥ first of A and last day ≤ last of B |

Year-granular filters are therefore exact for the whole library. A day-granular
one excludes year-only tracks it cannot place, and `imprecise_expr()` is how the
page counts them. The date a track was *added* (`stashedDate`) is a different
field and is never consulted by a release-date filter.

**Contradictions** on one field — two ranges that do not meet, a value both
required and refused, `known` with `unknown` — are found by `find_conflicts()`
from the clauses alone. A search that is merely empty is not one, and saying it
was would send someone looking for a mistake they did not make. For that case
`broaden()` says what removing each clause would find instead.

**Typed shortcuts** (`bpm>120`, `year:2020..2024`, `has:lyrics`, `no:bpm`) are
`shortcuts.parse()`: only a known field word with a value that field accepts
converts, so *Re: Stacks* and *4:44* stay titles, and a quoted token is always
text. A converted token becomes the same `Clause` the editor would build; the
chip list is the only stored representation.

### Natural order and explicit sorts

| Asked for | Order |
|---|---|
| Text, no sort | Relevance — the tiers above |
| Filters only, no sort | Newest added first, the Library page's own default |
| A sort field | That field through `TrackRepository._apply_sort()`, ties by id; **unknown values last in both directions**; approximate matches dropped |

---

## Taking a search to a plugin's source

The search box always searches the library. A plugin's track source is
somewhere a search is *taken* — the Search page offers one button per entry in
`sourceVM.sources`, and Enter does the same when the library found nothing —
and it has a page of its own. Everything about asking it, from how short a
query it takes to what happens when it fails, is in
[plugins](plugins.md#track-sources); the page is
[search-and-download](../04-workflows/search-and-download.md).

---

## Threading

| Runs on | What |
|---|---|
| Main thread | Every library search — index scan, filter SQL, ranking. A few milliseconds; see the budget below |

The index is replaced, never edited in place by another thread, so moving
scoring to a worker later needs no locking.

### Budget

`docs/code-analysis/scripts/bench_search.py` builds synthetic libraries with
realistic names and times each row cold (the result memo cleared).
`tests/test_search_performance.py` holds the 5k column with threefold slack,
ninefold on a CI runner. It is marked `speed`, which the release workflow skips.

| Measure | Budget 5k / 20k / 65k | Measured 5k / 20k / 65k |
|---|---|---|
| Index build (first search only) | 50 / 200 / 650 ms | 51 / 210 / 800 ms |
| Query, two characters or more, p95 | 8 / 16 / 40 ms | 2 / 7 / 37 ms |
| Query, one character, p95 | 10 / 25 / 80 ms | 3 / 14 / 57 ms |
| Filters only | 5 / 10 / 30 ms | 0.6 / 0.8 / 1.8 ms |
| Typo fallback, p95 | 15 / 30 / 60 ms | 3 / 14 / 58 ms |
| Text and filters, with `excluded()` | — | 3 / 4 / 12 ms |

The build overshoots by a few percent; it is paid once, lazily, by the first
search of a session, and roughly a third of it is reading the corpus out of
SQLite. Every per-keystroke figure is inside budget, which is why the unknown
counts in `excluded()` are recomputed per search rather than memoised.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| A library search returns **ids**, never truncated | `SearchIndex.search_tracks()`, `query_ids()` | Row data read before anything paints it; "Play all" plays the first page |
| The library and the query are folded by one function | `fold()` | `dont` stops finding *Don’t*, or a filter folds differently from the box |
| Filters are applied before ranking, as a hard set | `LibrarySearch._run()` | A row the filters refused appears because it matched the text well |
| A comparison never matches an unknown value | `clause_expr()` | `BPM < 100` quietly includes every track with no tempo |
| A date matches only when certain to | `_date_certain()` in `track_filters.py` | *After 2024* includes year-only 2024 tracks — or every track, as an integer compare did |
| An explicit sort never shows approximate rows | `LibrarySearch._run()` | Guesses scattered through a list ordered by tempo |
| Names never interleave with tracks | `SearchViewModel`, which keeps them in `topMatches` | An artist pushes the song that was typed off the top |
| Filters make the answer tracks | `effectiveKind` | A page of artists that ignores a filter the user can see |
| Every row kind that serves itself is in `_SELF_SERVED_KINDS` | `local_value()` | That kind's cells go to the row cache, find no `tracks` row, and stay blank forever with nothing logged |
| Nothing here asks a plugin | `tests/test_search_removals.py`, which also keeps "online" out of the vocabulary | The library search grows a second, slower kind of answer and the page a mode to be left in |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Change what a search matches | `fold()` for spelling, `SearchIndex.search_tracks()` for which fields count. Add a field to the index through `search_corpus()` in `app/repositories/track_repository.py` and `track_entry()` in `index.py` |
| Change relevance | `track_key()` in `ranking.py`. It is pure; add a row to the golden table in `tests/test_search_ranking.py` naming the rule you changed. Keep the tiers coarse and history in its reserved slot |
| Add a filterable field | A `_spec()` row in `_FIELD_LIST` in `search_query.py`, its branch in `clause_expr()` (and `known_expr()` if it can be missing) in `app/repositories/track_filters.py`, and its wording in `gui/nocturne/components/search/Filters.js` |
| Add an operator | `OPERATORS` and the field specs that take it in `search_query.py`, `_range()` if it bounds a value, and every `clause_expr()` branch it applies to |
| Add a typed shortcut | `_FIELDS` or `_PRESENCE` in `shortcuts.py`, and a row in `tests/test_search_shortcuts.py` — including one that must stay text |
| Add a kind of name search can return | A name source passed to `LibrarySearch`, the kind in `KINDS` and `_NAME_KINDS` in `SearchViewModel`, its ROW fields **appended** to `app/library/fields.py` (declaration order fixes role numbers), the kind in `_SELF_SERVED_KINDS`, and a row component in the GUI |
| Search somewhere other than the library | Write a plugin with a `trackSources` entry and a page. Nothing in `app/search/` changes — see [plugins](plugins.md#track-sources) |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_search_normalize.py` | `fold()` on apostrophes, accents, `Ø`, `ß`, `AC/DC`, emoji and CJK; `core_title()` |
| `tests/test_search_index.py` | Found by title, artist, any album, genre, words split across fields; `%` and `_`; the index after edits, deletes, renames and splits, and what a patch costs |
| `tests/test_search_ranking.py` | The golden order for every tier and tie-break; filters never relax; explicit sorts are the same set with unknowns last |
| `tests/test_search_filters.py` | *BPM above 120, released after 2024*; the date truth table; unknown counts against independent SQL; exclusions; conflicts; broaden counts |
| `tests/test_search_shortcuts.py` | Every typed shortcut, and the text that must stay text |
| `tests/test_search_modes.py` | `kind`, the top-matches strip, and filters making the answer tracks |
| `tests/test_search_page_qml.py` | The Search page's contract on the real GUI, including taking a search to a source's page |
| `tests/test_search_removals.py` | The old search's names stay gone, and "online" stays out of search and source code |
| `tests/test_search_performance.py` | The 5k budget |
| `tests/test_album_search_rows.py` | Album rows drawn by the real GUI, against the roles the model serves |
| `tests/test_track_query.py` | The clause vocabulary through `TrackQuery`, dates included |

## Listening-history tie breaks (GUI API 16)

The reserved play_bucket slot is populated by Home's read worker. Zero plays map
to 0, 1–2 to -1, 3–9 to -2, and 10+ to -3, for live library items only. The bucket
sits below every text key and above release date. Explicit sorts, empty-query
filters and matching are unchanged. LibrarySearch.set_play_buckets copies the
mapping, increments history_generation and invalidates memoized answers. No I/O
or activity imports enter app/search. Private sessions suppress recent searches;
clear-all empties them. Queries and filter values remain in memory only.
