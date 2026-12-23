"""Shuffle and repeat, from the player bar and from the pages that play a list.

The real window over a throwaway vault. What the two switches do to the queue is
`test_queue_rules.py`'s business. Here it is that each control reaches them, that
the bar always says which way they are set, and that using it does not take the
keyboard away from the page.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtQml import QQmlEngine, QQmlExpression
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.models.track import Album, Artist
from app.services.lyrics_service import SOURCE_MANUAL
from nocturne_shell import active
from test_album_search_rows import backend  # noqa: F401 (fixture)
from test_tab_navigation import _call, _ids, _settle, app  # noqa: F401 (fixture)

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
        self.next = next(i for i in self.shuffle.parentItem().childItems()
                         if i.property("tip") == "Next")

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


def test_the_buttons_keep_clear_of_each_other_in_the_smallest_window(bar):
    bar.window.resize(bar.window.minimumWidth(), bar.window.minimumHeight())
    _settle(bar.qt_app, 0.2)

    def rect(item):
        return QRectF(item.mapToScene(QPointF()), item.size())

    row = [i for i in bar.shuffle.parentItem().childItems() if i.width()]
    assert [i.property("tip") for i in row] == [
        "Shuffle is off", "Previous", "Play", "Next", "Repeat is off"]
    places = [rect(i) for i in row]
    assert all(a.right() <= b.left() for a, b in zip(places, places[1:]))
    # Inside the column that holds the seek bar, so clear of the title and volume.
    column = rect(bar.shuffle.parentItem().parentItem())
    assert column.left() <= places[0].left() and places[-1].right() <= column.right()


# ------------------------------------------------------------ the play button


def _playback(bar, playing):
    """What the audio backend reports, whoever started or stopped it."""
    bar.player.audio_backend.playback_state_changed.emit(playing)


def _progress(play):
    return play.findChild(QQuickItem, "playGlyph").property("progress")


@pytest.fixture
def play(bar):
    return _shown(bar.window, "playButton")


@pytest.fixture
def appearance(bar):
    made = _run(bar.shuffle, "Appearance")
    before = {name: made.property(name) for name in ("reducedMotion", "themeMode", "accent")}
    yield made
    for name, value in before.items():
        made.setProperty(name, value)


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


# ------------------------------------------------------------------- the keys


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
