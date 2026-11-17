"""Typed shortcuts: ``bpm>120 year>2024`` as the filters it stands for.

Nobody has to learn this. Every filter can be built by clicking, and the
shortcuts are only another way of *entering* one: a recognised token leaves
the text and becomes the same `Clause` the filter editor would have produced.
There is no second representation to keep in step — once parsed, a shortcut is
a chip like any other, and is edited as one.

What it will convert is deliberately narrow, because the text box is first of
all for typing the names of songs:

- the word before the operator has to be a field this module knows, and
- the value has to be one that field accepts.

Anything else is left exactly as typed. *Re: Stacks* and *4:44* are titles, and
stay titles. Quoting a token — ``"bpm>120"`` — always means the text itself.

    bpm>120  bpm>=120  bpm:120  bpm:120-130
    year>2024  year:2025  year:2020..2024  released<2020
    added:30d  added>2026-01-01
    longer:5:00  shorter:2:30  duration:3:00-4:00
    artist:"daft punk"  album:discovery  title:intro  genre:house
    key:Am  key:Am,C
    has:lyrics  no:artwork  no:bpm  has:playlist

No Qt, no database.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from app.search.search_query import (
    ANY_OF,
    BETWEEN,
    CONTAINS,
    EQ,
    GT,
    GTE,
    KNOWN,
    LAST,
    LT,
    LTE,
    UNKNOWN,
    Clause,
    ClauseError,
    parse_clause,
)

# A run of non-space characters, in which a quoted stretch may hold spaces —
# so `artist:"daft punk"` is one token.
_TOKEN = re.compile(r'(?:[^\s"]+|"[^"]*"?)+')
_SHORTCUT = re.compile(r"^([A-Za-z]+)(>=|<=|:|=|>|<)(.+)$")
_RANGE = re.compile(r"^(.+?)\.\.(.+)$")
_PLAIN_RANGE = re.compile(r"^(\d+(?::\d{2})*)-(\d+(?::\d{2})*)$")
_SPAN = re.compile(r"^\d+\s*(d|w|m|days?|weeks?|months?)$", re.IGNORECASE)

_FIELDS = {
    "bpm": "bpm", "tempo": "bpm",
    "year": "date", "released": "date", "release": "date", "date": "date",
    "added": "stashedDate",
    "duration": "duration", "length": "duration",
    "artist": "artist", "album": "album", "title": "title",
    "genre": "genres", "key": "key", "isrc": "isrc",
}

_COMPARISONS = {">": GT, ">=": GTE, "<": LT, "<=": LTE}

# `has:` and `no:` — what each word asks about, and how. A flag has a yes and
# a no; everything else is a field that either holds a value or does not.
_PRESENCE = {
    "lyrics": ("hasLyrics", True), "artwork": ("hasArtwork", True),
    "cover": ("hasArtwork", True), "art": ("hasArtwork", True),
    "bpm": ("bpm", False), "tempo": ("bpm", False), "key": ("key", False),
    "genre": ("genres", False), "album": ("album", False),
    "date": ("date", False), "year": ("date", False),
    "playlist": ("playlistId", False), "isrc": ("isrc", False),
}


def _unquote(text: str) -> str:
    return text.replace('"', "")


def _range(value: str) -> Optional[Tuple[str, str]]:
    found = _RANGE.match(value) or _PLAIN_RANGE.match(value)
    return (found.group(1), found.group(2)) if found else None


def _clause(word: str, operator: str, value: str) -> Optional[Clause]:
    """The clause one ``word<op>value`` token stands for, or ``None``."""
    word = word.lower()
    value = _unquote(value).strip()
    if not value:
        return None

    if word in ("has", "no") and operator == ":":
        target = _PRESENCE.get(value.lower())
        if target is None:
            return None
        field, is_flag = target
        if is_flag:
            return parse_clause({"field": field, "op": EQ, "value": word == "has"})
        return parse_clause({"field": field, "op": KNOWN if word == "has" else UNKNOWN})

    if word in ("longer", "shorter") and operator == ":":
        return parse_clause(
            {"field": "duration", "op": GT if word == "longer" else LT, "value": value}
        )

    field = _FIELDS.get(word)
    if field is None:
        return None

    if operator in _COMPARISONS:
        if field not in ("bpm", "date", "stashedDate", "duration"):
            return None
        return parse_clause({"field": field, "op": _COMPARISONS[operator], "value": value})

    # `:` and `=` — "is", for whatever "is" means for the field.
    if field in ("artist", "album", "title"):
        return parse_clause({"field": field, "op": CONTAINS, "value": value})
    if field == "genres":
        return parse_clause({"field": field, "op": CONTAINS, "value": value})
    if field == "key":
        return parse_clause({"field": field, "op": ANY_OF, "value": value.split(",")})
    if field == "isrc":
        return parse_clause({"field": field, "op": EQ, "value": value})
    if field == "stashedDate" and _SPAN.match(value):
        return parse_clause({"field": field, "op": LAST, "value": value})
    ends = _range(value)
    if ends is not None:
        try:
            return parse_clause({"field": field, "op": BETWEEN, "value": list(ends)})
        except ClauseError:
            # `2024-06` is a month, not a range from 2024 to 06.
            pass
    return parse_clause({"field": field, "op": EQ, "value": value})


def parse(text: str, final: bool = True) -> Tuple[str, List[Clause]]:
    """Split *text* into what is still text and the clauses its shortcuts meant.

    With ``final`` false, the last token is left alone unless a space follows
    it: it is still being typed, and ``bpm>1`` should not become a filter on
    the way to ``bpm>120``.

    Returns ``(remaining text, clauses)``. With no shortcut in it, the text
    comes back unchanged.
    """
    text = text or ""
    tokens = list(_TOKEN.finditer(text))
    if not tokens:
        return text, []

    kept: List[str] = []
    clauses: List[Clause] = []
    open_ended = not final and not text[-1:].isspace()
    for position, token in enumerate(tokens):
        raw = token.group(0)
        clause: Optional[Clause] = None
        still_typing = open_ended and position == len(tokens) - 1
        if not still_typing and not raw.startswith('"') and raw.count('"') % 2 == 0:
            found = _SHORTCUT.match(raw)
            if found:
                try:
                    clause = _clause(*found.groups())
                except ClauseError:
                    clause = None
        if clause is None:
            kept.append(raw)
        else:
            clauses.append(clause)

    if not clauses:
        return text, []
    remaining = " ".join(kept)
    # Whoever is typing carries on after the space they just pressed.
    if kept and text[-1:].isspace():
        remaining += " "
    return remaining, clauses
