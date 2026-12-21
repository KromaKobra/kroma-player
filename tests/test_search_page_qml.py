"""The Search page, loaded for real: the box always searches the library.

That sentence is the page's whole contract. A plugin's track source is
somewhere a search is *taken* — by its button, or by Enter when the library
found nothing — and it has a page of its own (view 14, `SourceView`), never a
mode of the box. So: typing asks no source, wherever it is typed from; a
source is asked exactly once, by a deliberate act; typing again is the library
again; and Back steps between the two as it steps between pages.

Driven through the window's own entry points (the title bar's signals, the
page's buttons, `visitHistory`) rather than by setting the view models up by
hand, because the promise is about what a person at the keyboard gets.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from test_album_search_rows import _load, backend  # noqa: F401 (fixture)
from test_tab_navigation import _call
from test_title_bar import click, item
from tests.fakes.providers import FakeRegistry, FakeTrackSource, row


def _all(under, name):
    """Every item called *name* in the picture below *under*.

    Walked through `childItems` rather than asked of `findChild`: most of this
    page is built by Repeaters, and what a Repeater builds is a visual child of
    its row without being a QObject child of anything a `findChild` would
    reach.
    """
    found, pending = [], [under]
    while pending:
        current = pending.pop()
        if current.objectName() == name:
            found.append(current)
        pending.extend(current.childItems())
    return found


def _one(under, name):
    found = _all(under, name)
    assert found, name
    return found[0]


def _wait(condition, what, timeout_ms=4000):
    waited = 0
    while not condition():
        assert waited < timeout_ms, f"timed out waiting for {what}"
        QTest.qWait(20)
        waited += 20


SOURCE_PAGE = 14


class _Search:
    """The window, and the handful of things these tests ask of it."""

    def __init__(self, window, app, registry, warnings, source):
        self.window, self.app, self.warnings, self.source = window, app, warnings, source
        self.vm = registry.get_service("search_view_model")
        self.sources = registry.get_service("track_source_view_model")
        self.bar = item(window, "navigationTools")
        self.page = item(window, "searchView")
        self.source_page = item(window, "sourceView")

    @property
    def history(self):
        return item(self.window, "contentArea").property("history")

    def type(self, text):
        self.bar.searchEdited.emit(text)
        # The page waits a beat before asking, so a word is one search.
        _wait(lambda: self.vm.query == text, f"the library to be asked for {text!r}")
        self.laid_out()

    def laid_out(self):
        """Let the page position what it has just been given to show."""
        QTest.qWait(60)

    def open_page(self):
        _call(self.window, self.app, "go", 2)
        self.laid_out()

    def enter(self, text):
        self.bar.searchAccepted.emit(text)
        self.app.processEvents()

    def view(self):
        return self.window.property("viewIndex")

    def take_to_source(self):
        ok = QMetaObject.invokeMethod(
            self.page, "takeTo", Qt.DirectConnection, Q_ARG("QVariant", self.source.key)
        )
        assert ok, "SearchView no longer exposes takeTo()"
        self.settle()

    def settle(self):
        """Let a source's request finish, and its thread go."""
        _wait(lambda: self.sources.state != "searching", "the source to answer")
        _wait(lambda: self.sources._request_thread is None, "the request's thread to stop")
        self.app.processEvents()

    def box(self):
        return item(self.window, "globalSearchField").property("text")

    def no_binding_errors(self):
        assert not self.warnings, [w.toString() for w in self.warnings]


def _open(qt_app, backend, *, with_source=True):  # noqa: F811
    source = FakeTrackSource({
        "seven": [row("Seven Nation Army", "The White Stripes", duration=231,
                      video="vidseven001")],
    })
    sources = backend.get_service("track_source_view_model")
    if with_source:
        fake = FakeRegistry(sources=[source])
        sources._registry = fake
        fake.changed.connect(sources._on_providers_changed)
        sources._on_providers_changed()
    engine, window, warnings = _load(qt_app, backend)
    window.show()
    qt_app.processEvents()
    return engine, _Search(window, qt_app, backend, warnings, source)


@pytest.fixture
def search(qt_app, backend):  # noqa: F811
    engine, found = _open(qt_app, backend)
    yield found
    found.settle()
    found.window.close()
    del engine


@pytest.fixture
def plain(qt_app, backend):  # noqa: F811
    """The same window on a plain install: no plugin, so no source."""
    engine, found = _open(qt_app, backend, with_source=False)
    yield found
    found.window.close()
    del engine


# ---------------------------------------------------------------------------
# The box searches the library
# ---------------------------------------------------------------------------


def test_typing_searches_the_library_and_asks_no_source(search):
    search.type("seven")

    assert search.view() == 2
    assert search.vm.rowCount() > 0
    assert search.source.calls == []
    search.no_binding_errors()


def test_enter_stays_in_the_library_when_the_library_answered(search):
    search.type("seven")
    search.enter("seven")

    assert search.view() == 2, "Enter left a library that had results"
    assert search.source.calls == []


def test_enter_looks_elsewhere_only_when_the_library_has_nothing(search):
    search.enter("zzzz")
    search.settle()

    assert search.view() == SOURCE_PAGE
    assert search.source.calls == ["zzzz"]
    assert search.box() == "zzzz"
    search.no_binding_errors()


# ---------------------------------------------------------------------------
# A source is somewhere a search is taken
# ---------------------------------------------------------------------------


def test_the_source_button_takes_the_search_there_and_typing_brings_it_back(search):
    search.type("seven")

    button = _one(search.page, "searchSourceButton")
    assert "Fake Music" in button.property("text")
    click(search.window, button)
    search.settle()

    assert search.view() == SOURCE_PAGE
    assert search.sources.state == "results"
    assert search.sources.rowCount() == 1
    assert search.source.calls == ["seven"]
    # The source's page says whose it is, and how to leave.
    assert _one(search.window.contentItem(), "back-source").property("visible")

    # Any typing at all is the library again — there is no mode to be left in.
    search.type("sevens")
    assert search.view() == 2
    assert search.source.calls == ["seven"], "typing asked the source"
    search.no_binding_errors()


def test_back_and_forward_step_between_the_library_and_the_source(search):
    search.type("seven")
    search.take_to_source()
    taken = search.history.property("cursor")

    _call(search.window, search.app, "visitHistory", taken - 1)
    assert search.view() == 2
    assert search.box() == "seven"
    assert search.vm.rowCount() > 0

    _call(search.window, search.app, "visitHistory", taken)
    search.settle()
    assert search.view() == SOURCE_PAGE
    assert search.sources.state == "results"
    # Coming back to an answer already given does not ask for it again.
    assert search.source.calls == ["seven"]


def test_the_arrow_on_a_source_page_returns_to_the_same_library_search(search):
    search.type("seven")
    search.take_to_source()

    click(search.window, _one(search.window.contentItem(), "back-source"))

    assert search.view() == 2
    assert search.box() == "seven"
    assert search.vm.rowCount() > 0


def test_enter_on_a_source_page_with_nothing_new_typed_stays_there(search):
    search.type("seven")
    search.take_to_source()

    search.enter("seven")

    assert search.view() == SOURCE_PAGE
    assert search.source.calls == ["seven"]


def test_typing_from_another_page_is_the_library_even_after_a_source(search):
    """The case the old source switch got wrong: a mode left on from last time."""
    search.type("seven")
    search.take_to_source()
    _call(search.window, search.app, "go", 4)

    search.type("rush")

    assert search.view() == 2
    assert search.vm.rowCount() > 0
    assert search.source.calls == ["seven"]


def test_a_failed_source_says_so_and_leaves_the_library_alone(search):
    def refuse(query, **_kwargs):
        raise RuntimeError("Couldn't reach Fake Music.")

    search.type("seven")
    library_rows = search.vm.rowCount()
    search.source.rows = refuse
    search.take_to_source()

    assert search.sources.state == "error"
    assert _one(search.source_page, "sourceErrorMessage").property("visible")
    assert "Couldn't reach Fake Music." in search.sources.error

    click(search.window, _one(search.window.contentItem(), "back-source"))
    assert search.view() == 2 and search.vm.rowCount() == library_rows


def test_with_no_plugin_there_is_no_way_out_and_nothing_missing(plain):
    plain.type("seven")
    assert plain.vm.rowCount() > 0
    assert not _all(plain.page, "searchSourceButton")

    plain.enter("zzzz")
    assert plain.view() == 2
    assert _one(plain.page, "searchEmptyMessage").property("visible")
    assert not _all(plain.page, "searchEmptySource")
    plain.no_binding_errors()


# ---------------------------------------------------------------------------
# What the list is showing
# ---------------------------------------------------------------------------


def _visible(page, name):
    return [found for found in _all(page, name) if found.property("visible")]


def test_names_are_offered_beside_the_songs_and_as_tabs(search):
    search.type("horizon")

    assert search.vm.effectiveKind == "all"
    assert _one(search.page, "searchTopMatches").property("visible")
    assert _one(search.page, "searchKind_albums").property("visible")

    click(search.window, _one(search.page, "searchKind_albums"))
    search.laid_out()
    assert search.vm.effectiveKind == "albums"
    assert [search.vm.row_value(i, "rowKind") for i in range(search.vm.rowCount())] \
        == ["album", "album"]

    # A different search starts from every kind again; more of the same one
    # keeps the tab it was given.
    search.type("horizo")
    assert search.vm.kind == "albums"
    search.type("seven")
    assert search.vm.kind == "all"
    search.no_binding_errors()


def test_a_filter_is_a_chip_that_can_be_taken_off(search):
    search.open_page()
    assert _visible(search.page, "searchFilterChip") == []

    assert search.vm.addFilter({"field": "duration", "op": "gt", "value": "1:00"}) == ""
    search.laid_out()

    chips = _visible(search.page, "searchFilterChip")
    assert [chip.property("text") for chip in chips] == ["Length > 1:00"]
    assert search.vm.rowCount() == 3

    chips[0].removed.emit()
    search.laid_out()
    assert search.vm.filters == []
    assert _visible(search.page, "searchFilterChip") == []
    search.no_binding_errors()


def test_a_typed_shortcut_becomes_a_chip_and_leaves_the_box(search):
    search.bar.searchEdited.emit("longer:1:00 rush")
    _wait(lambda: search.vm.query == "rush", "the shortcut to be taken out of the text")

    assert search.box() == "rush"
    assert [f["field"] for f in search.vm.filters] == ["duration"]
    assert search.vm.rowCount() == 1


def test_the_filter_popup_adds_what_it_was_asked_for(search):
    search.open_page()
    click(search.window, _one(search.page, "searchFilterButton"))
    popup = search.window.findChild(QObject, "searchFilterPopup")
    _wait(lambda: popup.property("opened"), "the filter popup to open")

    # Straight to the editor for one field, as picking it from the list does.
    from PySide6.QtQml import QQmlExpression, qmlContext

    pane = search.window.findChild(QQuickItem, "filterEditorPane")
    script = QQmlExpression(
        qmlContext(pane), pane,
        'root._load(Filters.field("duration"), null);'
        'fieldA.text = "1:00"; root.textA = "1:00"; root.applyIfReady()',
    )
    script.evaluate()
    assert not script.hasError(), script.error().toString()
    search.app.processEvents()

    assert search.vm.filters == [{"field": "duration", "op": "gt", "value": 60}]
    _wait(lambda: not popup.property("visible"), "the filter popup to close")
    search.no_binding_errors()


def test_history_puts_a_search_back_whole(search):
    search.type("rush")
    assert search.vm.addFilter({"field": "duration", "op": "gt", "value": "1:00"}) == ""
    was = search.history.property("cursor")

    _call(search.window, search.app, "go", 4)
    search.vm.clearFilters()
    search.type("seven")

    _call(search.window, search.app, "visitHistory", was)
    assert search.box() == "rush"
    assert [f["field"] for f in search.vm.filters] == ["duration"]
    assert search.vm.rowCount() == 1
