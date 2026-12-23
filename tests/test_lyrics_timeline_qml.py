"""*Edit timings*: a timeline where a line is as tall as it is long, and its bar.

What a drag may do is in `tests/test_lyrics_timing_draft.py`. Here is what is only in
the window: where things are drawn, what the mouse and the keyboard do, following the
song, and thin panels. In the real shell, as the menu opens it.

The songs are 200 seconds long, and so is the timeline.
"""
import pytest
from PySide6.QtCore import QMetaObject, QPoint, QPointF, Q_ARG, Qt
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_lyrics_menu_qml import dialog, lyrics, menu, wide  # noqa: F401
from test_lyrics_words_qml import message
from test_panel_controls import pick
from test_panels import live  # noqa: F401
from test_quilt_music_panels import below
from test_quilt_navigation import guard
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

SYNCED = "[ar:Someone]\n[00:04.00]One\n[00:08.00]Two\n[00:12.00]\n\n[00:16.00]Three"
PX = 25                 # pixels for a second when it opens
END = 200               # when the song is over


class Timeline:
    """The timeline of track 1, and the few things a person does to it."""

    def __init__(self, live):  # noqa: F811
        self.live, self.vm = live, live.vm("lyricTimingVM")
        self.view, self.flick = live.seen("lyricsTimeline"), live.seen("lyricsTimelineFlick")

    def parts(self, name):
        """Each line's part of this name, by the number of the line."""
        return {i.property("line"): i for i in below(self.view) if i.objectName() == name and i.isVisible()}

    def block(self, line):
        return self.parts("lyricsBlock")[line]

    def point(self, seconds, x=.6):
        """Where a moment is in the window."""
        return self.flick.mapToScene(QPointF(
            self.flick.width() * x, seconds * self.view.property("pxPerSec") - self.flick.property("contentY"))).toPoint()

    def pull(self, start, to, how=Qt.NoModifier, release=True):
        """Drags what is at one moment to another."""
        window, at, end = self.view.window(), self.point(start), self.point(to)
        QTest.mousePress(window, Qt.LeftButton, how, at)
        for step in range(1, 6):
            QTest.mouseMove(window, at + (end - at) * step / 5)
            wait(5)
        if release:
            QTest.mouseRelease(window, Qt.LeftButton, how, end)
            wait(20)

    def play_to(self, seconds):
        """The song gets there, without the glide of the playhead."""
        player = self.live.player
        player._position = seconds
        player.position_changed.emit()
        player.seeked.emit(seconds)
        wait(20)


@pytest.fixture
def timeline(lyrics):  # noqa: F811
    lyrics.store.save(1, SYNCED, "search", write_tag=False)
    menu(lyrics)
    pick(lyrics, "Edit timings")
    wait(50)
    return Timeline(lyrics)


# ------------------------------------------------------------- what is drawn


def test_a_line_is_as_tall_as_it_is_long(timeline):
    drawn = {line: (item.y(), item.height()) for line, item in timeline.parts("lyricsBlock").items()}
    assert drawn == {0: (4 * PX, 4 * PX), 1: (8 * PX, 4 * PX), 2: (12 * PX, 4 * PX), 4: (16 * PX, (END - 16) * PX)}
    assert timeline.flick.property("contentHeight") == END * PX
    said = {line: item.property("text") for line, item in timeline.parts("lyricsBlockWords").items()}
    assert said == {0: "One", 1: "Two", 2: "♪", 4: "Three"}, "a break is there, and a blank line is not"
    assert timeline.parts("lyricsTime")[1].property("text") == "00:08.00"


def test_the_words_cannot_be_edited(timeline):
    assert not [i for i in below(timeline.live.panel("lyrics")) if i.isVisible() and i.inherits("QQuickTextInput")]


def test_the_song_can_be_seen_going_by(timeline):
    timeline.play_to(9.0)
    head = timeline.live.seen("lyricsPlayhead")
    assert head.y() + head.height() / 2 == pytest.approx(9 * PX, abs=1)
    lit = [line for line, item in timeline.parts("lyricsBlock").items() if item.property("current")]
    assert lit == [1]
    timeline.live.play(2)                               # another song has no place on it
    assert not timeline.live.there("lyricsPlayhead")
    assert "Track 0" in timeline.live.seen("draftNotice").property("text")
    assert not timeline.live.seen("lyricsTapAlong").isEnabled()


# ------------------------------------------------------------------ dragging


def test_dragging_the_top_of_a_line_changes_when_it_starts(timeline):
    timeline.pull(8, 10)
    assert timeline.vm.times == [4.0, 10.0, 12.0, -1.0, 16.0]
    assert timeline.block(0).height() == 6 * PX and timeline.block(1).height() == 2 * PX
    timeline.vm.undo()
    assert timeline.vm.times[1] == 8.0 and not timeline.vm.can_undo, "it was one step"


def test_a_line_does_not_jump_to_the_pointer(timeline):
    """Its edge can be taken hold of a few pixels away from where it is."""
    window, at = timeline.view.window(), timeline.point(8) + QPoint(0, 4)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, at)
    QTest.mouseMove(window, at + QPoint(0, 25))
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, at + QPoint(0, 25))
    assert timeline.vm.times[1] == pytest.approx(9.0, abs=0.05)


@pytest.mark.parametrize("way", ["Ctrl", "the button"])
def test_later_lines_can_come_along(timeline, way):
    if way == "the button":
        timeline.live.click("lyricsMoveLater")
    timeline.pull(8, 11, Qt.ControlModifier if way == "Ctrl" else Qt.NoModifier)
    assert timeline.vm.times == [4.0, 11.0, 15.0, -1.0, 19.0]
    if way == "the button":
        timeline.live.click("lyricsMoveLater")
        timeline.pull(4, 5)
        assert timeline.vm.times[:2] == [5.0, 11.0], "and off again"


def test_every_line_that_comes_along_lights_up(timeline):
    timeline.pull(8, 9, Qt.ControlModifier, release=False)
    lit = [line for line, item in timeline.parts("lyricsBoundary").items() if item.property("lit")]
    assert lit == [1, 2, 4]
    QTest.mouseRelease(timeline.view.window(), Qt.LeftButton, Qt.ControlModifier, timeline.point(9))


def test_a_press_alone_changes_nothing_but_goes_there(timeline):
    went = []
    timeline.live.player.seeked.connect(went.append)
    timeline.pull(8, 8)
    assert went == [8.0] and not timeline.vm.can_undo and timeline.view.property("selected") == 1


def test_a_click_on_a_line_plays_from_there(timeline):
    went = []
    timeline.live.player.seeked.connect(went.append)
    QTest.mouseClick(timeline.view.window(), Qt.LeftButton, Qt.NoModifier, timeline.point(9.5))
    assert went == [pytest.approx(9.5, abs=0.05)] and timeline.view.property("selected") == 1
    QTest.mouseClick(timeline.view.window(), Qt.LeftButton, Qt.NoModifier, timeline.point(2))
    assert went[1] == pytest.approx(2, abs=0.05), "before the first line too"


def test_escape_puts_back_what_is_held(timeline):
    live, vm = timeline.live, timeline.vm  # noqa: F811
    timeline.pull(8, 10, release=False)
    assert vm.times[1] == 10.0
    live.key(Qt.Key_Escape)
    assert vm.times[1] == 8.0 and not guard(live)
    # It has been let go of, and is not taken up again by moving on or by the release.
    window = timeline.view.window()
    QTest.mouseMove(window, timeline.point(11))
    wait(20)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, timeline.point(11))
    wait(20)
    assert vm.times[1] == 8.0 and not vm.can_undo and live.text("title-lyrics") == "Edit timings"
    timeline.pull(8, 10)
    assert vm.times[1] == 10.0


# ------------------------------------------------- lines that start together

TOGETHER = "[00:04.00]One\n[00:04.00]Uno\n[00:08.00]Two\n[00:08.00]Dos\n[00:12.00]Three"


@pytest.fixture
def pairs(lyrics):  # noqa: F811
    lyrics.store.save(1, TOGETHER, "search", write_tag=False)
    menu(lyrics)
    pick(lyrics, "Edit timings")
    wait(50)
    return Timeline(lyrics)


def test_lines_that_start_together_can_all_be_read(pairs):
    words, times = pairs.parts("lyricsBlockWords"), pairs.parts("lyricsTime")
    assert [words[line].property("text") for line in range(5)] == ["One", "Uno", "Two", "Dos", "Three"]
    assert [times[line].property("text") for line in range(4)] == ["00:04.00"] * 2 + ["00:08.00"] * 2
    for first, second in ((0, 1), (2, 3)):
        for parts in (words, times):
            upper, lower = (parts[line].mapToScene(QPointF(0, 0)).y() for line in (first, second))
            assert upper + words[first].height() <= lower + 1
    assert list(pairs.parts("lyricsBoundary")) == [0, 2, 4], "with one edge to take hold of"
    # Too low for two rows of text, it shows one.
    pairs.vm.move(2, 5.0)
    wait(20)
    assert list(pairs.parts("lyricsBlockWords")) == [0, 2, 3, 4]


def test_they_are_dragged_together(pairs):
    pairs.pull(4, 6)
    assert pairs.vm.times == [6.0, 6.0, 8.0, 8.0, 12.0]
    pairs.pull(6, 5, Qt.ControlModifier)
    assert pairs.vm.times == [5.0, 5.0, 7.0, 7.0, 11.0]


def test_a_typed_time_takes_one_of_them_away(pairs):
    type_time(pairs, 1, "00:06")
    assert pairs.vm.times == [4.0, 6.0, 8.0, 8.0, 12.0] and pairs.vm.lines[1] == "Uno"
    assert list(pairs.parts("lyricsBoundary")) == [0, 1, 2, 4]


# -------------------------------------------------------------- typing a time


def type_time(timeline, line, text, end=Qt.Key_Return):
    timeline.live.click(timeline.parts("lyricsTime")[line])
    field = next(i for i in below(timeline.view) if i.isVisible() and i.inherits("QQuickTextInput"))
    assert field.hasActiveFocus() and field.property("selectedText") == field.property("text")
    timeline.live.type(text)
    timeline.live.key(end)
    wait(30)
    assert not [i for i in below(timeline.view) if i.isVisible() and i.inherits("QQuickTextInput")]


def test_a_time_can_be_typed_and_its_line_goes_there(timeline):
    type_time(timeline, 0, "00:14.5")
    assert timeline.vm.lines == ["Two", "", "One", "", "Three"] and timeline.vm.times == [8.0, 12.0, 14.5, -1.0, 16.0]
    assert timeline.view.property("selected") == 2
    # The keyboard is the timeline's again.
    timeline.live.key(Qt.Key_Z, Qt.ControlModifier)
    assert timeline.vm.times == [4.0, 8.0, 12.0, -1.0, 16.0]


def test_a_line_that_went_out_of_sight_is_shown(timeline):
    type_time(timeline, 0, "02:30")
    top, seen = 150 * PX, timeline.flick.property("contentY")
    assert timeline.view.property("selected") == 4 and seen <= top < seen + timeline.flick.height()
    # Undone, another line is in that place. It is not the one that was chosen.
    timeline.live.key(Qt.Key_Z, Qt.ControlModifier)
    assert timeline.view.property("selected") == -1


def test_a_time_that_cannot_be_read_is_refused(timeline):
    type_time(timeline, 1, "soon")
    assert timeline.vm.times[1] == 8.0 and "01:23.45" in message(timeline.live)[0]
    assert timeline.parts("lyricsTime")[1].property("text") == "00:08.00"


def test_escape_leaves_the_field_and_not_the_page(timeline):
    type_time(timeline, 1, "00:09", Qt.Key_Escape)
    assert timeline.vm.times[1] == 8.0 and timeline.live.text("title-lyrics") == "Edit timings"
    timeline.live.key(Qt.Key_Escape)
    assert timeline.live.text("title-lyrics") == "Lyrics"


# ------------------------------------------------------------------ keyboard


def test_ctrl_z_undoes_a_timing_and_not_the_panels(timeline):
    live, vm = timeline.live, timeline.vm  # noqa: F811
    undos = live.undos
    assert undos, "there is something else that could be undone"
    timeline.pull(8, 10)
    timeline.pull(16, 18)
    live.key(Qt.Key_Z, Qt.ControlModifier)
    live.key(Qt.Key_Z, Qt.ControlModifier)
    assert vm.times == [4.0, 8.0, 12.0, -1.0, 16.0]
    live.key(Qt.Key_Z, Qt.ControlModifier)
    assert live.undos == undos and vm.is_open, "with nothing left to undo either"
    live.key(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
    assert vm.times[1] == 10.0
    live.click("lyricsRedo")
    live.click("lyricsUndo")
    assert vm.times == [4.0, 10.0, 12.0, -1.0, 16.0]


@pytest.mark.parametrize("holder", ["lyricsZoomIn", "lyricsMoveLater", "a time"])
def test_so_it_does_from_whatever_has_the_keyboard(timeline, holder):
    timeline.pull(8, 10)
    undos = timeline.live.undos
    item = timeline.parts("lyricsTime")[0] if holder == "a time" else timeline.live.seen(holder)
    item.forceActiveFocus(Qt.TabFocusReason)
    for _ in range(2):
        timeline.live.key(Qt.Key_Z, Qt.ControlModifier)
    assert timeline.vm.times[1] == 8.0 and timeline.live.undos == undos


def test_ctrl_s_saves_and_space_plays(timeline):
    live, heard = timeline.live, []  # noqa: F811
    live.player.audio_backend.play = lambda: heard.append("play")
    live.key(Qt.Key_Space)
    assert heard == ["play"]
    live.click("lyricsPlay")
    assert heard == ["play"] * 2
    timeline.pull(8, 10)
    shuffled = live.player.shuffle
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert "[00:10.00]Two" in live.store.get(1) and live.text("title-lyrics") == "Lyrics"
    assert live.player.shuffle == shuffled


def test_ctrl_s_takes_the_time_that_is_being_typed(timeline):
    live = timeline.live  # noqa: F811
    live.click(timeline.parts("lyricsTime")[1])
    live.type("soon")
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert live.text("title-lyrics") == "Edit timings" and "01:23.45" in message(live)[0]
    live.click(timeline.parts("lyricsTime")[1])
    live.type("00:09.50")
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert "[00:09.50]Two" in live.store.get(1) and live.text("title-lyrics") == "Lyrics"


def test_cancel_asks_only_when_a_timing_changed(timeline):
    timeline.pull(8, 10)
    timeline.vm.undo()
    timeline.live.key(Qt.Key_Escape)
    assert not guard(timeline.live) and timeline.live.text("title-lyrics") == "Lyrics"


# ----------------------------------------------------------------- estimates


def test_an_estimate_says_so_until_the_timings_are_saved(lyrics):
    lyrics.store.save(1, SYNCED, "manual", write_tag=False, estimated=[1])

    def said():
        menu(lyrics)
        pick(lyrics, "Edit timings")
        wait(50)
        return list(Timeline(lyrics).parts("lyricsGuess"))

    assert said() == [1]
    timeline = Timeline(lyrics)
    assert timeline.parts("lyricsTime")[1].property("text") == "~00:08.00"
    lyrics.click("lyricsCancel")
    assert said() == [1]
    lyrics.click("lyricsSave")
    assert said() == []


# --------------------------------------------------------- zoom and following


def zoom(timeline, way, at=200.0):
    QMetaObject.invokeMethod(timeline.view, "zoomAt", Q_ARG("QVariant", way), Q_ARG("QVariant", at))
    wait(20)


def test_zooming_keeps_the_moment_under_the_pointer(timeline):
    timeline.view.setProperty("pxPerSec", 100)
    timeline.flick.setProperty("contentY", 300.0)
    zoom(timeline, 1)
    assert timeline.view.property("pxPerSec") == pytest.approx(125)
    assert timeline.flick.property("contentY") == pytest.approx(5 * 125 - 200)      # 5 s was 200 px down


def test_the_zoom_stops_at_both_ends(timeline):
    for button, limit in (("lyricsZoomOut", "minPxPerSec"), ("lyricsZoomIn", "maxPxPerSec")):
        for _ in range(40):
            if not timeline.live.seen(button).isEnabled():
                break
            timeline.live.click(button)
        assert timeline.view.property("pxPerSec") == timeline.view.property(limit)


def test_it_follows_the_song_until_someone_scrolls(timeline):
    timeline.view.setProperty("pxPerSec", 100)
    timeline.play_to(12.0)
    there = timeline.flick.property("contentY")
    assert there == pytest.approx(1200 - timeline.flick.height() * 0.35, abs=1) and timeline.view.property("follow")
    zoom(timeline, 1)
    assert timeline.view.property("follow"), "zooming is not scrolling"
    timeline.flick.setProperty("contentY", 20.0)
    assert not timeline.view.property("follow")
    timeline.live.player._position = 13.0
    timeline.live.player.position_changed.emit()
    wait(300)
    assert timeline.flick.property("contentY") == 20.0
    timeline.live.click("lyricsFollow")
    assert timeline.view.property("follow") and timeline.flick.property("contentY") > 1000


def test_it_holds_still_while_a_line_is_dragged(timeline):
    timeline.view.setProperty("pxPerSec", 100)
    timeline.play_to(8.0)
    was = timeline.flick.property("contentY")
    timeline.pull(8, 9, release=False)
    timeline.live.player._position = 14.0
    timeline.live.player.position_changed.emit()
    wait(300)
    assert timeline.flick.property("contentY") == was
    QTest.mouseRelease(timeline.view.window(), Qt.LeftButton, Qt.NoModifier, timeline.point(9))
    wait(50)
    assert timeline.flick.property("contentY") > was


# ------------------------------------------------------------ narrow and short


TOOLS = ("lyricsPlay", "lyricsTapAlong", "lyricsMoveLater", "lyricsUndo", "lyricsRedo", "lyricsFollow", "lyricsZoomOut",
         "lyricsZoomIn")


@pytest.mark.parametrize("width", [220, 260, 320, 420, 620, 900])
def test_all_of_it_can_be_reached(lyrics, width):
    lyrics.store.save(1, SYNCED.replace("Two", "Quite a long line of words that has to go somewhere " * 2),
                      "manual", write_tag=False, estimated=[1])
    wide(lyrics, width)
    lyrics.item("lyricsEditor").open("timings")
    wait(100)
    timeline, panel = Timeline(lyrics), lyrics.panel("lyrics")

    def edges(item):
        at = item.mapToItem(panel, QPointF(0, 0))
        return at.x(), at.y(), at.x() + item.width(), at.y() + item.height()

    taken = [edges(lyrics.seen(name)) for name in TOOLS]
    for number, (left, top, right, bottom) in enumerate(taken):
        assert left >= 0 and right <= panel.width() and bottom <= panel.height(), TOOLS[number]
        assert top >= edges(timeline.view)[3] - 1, "the bar is under the timeline"
        for other in taken[:number]:
            assert right <= other[0] or left >= other[2] or bottom <= other[1] or top >= other[3], TOOLS[number]
    named = bool(lyrics.seen("lyricsTapAlong").property("text"))
    assert named == (width >= 320)
    for line, words in timeline.parts("lyricsBlockWords").items():
        left, top, right, bottom = edges(words)
        assert left >= edges(timeline.parts("lyricsTime")[line])[2] and right <= panel.width()
        assert bottom <= edges(timeline.block(line))[3] + 1, "words stay inside of their line"
    assert timeline.block(1).height() == 4 * PX


def test_the_timings_outlive_their_panel(timeline):
    timeline.pull(8, 10)
    live = timeline.live  # noqa: F811
    live.close("lyrics")
    assert timeline.vm.is_open
    live.show("lyrics")
    assert timeline.vm.times[1] == 10.0 and live.text("title-lyrics") == "Edit timings"
    assert live.content.property("dirty")
    timeline.vm.undo()
    assert not live.content.property("dirty"), "quitting has nothing to ask about"


def test_ctrl_z_is_still_for_the_timings_in_another_place(lyrics):
    lyrics.lay(["home"], ["lyrics", "queue"])
    menu(lyrics)
    pick(lyrics, "Edit timings")
    wait(50)
    vm = lyrics.vm("lyricTimingVM")
    vm.move(1, 10.0)
    lyrics.show("queue")
    lyrics.show("lyrics")
    undos = lyrics.undos
    lyrics.key(Qt.Key_Z, Qt.ControlModifier)
    assert vm.times[1] == 6.0 and lyrics.undos == undos
    vm.move(1, 10.0)
    lyrics.choose("lyrics", "Open in new window")
    wait(200)
    window, undos = lyrics.panel("lyrics").window(), lyrics.undos
    assert window != lyrics.window
    QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
    assert vm.times[1] == 6.0 and lyrics.undos == undos
