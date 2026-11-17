"""What a filter clause selects, as SQL over ``tracks``.

`app/search/search_query.py` says what a clause *may* say. This says what one
*means*: `clause_expr` turns a `Clause` into a boolean expression that
`TrackRepository.query_ids` ANDs onto its select.

Three rules shape every branch:

**No joins.** A clause about a relationship — artists, albums, genres,
playlists — is an ``EXISTS`` or an ``IN (subquery)``, never a join. A join
multiplies the row out once per credit and has to be collapsed again, and two
joined clauses on the same table quietly narrow each other. As subqueries each
clause is its own question: two artist clauses mean "credits both".

**Unknown never matches a comparison.** ``bpm < 100`` does not let in a track
whose tempo was never measured. `known_expr` is what "has a value" means for
each field — for tempo and dates that is "not NULL and not 0", because both
have been written as 0 by sources that had nothing to say.

**A date matches only when it is certain to.** A release date is stored as
``yyyymmdd`` with zeros for what the source did not know, so ``20240000`` is
some day in 2024. `_span` gives the first and last day a stored value can
mean, and every comparison is made against whichever end makes the answer
true for the whole span. "After 15 June 2024" therefore leaves out a track
known only to be from 2024 — and `imprecise_expr` is how the caller finds out
how many it left out, so the page can say so instead of looking wrong.

No Qt, no session: expressions in, expressions out.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

from sqlalchemy import and_, case, false, func, not_, or_, select, true

from app.models.playlist import PlaylistTrack
from app.models.track import (
    Album,
    Artist,
    Genre,
    Track,
    TrackLyrics,
    track_albums_association,
    track_artists_association,
    track_genres_association,
)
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
    NE,
    NONE_OF,
    NOT_CONTAINS,
    STARTS_WITH,
    UNKNOWN,
    Clause,
    DateSpan,
    Relative,
)

_SCALARS = {
    "title": Track.title,
    "isrc": Track.isrc,
    "key": Track.musical_key,
    "bpm": Track.bpm,
    "duration": Track.duration_seconds,
    "date": Track.release_date,
    "stashedDate": Track.created_at,
}

_ESCAPE = "\\"


def _like(text: str, *, prefix: bool = False) -> str:
    """*text* as a ``LIKE`` pattern in which ``%`` and ``_`` mean themselves."""
    escaped = (
        str(text).replace(_ESCAPE, _ESCAPE * 2).replace("%", _ESCAPE + "%").replace("_", _ESCAPE + "_")
    )
    return f"{escaped}%" if prefix else f"%{escaped}%"


def _text_match(column, op: str, value: str):
    """A text comparison on one column, or ``None`` for an operator it has not got."""
    if op in (CONTAINS, NOT_CONTAINS):
        return column.ilike(_like(value), escape=_ESCAPE)
    if op == STARTS_WITH:
        return column.ilike(_like(value, prefix=True), escape=_ESCAPE)
    if op in (EQ, NE):
        return func.lower(column) == str(value).lower()
    return None


def _today() -> date:
    # UTC, because that is the clock `Track.created_at` is stamped from.
    return datetime.utcnow().date()


def _stamp(day: date) -> int:
    return day.year * 10000 + day.month * 100 + day.day


def relative_start(value: Relative, today: Optional[date] = None) -> int:
    """The first day "the last *n* days / weeks / months" covers, as ``yyyymmdd``."""
    today = today or _today()
    if value.unit == "months":
        months = today.year * 12 + (today.month - 1) - value.n
        year, month = divmod(months, 12)
        # Clamped, so "a month before the 31st" is the last day there is.
        day = min(today.day, 28)
        return _stamp(date(year, month + 1, day))
    days = value.n * (7 if value.unit == "weeks" else 1)
    return _stamp(today - timedelta(days=days))


# ----------------------------------------------------------------------
# Dates
# ----------------------------------------------------------------------

def _span(column):
    """``(lo, hi)``: the first and last day a stored partial date can mean."""
    lo = case(
        (column % 10000 == 0, column + 101),
        (column % 100 == 0, column + 1),
        else_=column,
    )
    hi = case(
        (column % 10000 == 0, column + 1231),
        (column % 100 == 0, column + 31),
        else_=column,
    )
    return lo, hi


def _date_bounds(clause: Clause, today: Optional[date]) -> tuple[Optional[int], Optional[int]]:
    """The inclusive ``(from, until)`` a date clause accepts; ``None`` is open."""
    value, op = clause.value, clause.op
    if op == LAST:
        return relative_start(value, today), None
    if op == BETWEEN:
        return value[0].lo, value[1].hi
    if op == EQ:
        return value.lo, value.hi
    if op == GT:
        return value.hi + 1, None
    if op == GTE:
        return value.lo, None
    if op == LT:
        return None, value.lo - 1
    if op == LTE:
        return None, value.hi
    return None, None


def _date_certain(column, clause: Clause, today: Optional[date]):
    """The stored date lies wholly inside what the clause accepts."""
    start, end = _date_bounds(clause, today)
    lo, hi = _span(column)
    parts = [known_expr(clause.field)]
    if start is not None:
        parts.append(lo >= start)
    if end is not None:
        parts.append(hi <= end)
    return and_(*parts)


def _date_possible(column, clause: Clause, today: Optional[date]):
    """Some day the stored date could mean is one the clause accepts."""
    start, end = _date_bounds(clause, today)
    lo, hi = _span(column)
    parts = [known_expr(clause.field)]
    if start is not None:
        parts.append(hi >= start)
    if end is not None:
        parts.append(lo <= end)
    return and_(*parts)


# ----------------------------------------------------------------------
# Relationships
# ----------------------------------------------------------------------

def _named(field: str):
    """``(association, model, its foreign key)`` for a relationship matched by name."""
    if field == "artist":
        return track_artists_association, Artist, track_artists_association.c.artist_id
    if field == "album":
        return track_albums_association, Album, track_albums_association.c.album_id
    return track_genres_association, Genre, track_genres_association.c.genre_id


def _name_exists(field: str, condition=None):
    assoc, model, key = _named(field)
    stmt = (
        select(1)
        .select_from(assoc)
        .join(model, model.id == key)
        .where(assoc.c.track_id == Track.id)
    )
    if condition is not None:
        stmt = stmt.where(condition(model.name))
    return stmt.exists()


def _id_members(field: str, ids=None):
    """Track ids linked to any of *ids* (or to anything at all) through *field*."""
    if field == "playlistId":
        stmt = select(PlaylistTrack.track_id)
        return stmt if ids is None else stmt.where(PlaylistTrack.playlist_id.in_(ids))
    assoc, column = (
        (track_artists_association, track_artists_association.c.artist_id)
        if field == "artistId"
        else (track_albums_association, track_albums_association.c.album_id)
    )
    stmt = select(assoc.c.track_id)
    return stmt if ids is None else stmt.where(column.in_(ids))


# ----------------------------------------------------------------------
# The compiler
# ----------------------------------------------------------------------

def known_expr(field: str):
    """Whether a track has a value for *field* at all."""
    if field in ("bpm", "date"):
        column = _SCALARS[field]
        return and_(column.is_not(None), column > 0)
    if field in ("key", "isrc"):
        column = _SCALARS[field]
        return and_(column.is_not(None), column != "")
    if field in ("album", "genres"):
        return _name_exists(field)
    if field == "playlistId":
        return Track.id.in_(_id_members(field))
    return true()


def clause_expr(clause: Clause, today: Optional[date] = None):
    """The tracks *clause* selects, as a boolean expression on ``tracks``.

    *today* is only read by ``last``, and only passed by a test that needs
    "the last 30 days" to mean the same thing tomorrow.
    """
    field, op, value = clause.field, clause.op, clause.value

    if op == KNOWN:
        return known_expr(field)
    if op == UNKNOWN:
        return not_(known_expr(field))

    if field in ("date", "stashedDate"):
        return _date_certain(_SCALARS[field], clause, today)

    if field in ("bpm", "duration"):
        column = _SCALARS[field]
        compared = {
            EQ: lambda: column == value,
            GT: lambda: column > value,
            GTE: lambda: column >= value,
            LT: lambda: column < value,
            LTE: lambda: column <= value,
            BETWEEN: lambda: column.between(value[0], value[1]),
        }.get(op)
        if compared is None:
            return false()
        return and_(known_expr(field), compared())

    if field in ("title", "isrc"):
        column = _SCALARS[field]
        matched = _text_match(column, op, value)
        if matched is None:
            return false()
        if op in (NOT_CONTAINS, NE):
            return or_(column.is_(None), not_(matched))
        return matched

    if field == "key":
        lowered = func.lower(Track.musical_key)
        wanted = [str(v).lower() for v in (value if isinstance(value, tuple) else (value,))]
        if op == NONE_OF:
            return or_(not_(known_expr(field)), lowered.not_in(wanted))
        return lowered.in_(wanted)

    if field in ("artist", "album"):
        if op in (NOT_CONTAINS, NE):
            positive = CONTAINS if op == NOT_CONTAINS else EQ
            return not_(_name_exists(field, lambda name: _text_match(name, positive, value)))
        return _name_exists(field, lambda name: _text_match(name, op, value))

    if field == "genres":
        if op == CONTAINS:
            return _name_exists(field, lambda name: _text_match(name, CONTAINS, value))
        wanted = [str(v).lower() for v in value]
        matched = _name_exists(field, lambda name: func.lower(name).in_(wanted))
        return not_(matched) if op == NONE_OF else matched

    if field in ("artistId", "albumId", "playlistId"):
        ids = list(value) if isinstance(value, tuple) else [value]
        members = Track.id.in_(_id_members(field, ids))
        return not_(members) if op == NONE_OF else members

    if field == "hasLyrics":
        has = Track.id.in_(select(TrackLyrics.track_id))
        return has if value else not_(has)

    if field == "hasArtwork":
        has = and_(Track.cover_hash.is_not(None), Track.cover_hash != "")
        return has if value else not_(has)

    return false()


def unknown_expr(clause: Clause):
    """Tracks *clause* could not compare because the value is missing, or ``None``.

    ``None`` for a clause that cannot leave anything out this way: one on a
    field that always has a value, one that asks about presence itself, and
    an exclusion — which a missing value satisfies.
    """
    if clause.op in (KNOWN, UNKNOWN, NONE_OF, NOT_CONTAINS, NE):
        return None
    if clause.field not in ("bpm", "date", "key", "isrc", "genres", "album"):
        return None
    if clause.field == "album" and clause.op in (CONTAINS, EQ, STARTS_WITH):
        # "Album contains …" is a text search, not a comparison someone would
        # expect an album-less single to have been weighed in.
        return None
    return not_(known_expr(clause.field))


def imprecise_expr(clause: Clause, today: Optional[date] = None):
    """Tracks whose date is too coarse to say whether *clause* holds, or ``None``.

    A track known only to be from 2024 neither passes nor fails "after 15 June
    2024". It is left out — a filter is a hard constraint — and this is what
    counts it, so the result can say how many tracks that was.
    """
    if clause.field not in ("date", "stashedDate") or clause.op in (KNOWN, UNKNOWN):
        return None
    column = _SCALARS[clause.field]
    return and_(
        _date_possible(column, clause, today),
        not_(_date_certain(column, clause, today)),
    )


def sort_unknown_last(expression, type_name: str) -> Any:
    """An ordering term that puts rows with no value after every row with one.

    Leading the ``ORDER BY`` with this is what keeps a column of mostly-empty
    values useful in both directions: sorted by tempo, the tracks that have a
    tempo come first whether the fastest or the slowest leads.
    """
    if type_name == "string":
        return case((expression.is_(None), 1), (expression == "", 1), else_=0)
    return case((expression.is_(None), 1), (expression == 0, 1), else_=0)
