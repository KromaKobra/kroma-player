"""Relevance: the order a library search answers in.

The index decides *what* matches; this module decides only the order, and it
does so in coarse tiers rather than with a continuous score. What someone is
doing when they type three letters is looking for a specific thing, and the
useful distinctions are all of one shape — "this is the song called that",
"this one starts with it", "this is by them". A finer metric reorders results
on edits that should not have moved anything.

The tiers, best first. A track is in the first one it qualifies for:

    1  the query is the title, or the artist and the title with nothing left over
    2  the title starts with the query
    3  every word of the query is in the title
    4  the words are split between the title and the artists
    5  every word is in the artists — that artist's catalogue
    6  an album name was needed
    7  a word matched only inside a longer word
    8  a genre was needed
    9  nothing matched as typed — an approximate match (see `closest_words`)

A word of the query matches a word of the library whole or as its beginning.
Matching *inside* a word is the weakest evidence there is and takes at least
three letters, which is what keeps ``a`` from matching the whole library.

**Structured filters are not this module's business.** They are applied before
anything here runs, as a set of ids, and ranking only orders what is left.

**Nothing here is personal.** There is one reserved place for it — see
`track_key` — and it sits below every textual signal, so no amount of
listening can move a row out of its tier.

No Qt, no database. Given entries, it orders them.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional, Sequence

WORD, PREFIX, INNER, NONE = 2, 1, 0, -1

TIER_EXACT = 1
TIER_TITLE_PREFIX = 2
TIER_TITLE_WORDS = 3
TIER_TITLE_AND_ARTIST = 4
TIER_ARTIST = 5
TIER_ALBUM = 6
TIER_INNER = 7
TIER_GENRE = 8
TIER_APPROXIMATE = 9

# Matching inside a word needs this much to go on, and matching across the
# join of two words — ``acdc`` for ``ac dc`` — a little more.
INNER_MIN = 3
SQUASHED_MIN = 4

Needle = tuple[str, str, str]


def needles(tokens: Sequence[str]) -> tuple[Needle, ...]:
    """Each token with the two padded forms the tests below look for.

    Built once per query rather than once per comparison: a search compares
    every token against every candidate, and three string builds per
    comparison is most of what that would cost.
    """
    return tuple((token, f" {token} ", f" {token}") for token in tokens)


def match_kind(padded: str, needle: Needle) -> int:
    """How *needle* matches *padded* — text with a space at each end.

    ``WORD`` for a whole word, ``PREFIX`` for the start of one, ``INNER`` for
    anywhere else, ``NONE`` for not at all.
    """
    token, as_word, as_prefix = needle
    if as_word in padded:
        return WORD
    if as_prefix in padded:
        return PREFIX
    if len(token) >= INNER_MIN and token in padded:
        return INNER
    return NONE


def track_key(entry: Any, wanted: Sequence[Needle], query: str, bucket: int = 0) -> Optional[tuple]:
    """The sort key for *entry* against a query, or ``None`` if it does not match.

    Smaller sorts first. The shape is the same in every tier so keys compare
    without ever reaching a mixed-type pair::

        (tier, k1, k2, k3, album, position, play_bucket, date, title, id)

    What ``k1``–``k3`` mean depends on what made the track an answer, because
    the same tie-break is not evidence everywhere. Where the *title* matched
    they are: more whole words than beginnings of words, then fewer version
    qualifiers, then the shorter title — which is what puts the original ahead
    of its remix. Where only the *artist* matched the title is not evidence of
    anything, so they are: the artist named exactly, then the lead credit ahead
    of a feature. Where the *album* matched, the album's own running order.

    ``play_bucket`` is the reserved slot for listening history. It is 0 for
    every track until there is history to read, and it stays below every
    textual signal when there is.

    Then newest release first with unknown dates last, then title, then id —
    so the order is the same every time it is asked for.
    """
    title_p = entry.title_p
    in_title = [match_kind(title_p, needle) for needle in wanted]
    tail = (bucket, -entry.date, entry.title, entry.id)

    if min(in_title) >= PREFIX:
        if query == entry.core or query == entry.title:
            tier = TIER_EXACT
        elif entry.title.startswith(query):
            tier = TIER_TITLE_PREFIX
        else:
            tier = TIER_TITLE_WORDS
        return (tier, -in_title.count(WORD), entry.qualifiers, len(entry.core), "", 0) + tail

    artists_p = entry.artists_p
    if _is_artist_and_title(entry, query):
        return (TIER_EXACT, -len(wanted), entry.qualifiers, len(entry.core), "", 0) + tail

    words = 0
    used_title = used_artist = used_album = used_genre = used_inner = False
    for kind, needle in zip(in_title, wanted):
        if kind >= PREFIX:
            used_title = True
        else:
            in_artist = match_kind(artists_p, needle)
            if in_artist >= PREFIX:
                used_artist, kind = True, in_artist
            else:
                in_album = match_kind(entry.albums_p, needle)
                if in_album >= PREFIX:
                    used_album, kind = True, in_album
                else:
                    in_genre = match_kind(entry.genres_p, needle)
                    if in_genre >= PREFIX:
                        used_genre, kind = True, in_genre
                    elif (kind == INNER or in_artist == INNER or in_album == INNER
                            or (len(needle[0]) >= SQUASHED_MIN and needle[0] in entry.squashed)):
                        used_inner, kind = True, INNER
                    elif in_genre == INNER:
                        used_genre = used_inner = True
                        kind = INNER
                    else:
                        return None
        if kind == WORD:
            words += 1

    if used_genre:
        tier = TIER_GENRE
    elif used_inner:
        tier = TIER_INNER
    elif used_album:
        return (TIER_ALBUM, -words, 0, 0, entry.album_key, entry.album_position) + tail
    elif used_title:
        tier = TIER_TITLE_AND_ARTIST
    else:
        return (TIER_ARTIST, 0 if query in entry.artists else 1,
                _credit_position(entry, wanted), 0, "", 0) + tail
    return (tier, -words, entry.qualifiers, len(entry.core), "", 0) + tail


def _is_artist_and_title(entry: Any, query: str) -> bool:
    """Whether *query* is the title with an artist's name on one end, and no more.

    ``skrillex kyoto`` and ``kyoto skrillex`` both name one recording exactly;
    that is as good an answer as typing the title alone.
    """
    core = entry.core
    if not core:
        return False
    if query.startswith(core + " "):
        rest = query[len(core) + 1:]
    elif query.endswith(" " + core):
        rest = query[:-len(core) - 1]
    else:
        return False
    return all(f" {word} " in entry.artists_p for word in rest.split())


def _credit_position(entry: Any, wanted: Sequence[Needle]) -> int:
    """Where the first artist the query names sits in the track's credits."""
    for position, name in enumerate(entry.artists):
        padded = f" {name} "
        if any(needle[2] in padded for needle in wanted):
            return position
    return len(entry.artists)


def name_key(entry: Any, wanted: Sequence[Needle], query: str) -> Optional[tuple]:
    """The sort key for an artist, album or playlist name, or ``None``.

    Four bands — the name exactly, the name starting with the query, every
    word present, a word matched only inside another — and then catalogue
    size: between two names matched equally well, the one with more of the
    library behind it is the likelier answer.
    """
    folded = entry.folded
    if folded == query:
        band = 0
    elif folded.startswith(query):
        band = 1
    else:
        band = 2
        padded = entry.padded
        for needle in wanted:
            kind = match_kind(padded, needle)
            if kind >= PREFIX:
                continue
            if kind == INNER or (
                len(needle[0]) >= SQUASHED_MIN and needle[0] in entry.squashed
            ):
                band = 3
                continue
            return None
    return (band, -entry.count, folded, entry.id)


def rank_names(entries: Iterable[Any], query: str) -> list[Any]:
    """*entries* whose name answers the folded *query*, best first.

    For anything with ``folded``, ``padded``, ``squashed``, ``count`` and
    ``id`` — which is what `app.search.index.NameEntry` is, and why the
    Search page and the editors' pickers cannot disagree about what a name
    matches.
    """
    wanted = needles(query.split())
    if not wanted:
        return []
    keyed = []
    for entry in entries:
        key = name_key(entry, wanted, query)
        if key is not None:
            keyed.append((key, entry))
    keyed.sort(key=lambda pair: pair[0])
    return [entry for _key, entry in keyed]


# ----------------------------------------------------------------------
# Approximate matching
# ----------------------------------------------------------------------

def edit_budget(word: str) -> int:
    """How many slips a word of this length is allowed. Short words get none.

    One for four to seven letters, two from eight. Below four a single edit
    turns most words into most other words, and "approximately `the`" is not
    a question anybody is asking.
    """
    if len(word) < 4:
        return 0
    return 1 if len(word) < 8 else 2


def within(a: str, b: str, budget: int) -> bool:
    """Whether *a* becomes *b* in at most *budget* edits.

    Damerau–Levenshtein — a swapped pair counts once, because ``beleive`` is
    one mistake and not two — and it gives up on a row as soon as nothing in
    it can still come in under the budget.
    """
    if abs(len(a) - len(b)) > budget:
        return False
    before: list[int] = []
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i] + [0] * len(b)
        low = i
        for j, cb in enumerate(b, 1):
            cost = min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + (ca != cb),
            )
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cost = min(cost, before[j - 2] + 1)
            current[j] = cost
            if cost < low:
                low = cost
        if low > budget:
            return False
        before, previous = previous, current
    return previous[-1] <= budget


def closest_words(word: str, vocabulary: Iterable[str]) -> list[str]:
    """The library's own words that *word* is probably a misspelling of.

    Nearest first — one slip before two — and then shortest, then
    alphabetical, so the correction offered is the same one every time.
    """
    budget = edit_budget(word)
    if budget == 0:
        return []
    found = []
    for candidate in vocabulary:
        if candidate == word or abs(len(candidate) - len(word)) > budget:
            continue
        if budget > 1 and within(word, candidate, 1):
            found.append((1, len(candidate), candidate))
        elif within(word, candidate, budget):
            found.append((budget, len(candidate), candidate))
    found.sort()
    return [candidate for _distance, _length, candidate in found]
