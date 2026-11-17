"""The filter vocabulary: what a structured condition on the library may say.

A GUI sends conditions as plain dicts::

    { field: "bpm",  op: "gt",    value: 120 }
    { field: "date", op: "gt",    value: "2024" }          // released after 2024
    { field: "artistId", op: "anyOf", value: [12, 55] }

`parse_clause` turns one into a `Clause` or says, in a sentence, why it cannot.
Clauses are **AND-ed**; the values inside one ``anyOf`` are OR-ed. There is no
grouping and no "match any" — see ``docs/architecture/03-components/search.md``
for why that is the whole of the algebra.

This module is the vocabulary and nothing else: which fields exist, which
operators each takes, what a value has to look like, and when two clauses
cannot both hold. What a clause *selects* is `TrackRepository`'s business
(`clause_expr`), and the text ones are answered on the folded index by
`LibrarySearch`. No Qt, no database.

**Unknown is not a value.** A comparison never matches a track that has no
value for the field, and ``known`` / ``unknown`` exist for every field that can
lack one — so "no BPM" is something a user asks for by name rather than
something a ``<`` quietly lets in.

**A date is a span.** Most of a real library knows a release *year* and no
more, and stores it as ``20240000``. `DateSpan` is what makes "after 2024"
mean the year 2025 onwards rather than an integer comparison against 2024,
and what lets the repository match only the tracks that are *certain* to
qualify.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# ----------------------------------------------------------------------
# Operators
# ----------------------------------------------------------------------

EQ, NE = "eq", "ne"
GT, GTE, LT, LTE = "gt", "gte", "lt", "lte"
BETWEEN = "between"
CONTAINS, NOT_CONTAINS, STARTS_WITH = "contains", "notContains", "startsWith"
ANY_OF, NONE_OF = "anyOf", "noneOf"
KNOWN, UNKNOWN = "known", "unknown"
LAST = "last"

OPERATORS: Tuple[str, ...] = (
    EQ, NE, GT, GTE, LT, LTE, BETWEEN, CONTAINS, NOT_CONTAINS, STARTS_WITH,
    ANY_OF, NONE_OF, KNOWN, UNKNOWN, LAST,
)

_COMPARISONS = (EQ, GT, GTE, LT, LTE, BETWEEN)

# ----------------------------------------------------------------------
# Fields
# ----------------------------------------------------------------------

TEXT = "text"        # one string
NAMES = "names"      # several names per track: genres
IDS = "ids"          # several library ids per track: artists, albums, playlists
NUMBER = "number"    # a whole number
SECONDS = "seconds"  # a length of time
DATE = "date"        # a yyyymmdd date, possibly partial
CHOICE = "choice"    # one of a small set of strings: the key
FLAG = "flag"        # yes or no


@dataclass(frozen=True)
class FieldSpec:
    """One filterable field: what kind of value it holds and what may be asked of it."""

    key: str
    kind: str
    ops: Tuple[str, ...]
    #: Whether a track can lack a value. Such fields offer ``known`` and
    #: ``unknown``, and a comparison on one reports what it could not compare.
    nullable: bool = False


def _spec(key: str, kind: str, ops: Sequence[str], nullable: bool = False) -> FieldSpec:
    extra = (KNOWN, UNKNOWN) if nullable else ()
    return FieldSpec(key, kind, tuple(ops) + extra, nullable)


# Keys match the field catalog (`app/library/fields.py`) wherever the field is
# one a list can also show, so a GUI has one spelling for each. The ``…Id`` and
# ``has…`` fields are filter-only: a track credits a *set* of artists and sits
# in a *set* of playlists, so there is no scalar for a column to read.
_FIELD_LIST: Tuple[FieldSpec, ...] = (
    _spec("title", TEXT, (CONTAINS, NOT_CONTAINS, STARTS_WITH, EQ)),
    _spec("artist", TEXT, (CONTAINS, NOT_CONTAINS, EQ)),
    _spec("album", TEXT, (CONTAINS, NOT_CONTAINS, EQ), nullable=True),
    _spec("genres", NAMES, (ANY_OF, NONE_OF, CONTAINS), nullable=True),
    _spec("artistId", IDS, (EQ, ANY_OF, NONE_OF)),
    _spec("albumId", IDS, (EQ, ANY_OF, NONE_OF)),
    _spec("playlistId", IDS, (EQ, ANY_OF, NONE_OF), nullable=True),
    _spec("bpm", NUMBER, _COMPARISONS, nullable=True),
    _spec("duration", SECONDS, (GT, GTE, LT, LTE, BETWEEN, EQ)),
    _spec("key", CHOICE, (EQ, ANY_OF, NONE_OF), nullable=True),
    _spec("date", DATE, _COMPARISONS, nullable=True),
    _spec("stashedDate", DATE, _COMPARISONS + (LAST,)),
    _spec("isrc", TEXT, (EQ, STARTS_WITH, CONTAINS), nullable=True),
    _spec("hasLyrics", FLAG, (EQ,)),
    _spec("hasArtwork", FLAG, (EQ,)),
)

FIELDS: Dict[str, FieldSpec] = {spec.key: spec for spec in _FIELD_LIST}

# The fields whose text operators the search answers on its folded index
# rather than in SQL, so a filter folds exactly as the search box does.
INDEXED_TEXT_FIELDS = frozenset({"title", "artist", "album"})
_TEXT_OPS = frozenset({CONTAINS, NOT_CONTAINS, STARTS_WITH, EQ})


def field_catalog() -> List[Dict[str, Any]]:
    """The fields as plain dicts for a GUI: ``{key, kind, ops, nullable}``.

    No labels and no wording. Whether ``gt`` on a date reads "after" or "later
    than" is the interface's business, like every other label.
    """
    return [
        {"key": spec.key, "kind": spec.kind, "ops": list(spec.ops), "nullable": spec.nullable}
        for spec in _FIELD_LIST
    ]


def operators_for(field_key: str) -> List[str]:
    spec = FIELDS.get(field_key)
    return list(spec.ops) if spec is not None else []


# ----------------------------------------------------------------------
# Values
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class DateSpan:
    """A year, a month or a day, as the first and last ``yyyymmdd`` it can mean.

    ``text`` is how it was written — ``2024``, ``2024-06``, ``2024-06-15`` —
    and is what a GUI is handed back, so a chip reads the way it was typed.
    """

    lo: int
    hi: int
    text: str


@dataclass(frozen=True)
class Relative:
    """"In the last *n* days" — kept relative so a saved filter stays that way."""

    n: int
    unit: str  # "days" | "weeks" | "months"


@dataclass(frozen=True)
class Clause:
    """One condition, validated. ``value`` is already in its working form:

    an ``int`` for numbers and seconds, a `DateSpan` for dates, a tuple of two
    for ``between``, a tuple of ints or folded-as-typed strings for ``anyOf`` /
    ``noneOf``, a ``bool`` for a flag, a `Relative` for ``last``, ``None`` for
    ``known`` / ``unknown``, and the string otherwise.
    """

    field: str
    op: str
    value: Any = None

    @property
    def is_indexed_text(self) -> bool:
        """Whether the search answers this on its index rather than in SQL."""
        return self.field in INDEXED_TEXT_FIELDS and self.op in _TEXT_OPS


class ClauseError(ValueError):
    """Why a raw filter cannot be a `Clause`, written for the person who typed it."""


_YEAR = re.compile(r"^(\d{4})$")
_MONTH = re.compile(r"^(\d{4})[-/.](\d{1,2})$")
_DAY = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})?$")
_CLOCK = re.compile(r"^(?:(\d+):)?(\d{1,3}):(\d{2})$")
_UNITS = {"d": "days", "day": "days", "days": "days",
          "w": "weeks", "week": "weeks", "weeks": "weeks",
          "m": "months", "month": "months", "months": "months"}

_DATE_HINT = "Use a year like 2024, or a date like 2024-06-15."


def parse_date(raw: Any) -> DateSpan:
    """``2024``, ``2024-06``, ``2024-06-15`` — or the same as an integer — as a span.

    An eight-digit integer with a zero month or day is the library's own
    partial form (``20240000``) and reads as the year or month it stands for.
    """
    text = str(raw).strip() if raw is not None and not isinstance(raw, bool) else ""
    if isinstance(raw, float) and raw == int(raw):
        text = str(int(raw))
    year = month = day = 0
    found = _YEAR.match(text)
    if found:
        year = int(found.group(1))
    else:
        found = _DAY.match(text) or _MONTH.match(text) or _COMPACT.match(text)
        if not found:
            raise ClauseError(_DATE_HINT)
        year, month = int(found.group(1)), int(found.group(2))
        day = int(found.group(3) or 0) if found.lastindex and found.lastindex >= 3 else 0
    if not 1 <= year <= 9999 or month > 12 or day > 31:
        raise ClauseError(_DATE_HINT)
    if month == 0:
        return DateSpan(year * 10000 + 101, year * 10000 + 1231, f"{year:04d}")
    if day == 0:
        base = year * 10000 + month * 100
        return DateSpan(base + 1, base + 31, f"{year:04d}-{month:02d}")
    stamp = year * 10000 + month * 100 + day
    return DateSpan(stamp, stamp, f"{year:04d}-{month:02d}-{day:02d}")


def parse_seconds(raw: Any) -> int:
    """A length of time: seconds as a number, or ``m:ss`` / ``h:mm:ss``."""
    if isinstance(raw, bool):
        raise ClauseError("Use a length like 3:30.")
    if isinstance(raw, (int, float)):
        seconds = int(raw)
    else:
        text = str(raw or "").strip()
        found = _CLOCK.match(text)
        if found:
            hours, minutes, secs = (int(part or 0) for part in found.groups())
            if secs > 59:
                raise ClauseError("Use a length like 3:30.")
            seconds = hours * 3600 + minutes * 60 + secs
        else:
            try:
                seconds = int(text)
            except ValueError:
                raise ClauseError("Use a length like 3:30.") from None
    if seconds < 0:
        raise ClauseError("A length cannot be negative.")
    return seconds


def _parse_int(raw: Any, what: str) -> int:
    if isinstance(raw, bool):
        raise ClauseError(f"{what} is a whole number.")
    if isinstance(raw, float):
        if raw != int(raw):
            raise ClauseError(f"{what} is a whole number.")
        return int(raw)
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        raise ClauseError(f"{what} is a whole number.") from None


def _parse_flag(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("1", "true", "yes"):
        return True
    if text in ("0", "false", "no"):
        return False
    raise ClauseError("Choose yes or no.")


def _parse_relative(raw: Any) -> Relative:
    if isinstance(raw, Mapping):
        n, unit = raw.get("n"), str(raw.get("unit") or "days")
    else:
        found = re.match(r"^\s*(\d+)\s*([a-zA-Z]*)\s*$", str(raw or ""))
        if not found:
            raise ClauseError("Use a span like 30 days.")
        n, unit = found.group(1), found.group(2) or "days"
    unit = _UNITS.get(unit.lower())
    count = _parse_int(n, "The span")
    if unit is None or count < 1:
        raise ClauseError("Use a span like 30 days.")
    return Relative(count, unit)


def _as_list(raw: Any) -> list:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set, frozenset)):
        return list(raw)
    if hasattr(raw, "toVariant"):
        return _as_list(raw.toVariant())
    return [raw]


def _scalar(spec: FieldSpec, raw: Any) -> Any:
    if spec.kind == NUMBER:
        value = _parse_int(raw, "BPM" if spec.key == "bpm" else "This")
        if spec.key == "bpm" and not 1 <= value <= 999:
            raise ClauseError("BPM is a whole number between 1 and 999.")
        return value
    if spec.kind == SECONDS:
        return parse_seconds(raw)
    if spec.kind == DATE:
        return parse_date(raw)
    if spec.kind == IDS:
        return _parse_int(raw, "This")
    if spec.kind == FLAG:
        return _parse_flag(raw)
    text = str(raw).strip() if raw is not None else ""
    if not text:
        raise ClauseError("Type something to look for.")
    return text


def parse_clause(raw: Any) -> Clause:
    """A raw filter dict as a `Clause`. Raises `ClauseError` with the reason."""
    if hasattr(raw, "toVariant"):
        raw = raw.toVariant()
    if isinstance(raw, Clause):
        return raw
    if not isinstance(raw, Mapping):
        raise ClauseError("That is not a filter.")
    spec = FIELDS.get(str(raw.get("field") or ""))
    if spec is None:
        raise ClauseError("That field cannot be filtered on.")
    op = str(raw.get("op") or "")
    if op not in spec.ops:
        raise ClauseError("That comparison does not apply to this field.")
    value = raw.get("value")
    if hasattr(value, "toVariant"):
        value = value.toVariant()

    if op in (KNOWN, UNKNOWN):
        return Clause(spec.key, op)
    if op == LAST:
        return Clause(spec.key, op, _parse_relative(value))
    if op == BETWEEN:
        ends = _as_list(value)
        if len(ends) != 2:
            raise ClauseError("A range needs a start and an end.")
        low, high = _scalar(spec, ends[0]), _scalar(spec, ends[1])
        if _lower_bound(low) > _upper_bound(high):
            raise ClauseError("The start of the range is after its end.")
        return Clause(spec.key, op, (low, high))
    if op in (ANY_OF, NONE_OF):
        items = []
        for item in _as_list(value):
            parsed = _scalar(spec, item) if spec.kind == IDS else str(item).strip()
            if parsed != "" and parsed not in items:
                items.append(parsed)
        if not items:
            raise ClauseError("Choose at least one.")
        return Clause(spec.key, op, tuple(items))
    return Clause(spec.key, op, _scalar(spec, value))


def parse_clauses(raws: Optional[Iterable[Any]]) -> List[Clause]:
    """Every raw filter that is a valid clause, in order. The rest are dropped.

    Lenient on purpose: this is what a list model declared in QML is run
    through, and a half-typed filter there should narrow nothing rather than
    empty the page. A caller that needs to say *why* uses `parse_clause`.
    """
    out: List[Clause] = []
    for raw in raws or ():
        try:
            out.append(parse_clause(raw))
        except ClauseError:
            continue
    return out


def clause_to_dict(clause: Clause) -> Dict[str, Any]:
    """A clause as the plain dict a GUI holds — the inverse of `parse_clause`."""
    return {"field": clause.field, "op": clause.op, "value": _plain(clause.value)}


def _plain(value: Any) -> Any:
    if isinstance(value, DateSpan):
        return value.text
    if isinstance(value, Relative):
        return {"n": value.n, "unit": value.unit}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value


# ----------------------------------------------------------------------
# Contradictions
# ----------------------------------------------------------------------

_INFINITY = float("inf")


def _lower_bound(value: Any) -> Any:
    return value.lo if isinstance(value, DateSpan) else value


def _upper_bound(value: Any) -> Any:
    return value.hi if isinstance(value, DateSpan) else value


def _range(clause: Clause) -> Optional[Tuple[float, float]]:
    """The values a comparison accepts, as an inclusive range, or ``None``."""
    value, op = clause.value, clause.op
    if op == BETWEEN:
        return _lower_bound(value[0]), _upper_bound(value[1])
    if op == EQ:
        return _lower_bound(value), _upper_bound(value)
    if op == GT:
        return _upper_bound(value) + 1, _INFINITY
    if op == GTE:
        return _lower_bound(value), _INFINITY
    if op == LT:
        return -_INFINITY, _lower_bound(value) - 1
    if op == LTE:
        return -_INFINITY, _upper_bound(value)
    return None


def _contradict(a: Clause, b: Clause) -> bool:
    spec = FIELDS[a.field]
    if {a.op, b.op} == {KNOWN, UNKNOWN}:
        return True
    # "Has no BPM" and "BPM above 120" cannot both hold; neither can "in no
    # playlist" and "in playlist X". An exclusion is the exception: absence
    # satisfies it.
    for unknown, other in ((a, b), (b, a)):
        if unknown.op == UNKNOWN and other.op not in (UNKNOWN, NONE_OF, NOT_CONTAINS, NE):
            return True

    if spec.kind in (NUMBER, SECONDS, DATE):
        first, second = _range(a), _range(b)
        if first is not None and second is not None:
            return max(first[0], second[0]) > min(first[1], second[1])
        return False

    if spec.kind == FLAG:
        return a.op == EQ and b.op == EQ and a.value != b.value

    chosen = {ANY_OF: None, EQ: None}
    if a.op in chosen and b.op in chosen:
        # Only for a field holding one value. A track can credit two artists,
        # so "by A" and "by B" is a narrower search, not an impossible one.
        if spec.kind == CHOICE:
            return not (_as_set(a) & _as_set(b))
        return False
    for wanted, refused in ((a, b), (b, a)):
        if wanted.op in chosen and refused.op == NONE_OF:
            return _as_set(wanted) <= _as_set(refused)
    return False


def _as_set(clause: Clause) -> set:
    values = clause.value if isinstance(clause.value, tuple) else (clause.value,)
    return {v.casefold() if isinstance(v, str) else v for v in values}


def find_conflicts(clauses: Sequence[Clause]) -> List[Tuple[int, int]]:
    """Pairs of clauses, by position, that no track can satisfy together.

    Only what can be *proved* from the two clauses alone — two ranges on one
    field that do not meet, a value both required and refused. A search that
    is merely empty is not a contradiction, and saying it was would send
    someone looking for a mistake they did not make.
    """
    out: List[Tuple[int, int]] = []
    for i, first in enumerate(clauses):
        for j in range(i + 1, len(clauses)):
            second = clauses[j]
            if first.field == second.field and _contradict(first, second):
                out.append((i, j))
    return out
