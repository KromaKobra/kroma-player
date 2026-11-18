"""A plugin's track source: asked as the plugin says, one request at a time.

These drive the real `TrackSourceViewModel` and the real `TrackSourceWorker`
against a gated `FakeTrackSource`, so "the first request is still running" is
a state the test holds open rather than a race it hopes to win. Nothing here
is about a network: how a source is asked — how short a query, how many rows a
page, whether to ask as the text changes, how long an answer is good for — is
read off the plugin's manifest, and the tests set it there.
"""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import pytest

from app.plugins.manifest import PluginManifestError, TrackSourceDecl, parse
from app.plugins.process import PluginError
from app.plugins.providers import ProviderRegistry
from app.viewmodels.track_source_view_model import TrackSourceViewModel
from tests.fakes.providers import (
    FAKE_MANIFEST,
    MANIFEST,
    FakeRegistry,
    FakeTrackSource,
    row,
)


def _songs(prefix, count):
    return [row(f"{prefix} {n}", "Someone", video=f"{prefix[:4]:x<4}{n:07d}") for n in range(count)]


class _Recording(FakeTrackSource):
    """Records every offset it is asked for; fails on the queries told to."""

    def __init__(self, *args, fail=(), fail_pages=False, decl=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.offsets = []
        self.fail = set(fail)
        self.fail_pages = fail_pages
        # What the manifest declared for this source — the asking policy.
        self.source = decl or TrackSourceDecl("search", query=True, label="Fake Music")

    def rows(self, query, *, offset=0, limit=20, should_stop=None):
        self.offsets.append((query, offset, limit))
        if query in self.fail or (self.fail_pages and offset):
            self.calls.append(query)
            raise PluginError("Couldn't reach Fake Music")
        return super().rows(query, offset=offset, limit=limit, should_stop=should_stop)


class _Owned:
    """`find_owned` for a library holding the rows named in *titles*."""

    def __init__(self, titles=None):
        self.titles = dict(titles or {})

    def find_owned(self, rows):
        return [self.titles.get(r.get("title")) for r in rows]


def _pump_until(qt_app, condition, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qt_app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    qt_app.processEvents()
    return bool(condition())


def _idle(vm):
    return vm._request_thread is None and vm._pending is None


@pytest.fixture
def make(qt_app, cache, event_bus):
    built = []

    def factory(source=None, owned=None, **registry):
        sources = [source] if source is not None else []
        vm = TrackSourceViewModel(
            FakeRegistry(sources=sources, **registry), event_bus, _Owned(owned),
            row_cache=cache,
        )
        built.append(vm)
        return vm

    yield factory
    for vm in built:
        vm.shutdown()
        _pump_until(qt_app, lambda: _idle(vm))


def _offsets(source):
    return [(query, offset) for query, offset, _limit in source.offsets]


# ----------------------------------------------------------------------
# No sources at all
# ----------------------------------------------------------------------


def test_with_no_registry_there_is_nothing(cache, event_bus):
    vm = TrackSourceViewModel(None, event_bus, _Owned(), row_cache=cache)
    assert vm.sources == [] and vm.unavailableSources == []

    vm.setSource("someone/search")
    assert vm.source == "", "a source nothing offers is refused"
    vm.query = "anything"
    vm.runSearch()
    assert vm.state == "idle"
    assert vm.rowCount() == 0


# ----------------------------------------------------------------------
# One request at a time
# ----------------------------------------------------------------------


def test_a_second_request_cancels_the_first(qt_app, make):
    gate = threading.Event()
    source = _Recording({"alpha": _songs("alpha", 3), "beta": _songs("beta", 2)}, gate=gate)
    vm = make(source)

    vm.query = "alpha"
    vm.setSource(source.key)
    assert vm.state == "searching"
    assert _pump_until(qt_app, lambda: _offsets(source) == [("alpha", 0)])

    vm.query = "beta"
    vm.runSearch()
    # The first was told to stop; the second starts only once it has.
    assert _pump_until(qt_app, lambda: _offsets(source) == [("alpha", 0), ("beta", 0)])
    gate.set()
    assert _pump_until(qt_app, lambda: vm.state == "results")

    assert vm.answeredQuery == "beta"
    assert vm.rowCount() == 2
    assert vm.sourceRow(vm.uidAt(0))["title"] == "beta 0"


def test_a_late_answer_for_an_old_token_is_dropped(qt_app, make):
    source = _Recording({"alpha": _songs("alpha", 3), "beta": _songs("beta", 2)})
    vm = make(source)
    vm.query = "alpha"
    vm.setSource(source.key)
    stale = vm._states[source.key].token
    assert _pump_until(qt_app, lambda: vm.state == "results")

    vm.query = "beta"
    vm.runSearch()
    assert _pump_until(qt_app, lambda: vm.answeredQuery == "beta" and vm.state == "results")

    vm._on_request_finished(source.key, stale, _songs("alpha", 3))
    vm._on_request_failed(source.key, stale, "too late")
    assert vm.rowCount() == 2
    assert vm.state == "results"
    assert vm.error == ""


def test_by_default_typing_asks_nothing(qt_app, make):
    source = _Recording({"alpha": _songs("alpha", 3)})
    vm = make(source)
    vm.setSource(source.key)

    vm.query = "alpha"
    assert vm.isDraft is True
    _pump_until(qt_app, lambda: False, timeout=0.1)
    assert source.offsets == []


def test_a_query_shorter_than_the_source_takes_is_not_sent(qt_app, make):
    source = _Recording({"a": _songs("a", 3)})
    vm = make(source)
    vm.query = "a"
    vm.setSource(source.key)
    vm.runSearch()

    assert vm.sources[0]["minQuery"] == 2
    assert vm.state == "idle"
    assert source.offsets == []


# ----------------------------------------------------------------------
# The policy is the plugin's
# ----------------------------------------------------------------------


def test_the_manifest_says_how_a_source_is_asked():
    raw = json.loads(json.dumps(MANIFEST))
    raw["provides"]["trackSources"][0].update(
        minQuery=1, pageSize=5, maxRows=12, cacheSeconds=0, searchAsYouType=True,
    )
    decl = parse(json.dumps(raw)).track_sources[0]
    assert (decl.min_query, decl.page_size, decl.max_rows, decl.cache_seconds,
            decl.search_as_you_type) == (1, 5, 12, 0, True)

    plain = FAKE_MANIFEST.track_sources[0]
    assert (plain.min_query, plain.page_size, plain.max_rows, plain.cache_seconds,
            plain.search_as_you_type) == (2, 20, 100, 600, False)


@pytest.mark.parametrize("field, value", [
    ("pageSize", 0), ("pageSize", "20"), ("maxRows", -1), ("minQuery", 1.5),
    ("cacheSeconds", True), ("searchAsYouType", "yes"),
])
def test_a_policy_that_makes_no_sense_is_refused_at_install(field, value):
    raw = json.loads(json.dumps(MANIFEST))
    raw["provides"]["trackSources"][0][field] = value
    with pytest.raises(PluginManifestError, match=field):
        parse(json.dumps(raw))


def test_pages_and_the_cap_come_from_the_declaration(qt_app, make):
    decl = TrackSourceDecl("search", True, "Fake", page_size=5, max_rows=12)
    source = _Recording({"many": _songs("many", 30)}, decl=decl)
    vm = make(source)
    vm.query = "many"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")
    assert vm.rowCount() == 5

    for expected in (10, 12):
        vm.loadMore()
        assert _pump_until(qt_app, lambda: vm.rowCount() == expected)
    vm.loadMore()
    _pump_until(qt_app, lambda: False, timeout=0.1)

    # The last page asks only for what the cap leaves room for.
    assert source.offsets == [("many", 0, 5), ("many", 5, 5), ("many", 10, 2)]
    assert vm.rowCount() == 12
    assert not vm.canLoadMore, "past the cap is not asked for"


def test_a_source_can_ask_to_be_asked_as_the_text_changes(qt_app, make):
    decl = TrackSourceDecl("search", True, "Fake", min_query=1, search_as_you_type=True)
    source = _Recording({"a": _songs("a", 1), "ab": _songs("ab", 2)}, decl=decl)
    vm = make(source)
    vm.setSource(source.key)

    vm.query = "a"
    assert _pump_until(qt_app, lambda: vm.answeredQuery == "a" and vm.state == "results")
    vm.query = "ab"
    assert _pump_until(qt_app, lambda: vm.answeredQuery == "ab" and vm.state == "results")
    assert vm.rowCount() == 2


def test_a_source_can_ask_never_to_be_cached(qt_app, make):
    decl = TrackSourceDecl("search", True, "Fake", cache_seconds=0)
    source = _Recording({"alpha": _songs("alpha", 3), "beta": _songs("beta", 1)}, decl=decl)
    vm = make(source)
    vm.setSource(source.key)
    for query in ("alpha", "beta", "alpha"):
        vm.query = query
        vm.runSearch()
        assert _pump_until(qt_app, lambda: vm.answeredQuery == query and vm.state == "results")
    assert [q for q, _offset in _offsets(source)] == ["alpha", "beta", "alpha"]


# ----------------------------------------------------------------------
# Failure is said
# ----------------------------------------------------------------------


def test_a_failing_source_says_so(qt_app, make):
    source = _Recording(fail={"track"})
    vm = make(source)
    vm.query = "track"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "error")
    assert vm.error == "Couldn't reach Fake Music"
    assert vm.rowCount() == 0

    vm.setSource("")
    assert vm.state == "idle" and vm.error == ""


def test_retry_asks_again(qt_app, make):
    source = _Recording({"track": _songs("track", 3)}, fail={"track"})
    vm = make(source)
    vm.query = "track"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "error")

    source.fail.clear()
    vm.retry()
    assert _pump_until(qt_app, lambda: vm.state == "results")
    assert vm.rowCount() == 3
    assert len(source.offsets) == 2


def test_nothing_found_is_empty_not_an_error(qt_app, make):
    source = _Recording()
    vm = make(source)
    vm.query = "nothing here"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "empty")
    assert vm.error == ""


# ----------------------------------------------------------------------
# Pages, and the cache
# ----------------------------------------------------------------------


def test_load_more_asks_from_where_the_rows_end(qt_app, make):
    source = _Recording({"many": _songs("many", 45)})
    vm = make(source)
    vm.query = "many"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")
    assert vm.rowCount() == 20
    assert vm.canLoadMore

    vm.loadMore()
    assert vm.isLoadingMore
    assert _pump_until(qt_app, lambda: vm.rowCount() == 40)
    vm.loadMore()
    assert _pump_until(qt_app, lambda: vm.rowCount() == 45)

    assert _offsets(source) == [("many", 0), ("many", 20), ("many", 40)]
    assert not vm.canLoadMore, "a short page is the last one"


def test_a_failed_page_keeps_the_rows_already_there(qt_app, make):
    source = _Recording({"many": _songs("many", 45)}, fail_pages=True)
    vm = make(source)
    vm.query = "many"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")

    vm.loadMore()
    assert _pump_until(qt_app, lambda: vm.loadMoreError != "")
    assert vm.state == "results"
    assert vm.rowCount() == 20
    assert not vm.isLoadingMore

    source.fail_pages = False
    vm.retry()
    assert _pump_until(qt_app, lambda: vm.rowCount() == 40)
    assert vm.loadMoreError == ""


def test_a_repeated_query_is_answered_from_the_cache(qt_app, make):
    source = _Recording({"alpha": _songs("alpha", 3), "beta": _songs("beta", 2)})
    vm = make(source)
    vm.query = "alpha"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")
    vm.query = "beta"
    vm.runSearch()
    assert _pump_until(qt_app, lambda: vm.answeredQuery == "beta" and vm.state == "results")

    vm.query = "Alpha"
    vm.runSearch()
    assert vm.state == "results", "answered at once, with no request out"
    assert vm.rowCount() == 3
    assert [q for q, _offset in _offsets(source)] == ["alpha", "beta"]


def test_an_expired_answer_is_asked_again(qt_app, make, monkeypatch):
    from app.viewmodels import track_source_view_model as module

    source = _Recording({"alpha": _songs("alpha", 3), "beta": _songs("beta", 2)})
    vm = make(source)
    vm.query = "alpha"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")

    later = time.monotonic() + source.source.cache_seconds + 1
    monkeypatch.setattr(module.time, "monotonic", lambda: later)
    vm.query = "beta"
    vm.runSearch()
    assert _pump_until(qt_app, lambda: vm.answeredQuery == "beta" and vm.state == "results")
    vm.query = "alpha"
    vm.runSearch()
    assert _pump_until(qt_app, lambda: len(source.offsets) == 3)


def test_coming_back_to_a_source_asks_nothing(qt_app, make):
    source = _Recording({"alpha": _songs("alpha", 3)})
    vm = make(source)
    vm.query = "alpha"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")

    vm.setSource("")
    vm.setSource(source.key)
    assert vm.rowCount() == 3
    assert len(source.offsets) == 1


# ----------------------------------------------------------------------
# The library, from the outside
# ----------------------------------------------------------------------


def test_rows_the_library_holds_are_marked_and_unmarked(qt_app, make, event_bus):
    source = _Recording({"alpha": _songs("alpha", 2)})
    vm = make(source, owned={"alpha 0": 42})
    vm.query = "alpha"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")
    assert [vm.row_value(i, "trackId") for i in range(2)] == [42, None]

    # Deleted from the library: still the source's row, and fetchable again.
    event_bus.emit("track.deleted", 42)
    qt_app.processEvents()
    assert vm.rowCount() == 2
    assert vm.row_value(0, "trackId") is None


# ----------------------------------------------------------------------
# A source that is there and cannot be used
# ----------------------------------------------------------------------

UNAVAILABLE = {
    "key": "test.off/search", "label": "Off Music", "plugin": "test.off",
    "pluginName": "Off", "reason": "Off needs you to agree to its terms first",
    "enabled": True, "needsConsent": True,
}


def test_an_unusable_source_is_listed_with_its_reason(qt_app, make):
    vm = make(unavailable=[UNAVAILABLE])
    assert vm.unavailableSources == [UNAVAILABLE]

    vm.query = "anything"
    vm.setSource("test.off/search")
    assert vm.source == "test.off/search"
    assert vm.state == "unavailable"
    assert vm.error == UNAVAILABLE["reason"]
    assert vm.label == "Off Music"
    assert vm._request_thread is None, "nothing was asked"


def test_the_registry_reads_unusable_sources_off_the_host():
    records = {
        "off": SimpleNamespace(id="off", manifest=FAKE_MANIFEST),
        "on": SimpleNamespace(id="on", manifest=FAKE_MANIFEST),
        "gone": SimpleNamespace(id="gone", manifest=None),
    }

    class _Host:
        def records(self):
            return list(records.values())

        def usable(self, plugin_id):
            return plugin_id == "on"

        def unusable_reason(self, plugin_id):
            return f"{plugin_id} is turned off"

        def is_enabled(self, plugin_id):
            return False

        def needs_consent(self, plugin_id):
            return False

    found = ProviderRegistry(_Host()).unavailable_track_sources()
    assert found == [{
        "key": "test.fake/search", "label": "Fake Music", "plugin": "test.fake",
        "pluginName": "Fake Source", "reason": "off is turned off",
        "enabled": False, "needsConsent": False,
    }]


def test_a_source_that_goes_away_takes_its_rows_with_it(qt_app, make):
    source = _Recording({"alpha": _songs("alpha", 3)})
    vm = make(source)
    vm.query = "alpha"
    vm.setSource(source.key)
    assert _pump_until(qt_app, lambda: vm.state == "results")

    vm._registry.set(sources=[])
    assert vm.source == ""
    assert vm.sources == []
    assert vm.rowCount() == 0


def test_source_failure_journal_drops_stale_token_and_query_echo(make, tmp_path):
    from app.activity.recorder import create_recorder
    from app.settings.activity import ActivitySettings
    from app.settings.store import SettingsStore
    import sqlite3
    vm = make(FakeTrackSource())
    source = vm.sources[0]['key']
    vm.setSource(source)
    state = vm._states[source]
    state.token = 17
    state.query = 'private source query'
    recorder = create_recorder(tmp_path/'activity.db', ActivitySettings(SettingsStore({}, {})))
    vm._activity = recorder
    try:
        vm._on_request_failed(source, 16, 'private source query')
        vm._on_request_failed(source, 17, 'private source query https://example.test')
        vm._on_request_failed(source, 17, 'duplicate')
        recorder.writer.queue.join()
        with sqlite3.connect(recorder.writer.path) as conn:
            result = conn.execute("SELECT detail FROM events WHERE kind='source.failed'").fetchall()
        assert len(result) == 1
        assert 'private source query' not in result[0][0]
        assert 'example.test' not in result[0][0]
        assert json.loads(result[0][0])['plugin_id']
    finally:
        recorder.shutdown()
