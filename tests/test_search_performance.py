"""The 5k column of the search budget, held with room to spare.

The numbers come from `docs/code-analysis/scripts/bench_search.py`, which this
imports rather than duplicates; run that script for the full table. The slack
is generous on purpose, and wider again on a CI runner (see `tests/speed.py`),
so this catches a search that has become several times slower, not one that
had a bad millisecond.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from tests.speed import SLOWER_MACHINE

pytestmark = pytest.mark.speed

SLACK = 3.0 * SLOWER_MACHINE
SIZE = 5_000

_SCRIPT = Path(__file__).resolve().parents[1] / "docs" / "code-analysis" / "scripts" / "bench_search.py"


def _bench():
    # `docs/` is not part of every checkout; the guard needs the script.
    if not _SCRIPT.exists():
        pytest.skip(f"{_SCRIPT.relative_to(_SCRIPT.parents[3])} is not in this checkout")
    spec = importlib.util.spec_from_file_location("bench_search", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module", params=[False, True], ids=["no-history", "full-buckets"])
def timings(tmp_path_factory, request):
    bench = _bench()
    from app.search.library_search import LibrarySearch
    original = LibrarySearch.__init__
    def initialize(search, *args, **kwargs):
        original(search, *args, **kwargs)
        if request.param:
            search.set_play_buckets({i: -(i % 4) for i in range(1, SIZE + 1)})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(LibrarySearch, '__init__', initialize)
        return bench.BUDGET[SIZE], bench.measure(SIZE, tmp_path_factory.mktemp("bench"))


@pytest.mark.parametrize("label", [
    "index build", "query p95", "1 character p95", "filter-only", "typo fallback p95",
])
def test_the_5k_budget(timings, label):
    budget, measured = timings
    assert measured[label] <= budget[label] * SLACK, (
        f"{label}: {measured[label]:.1f} ms against a budget of {budget[label]} ms, "
        f"with {SLACK:g}x slack"
    )
