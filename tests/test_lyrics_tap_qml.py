"""*Tap along*: the screen, and the keys it borrows from the player while it runs.

The rules of tapping are in `tests/test_lyrics_timing.py`.
"""
import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_lyrics_menu_qml import PLAIN, lyrics, menu, wide  # noqa: F401
from test_panel_controls import pick
from test_panels import live  # noqa: F401
from test_quilt_music_panels import below
from test_quilt_navigation import answer
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


@pytest.fixture
def tapping(lyrics):  # noqa: F811
    """A player that starts and stops at once, and is where it is told to be."""
    player = lyrics.player
    player.audio_backend.play = lambda: player._on_playback_state_changed(True)
    player.audio_backend.pause = lambda: player._on_playback_state_changed(False)
    lyrics.timing = lyrics.vm("lyricTimingVM")
    return lyrics


def begin(live, entry="Edit timings"):  # noqa: F811
    menu(live)
    pick(live, entry)
    wait(50)
    if entry == "Edit timings":
        live.click("lyricsTapAlong")


def at(live, seconds):  # noqa: F811
    live.player._on_position_changed(float(seconds))


def lit(live):  # noqa: F811
    rows = [i for i in below(live.seen("lyricsTapScreen")) if i.objectName() == "lyricsLine"]
    return ([i.property("text") for i in rows if i.property("isCurrent")],
            [i.property("text") for i in rows if i.property("isNext")])


def test_the_keys_are_for_tapping_while_it_runs(tapping):
    begin(tapping)
    vm = tapping.timing
    assert vm.tapping and not tapping.there("lyricsTimeline") and lit(tapping) == ([], ["One"])
    tapping.key(Qt.Key_Space)
    assert tapping.player.is_playing and vm.tap_index == -1, "the first one only plays"
    at(tapping, 1.5)
    tapping.key(Qt.Key_Space)
    assert vm.times[0] == 1.5 and lit(tapping) == (["One"], ["Two"]) and tapping.player.is_playing
    at(tapping, 5)
    tapping.key(Qt.Key_Space)
    tapping.key(Qt.Key_Backspace)
    assert vm.tap_index == 0 and vm.times[1] == 6.0
    tapping.key(Qt.Key_Return)
    assert not vm.tapping and tapping.there("lyricsTimeline") and vm.times[0] == 1.5
    tapping.key(Qt.Key_Space)
    assert not tapping.player.is_playing, "and the keys are the player's again"


def test_escape_drops_the_pass_and_stays_on_the_page(tapping):
    begin(tapping)
    tapping.key(Qt.Key_Space)
    tapping.key(Qt.Key_Space)
    tapping.key(Qt.Key_Escape)
    assert not tapping.timing.tapping and not tapping.timing.changed
    assert tapping.text("title-lyrics") == "Edit timings"


def test_a_held_space_marks_one_line(tapping):
    begin(tapping)
    tapping.key(Qt.Key_Space)
    at(tapping, 1.5)
    tapping.key(Qt.Key_Space)
    for step in range(1, 6):
        at(tapping, 1.5 + step / 10)
        QCoreApplication.sendEvent(tapping.window, QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, " ", True))
    assert tapping.timing.tap_index == 0


def test_the_button_does_what_space_does(tapping):
    begin(tapping)
    button = tapping.seen("lyricsTap")
    assert button.property("text") == "Play"
    tapping.click(button)
    assert tapping.player.is_playing and button.property("text") == "Tap"
    at(tapping, 2)
    QTest.mousePress(tapping.window, Qt.LeftButton, Qt.NoModifier, tapping.at(button))
    assert tapping.timing.tap_index == 0, "as it is pressed, not as it is let go"
    QTest.mouseRelease(tapping.window, Qt.LeftButton, Qt.NoModifier, tapping.at(button))
    assert tapping.timing.tap_index == 0
    tapping.click("lyricsUntap")
    assert tapping.timing.tap_index == -1
    tapping.click("lyricsEndTap")
    assert not tapping.timing.tapping


def test_it_begins_at_the_line_that_is_selected(tapping):
    menu(tapping)
    pick(tapping, "Edit timings")
    wait(50)
    tapping.seen("lyricsTimeline").setProperty("selected", 3)
    tapping.click("lyricsTapAlong")
    assert tapping.timing.tap_next == 3 and lit(tapping) == (["Two"], ["Three"])
    assert tapping.player.position == 9.0


def test_out_of_sight_it_leaves_the_keys_alone(tapping):
    tapping.lay(["home"], ["lyrics", "queue"])
    begin(tapping)
    assert tapping.content.property("tapping")
    tapping.show("queue")
    assert tapping.timing.tapping and not tapping.content.property("tapping")
    tapping.content.forceActiveFocus()
    tapping.key(Qt.Key_Space)
    assert tapping.timing.tap_index == -1
    tapping.show("lyrics")
    assert tapping.content.property("tapping")


def test_it_works_in_a_window_of_its_own(tapping):
    begin(tapping)
    tapping.choose("lyrics", "Open in new window")
    wait(200)
    window = tapping.panel("lyrics").window()
    assert window != tapping.window
    window.requestActivate()
    wait(100)
    QTest.keyClick(window, Qt.Key_Space)
    assert tapping.player.is_playing
    at(tapping, 2)
    QTest.keyClick(window, Qt.Key_Space)
    assert tapping.timing.tap_index == 0


def test_lyrics_without_timings_open_ready_to_tap(tapping):
    tapping.play(2)
    before = tapping.store.get(2)
    begin(tapping, "Add timings")
    vm = tapping.timing
    assert tapping.text("title-lyrics") == "Add timings" and vm.tapping
    assert lit(tapping) == ([], ["One"]) and not tapping.seen("lyricsSave").isEnabled()
    tapping.key(Qt.Key_Space)
    at(tapping, 3)
    tapping.key(Qt.Key_Space)
    tapping.key(Qt.Key_Return)
    # Stopped too early. There is no timeline yet, and a button to go on.
    assert not vm.tapping and not tapping.there("lyricsTimeline") and not tapping.seen("lyricsSave").isEnabled()
    assert tapping.seen("lyricsTap").property("text") == "Tap along"
    tapping.click("lyricsTap")
    assert vm.tapping and vm.tap_next == 2
    if not tapping.player.is_playing:
        tapping.key(Qt.Key_Space)
    at(tapping, 8)
    tapping.key(Qt.Key_Space)
    assert not vm.tapping and tapping.there("lyricsTimeline"), "to look at before it is saved"
    assert tapping.store.get(2) == before
    tapping.click("lyricsSave")
    assert tapping.store.get(2) == "[00:03.00]One\n\n[00:08.00]Two" and tapping.lyrics.is_synced


def test_cancel_asks_about_what_was_tapped(tapping):
    tapping.play(2)
    begin(tapping, "Add timings")
    tapping.key(Qt.Key_Space)
    at(tapping, 3)
    tapping.key(Qt.Key_Space)
    tapping.click("lyricsCancel")
    wait(250)
    answer(tapping, True)
    assert tapping.text("title-lyrics") == "Lyrics" and tapping.store.get(2) == PLAIN and not tapping.timing.is_open


@pytest.mark.parametrize("width, height", [(220, 900), (320, 900), (620, 900), (420, 420)])
def test_the_screen_fits(tapping, width, height):
    tapping.window.resize(1440, height)
    wide(tapping, width)
    tapping.item("lyricsEditor").open("timings")
    wait(50)
    tapping.click("lyricsTapAlong")
    wait(100)
    panel, screen = tapping.panel("lyrics"), tapping.seen("lyricsTapScreen")
    lines = tapping.seen("lyricsTapLines")
    bottom = lines.mapToItem(panel, QPointF(0, lines.height())).y()
    assert lines.height() >= 60
    for name in ("lyricsUntap", "lyricsTap", "lyricsEndTap"):
        item = tapping.seen(name)
        at_ = item.mapToItem(panel, QPointF(0, 0))
        assert at_.x() >= 0 and at_.x() + item.width() <= panel.width() and at_.y() >= bottom
        assert at_.y() + item.height() <= panel.height()
    assert screen.width() == panel.width()
