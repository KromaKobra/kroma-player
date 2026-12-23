"""Shuffle and repeat, from the player bar and from the pages that play a list.

The real window over a throwaway vault. What the two switches do to the queue is
`test_queue_rules.py`'s business. Here it is that each control reaches them, that
the bar always says which way they are set, and that using it does not take the
keyboard away from the page.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRectF, Qt, QThreadPool, qInstallMessageHandler
from PySide6.QtGui import QKeyEvent
from PySide6.QtQml import QQmlEngine, QQmlExpression
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from shiboken6 import isValid

from app.models.track import Album, Artist
from app.services.lyrics_service import SOURCE_MANUAL
from app.viewmodels import loudness_view_model
from conftest import GUI
from nocturne_shell import active
from test_album_search_rows import backend  # noqa: F401 (fixture)
from test_artwork_palette import COVERS
from test_tab_navigation import COVER, _call, _ids, _settle, app  # noqa: F401 (fixture)

QUEUE, SEARCH, LYRICS, TRACK_EDITOR = 1, 2, 0, 7


def _shown(window, name):
    found = [i for i in window.findChildren(QQuickItem, name) if i.isVisible()]
    assert len(found) == 1, f"{len(found)} of {name} on screen"
    return found[0]


def _below(item):
    for child in item.childItems():
        yield child
        yield from _below(child)


def _run(item, code):
    expression = QQmlExpression(QQmlEngine.contextForObject(item), item, code)
    value, _ = expression.evaluate()
    assert not expression.hasError(), expression.error().toString()
    return value


def _click(window, item):
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                     item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())


class Bar:
    def __init__(self, window, qt_app, registry):
        self.window, self.qt_app, self.registry = window, qt_app, registry
        self.player = registry.get_service("player_view_model")
        self.queue = registry.get_service("queue_view_model")
        self.shuffle = _shown(window, "shuffleButton")
        self.repeat = _shown(window, "repeatButton")
        self.next = _shown(window, "nextButton")

    def says(self, button):
        """What a screen reader is told, whether it is lit, and whether it has its dot."""
        dot = button.findChild(QQuickItem, "modeDot")
        assert button.property("checked") == dot.isVisible()
        assert _run(button, "Accessible.name") == button.property("tip")
        return button.property("tip"), button.property("checked")

    def key(self, *args):
        QTest.keyClick(self.window, *args)
        self.qt_app.processEvents()


@pytest.fixture
def bar(app):  # noqa: F811
    window, qt_app, registry, warnings = app
    assert active(window)
    made = Bar(window, qt_app, registry)
    made.player.playCollection([{"id": i} for i in range(1, 5)], 0, False)
    _settle(qt_app, 0.1)
    yield made
    assert not [w.toString() for w in warnings]


@pytest.fixture
def appearance(bar):
    made = _run(bar.shuffle, "Appearance")
    before = {name: made.property(name) for name in ("reducedMotion", "themeMode", "accent", "playerLayout", "playerSeekBar",
                                                   "playerArc", "playerArcAmount", "playerCompact",
                                                   "followArtwork", "playerCoverColours")}
    yield made
    for name, value in before.items():
        made.setProperty(name, value)


# In seconds, a little longer than a change of a setting takes to be all there.
MOVED = 0.42

# The layout, and whether it is compact.
LAYOUTS = [(name, compact) for name in ("deck", "edge", "inline") for compact in (False, True)]


@pytest.fixture(params=LAYOUTS, ids=lambda form: form[0] + "-compact" * form[1])
def layout(request, bar, appearance):
    """The bar in each layout and size, with nothing still moving."""
    _choose(bar, appearance, *request.param)
    return request.param[0]


def _choose(bar, appearance, layout, compact=False, arc=60):
    appearance.setProperty("playerLayout", layout)
    appearance.setProperty("playerCompact", compact)
    appearance.setProperty("playerArc", arc > 0)
    if arc:
        appearance.setProperty("playerArcAmount", arc)
    _settle(bar.qt_app, MOVED)


def _rect(item):
    return QRectF(item.mapToScene(QPointF()), item.size())


def _panel(bar):
    return _shown(bar.window, "playerPanel")


# Everything in the panel that takes the pointer or says something, but for the seek bar.
CONTROLS = ("shuffleButton", "previousButton", "playButton", "nextButton", "repeatButton", "favoriteButton",
            "backingButton", "muteButton", "volumeSlider", "playerCover", "playerText", "elapsedTime", "songLength")


def _controls(bar):
    return {name: _rect(_shown(bar.window, name)) for name in CONTROLS}


def _assert_clear(panel, places):
    for name, place in places.items():
        assert panel.contains(place), name
        for other, at in places.items():
            assert name == other or not place.intersects(at), (name, other)


def _another_player(bar, width):
    """As a window that panels were taken out into can have."""
    folder = (GUI / "components/playback").as_uri()
    return _run(_panel(bar), f'Qt.createQmlObject("import \\"{folder}\\"; PlayerBar {{ width: {width} }}", parent)')


def _close(bar, player):
    player.deleteLater()
    bar.qt_app.sendPostedEvents(None, QEvent.DeferredDelete)
    bar.qt_app.processEvents()
    assert not isValid(player)


def _on_line(bar, part, off=0):
    """The point in the window at a part of the seek bar, *off* pixels out of the line."""
    seek = _shown(bar.window, "seekBar")
    x, y = (_run(seek, f"line.at({part} * line.length).{axis} + line.at({part} * line.length).n{axis} * {off}")
            for axis in "xy")
    return seek.mapToScene(QPointF(x, y + seek.property("lineY"))).toPoint()


# ------------------------------------------------------------ the two buttons


def test_a_click_turns_shuffle_on_and_off_without_touching_the_song(bar):
    starts, resets = [], []
    bar.player.track_started.connect(lambda *_: starts.append(1))
    bar.player.current_track_changed.connect(lambda: resets.append(1))
    order = bar.queue.trackIds()
    assert bar.says(bar.shuffle) == ("Shuffle is off", False)

    _click(bar.window, bar.shuffle)
    assert bar.player.shuffle is True
    assert bar.says(bar.shuffle) == ("Shuffle is on", True)
    assert bar.queue.trackIds()[0] == order[0]
    assert sorted(bar.queue.trackIds()) == sorted(order)

    _click(bar.window, bar.shuffle)
    assert bar.player.shuffle is False
    assert bar.says(bar.shuffle) == ("Shuffle is off", False)
    assert bar.queue.trackIds() == order
    assert not starts and not resets


def test_repeat_steps_through_its_three_states(bar):
    seen = [(bar.player.repeatMode, *bar.says(bar.repeat), bar.repeat.property("iconName"))]
    for _ in range(3):
        _click(bar.window, bar.repeat)
        seen.append((bar.player.repeatMode, *bar.says(bar.repeat), bar.repeat.property("iconName")))
    assert seen == [
        ("off", "Repeat is off", False, "repeat"),
        ("all", "Repeat is on", True, "repeat"),
        ("one", "Repeating this song", True, "repeat-one"),
        ("off", "Repeat is off", False, "repeat"),
    ]


def test_the_buttons_follow_a_change_made_elsewhere(bar):
    """The media keys and the page buttons set the same switches."""
    bar.player.shuffle = True
    bar.player.repeatMode = "one"
    assert bar.says(bar.shuffle) == ("Shuffle is on", True)
    assert bar.says(bar.repeat) == ("Repeating this song", True)
    # Neither button keeps an idea of its own after being pressed.
    _click(bar.window, bar.shuffle)
    bar.player.shuffle = True
    assert bar.says(bar.shuffle) == ("Shuffle is on", True)


def test_the_desktop_and_the_bar_never_disagree(bar, monkeypatch):
    """Whoever moves a switch: the bar, a desktop widget, Windows or a page.

    The widget is taken at what it was last told, because that is all it goes by.
    """
    from random import Random
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.system import smtc
    from app.system.mpris import MprisService, MprisUnavailable

    widget = {"Shuffle": False, "LoopStatus": "None"}
    linux = MprisService(bar.player)
    linux._emit_properties_changed = lambda _, changed: widget.update(changed)
    try:
        linux.start()
    except MprisUnavailable as reason:
        pytest.skip(str(reason))
    media, controls = Mock(), Mock()
    media.MediaPlaybackAutoRepeatMode = SimpleNamespace(NONE="None", TRACK="Track", LIST="Playlist")
    monkeypatch.setattr(smtc, "_open_controls", lambda window: (media, controls))
    windows = smtc.SmtcService(bar.player, bar.queue, Mock())
    windows.start(object())

    rng = Random(6)
    album = [{"id": i} for i in range(1, 5)]
    moves = [
        lambda: _click(bar.window, bar.shuffle),
        lambda: _click(bar.window, bar.repeat),
        lambda: linux._player_adaptor.setProperty("Shuffle", rng.random() < 0.5),
        lambda: linux._player_adaptor.setProperty("LoopStatus", rng.choice(["None", "Track", "Playlist"])),
        lambda: windows._shuffle.emit(rng.random() < 0.5),
        lambda: windows._repeat.emit(rng.choice(["NONE", "TRACK", "LIST"])),
        lambda: bar.player.playCollection(album, -1, rng.choice([True, False, None])),
        bar.player.next,
    ]
    loop_status = {"Repeat is off": "None", "Repeat is on": "Playlist",
                   "Repeating this song": "Track"}
    seen = set()
    try:
        for _ in range(80):
            rng.choice(moves)()
            bar.qt_app.processEvents()
            while linux._flush_timer.isActive():
                bar.qt_app.processEvents()
            shown = bar.says(bar.shuffle)[1], loop_status[bar.says(bar.repeat)[0]]
            assert (widget["Shuffle"], widget["LoopStatus"]) == shown
            assert (controls.shuffle_enabled, controls.auto_repeat_mode) == shown
            seen.add(shown)
    finally:
        linux.stop()
        windows.stop()
    assert len(seen) == 6, "every combination came up"


def test_both_work_with_nothing_playing(bar):
    bar.player.stop_player()
    bar.queue.clearAll()
    _click(bar.window, bar.shuffle)
    _click(bar.window, bar.repeat)
    assert bar.player.shuffle and bar.player.repeatMode == "all"


def test_the_buttons_keep_clear_of_each_other_in_the_smallest_window(bar, layout):
    bar.window.resize(bar.window.minimumWidth(), bar.window.minimumHeight())
    _settle(bar.qt_app, 0.2)

    places = _controls(bar)
    order = {"inline": ["previousButton", "playButton", "nextButton", "shuffleButton", "repeatButton"]}.get(
        layout, ["shuffleButton", "previousButton", "playButton", "nextButton", "repeatButton"])
    row = [places[name] for name in order]
    assert all(a.right() <= b.left() for a, b in zip(row, row[1:]))
    _assert_clear(_rect(_panel(bar)), places)


def test_a_player_in_a_narrow_window(bar, layout, panel_colours, appearance):
    player = _another_player(bar, 320)
    before = 0
    for width in (320, 440, 600, 800, 960):
        player.setWidth(width)
        bar.qt_app.processEvents()      # A window that is made wider does not leave its player behind.
        shown = {name: player.findChild(QQuickItem, name) for name in CONTROLS}
        shown = {name: _rect(item) for name, item in shown.items() if item.isVisible()}
        _assert_clear(_rect(player), shown)
        assert len(shown) >= before and {"playerCover", "previousButton", "playButton", "nextButton"} <= set(shown)
        before = len(shown)
    assert set(shown) == set(CONTROLS)
    _close(bar, player)


def test_no_words_lie_on_the_cover(bar, layout, panel_colours, appearance):
    """It may be white. In a narrow window Deck has no place without any, so it is a picture there."""
    player = _another_player(bar, 320)
    _colour_the_panel(bar, appearance, panel_colours)
    words = [player.findChild(QQuickItem, name) for name in ("playerText", "elapsedTime", "songLength")]
    backdrop, cover = (player.findChild(QQuickItem, name) for name in ("playerBackdrop", "playerCover"))
    for width in (320, 440, 600, 800, 938, 940, 1280):
        player.setWidth(width)
        _settle(bar.qt_app, MOVED)
        spills = backdrop.property("hash") == COVER
        assert spills == (layout != "deck" or width >= 940) and spills != cover.isVisible()
        assert _run(backdrop, "mid").name() == panel_colours.panel["mid"].lower(), "the colours are there either way"
        for item in words:
            # It has faded to a quarter by here: see PlayerBackdrop.qml.
            assert not item.isVisible() or not spills or item.x() >= player.height() * 1.08, (width, item.objectName())
        button = _rect(player.findChild(QQuickItem, "coverButton"))
        assert 30 <= button.width() <= 120 and button.contains(QPointF(20, 52 if player.height() > 60 else 27) + _rect(player).topLeft())
    _close(bar, player)


# ------------------------------------------------------------ the play button


def _playback(bar, playing):
    """What the audio backend reports, whoever started or stopped it."""
    bar.player.audio_backend.playback_state_changed.emit(playing)


def _progress(play):
    return play.findChild(QQuickItem, "playGlyph").property("progress")


@pytest.fixture
def play(bar):
    return _shown(bar.window, "playButton")


def test_play_changes_shape_with_playback(bar, play):
    assert (_progress(play), play.property("tip")) == (0, "Play")
    _playback(bar, True)
    seen = []
    for _ in range(40):
        _settle(bar.qt_app, 0.02)
        seen.append(_progress(play))
    assert any(0 < value < 1 for value in seen), "it moves and does not jump"
    assert max(seen) <= 1.12
    assert seen[-1] == 1
    assert _run(play, "Accessible.name") == "Pause"
    _playback(bar, False)
    _settle(bar.qt_app, 0.8)
    assert _progress(play) == 0
    assert _run(play, "Accessible.name") == "Play"


def test_the_play_icon_is_centred(bar, play, appearance):
    """A Qt Shape sizes itself to what it draws, so centring one moves with the drawing."""
    appearance.setProperty("reducedMotion", True)
    glyph = play.findChild(QQuickItem, "playGlyph")
    for playing in (True, False):
        _playback(bar, playing)
        _settle(bar.qt_app, 0.05)
        assert (glyph.width(), glyph.height()) == (glyph.property("size"),) * 2
        middle = glyph.mapToItem(play, QPointF(glyph.width() / 2, glyph.height() / 2))
        assert (middle.x(), middle.y()) == pytest.approx((play.width() / 2, play.height() / 2), abs=0.51)


def test_the_icon_jumps_with_reduced_motion(bar, play, appearance):
    appearance.setProperty("reducedMotion", True)
    _playback(bar, True)
    assert _progress(play) == 1
    _playback(bar, False)
    assert _progress(play) == 0


def test_pressing_play_twice_quickly_ends_on_the_right_icon(bar, play):
    _playback(bar, True)
    _settle(bar.qt_app, 0.06)
    assert 0 < _progress(play) < 1
    _playback(bar, False)
    _settle(bar.qt_app, 0.8)
    assert _progress(play) == 0


def test_domes_have_no_coloured_shadow(bar, play, appearance):
    """The old mockups lit the panel under Play in the accent. The listener wants it plain."""
    code = """(function () {
        const made = background.style.rest.material
        return [made.raiseA.color, made.insetA.color, made.raiseB.color, made.insetB.color].map(String)
    })()"""
    previous = _run(bar.shuffle, "Appearance.accentKeys")
    accents = previous.toVariant() if hasattr(previous, "toVariant") else previous
    for mode, shadow in (("dark", "#73000000"), ("light", "#381e223c")):
        appearance.setProperty("themeMode", mode)
        for accent in accents:
            appearance.setProperty("accent", accent)
            for button in (play, bar.next):
                found = _run(button, code)
                found = found.toVariant() if hasattr(found, "toVariant") else found
                assert found == [shadow, "#66000000", "#00000000", "#00000000"], (mode, accent)


def test_a_press_at_the_very_edge_of_a_button_counts(bar, play):
    """The button sinks under the pointer. It must not slip out from under it."""
    asked = []
    bar.player.is_playing_changed.connect(lambda: asked.append(1))
    corner = play.mapToScene(QPointF(0, play.height() / 2)).toPoint()
    clicked = []
    play.clicked.connect(lambda: clicked.append(1))
    QTest.mousePress(bar.window, Qt.LeftButton, Qt.NoModifier, corner)
    _settle(bar.qt_app, 0.3)
    assert play.property("down") and _run(play, "background.scale") == pytest.approx(0.96)
    QTest.mouseRelease(bar.window, Qt.LeftButton, Qt.NoModifier, corner)
    _settle(bar.qt_app, 0.3)
    assert clicked and _run(play, "background.scale") == 1


# --------------------------------------------------------------- the layouts


def _watch(bar, read, seconds=MOVED):
    """What *read* gives until a change is all there, again and again."""
    found = [read()]
    for _ in range(round(seconds / 0.015)):
        _settle(bar.qt_app, 0.015)
        found.append(read())
    return found


def test_the_layout_setting(bar, appearance):
    """Chosen in settings. The panel ends at the bottom of the window all the way."""
    assert (appearance.property("playerLayout"), appearance.property("playerCompact")) == ("deck", False)
    panel, seek = _panel(bar), _shown(bar.window, "seekBar")
    assert panel.height() == 92
    heights = {("deck", False): (92, 104), ("deck", True): (66, 72), ("edge", False): (78, 84), ("edge", True): (54, 58),
               ("inline", False): (68, 76), ("inline", True): (50, 54)}

    def height():
        assert _rect(panel).bottom() == pytest.approx(bar.window.height())
        return panel.height()

    for (name, compact), (straight, wavy) in heights.items():
        appearance.setProperty("playerLayout", name)
        appearance.setProperty("playerCompact", compact)
        for look, end in (("straight", straight), ("wave", wavy), ("straight", straight), ("bars", wavy)):
            appearance.setProperty("playerSeekBar", look)
            assert _run(panel, "restingHeight") == end, "known from the start, for the window's smallest size"
            before = panel.height()
            seen = _watch(bar, height)
            assert seen[-1] == end, "whether this song has bars yet or not"
            assert end == before or any(min(before, end) < value < max(before, end) for value in seen)
        assert (seek.property("rise") > 0) == (name == "deck")


CHANGES = {"edge": ("playerLayout", "edge"), "inline": ("playerLayout", "inline"),
           "compact": ("playerCompact", True), "wave": ("playerSeekBar", "wave")}


@pytest.mark.parametrize("change", [*CHANGES, "compact edge", "compact inline"])
def test_everything_moves_to_where_it_belongs(bar, appearance, change):
    """And back. All of it is there on the way, and nothing jumps."""
    *first, last = change.split()
    key, value = CHANGES[last]
    for name in first:
        appearance.setProperty(*CHANGES[name])
    _settle(bar.qt_app, MOVED)
    seek = _shown(bar.window, "seekBar")

    def places():
        found = {name: [*rect.getRect()] for name, rect in _controls(bar).items()}
        line = _on_line(bar, 0), _on_line(bar, 1)
        return found | {"line": [line[0].x(), line[0].y(), line[1].x(), seek.property("amp")]}

    plain = appearance.property(key)
    for end in (value, plain):
        before = places()
        appearance.setProperty(key, end)
        seen = _watch(bar, places)
        after = seen[-1]
        assert before != after
        for name in before:
            for start, *way, stop in zip(before[name], *(at[name] for at in seen)):
                low, high = min(start, stop), max(start, stop)
                assert all(low - 1.5 <= value <= high + 1.5 for value in way), (name, "straight there")
                assert abs(way[0] - start) <= max(3, abs(stop - start) / 3), (name, "it starts where it was")
                assert high - low < 12 or any(low + 1 < value < high - 1 for value in way), (name, "it is seen moving")
        _settle(bar.qt_app, 0.05)
        assert places() == after, "it has arrived"


def test_a_change_of_mind_starts_where_things_are(bar, appearance):
    """Two clicks, one after the other, while everything still moves."""
    play = _shown(bar.window, "playButton")
    at = lambda: _rect(play).x()  # noqa: E731
    centre = at()
    appearance.setProperty("playerLayout", "inline")
    _settle(bar.qt_app, 0.1)
    middle = at()
    assert middle < centre - 20
    appearance.setProperty("playerLayout", "deck")
    appearance.setProperty("playerCompact", True)
    assert at() == pytest.approx(middle, abs=1), "not back at the start, nor at the end"
    _settle(bar.qt_app, MOVED)
    assert at() == pytest.approx(bar.window.width() / 2 - 19)


@pytest.mark.parametrize("change", CHANGES)
def test_a_change_is_there_at_once_with_reduced_motion(bar, appearance, change):
    appearance.setProperty("reducedMotion", True)
    appearance.setProperty(*CHANGES[change])
    bar.qt_app.processEvents()
    at_once = _controls(bar), _panel(bar).height()
    _settle(bar.qt_app, MOVED)
    assert at_once == (_controls(bar), _panel(bar).height())
    assert at_once[1] == {"edge": 78, "inline": 68, "compact": 66, "wave": 104}[change]


def test_a_window_has_one_player(bar):
    """Tests of windows with a player each find it by its part's name."""
    assert [item.objectName() for item in _below(bar.window.contentItem().parentItem() or bar.window.contentItem())
            if item.property("name") == "playerBar"] == ["playerPanel"]


def test_a_new_player_starts_where_it_belongs(bar, appearance):
    """Nothing flies in with the window."""
    _choose(bar, appearance, "inline", True)
    other = _another_player(bar, 1000)
    seen = _watch(bar, lambda: (other.height(), other.findChild(QQuickItem, "playButton").x()), 0.2)
    assert len(set(seen)) == 1 and seen[0][0] == 50
    _close(bar, other)


def test_a_line_that_gets_shorter_says_nothing_in_the_log(bar, appearance):
    """Its colours were worked out past its end for a moment."""
    seek, said = _shown(bar.window, "seekBar"), []
    seek.setProperty("dragging", True)
    before = qInstallMessageHandler(lambda kind, context, text: said.append(text))
    try:
        for part in (0.3, 0.62, 0.9):
            seek.setProperty("dragFraction", part)
            for name in ("edge", "inline", "edge", "deck"):
                appearance.setProperty("playerLayout", name)
                _settle(bar.qt_app, 0.2)
    finally:
        qInstallMessageHandler(before)
        seek.setProperty("dragging", False)
    assert not said


def test_the_arc_moves_to_what_is_set(bar, appearance):
    panel, seek = _panel(bar), _shown(bar.window, "seekBar")
    rise = lambda: seek.property("rise")  # noqa: E731
    assert rise() == pytest.approx(42 * 0.6), "the middle one of the five to begin with"

    def seen():
        found = []
        for _ in range(25):
            _settle(bar.qt_app, 0.02)
            found.append(rise())
            assert panel.height() == 92
        return found

    other = _another_player(bar, 1000)
    assert other.findChild(QQuickItem, "seekBar").property("rise") == rise(), "a new window's is there at once"
    _close(bar, other)

    appearance.setProperty("playerArcAmount", 100)
    assert any(26 < value < 41 for value in seen()) and rise() == pytest.approx(42)
    appearance.setProperty("playerArc", False)
    assert any(1 < value < 41 for value in seen()) and rise() == 0
    appearance.setProperty("playerArcAmount", 37.5)
    _settle(bar.qt_app, 0.05)
    assert rise() == 0, "it is off"
    appearance.setProperty("playerArc", True)
    assert seen()[-1] == pytest.approx(42 * 0.375)


def test_the_arc_jumps_with_reduced_motion(bar, appearance):
    appearance.setProperty("reducedMotion", True)
    appearance.setProperty("playerArcAmount", 100)
    bar.qt_app.processEvents()
    assert _shown(bar.window, "seekBar").property("rise") == pytest.approx(42)


def test_the_seek_bar_on_the_edge(bar, appearance):
    """From side to side, with its handle in the window at both ends. The page over it keeps its clicks."""
    _choose(bar, appearance, "edge")
    asked = []
    bar.player.seeked.connect(asked.append)
    panel, seek = _rect(_panel(bar)), _shown(bar.window, "seekBar")
    assert (seek.x(), seek.width()) == (0, bar.window.width())
    assert _on_line(bar, 0.5).y() == panel.top() + 1
    for off in (6, 12):
        QTest.mouseClick(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.5, off))
    assert not asked
    handle = seek.findChild(QQuickItem, "seekHandle")
    try:
        seek.setProperty("dragging", True)
        for part in (0, 0.5, 1):
            seek.setProperty("dragFraction", part)
            _settle(bar.qt_app, 0.2)
            place = handle.mapRectToScene(handle.boundingRect())
            assert 0 <= place.left() + 2 and place.right() - 2 <= bar.window.width(), part
    finally:
        seek.setProperty("dragging", False)


def test_clicking_the_line_seeks_there(bar, layout):
    asked = []
    bar.player.seeked.connect(asked.append)
    length = bar.player.duration
    assert length > 0
    for part in (0.1, 0.5, 0.9):
        for off in (0, -6, 3, -8 if layout == "edge" else 10):
            QTest.mouseClick(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, part, off))
            assert asked.pop() == pytest.approx(part * length, abs=0.01 * length), (part, off)
    assert not asked
    # The middle of the line is the middle of the window, wherever the ends are.
    middle = _on_line(bar, 0.5)
    if layout != "inline":
        assert middle.x() == pytest.approx(bar.window.width() / 2, abs=1)


def test_dragging_shows_the_time_and_seeks_once(bar, layout):
    asked = []
    bar.player.seeked.connect(asked.append)
    before = bar.player.position
    elapsed = _shown(bar.window, "elapsedTime")
    QTest.mousePress(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.2))
    for part in (0.3, 0.45, 0.6):
        QTest.mouseMove(bar.window, _on_line(bar, part, 3))
        bar.qt_app.processEvents()
    minutes, seconds = elapsed.property("text").split(":")
    assert int(minutes) * 60 + int(seconds) == pytest.approx(0.6 * bar.player.duration, abs=2)
    assert not asked and bar.player.position == before
    QTest.mouseRelease(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.6, 3))
    assert asked == [pytest.approx(0.6 * bar.player.duration, abs=0.01 * bar.player.duration)]


def test_a_drag_far_above_the_line_stays_under_the_pointer(bar, appearance):
    _choose(bar, appearance, "deck", arc=100)
    asked = []
    bar.player.seeked.connect(asked.append)
    far = _on_line(bar, 0.8) - QPoint(0, 300)
    QTest.mousePress(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.5))
    QTest.mouseMove(bar.window, far)
    QTest.mouseRelease(bar.window, Qt.LeftButton, Qt.NoModifier, far)
    assert asked == [pytest.approx(0.8 * bar.player.duration, abs=0.02 * bar.player.duration)]


def test_saving_the_song_during_a_drag_does_not_drop_it(bar):
    """As lyrics that arrive or an edit do: it is still the same song."""
    asked = []
    bar.player.seeked.connect(asked.append)
    QTest.mousePress(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.4))
    QTest.mouseMove(bar.window, _on_line(bar, 0.6))
    bar.player.event_bus.emit("track.updated", bar.player._current_track)
    bar.qt_app.processEvents()
    QTest.mouseRelease(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.6))
    assert asked == [pytest.approx(0.6 * bar.player.duration, abs=0.01 * bar.player.duration)]


def test_the_space_under_the_arc_does_not_seek(bar, appearance):
    asked = []
    bar.player.seeked.connect(asked.append)
    for arc in (60, 100):
        _choose(bar, appearance, "deck", arc=arc)
        seek, shuffle = _rect(_shown(bar.window, "seekBar")), _rect(bar.shuffle)
        between = QPointF((seek.left() + shuffle.left()) / 2 + 40, shuffle.bottom()).toPoint()
        QTest.mouseClick(bar.window, Qt.LeftButton, Qt.NoModifier, between)
        QTest.mouseClick(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.25, -14))
    assert not asked


def test_a_song_that_ends_during_a_drag_is_not_seeked(bar, layout):
    """Letting go after it used to seek in the next song, which nobody had asked for."""
    asked = []
    song = bar.player.current_track_id
    QTest.mousePress(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.4))
    QTest.mouseMove(bar.window, _on_line(bar, 0.8))
    bar.player._on_track_finished()
    bar.qt_app.processEvents()
    assert bar.player.current_track_id != song
    bar.player.seeked.connect(asked.append)
    QTest.mouseMove(bar.window, _on_line(bar, 0.9))
    QTest.mouseRelease(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.9))
    bar.qt_app.processEvents()
    assert not asked
    assert _shown(bar.window, "elapsedTime").property("text") == "0:00"


def test_nothing_playing(bar, layout):
    bar.player.stop_player()
    bar.queue.clearAll()
    _settle(bar.qt_app, 0.1)
    asked = []
    bar.player.seeked.connect(asked.append)
    seek = _shown(bar.window, "seekBar")
    assert not seek.findChild(QQuickItem, "seekHandle").isVisible()
    QTest.mouseClick(bar.window, Qt.LeftButton, Qt.NoModifier, _on_line(bar, 0.5))
    assert not asked


# --------------------------------------------------------------- the wave


@pytest.fixture
def seek(bar):
    return _shown(bar.window, "seekBar")


def test_the_seek_bar_setting(bar, appearance, seek):
    assert appearance.property("playerSeekBar") == seek.property("look") == "straight"
    appearance.setProperty("playerSeekBar", "wave")
    assert seek.property("look") == "wave"


def test_the_wave_rests(bar, appearance, seek):
    """Nothing is redrawn for a wave nobody sees moving."""
    def moving():
        bar.qt_app.processEvents()
        before = seek.property("slide")
        _settle(bar.qt_app, 0.15)
        assert (seek.property("slide") != before) == seek.property("moving")
        return seek.property("moving")

    _playback(bar, True)
    assert not moving(), "another seek bar"
    appearance.setProperty("playerSeekBar", "wave")
    assert moving()
    appearance.setProperty("reducedMotion", True)
    assert not moving() and seek.property("strength") == 1, "a wave that stands still"
    appearance.setProperty("reducedMotion", False)
    bar.window.showMinimized()
    assert not moving()
    bar.window.hide()
    assert not moving()
    bar.window.show()
    assert active(bar.window) and moving()
    _playback(bar, False)
    assert not moving()


def test_the_wave_settles_when_the_song_stops(bar, appearance, seek):
    appearance.setProperty("playerSeekBar", "wave")
    assert seek.property("strength") == 0
    for playing in (True, False):
        _playback(bar, playing)
        seen = []
        for _ in range(25):
            _settle(bar.qt_app, 0.02)
            seen.append(seek.property("strength"))
        assert any(0 < value < 1 for value in seen) and seen[-1] == playing


@pytest.mark.parametrize("name, arc", [("deck", 0), ("deck", 100), ("edge", 0)])
def test_the_wave_is_drawn_where_it_should_be(bar, appearance, seek, name, arc):
    """Its middle is one drawing that slides, and its ends are drawn anew. They have to meet."""
    _choose(bar, appearance, name, arc=arc)
    appearance.setProperty("playerSeekBar", "wave")
    appearance.setProperty("reducedMotion", True)
    _playback(bar, True)
    seek.setProperty("dragFraction", 0.7)
    seek.setProperty("dragging", True)
    try:
        for slide in (0, 6, 20):
            seek.setProperty("slide", slide)
            _settle(bar.qt_app, 0.05)
            picture = bar.window.grabWindow()
            spots = _run(seek, """Array.from({length: 60}, (_, i) => {
                const s = 3 + i / 60 * (reached - 14), p = line.at(s), out = outAt(s)
                const at = mapToItem(null, p.x + p.nx * out, lineY + p.y + p.ny * out)
                return [at.x, at.y] })""")
            spots = spots.toVariant() if hasattr(spots, "toVariant") else spots
            scale = picture.devicePixelRatio()
            for x, y in spots:
                color = picture.pixelColor(int(x * scale), int(y * scale))
                assert color.blue() > 200, (slide, x, y, color.name())
    finally:
        seek.setProperty("dragging", False)


# --------------------------------------------------------------- the bars


@pytest.fixture
def loudness(bar, appearance, monkeypatch):
    """The songs' loudness: a quiet start, and loud from there on."""
    made = bar.registry.get_service("loudness_view_model")
    monkeypatch.setattr(loudness_view_model, "measure", lambda path, cancelled: bytes([25] * 100 + [255] * 300))
    monkeypatch.setattr(made._store, "get", lambda *_: None)
    monkeypatch.setattr(made._store, "put", lambda *_: None)
    yield made
    appearance.setProperty("playerSeekBar", "straight")
    bar.qt_app.processEvents()
    made._pool.waitForDone()
    bar.qt_app.processEvents()


def _measured(bar, loudness):
    loudness._pool.waitForDone()
    bar.qt_app.processEvents()


def test_bars_are_asked_for_and_there_when_the_song_is_measured(bar, appearance, seek, loudness):
    assert not loudness.wanted and not seek.property("barred")
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    assert loudness.wanted and seek.property("look") == "bars"
    _measured(bar, loudness)
    assert seek.property("barred")
    seen = []
    for _ in range(25):
        _settle(bar.qt_app, 0.02)
        seen.append(seek.property("growth"))
    assert any(0 < value < 1 for value in seen) and seen[-1] == 1, "they grow out of the line"

    bar.player.next()
    bar.qt_app.processEvents()
    if not loudness.levels:
        assert not seek.property("barred"), "a plain line until the next song is measured"
    _measured(bar, loudness)
    assert seek.property("barred")
    appearance.setProperty("playerSeekBar", "wave")
    bar.qt_app.processEvents()
    assert not loudness.wanted and not seek.property("barred")


def _tallest(seek):
    found = _run(seek, "bars.reduce((most, bar) => Math.max(most, Math.hypot(bar[2] - bar[0], bar[3] - bar[1])), -1)")
    return float(found)


@pytest.mark.parametrize("name", ["deck", "edge", "inline"])
def test_the_bars_sink_into_the_line_before_it_takes_over(bar, appearance, seek, loudness, name):
    """The song's loudness is let go of at once. The bars have to be there still."""
    _choose(bar, appearance, name)
    line, handle, mark = (seek.findChild(QQuickItem, part) for part in ("seekLine", "seekHandle", "seekMark"))
    assert line.isVisible() and line.opacity() == 1 and handle.isVisible() and not mark.isVisible()
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    _measured(bar, loudness)
    _settle(bar.qt_app, MOVED)
    full = _tallest(seek)
    assert full > 5 and not line.isVisible() and not handle.isVisible() and mark.isVisible()

    appearance.setProperty("playerSeekBar", "straight")
    seen = _watch(bar, lambda: (_tallest(seek), line.opacity() if line.isVisible() else 0, handle.scale()))
    assert loudness.levels == []
    assert seen[0][0] == pytest.approx(full, abs=2) and seen[0][1] < 0.2, "not gone with one click"
    heights = [height for height, _, _ in seen]
    assert heights == sorted(heights, reverse=True) and any(1 < height < full - 2 for height in heights)
    assert all(b[1] >= a[1] and b[2] >= a[2] for a, b in zip(seen, seen[1:])), "the line and its handle come in for them"
    assert seen[-1] == (-1, 1, 1) and handle.isVisible() and not mark.isVisible()

    appearance.setProperty("reducedMotion", True)
    for look, bars in (("bars", True), ("wave", False)):
        appearance.setProperty("playerSeekBar", look)
        bar.qt_app.processEvents()
        _measured(bar, loudness)
        assert (seek.property("growth"), line.isVisible(), mark.isVisible()) == (bars, not bars, bars)


def test_the_wave_rises_as_the_bars_sink(bar, appearance, seek, loudness):
    """Or a row of dots, all that is left of them, lies across it."""
    _playback(bar, True)
    layer = seek.findChild(QQuickItem, "seekBars")
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    _measured(bar, loudness)
    _settle(bar.qt_app, MOVED)
    assert (seek.property("swing"), layer.opacity()) == (0, 1)
    appearance.setProperty("playerSeekBar", "wave")
    seen = _watch(bar, lambda: (seek.property("growth"), seek.property("swing"), layer.opacity() if layer.isVisible() else 0))
    assert all(swing <= 1 - growth and dots <= growth * 4 for growth, swing, dots in seen)
    assert any(0 < swing < 1 for _, swing, _ in seen) and seen[-1] == (0, 1, 0)


def test_bars_move_with_the_layout(bar, appearance, seek, loudness):
    """They stand on the line in Deck and hang from it on the edge, and turn over on the way."""
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    _measured(bar, loudness)
    _settle(bar.qt_app, MOVED)
    appearance.setProperty("playerLayout", "edge")
    seen = _watch(bar, lambda: (seek.property("hang"), seek.property("growth"), len(_run(seek, "bars.map(bar => bar[0])").toVariant())))
    assert any(0.1 < hang < 0.9 for hang, _, _ in seen) and seen[-1][0] == 1
    assert all(growth == 1 and count > 50 for _, growth, count in seen)


def test_a_second_player_that_closes_does_not_switch_the_bars_off(bar, appearance, seek, loudness):
    """As a window with a player of its own does."""
    appearance.setProperty("playerSeekBar", "bars")
    other = _another_player(bar, 960)
    _measured(bar, loudness)
    assert loudness.wanted and other.findChild(QQuickItem, "seekBar").property("barred")
    _close(bar, other)
    assert loudness.wanted and seek.property("barred")


def test_a_song_that_cannot_be_measured_has_a_plain_line(bar, appearance, seek, loudness, monkeypatch):
    monkeypatch.setattr(loudness_view_model, "measure", lambda path, cancelled: b"")
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    _measured(bar, loudness)
    assert not seek.property("barred") and appearance.property("playerSeekBar") == "bars"
    assert seek.findChild(QQuickItem, "seekHandle").isVisible()


def test_installing_ffmpeg_and_looking_again_brings_the_bars(bar, appearance, seek, loudness, monkeypatch):
    """Settings, Dependencies has a button for it. The song does not have to change."""
    monkeypatch.setattr(loudness_view_model, "ffmpeg_path", lambda: None)
    monkeypatch.setattr(loudness_view_model, "measure", lambda path, cancelled: b"")
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    _measured(bar, loudness)
    assert not loudness.available and not seek.property("barred")
    monkeypatch.setattr(loudness_view_model, "ffmpeg_path", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(loudness_view_model, "measure", lambda path, cancelled: bytes([255] * 400))
    bar.registry.get_service("dependencies_view_model").refresh()
    _measured(bar, loudness)
    assert loudness.available and seek.property("barred")


@pytest.mark.parametrize("name, arc", [("deck", 0), ("deck", 100), ("edge", 0), ("inline", 0)])
def test_the_bars_are_drawn_where_they_should_be(bar, appearance, seek, loudness, name, arc):
    appearance.setProperty("reducedMotion", True)
    _choose(bar, appearance, name, arc=arc)
    appearance.setProperty("playerSeekBar", "bars")
    bar.qt_app.processEvents()
    _measured(bar, loudness)
    seek.setProperty("dragFraction", 0.6)
    seek.setProperty("dragging", True)
    try:
        _settle(bar.qt_app, 0.1)
        picture = bar.window.grabWindow()
        scale = picture.devicePixelRatio()
        at = _run(seek, """bars.map(([x1, y1, x2, y2]) => [0.1, 0.5, 0.9].map(part => {
            const p = mapToItem(null, x1 + (x2 - x1) * part, lineY + y1 + (y2 - y1) * part); return [p.x, p.y] }))""")
        at = at.toVariant() if hasattr(at, "toVariant") else at
        assert len(at) > 40
        for i, points in enumerate(at):
            played = (i + 0.5) / len(at)
            if abs(played - 0.6) < 0.02:
                continue    # under the mark
            for x, y in points:
                color = picture.pixelColor(int(x * scale), int(y * scale))
                assert (color.blue() > 200) == (played < 0.6), (i, len(at), color.name())
                assert color.blue() > 40, "drawn at all"
        mark = seek.findChild(QQuickItem, "seekMark")
        assert mark.isVisible() and not seek.findChild(QQuickItem, "seekHandle").isVisible()
        assert _rect(_panel(bar)).adjusted(0, -1, 0, 0).contains(mark.mapRectToScene(mark.boundingRect()))
    finally:
        seek.setProperty("dragging", False)


# --------------------------------------------------------- the cover's colours


@pytest.fixture
def panel_colours(bar, appearance, monkeypatch):
    """The panel's colours, once the first song has a cover: a red disc on cream. The next has none."""
    picture = COVERS["red disc on cream"]
    monkeypatch.setattr(bar.registry.get_service("cover_store"), "get",
                        lambda key, size: picture if key == COVER else None)
    made = bar.registry.get_service("artwork_palette_view_model")
    appearance.setProperty("followArtwork", False)
    bar.qt_app.processEvents()
    assert bar.player.current_track_cover_hash == COVER and made.coverHash == ""
    yield made
    appearance.setProperty("playerCoverColours", False)
    bar.qt_app.processEvents()
    QThreadPool.globalInstance().waitForDone()
    bar.qt_app.processEvents()
    made._cache.clear()


def _colour_the_panel(bar, appearance, made):
    appearance.setProperty("playerCoverColours", True)
    QThreadPool.globalInstance().waitForDone()
    bar.qt_app.processEvents()
    assert made.panel


def _palette(item, role):
    return _run(item, f"theme.palette.{role}").name()


def test_cover_colours_do_not_need_follow_the_artwork(bar, appearance, panel_colours):
    """And the rest of the app keeps the accent that was chosen."""
    rail, panel = _shown(bar.window, "navRail"), _panel(bar)
    chosen = _palette(rail, "accent")
    assert _palette(panel, "accent") == chosen
    _colour_the_panel(bar, appearance, panel_colours)
    assert _palette(panel, "accent") == panel_colours.panel["warm"] != chosen
    assert _palette(bar.next, "accent") == panel_colours.panel["warm"], "the buttons follow"
    assert _palette(rail, "accent") == chosen
    appearance.setProperty("playerCoverColours", False)
    bar.qt_app.processEvents()
    assert _palette(panel, "accent") == chosen and panel_colours.panel == {}


def test_cover_colours_fade_in_and_out(bar, appearance, panel_colours):
    """The cover changes from a picture to the end of the panel, and the name moves over for it."""
    panel = _panel(bar)
    backdrop, cover, text = (panel.findChild(QQuickItem, name) for name in ("playerBackdrop", "playerCover", "playerText"))
    seen = lambda item: item.opacity() if item.isVisible() else 0  # noqa: E731
    def red():
        """The red in the panel's own colour, where nothing is on it. There is little in the plain panel."""
        at, picture = _rect(panel), bar.window.grabWindow()
        scale = picture.devicePixelRatio()
        return picture.pixelColor(int((at.left() + at.width() * 0.62) * scale), int((at.bottom() - 4) * scale)).red()

    look = lambda: (seen(backdrop), seen(cover), text.x(), red())  # noqa: E731
    plain = look()
    assert plain[:3] == (0, 1, 96) and plain[3] < 20
    for on in (True, False):
        before = look()
        if on:
            _colour_the_panel(bar, appearance, panel_colours)
        else:
            appearance.setProperty("playerCoverColours", False)
        way = _watch(bar, look, 0.5)
        after = way[-1]
        assert after == plain if not on else after[:3] == (1, 0, 118) and after[3] > 60
        for part, (a, b) in enumerate(zip(before, after)):
            assert any(0.05 < (value[part] - a) / (b - a) < 0.85 for value in way), (on, part)
        assert backdrop.property("hash") == (COVER if on else "")

    appearance.setProperty("reducedMotion", True)
    _colour_the_panel(bar, appearance, panel_colours)
    assert look()[:3] == (1, 0, 118)
    appearance.setProperty("playerCoverColours", False)
    bar.qt_app.processEvents()
    assert look() == plain


def test_a_song_without_a_cover_uses_the_normal_panel(bar, appearance, panel_colours):
    panel, rail = _panel(bar), _shown(bar.window, "navRail")
    _colour_the_panel(bar, appearance, panel_colours)
    warm = panel_colours.panel["warm"]
    for song, coloured in ((2, False), (1, True), (2, False)):
        bar.player.playCollection([{"id": i} for i in range(1, 5)], song - 1, False)
        assert (bar.player.current_track_cover_hash == COVER) == coloured
        QThreadPool.globalInstance().waitForDone()
        bar.qt_app.processEvents()
        assert _palette(panel, "accent") == (warm if coloured else _palette(rail, "accent"))
        _settle(bar.qt_app, MOVED)
        cover = panel.findChild(QQuickItem, "playerCover")
        backdrop = panel.findChild(QQuickItem, "playerBackdrop")
        assert (cover.isVisible(), backdrop.isVisible()) == (not coloured, coloured)


def test_cover_colours_follow_the_mode(bar, appearance, panel_colours):
    """A light panel with dark words in light mode. It was the dark one in both."""
    _colour_the_panel(bar, appearance, panel_colours)
    panel, title = _panel(bar), _shown(bar.window, "playerTitle")
    backdrop = panel.findChild(QQuickItem, "playerBackdrop")
    dark = panel_colours.panel
    for mode, colours, words in (("dark", dark, "#ffffff"), ("light", dark["light"], "#111318"), ("dark", dark, "#ffffff")):
        appearance.setProperty("themeMode", mode)
        _settle(bar.qt_app, MOVED)
        assert title.property("color").name() == words
        assert _palette(panel, "accent") == colours["warm"]
        assert [_run(backdrop, key).name() for key in ("deep", "mid", "hot")] == [colours[key] for key in ("deep", "mid", "hot")]
        at, picture = _rect(panel), bar.window.grabWindow()
        scale = picture.devicePixelRatio()
        seen = picture.pixelColor(int((at.left() + at.width() * 0.62) * scale), int((at.bottom() - 4) * scale))
        assert (seen.lightnessF() > 0.7) == (mode == "light"), seen.name()


def test_the_cover_opens_lyrics_with_and_without_its_colours(bar, appearance, panel_colours, layout):
    for coloured in (False, True):
        if coloured:
            _colour_the_panel(bar, appearance, panel_colours)
        _call(bar.window, bar.qt_app, "go", SEARCH)
        _click(bar.window, _shown(bar.window, "coverButton"))
        bar.qt_app.processEvents()
        assert bar.window.property("viewIndex") == LYRICS, coloured
        assert not _rect(_shown(bar.window, "coverButton")).intersects(_rect(_shown(bar.window, "playerText")))


def test_a_long_title_and_a_private_session(bar, layout, appearance):
    window = bar.window
    window.resize(window.minimumWidth(), window.minimumHeight())
    activity = bar.registry.get_service("activity_view_model")
    text = _shown(window, "playerText")
    title, artist = (text.findChild(QQuickItem, name) for name in ("playerTitle", "playerArtist"))
    track = bar.player._current_track
    before = track.title
    try:
        activity.privateSession = True
        track.title = "A song with a name that goes on and on and never seems to come to an end"
        bar.player.current_track_changed.emit()
        _settle(bar.qt_app, 0.2)
        assert title.property("truncated")
        private = _shown(window, "privateSessionIndicator")
        assert artist.isVisible() == (not appearance.property("playerCompact")), "there is no room for a third line"
        for line in (title, private, *([artist] if artist.isVisible() else [])):
            assert _rect(text).adjusted(-0.5, -0.5, 0.5, 0.5).contains(_rect(line))
        assert _rect(_panel(bar)).contains(_rect(text))
    finally:
        activity.privateSession = False
        track.title = before


# ------------------------------------------------------------------- the keys


def test_tab_order(bar, layout):
    """The same in every layout, though Inline draws Shuffle and Repeat elsewhere."""
    bar.shuffle.forceActiveFocus(Qt.TabFocusReason)
    seen = [bar.window.activeFocusItem().objectName()]
    for _ in range(7):
        bar.key(Qt.Key_Tab)
        seen.append(bar.window.activeFocusItem().objectName())
    # The song has no backing track, so that button cannot be pressed and is passed over.
    assert seen[:7] == ["shuffleButton", "previousButton", "playButton", "nextButton", "repeatButton",
                        "favoriteButton", "muteButton"]


def test_tab_and_space_work_the_buttons(bar):
    bar.shuffle.forceActiveFocus(Qt.TabFocusReason)
    assert bar.shuffle.property("visualFocus")
    bar.key(Qt.Key_Space)
    assert bar.player.shuffle is True
    # Shuffle, Previous, Play, Next, Repeat.
    for _ in range(4):
        bar.key(Qt.Key_Tab)
    assert bar.repeat.hasActiveFocus()
    bar.key(Qt.Key_Space)
    assert bar.player.repeatMode == "all"


def test_a_click_leaves_the_keyboard_with_the_page(bar):
    """Space has to pause after Next was clicked, and not skip again."""
    before = bar.window.activeFocusItem()
    for button in (bar.next, bar.shuffle, bar.repeat):
        _click(bar.window, button)
        assert bar.window.activeFocusItem() is before
    track, shuffle, repeat = bar.player.current_track_id, bar.player.shuffle, bar.player.repeatMode
    bar.key(Qt.Key_Space)
    assert (bar.player.current_track_id, bar.player.shuffle, bar.player.repeatMode) \
        == (track, shuffle, repeat)


def test_the_shortcuts(bar):
    bar.key(Qt.Key_S, Qt.ControlModifier)
    assert bar.player.shuffle is True
    bar.key(Qt.Key_S, Qt.ControlModifier)
    assert bar.player.shuffle is False
    for mode in ("all", "one", "off"):
        bar.key(Qt.Key_R, Qt.ControlModifier)
        assert bar.player.repeatMode == mode
    # Neither letter does anything by itself or with more held down.
    for modifiers in (Qt.NoModifier, Qt.ShiftModifier, Qt.ControlModifier | Qt.ShiftModifier):
        bar.key(Qt.Key_S, modifiers)
        bar.key(Qt.Key_R, modifiers)
    assert (bar.player.shuffle, bar.player.repeatMode) == (False, "off")


def test_holding_a_shortcut_down_is_one_press(bar):
    for key in (Qt.Key_S, Qt.Key_R):
        for repeated in (False, True, True):
            QCoreApplication.sendEvent(bar.window, QKeyEvent(
                QEvent.KeyPress, key, Qt.ControlModifier, "", repeated))
    assert (bar.player.shuffle, bar.player.repeatMode) == (True, "all")


def test_ctrl_s_is_not_shuffle_while_something_is_being_edited(bar):
    """People press it to save. Reshuffling the queue instead would be a nasty surprise."""
    window, qt_app = bar.window, bar.qt_app
    artist, album = _ids(bar.registry, Artist)[0], _ids(bar.registry, Album)[0]
    for name, entity in (("editTrack", 1), ("editArtist", artist), ("editAlbum", album)):
        _call(window, qt_app, name, entity)
        bar.key(Qt.Key_S, Qt.ControlModifier)
        assert bar.player.shuffle is False, name
        bar.key(Qt.Key_R, Qt.ControlModifier)
        assert bar.player.repeatMode == "all", name
        bar.player.repeatMode = "off"

    _call(window, qt_app, "go", LYRICS)
    lyrics = _shown(window, "lyricsEditor")
    lyrics.setProperty("editing", True)
    bar.key(Qt.Key_S, Qt.ControlModifier)
    assert bar.player.shuffle is False
    # An editor left open on a page out of sight is no reason to ignore it.
    _call(window, qt_app, "go", QUEUE)
    bar.key(Qt.Key_S, Qt.ControlModifier)
    assert bar.player.shuffle is True
    lyrics.setProperty("editing", False)


# ------------------------------------------------- Play and Shuffle on a page


@pytest.fixture(params=["songs", "album", "artist", "playlist", "search"])
def page(request, bar):
    """A page that lists songs, its two buttons, and the songs it lists."""
    window, qt_app, registry = bar.window, bar.qt_app, bar.registry
    kind = request.param
    buttons = ("heroPlay", "heroShuffle")
    if kind == "songs":
        _call(window, qt_app, "goLibrary", 0)
        buttons = ("songsPlayButton", "songsShuffleButton")
    elif kind == "album":
        _call(window, qt_app, "openAlbum", _ids(registry, Album)[0])
    elif kind == "artist":
        _call(window, qt_app, "openArtist", _ids(registry, Artist)[0])
    elif kind == "playlist":
        playlists = registry.get_service("playlist_service")
        made = playlists.create_playlist("Evening")
        playlists.add_tracks(made, [3, 1, 2])
        _call(window, qt_app, "openPlaylist", made)
    else:
        _call(window, qt_app, "go", SEARCH)
        registry.get_service("search_view_model").query = "seven lions"
        _settle(qt_app, 0.2)
        buttons = ("searchPlayAll", "searchShuffle")
    songs = _shown(window, "trackList").parentItem().property("listVM").trackIds()
    assert len(songs) >= 2 and (kind != "playlist" or songs == [3, 1, 2])
    return kind, songs, *(_shown(window, name) for name in buttons)


def test_play_and_shuffle_name_an_order_and_keep_what_was_queued(bar, page):
    kind, songs, play, shuffle = page
    manager = bar.player.queue_manager
    extra = 4
    bar.queue.appendEntries([{"id": extra}])

    _click(bar.window, shuffle)
    assert bar.player.shuffle is True
    assert bar.says(bar.shuffle) == ("Shuffle is on", True)
    entries = manager.queue_entries()
    assert sorted(e["id"] for e in entries if e.get("via") != "queued") == sorted(songs)
    assert entries[1]["id"] == extra, "added by hand, so it plays before the rest"

    _click(bar.window, play)
    assert bar.player.shuffle is False
    ids = bar.queue.trackIds()
    assert (ids[0], ids[1], ids[2:]) == (songs[0], extra, songs[1:])
    source = manager.current()["sourceType"]
    assert source == {"songs": "library"}.get(kind, kind)


def test_add_to_queue_goes_before_the_rest_of_the_album(bar):
    """Until a page's Play made a collection, there was no rest to go before."""
    window = bar.window
    _call(window, bar.qt_app, "goLibrary", 0)
    _click(window, _shown(window, "songsPlayButton"))
    ids = bar.queue.trackIds()
    bar.queue.appendEntries([{"id": ids[-1]}, {"id": ids[0]}])
    bar.queue.appendEntries([{"id": ids[1]}])
    bar.queue.insertNextEntries([{"id": ids[2]}])
    assert bar.queue.trackIds() == [ids[0], ids[2], ids[-1], ids[0], ids[1], *ids[1:]]


# ------------------------------------------------------- one song, over again


def test_a_repeating_song_leaves_its_lyrics_and_artwork_standing(bar):
    """The song loads again at its end. What is on screen has to be left alone.

    The lyrics are announced again, and it is Qt that ignores a list equal to the
    one it has. So this watches the rows themselves.
    """
    window, player = bar.window, bar.player
    bar.registry.get_service("lyrics_service").save(
        player.current_track_id, "[00:01.00]One\n[00:02.00]Two\n[00:03.00]Three", SOURCE_MANUAL)
    _call(window, bar.qt_app, "go", LYRICS)
    view = bar.registry.get_service("lyrics_view_model")
    assert list(view.synced_lines) == ["One", "Two", "Three"]

    def rows():
        editor = _shown(window, "lyricsEditor")
        lines = next(i for i in _below(editor) if i.property("timestamps") is not None)
        return [i for i in lines.property("contentItem").childItems()
                if i.property("isCurrent") is not None and i.isVisible()]

    before = rows()
    assert len(before) == 3
    for row in before:
        row.setObjectName("was here")
    covers = []
    palette = bar.registry.get_service("artwork_palette_view_model")
    palette.paletteChanged.connect(lambda: covers.append(1))
    palette.coverHashChanged.connect(lambda: covers.append(1))
    player.repeatMode = "one"

    player._on_position_changed(2.5)
    assert view.current_line_index == 1
    started = []
    player.track_started.connect(lambda track, reason: started.append(track))
    player._on_track_finished()
    _settle(bar.qt_app, 0.2)

    assert started == [player.current_track_id], "it did play again"
    assert [row.objectName() for row in rows()] == ["was here"] * 3
    assert not covers
    assert view.current_line_index == -1, "back before the first line"


def test_play_on_a_home_card_follows_the_switch(bar):
    """A card names no order, so a lit shuffle button has to mean something here."""
    home, manager = bar.registry.get_service("home_view_model"), bar.player.queue_manager
    lions = _ids(bar.registry, Artist)[0]
    home.cards("jump_back_in").set_rows([dict(kind="artist", id=lions, title="Lions", subtitle="", coverHash="")])
    bar.queue.appendEntries([{"id": 4}])

    home.playCard("jump_back_in", 0)
    in_order = [e["id"] for e in manager.queue_entries() if e.get("via") != "queued"]
    assert len(in_order) == 3 and bar.player.shuffle is False
    assert bar.queue.trackIds()[1] == 4, "added by hand, so still there"
    assert manager.current()["sourceId"] == lions

    bar.player.shuffle = True
    orders = set()
    for _ in range(30):
        home.playCard("jump_back_in", 0)
        assert bar.player.shuffle is True
        orders.add(tuple(e["id"] for e in manager.queue_entries() if e.get("via") != "queued"))
    assert len(orders) > 1 and all(sorted(order) == sorted(in_order) for order in orders)


# ------------------------------------------------------------------ the heart


def test_the_heart_is_filled_for_a_favorite_and_leaves_the_keyboard_alone(bar):
    heart, service = _shown(bar.window, "favoriteButton"), bar.registry.get_service("track_service")

    def says():
        assert _run(heart, "Accessible.name") == heart.property("tip")
        return heart.property("tip"), heart.property("iconName"), heart.property("checked")

    held = bar.window.activeFocusItem()
    song = bar.player.current_track_id
    assert says() == ("Add to favorites", "heart", False)
    _click(bar.window, heart)
    _settle(bar.qt_app, 0.1)
    assert says() == ("Remove from favorites", "heart-filled", True)
    assert service.opinions() == {song: "favorite"} and bar.window.activeFocusItem() is held
    _click(bar.window, bar.next)
    _settle(bar.qt_app, 0.1)
    assert says() == ("Add to favorites", "heart", False)
    bar.player.previous()
    _settle(bar.qt_app, 0.1)
    if bar.player.current_track_id == song:
        assert says()[2]
    bar.player.stop_player()
    _settle(bar.qt_app, 0.1)
    assert not heart.isVisible()
