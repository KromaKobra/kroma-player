"""Text folding for search — one rule, applied to the library and to the query.

Everything search compares has been through :func:`fold` first: what is in the
library when the index is built, and what was typed when a query arrives. That
is the whole of how ``dont wake`` finds *Don’t Wake Me Up* and ``browns`` finds
*BRØWNS* — neither side is clever about the other, they are simply spelled the
same way by the time they meet.

SQLite cannot do this. Its ``lower()`` and ``LIKE`` fold ASCII only, and the
``unicode61`` tokenizer's diacritic removal stops at letters that decompose,
which ``ø``, ``æ`` and ``ß`` do not. So the fold lives here, in Python, and
the matching happens over text that has already been through it.

No Qt, no database. Given text, it answers text.
"""
from __future__ import annotations

import re
import unicodedata

# Letters that are their own code point rather than a base letter plus a mark,
# so NFKD leaves them alone. Applied after casefolding, hence lower case only.
_LETTERS = str.maketrans({
    "ø": "o", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d", "ł": "l",
    "þ": "th", "ħ": "h", "ı": "i", "ŋ": "n",
    # Deleted rather than spaced: "don't" and "dont" are one word to whoever
    # is typing it, and the library spells it with U+2019 as often as not.
    "'": None, "’": None, "‘": None, "ʼ": None, "`": None, "´": None,
    # "Skrillex & Diplo" and "skrillex and diplo" are the same credit.
    "&": " and ",
    # A word character to the regex below, a separator to everyone else.
    "_": " ",
})

_NON_WORD = re.compile(r"[^\w]+")

# Where a title stops being the song's name and starts describing the version:
# "(feat. X)", "[Remix]", " - Live". Read off the original text, before folding
# turns the brackets into spaces.
_QUALIFIER = re.compile(r"\s+[(\[]|\s+[-–—]\s+")


def fold(text: str | None) -> str:
    """*text* as search compares it: unaccented, caseless, single-spaced words."""
    if not text:
        return ""
    # Most of a library is plain ASCII, which has nothing to decompose and no
    # marks to drop. Skipping that walk is most of what building the index
    # costs, since it is the only part of the fold that goes a character at a
    # time in Python.
    if text.isascii():
        stripped = text
    else:
        decomposed = unicodedata.normalize("NFKD", text)
        stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _NON_WORD.sub(" ", stripped.casefold().translate(_LETTERS)).strip()


def tokens(text: str | None) -> list[str]:
    """The folded words of *text*, in order."""
    return fold(text).split()


def squash(folded: str) -> str:
    """*folded* with its spaces removed, so ``acdc`` can find ``ac dc``."""
    return folded.replace(" ", "")


def core_title(title: str | None) -> str:
    """The folded title without its version qualifiers.

    ``Work It Out (Pink Panda Remix) (feat. Emelie Cyréus)`` is, to someone
    typing it, a song called *Work It Out*. A title that is nothing but a
    qualifier — ``(Intro)`` — is its own core.
    """
    text = (title or "").strip()
    found = _QUALIFIER.search(text)
    core = fold(text[:found.start()]) if found else ""
    return core or fold(text)


def qualifier_count(title: str | None) -> int:
    """How many version qualifiers follow the title's core. The original has none."""
    return len(_QUALIFIER.findall((title or "").strip()))
