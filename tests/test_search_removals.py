"""The search rework replaced the old search; it did not sit down beside it.

Each name below belonged to something the rework removed on purpose — the
``LIKE`` queries, the ``"best"`` mode, the advanced search no GUI called, the
operator spelling that differed per caller. Bringing one back is how two
searches with different rules come to exist again, so their absence is pinned
here rather than left to review.

A walk over the files rather than ``git grep``: the tree a test runs in is not
always a checkout.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

REMOVED = (
    "quick_search_", "advanced_search", "searchMode", "text_search", '"Equals"',
    # The library search once asked plugin sources itself, as "online" search.
    "webResult", "webMode", "goOnline", "_on_web_search", "search_in_database",
)


def _sources():
    for folder in ("app", "gui"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in (".py", ".qml", ".js") and "__pycache__" not in path.parts:
                yield path


@pytest.mark.parametrize("name", REMOVED)
def test_the_old_search_is_gone(name):
    found = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in _sources()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if name in line
    ]
    assert found == [], f"{name} is back: {found}"


# The library search and the plugin-source page, and nothing else: elsewhere —
# the import list, the plugin host — the words have their own, older meanings.
SEARCH_AND_SOURCES = (
    "app/search", "app/viewmodels/search_view_model.py",
    "app/viewmodels/track_source_view_model.py", "app/plugins/source_worker.py",
    "gui/nocturne/views/search", "gui/nocturne/views/sources",
    "gui/nocturne/components/search",
)


def test_search_and_sources_do_not_assume_a_network():
    """A track source is whatever a plugin puts behind it.

    How it is asked — how often, how much, how long an answer keeps — is the
    plugin's to declare in its manifest. Code here that called a source
    "online" or its rows "web results" would be building on an assumption
    nothing guarantees, and the policy would creep back in after the word.
    """
    import re

    word = re.compile(r"\b(online|web)\b", re.IGNORECASE)
    found = []
    for entry in SEARCH_AND_SOURCES:
        root = ROOT / entry
        paths = [root] if root.is_file() else [
            p for p in root.rglob("*") if p.suffix in (".py", ".qml", ".js")
            and "__pycache__" not in p.parts
        ]
        for path in paths:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if word.search(line):
                    found.append(f"{path.relative_to(ROOT)}:{number}")
    assert found == []
