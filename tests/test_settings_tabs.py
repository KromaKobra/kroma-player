"""The Settings page's seven tabs, and the three things QML will not tell you about.

Settings was one column of ten sections. It is seven tabs now, one file each under
``gui/views/settings/``, with the content gliding sideways as you move
between them. Splitting a page into tabs invites three mistakes, and none of
them is an error in QML — each leaves a window that loads clean and behaves
wrong, which is why they are asked about here rather than left to
``test_nocturne_loads``.

**The first is putting the tabs behind a Loader.** It is the obvious way to make
a tab lazy, and it silently costs three things: a tab's scroll position, the
``Connections`` declared inside it — ``PluginsTab`` listens for
``pluginsVM.error_occurred``, and an install that fails after its dialog has
closed must still be said on the tab it was started from — and the import
switch's reachability, which ``test_import_clear`` depends on. Laziness is
bought elsewhere: each tab hangs its backend refresh off its own ``active``, so
no tab asks the backend anything until it is looked at.

**The second is a control that owns its own index.** The settings tab bar
reports clicks and draws the index supplied by the view. If someone later adds ``root.currentIndex = index`` to its
``onClicked``, nothing errors — the bar goes on looking right when clicked, and
the restored-preference path quietly stops working. So the click is raised here
without the click, and the index has to come back around through the view to
arrive.

**The third is hiding a tab's sections while a search has them.** The search moves
every tab's sections into one column of results and back. A column that was itself
hidden while it was away comes back blank, with every property as it should be.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SETTINGS_VIEW_INDEX = 5

TAB_OBJECT_NAMES = (
    "appearanceTab",
    "playbackTab",
    "backingTab",
    "libraryTab",
    "pluginsTab",
    "systemTab",
    "aboutTab",
)


@pytest.fixture(scope="module")
def gui(qt_app, tmp_path_factory):
    """The real window over a throwaway vault."""
    from PySide6.QtQml import QQmlApplicationEngine

    from nocturne_shell import load_window
    from app.artwork.cover_provider import CoverImageProvider
    from app.artwork.local_art_provider import LocalArtImageProvider
    from app.gui.nocturne import gui_root
    from app.main import CONTEXT_PROPERTIES, _register_qml_types
    from app.utils.library_paths import set_library_root

    vault = tmp_path_factory.mktemp("vault") / "venomvault"
    (vault / ".data").mkdir(parents=True)
    set_library_root(vault)

    from app.bootstrap import create_service_registry

    registry = create_service_registry()
    _register_qml_types(registry)

    directory = gui_root()
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    engine.addImageProvider(
        "cover", CoverImageProvider(registry.get_service("cover_store"))
    )
    engine.addImageProvider("localart", LocalArtImageProvider())
    context = engine.rootContext()
    for qml_name, service in CONTEXT_PROPERTIES.items():
        context.setContextProperty(qml_name, registry.get_service(service))
    load_window(engine, directory)

    roots = engine.rootObjects()
    assert roots, "the GUI failed to load"
    qt_app.processEvents()

    yield roots[0], qt_app
    # Nothing any of these tests opened had a broken binding.
    assert warnings == []

    del engine


def _tab_bar(window):
    from PySide6.QtCore import QObject

    bar = window.findChild(QObject, "settingsTabBar")
    assert bar is not None, "the settings tab bar is gone or renamed"
    return bar


def _go(window, qt_app, index):
    """Change tabs the way a click does.

    Not ``setProperty("currentIndex", …)``: that writes through the metaobject
    without disturbing the QML binding, so the bar shows the new number for a
    moment and nothing downstream ever hears about it. The click is a signal,
    and the signal is what the view is listening to.
    """
    _tab_bar(window).selected.emit(index)
    _settle(qt_app)


def _settle(qt_app, timeout_ms=2000):
    """Pump until the glide has finished.

    ``x`` is under a Behavior, so reading it straight after the switch catches
    a page mid-flight — somewhere between where it was and where it is going,
    which is every value the assertions care about and a few they do not.
    """
    import time

    from PySide6.QtCore import QObject

    started = time.monotonic()
    deadline = started + timeout_ms / 1000.0
    # Longer than the glide itself, so "nothing moved between two polls" cannot
    # be answered before anything has had the chance to start moving.
    floor = started + 0.4

    previous = None
    while time.monotonic() < deadline:
        qt_app.processEvents()
        windows = qt_app.topLevelWindows()
        if not windows:
            return
        current = tuple(
            (windows[0].findChild(QObject, name) or QObject()).property("x")
            for name in TAB_OBJECT_NAMES
        )
        if current == previous and time.monotonic() > floor:
            return
        previous = current
        time.sleep(0.02)


def test_every_tab_is_built_whether_or_not_it_is_the_one_showing(gui):
    """No Loaders. A tab that does not exist cannot hear a signal or glide in."""
    from PySide6.QtCore import QObject

    window, _ = gui

    for name in TAB_OBJECT_NAMES:
        assert window.findChild(QObject, name) is not None, (
            f"{name} was not built — a Loader would also cost this tab its "
            "scroll position and any Connections declared inside it"
        )


def test_exactly_one_tab_reports_itself_current(gui):
    """`index === currentIndex` decides everything: which page is up, which way
    the others wait, and which one takes the wheel. A comparison against the
    wrong property is not an error — it just leaves the page blank."""
    from PySide6.QtCore import QObject

    window, qt_app = gui

    for wanted in range(len(TAB_OBJECT_NAMES)):
        _go(window, qt_app, wanted)

        current = [
            name
            for name in TAB_OBJECT_NAMES
            if window.findChild(QObject, name).property("current")
        ]
        assert current == [TAB_OBJECT_NAMES[wanted]], (
            f"with tab {wanted} selected, {current} reported themselves current"
        )


def test_every_tab_draws_on_screen(gui):
    """With Settings itself showing, which is when a tab asks the backend for what
    it lists. The fixture holds that no binding failed on the way."""
    from PySide6.QtCore import QObject, Q_ARG, QMetaObject, Qt

    window, qt_app = gui
    assert QMetaObject.invokeMethod(window, "go", Qt.DirectConnection, Q_ARG("QVariant", SETTINGS_VIEW_INDEX))

    for index, name in enumerate(TAB_OBJECT_NAMES):
        _go(window, qt_app, index)
        tab = window.findChild(QObject, name)
        assert tab.property("visible") and tab.property("width") > 0, name


def test_the_waiting_tabs_sit_on_the_side_they_live_on(gui):
    """The spatial cue. A tab left of the one showing waits off the left edge and
    one to its right waits off the right, so moving right always brings the new
    page in from the right — without anything having to remember which way the
    last move went, and still correct for a tab restored at startup."""
    from PySide6.QtCore import QObject

    window, qt_app = gui

    _go(window, qt_app, 3)

    resting = [
        window.findChild(QObject, name).property("x") for name in TAB_OBJECT_NAMES
    ]

    assert all(x < 0 for x in resting[:3]), (
        f"tabs left of the current one should wait off the left edge: {resting}"
    )
    assert resting[3] == 0, f"the current tab should be at rest: {resting}"
    assert all(x > 0 for x in resting[4:]), (
        f"tabs right of the current one should wait off the right edge: {resting}"
    )


def test_the_tab_bar_does_not_own_its_own_index(gui):
    """NavRail's rule, not Pill's: report the click, draw what you are handed.

    Raised as the signal rather than as a click, so the only thing that can move
    the bar is the view pushing the new index back down. A bar that set its own
    index would pass a click test and fail this one.
    """
    window, qt_app = gui
    bar = _tab_bar(window)

    _go(window, qt_app, 0)
    assert bar.property("currentIndex") == 0

    bar.selected.emit(4)
    _settle(qt_app)

    assert bar.property("currentIndex") == 4, (
        "the view never pushed the new index back down — either the handler is "
        "under the wrong name, or the bar is writing its own index and the "
        "view's binding has been destroyed"
    )


def _search(window, app, text):
    """Type a search, and return the settings and sections left on the page."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    window.findChild(QObject, "settingsSearch").setProperty("text", text)
    app.processEvents()
    return {
        item.property("label"): item
        for item in window.findChild(QObject, "settingsResults").findChildren(QQuickItem)
        + [i for name in TAB_OBJECT_NAMES for i in window.findChild(QObject, name).findChildren(QQuickItem)]
        if item.property("searchResult") is not None and item.property("shown")
    }


@pytest.fixture
def settings(gui):
    """Settings on screen with no search, and left that way."""
    from PySide6.QtCore import QObject, Q_ARG, QMetaObject, Qt

    window, app = gui
    assert QMetaObject.invokeMethod(window, "go", Qt.DirectConnection, Q_ARG("QVariant", SETTINGS_VIEW_INDEX))
    _go(window, app, 0)
    yield window, app
    window.findChild(QObject, "settingsSearch").setProperty("text", "")
    _go(window, app, 0)


def test_a_search_shows_the_settings_themselves_from_any_tab(settings):
    """Not a list of links to them: what is found is changed where it was found."""
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine

    window, app = settings
    view = window.findChild(QObject, "settingsView")
    found = _search(window, app, "history")

    assert {"Listening history", "Keep listening history", "History length"} <= set(found)
    assert "Theme" not in found
    assert view.property("currentTab") == 0, "searching is not going to another tab"
    assert _tab_bar(window).property("currentIndex") == -1

    toggle = window.findChild(QObject, "historyEnabled")
    assert found["Keep listening history"] is toggle and toggle.isVisible()
    activity = QQmlEngine.contextForObject(window).contextProperty("activityVM")
    before = activity.enabled
    try:
        toggle.toggled.emit(not before)
        app.processEvents()
        assert activity.enabled is not before
        assert toggle.property("checked") is not before
        assert toggle.isVisible(), "changing a setting is no reason for it to leave the results"
    finally:
        activity.enabled = before


def test_listening_history_says_what_it_records_and_what_clearing_leaves(settings):
    window, app = settings
    found = _search(window, app, "history")
    recorded = found["Keep listening history"].property("info")
    for part in ("What you play", "What Home suggests", "open and in use", "playlists", "search for is not saved"):
        assert part in recorded, part
    assert "Favorites and Suggest less stay" in found["Clear history"].property("info")


@pytest.mark.parametrize("name", ["playerLayoutSetting", "playerSeekBarSetting"])
def test_every_choice_for_the_player_can_be_read(settings, name):
    from PySide6.QtCore import QObject

    window, app = settings
    width = window.width()
    row = window.findChild(QObject, name)
    options = [str(option) for option in _list(row.property("options"))]
    try:
        for size in (width, window.minimumWidth()):
            window.setWidth(size)
            _settle(app)
            labels = [i for i in _below(row) if i.property("text") in options
                      and i.property("truncated") is not None]
            assert {i.property("text") for i in labels} == set(options)
            assert not [i.property("text") for i in labels
                        if i.property("truncated") or i.property("contentWidth") > i.width() + 0.5]
    finally:
        window.setWidth(width)
        _settle(app)


def test_the_arc_is_set_where_there_can_be_one(settings):
    """Only Deck has one, and how far it curves only matters while it is on."""
    window, app = settings
    found = _search(window, app, "player panel")
    layout, arc, amount = (found[name] for name in ("Layout", "Arc", "Arc size"))
    seen = lambda: (arc.property("shown"), amount.property("shown"))  # noqa: E731
    try:
        assert seen() == (True, True)
        arc.toggled.emit(False)
        assert seen() == (True, False)
        arc.toggled.emit(True)
        for index, shown in ((1, False), (2, False), (0, True)):
            layout.selected.emit(index)
            app.processEvents()
            assert seen() == (shown, shown)
            assert found["Compact"].property("shown"), "for every layout"
    finally:
        arc.toggled.emit(True)
        layout.selected.emit(0)
        app.processEvents()


def test_the_arc_slider_has_five_stops_and_ctrl_lets_go_of_them(settings):
    from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest

    window, app = settings
    row = _search(window, app, "arc size")["Arc size"]
    _settle(app)
    slider, = (i for i in _below(row) if i.metaObject().indexOfProperty("stepSize") >= 0)
    got = []
    row.committed.connect(got.append)

    def mouse(kind, part, ctrl):
        at = slider.mapToScene(QPointF(slider.width() * part, slider.height() / 2))
        held = Qt.LeftButton if kind != QEvent.MouseButtonRelease else Qt.NoButton
        QCoreApplication.sendEvent(window, QMouseEvent(
            kind, at, window.mapToGlobal(at), Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton, held,
            Qt.ControlModifier if ctrl else Qt.NoModifier))
        app.processEvents()

    def drag(ctrl):
        got.clear()
        mouse(QEvent.MouseButtonPress, 0.01, ctrl)
        for i in range(101):
            mouse(QEvent.MouseMove, i / 100, ctrl)
        mouse(QEvent.MouseButtonRelease, 1, ctrl)
        return sorted(set(got))

    try:
        assert row.property("value") == 60
        assert drag(False) == [20, 40, 60, 80, 100]
        fine = drag(True)
        assert len(fine) > 80 and (fine[0], fine[-1]) == (20, 100)
        assert max(b - a for a, b in zip(fine, fine[1:])) < 1.5

        # In the middle of one drag, too.
        mouse(QEvent.MouseButtonPress, 0.5, False)
        assert row.property("value") == 60
        for part in (0.56, 0.57):
            mouse(QEvent.MouseMove, part, True)
        assert 63 < row.property("value") < 67
        mouse(QEvent.MouseMove, 0.58, False)
        mouse(QEvent.MouseMove, 0.58, False)
        assert row.property("value") == 60
        for part in (0.62, 0.63):
            mouse(QEvent.MouseMove, part, True)
        held = row.property("value")
        mouse(QEvent.MouseButtonRelease, 0.63, True)
        assert held == row.property("value") and 67 < held < 73

        # The arrow keys: from stop to stop, and with Ctrl in small steps.
        slider.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(window, Qt.Key_Right)
        assert row.property("value") in (80, 100) and row.property("value") > held
        QTest.keyClick(window, Qt.Key_Right, Qt.ControlModifier) if row.property("value") < 100 else None
        before = row.property("value")
        QTest.keyClick(window, Qt.Key_Left, Qt.ControlModifier)
        assert 0 < before - row.property("value") <= 2
        QTest.keyClick(window, Qt.Key_Left)
        assert row.property("value") in (20, 40, 60, 80)
    finally:
        row.committed.emit(60)
        app.processEvents()


def test_the_player_takes_the_covers_colours_with_one_switch(settings):
    window, app = settings
    assert "Cover colors" in _search(window, app, "color"), "however it is spelled"
    assert {"Fallback color", "Cover colors"} <= set(_search(window, app, "colour")), "the other spelling still finds them"
    toggle = _search(window, app, "album art")["Cover colors"]
    assert toggle.property("checked") is False
    for on in (True, False):
        toggle.toggled.emit(on)
        app.processEvents()
        assert toggle.property("checked") is on


def test_bars_without_ffmpeg_say_why_there_are_none(settings, monkeypatch):
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine

    from app.viewmodels import loudness_view_model

    window, app = settings
    loudness = QQmlEngine.contextForObject(window).contextProperty("loudnessVM")
    choice, note = (window.findChild(QObject, name) for name in ("playerSeekBarSetting", "barsNeedFfmpeg"))
    monkeypatch.setattr(loudness_view_model, "ffmpeg_path", lambda: None)
    try:
        assert not note.isVisible()
        choice.selected.emit(2)
        app.processEvents()
        assert note.isVisible() and choice.property("currentIndex") == 2
        assert "Bars need ffmpeg" in note.property("text")
        choice.selected.emit(1)
        app.processEvents()
        assert not note.isVisible()
        monkeypatch.setattr(loudness_view_model, "ffmpeg_path", lambda: "ffmpeg")
        choice.selected.emit(2)
        app.processEvents()
        assert loudness.available and not note.isVisible()
    finally:
        choice.selected.emit(0)
        app.processEvents()


def test_volume_leveling_is_switched_on_and_says_what_it_is_doing(settings, monkeypatch):
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine

    from app.viewmodels import volume_leveling_view_model as module

    window, app = settings
    leveling = QQmlEngine.contextForObject(window).contextProperty("levelingVM")
    switch, target = (window.findChild(QObject, name) for name in ("volumeLeveling", "volumeLevelingTarget"))
    monkeypatch.setattr(module, "ffmpeg_path", lambda: None)
    # On its own tab: an item inside one that is not open is never enabled.
    _go(window, app, TAB_OBJECT_NAMES.index("playbackTab"))
    try:
        assert switch.property("checked") is False and target.property("enabled") is False
        switch.toggled.emit(True)
        app.processEvents()
        assert leveling.enabled and switch.property("checked") is True and target.property("enabled") is True
        assert switch.property("description") == ""
        leveling._survey()
        app.processEvents()
        assert "needs ffmpeg" in switch.property("description")
        monkeypatch.setattr(module, "ffmpeg_path", lambda: "ffmpeg")
        leveling._can_measure()
        leveling._running = set(range(1234))
        leveling.remainingChanged.emit()
        app.processEvents()
        assert switch.property("description").endswith("songs left")
        assert "234" in switch.property("description")
        target.committed.emit(-18)
        app.processEvents()
        assert leveling.targetLufs == -18 and target.property("value") == -18
    finally:
        leveling._running = set()
        leveling.targetLufs = -14
        switch.toggled.emit(False)
        _go(window, app, 0)


def _list(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def _below(item):
    for child in item.childItems():
        yield child
        yield from _below(child)


def test_the_queue_is_remembered_or_not_with_one_switch(settings):
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine

    window, app = settings
    toggle = _search(window, app, "remember queue")["Remember the queue"]
    assert toggle is window.findChild(QObject, "rememberQueue") and toggle.property("checked")
    player = QQmlEngine.contextForObject(window).contextProperty("playerVM")
    try:
        toggle.toggled.emit(False)
        app.processEvents()
        assert player.rememberQueue is False and toggle.property("checked") is False
    finally:
        player.rememberQueue = True
    app.processEvents()
    assert toggle.property("checked") is True


def test_autoplay_has_a_switch_here_too(settings):
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine

    window, app = settings
    toggle = _search(window, app, "similar")["Autoplay"]
    assert toggle is window.findChild(QObject, "autoplay") and not toggle.property("checked")
    player = QQmlEngine.contextForObject(window).contextProperty("playerVM")
    try:
        toggle.toggled.emit(True)
        app.processEvents()
        assert player.autoplay is True and toggle.property("checked") is True
    finally:
        player.autoplay = False
    app.processEvents()
    assert toggle.property("checked") is False


def test_leaning_toward_what_is_liked_can_be_turned_off(settings):
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine

    window, app = settings
    toggle = _search(window, app, "shuffle")["Lean toward music you like"]
    assert toggle is window.findChild(QObject, "adaptive") and toggle.property("checked")
    for part in ("Autoplay", "every song once", "private session", "listening history is off"):
        assert part in toggle.property("info"), part
    player = QQmlEngine.contextForObject(window).contextProperty("playerVM")
    try:
        toggle.toggled.emit(False)
        app.processEvents()
        assert player.adaptive is False and toggle.property("checked") is False
    finally:
        player.adaptive = True
    app.processEvents()
    assert toggle.property("checked") is True


def test_a_search_marks_what_was_typed(settings):
    from PySide6.QtQuick import QQuickItem

    window, app = settings
    setting = _search(window, app, "histo length")["History length"]
    texts = [i.property("text") for i in setting.findChildren(QQuickItem) if i.property("plain") == "History length"]
    assert len(texts) == 1
    assert texts[0].count("background-color") == 2
    assert ">Histo</span>ry " in texts[0] and ">length</span>" in texts[0]


def test_enter_goes_to_the_first_setting_found(settings):
    from PySide6.QtCore import QObject

    window, app = settings
    found = _search(window, app, "history length")
    window.findChild(QObject, "settingsSearch").accepted.emit()
    app.processEvents()
    focused = window.activeFocusItem()
    while focused is not None and focused is not found["History length"]:
        focused = focused.parentItem()
    assert focused is not None


def test_a_synonym_finds_a_setting_and_nothing_found_says_so(settings):
    from PySide6.QtCore import QObject

    window, app = settings
    empty = window.findChild(QObject, "settingsNoMatch")
    assert "Output device" in _search(window, app, "HEADPHONES")
    assert not empty.isVisible()
    assert _search(window, app, "no-setting-has-this-name") == {}
    assert empty.isVisible() and "no-setting-has-this-name" in empty.property("text")


@pytest.mark.parametrize("query", ["package", "rescan", "gui api", "interface api"])
def test_search_offers_nothing_about_swapping_the_interface(settings, query):
    assert _search(*settings, query) == {}


def test_choosing_a_tab_ends_the_search(settings):
    from PySide6.QtCore import QObject

    window, app = settings
    _search(window, app, "history")
    _go(window, app, 3)
    assert window.findChild(QObject, "settingsSearch").property("text") == ""
    assert window.findChild(QObject, "settingsView").property("currentTab") == 3
    assert window.findChild(QObject, "libraryTab").isVisible()
    assert not window.findChild(QObject, "settingsResults").isVisible()


def _drawn(window, tab):
    """How many pixels of `tab` are not its background. Every other one is read."""
    from PySide6.QtCore import QPointF

    at = tab.mapToScene(QPointF(0, 0)).toPoint()
    image = window.grabWindow()
    ratio = image.devicePixelRatio()
    left, top = int(at.x() * ratio), int(at.y() * ratio)
    right = min(image.width(), left + int(tab.width() * ratio)) - 20
    bottom = min(image.height(), top + int(tab.height() * ratio)) - 100
    background = image.pixelColor(right, bottom).lightness()
    return sum(
        abs(image.pixelColor(x, y).lightness() - background) > 25
        for x in range(left, right, 2) for y in range(top, bottom, 2)
    )


def test_every_tab_is_drawn_again_after_a_search(settings):
    """The sections go to the results and back. A column that was itself hidden
    over there comes back with every property right and nothing on the screen, so
    the screen is what gets asked. One search that matches nothing hides them all."""
    from PySide6.QtCore import QObject

    window, app = settings
    before = []
    for index, name in enumerate(TAB_OBJECT_NAMES):
        _go(window, app, index)
        before.append(_drawn(window, window.findChild(QObject, name)))
    assert min(before) > 200, before

    _search(window, app, "no-setting-has-this-name")
    window.grabWindow()
    for index, name in enumerate(TAB_OBJECT_NAMES):
        _go(window, app, index)
        after = _drawn(window, window.findChild(QObject, name))
        assert after > before[index] * 0.8, f"{name} drew {after} pixels, and {before[index]} before the search"


def test_a_tab_is_where_it_was_scrolled_to_after_a_search(settings):
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    window, app = settings
    _go(window, app, 1)
    tab = window.findChild(QObject, "playbackTab")
    flick = next(i for i in tab.childItems() if i.metaObject().indexOfProperty("contentY") >= 0)
    height = window.height()
    try:
        window.setHeight(560)
        _settle(app)
        assert flick.property("contentHeight") > flick.height() + 60
        flick.setProperty("contentY", 60)
        _search(window, app, "theme")
        # A frame lays the page out without what the search hid, which is less than
        # a screenful. Coming back must not scroll to fit that.
        window.grabWindow()
        _search(window, app, "")
        _settle(app)
        assert flick.property("contentY") == 60
    finally:
        flick.setProperty("contentY", 0)
        window.setHeight(height)
        app.processEvents()


def test_narrow_settings_keep_every_category(gui):
    from PySide6.QtCore import QObject

    from PySide6.QtCore import Q_ARG, QMetaObject, Qt

    window, app = gui
    # On screen: a hidden page holds its size (see SizeWhileVisible), so the
    # narrow layout is only there to inspect once Settings is showing.
    assert QMetaObject.invokeMethod(
        window, "go", Qt.DirectConnection, Q_ARG("QVariant", SETTINGS_VIEW_INDEX)
    )
    original_width = window.width()
    window.setWidth(940)
    _go(window, app, 1)
    bar = _tab_bar(window)
    assert bar.property("compact")
    assert bar.property("tabs").toVariant() == [
        "Appearance", "Playback", "Backing", "Library", "Plugins", "System", "About"
    ]
    window.setWidth(original_width)
    app.processEvents()


def test_diagnostics_controls_are_wired_to_backend(gui):
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlEngine
    window, qt_app = gui
    toggle = window.findChild(QObject, 'diagnosticsEnabledToggle')
    copy = window.findChild(QObject, 'copyDiagnosticReportButton')
    clear = window.findChild(QObject, 'clearDiagnosticsButton')
    assert toggle is not None and copy is not None and clear is not None
    activity = QQmlEngine.contextForObject(window).contextProperty('activityVM')
    previous = activity.diagnosticsEnabled
    try:
        toggle.toggled.emit(not previous)
        qt_app.processEvents()
        assert activity.diagnosticsEnabled is (not previous)
        assert toggle.property('checked') is (not previous)
    finally:
        activity.diagnosticsEnabled = previous
