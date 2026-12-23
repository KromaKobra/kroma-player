"""Reading lyrics: how large they are, and who decides where they are scrolled to.

LyricsReader.qml in a window of its own, given lines and told which one is sung. That
the lyrics panel gives it the right ones is `test_quilt_music_panels.py`'s business.
"""
import time

import pytest
from PySide6.QtCore import QObject, QPointF, Qt, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from shiboken6 import delete

from conftest import GUI, gui_engine
from test_native_scrolling import wheel

HARNESS = b"""
import QtQuick
import Quilt.Style as S
import App
import "components/playback"

Window {
    id: window
    width: 620; height: 700; visible: true
    property real sought: -1
    property bool still: false
    onStillChanged: Appearance.reducedMotion = still
    // Every third line is long enough to wrap, and more so in a thin panel.
    readonly property var many: Array.from({ length: 40 }, (_, i) =>
        i % 3 ? "Line " + i : "Line " + i + " goes on for longer than there is room for in one row of a panel")
    property var beats: many.map((_, i) => 10 + i * 4)
    function side(label) { return label.effectiveHorizontalAlignment === Text.AlignHCenter ? "center" : "left" }
    LyricsReader {
        objectName: "reader"
        anchors.fill: parent
        synced: true
        lines: window.many
        times: window.beats
        song: 1
        current: 4
        onSeekRequested: seconds => { window.sought = seconds; current = times.indexOf(seconds) }
    }
}
"""
SETTLED = 450           # longer than the lyrics take to get to a line
COASTED = 900           # and than they take to stop after a wheel


class Reader:
    def __init__(self, window):
        self.window = window
        self.item = window.findChild(QQuickItem, "reader")
        self.scroller = window.findChild(QQuickItem, "lyricsScroller")
        self.sync = window.findChild(QQuickItem, "lyricsSync")

    def set(self, wait=SETTLED, **values):
        for name, value in values.items():
            assert self.item.setProperty(name, value), name
        QTest.qWait(wait)

    def resize(self, width, height):
        self.window.resize(width, height)
        QTest.qWait(SETTLED)

    @property
    def lines(self):
        found = []

        def look(item):
            for child in item.childItems():
                found.append(child) if child.objectName() == "lyricsLine" else look(child)
        look(self.scroller)
        return found

    def label(self, line):
        """What draws the words of a line."""
        found, = [item for item in line.childItems() if item.inherits("QQuickText")]
        return found

    def sizes(self):
        return {self.label(line).property("font").pixelSize() for line in self.lines}

    def off(self, index):
        """How far a line is from the middle of the panel."""
        line = self.lines[index]
        return line.mapToItem(self.scroller, QPointF(0, line.height() / 2)).y() - self.scroller.height() / 2

    def middle(self):
        """The line in the middle of the panel, or the nearest one."""
        return min(range(len(self.lines)), key=lambda i: abs(self.off(i)) - self.lines[i].height() / 2)

    @property
    def top(self):
        return self.scroller.property("contentY")

    @property
    def following(self):
        return self.item.property("following")

    def click(self, item):
        at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, at)
        QTest.qWait(SETTLED)

    def scroll(self, how="wheel"):
        """Moves the lyrics by hand, some lines down."""
        if how == "wheel":
            for _ in range(10):
                wheel(self.window, self.scroller, angle=-120)
                QTest.qWait(30)
        elif how == "touchpad":
            stamp = int(time.monotonic() * 1000)
            for phase in (Qt.ScrollBegin, *[Qt.ScrollUpdate] * 8, Qt.ScrollEnd):
                stamp, moves = stamp + 15, phase == Qt.ScrollUpdate
                wheel(self.window, self.scroller, pixels=-40 * moves, angle=-120 * moves, phase=phase, timestamp=stamp,
                      source=Qt.MouseEventSynthesizedBySystem if moves else Qt.MouseEventNotSynthesized)
                QTest.qWait(15)
        else:
            thumb = self.window.findChild(QQuickItem, "lyricsBar").property("contentItem")
            at = thumb.mapToScene(QPointF(thumb.width() / 2, thumb.height() / 2)).toPoint()
            QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, at)
            for step in range(1, 9):
                QTest.mouseMove(self.window, at + QPointF(0, step * 20).toPoint())
                QTest.qWait(10)
            at += QPointF(0, 160).toPoint()
            QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, at)
        QTest.qWait(COASTED)


@pytest.fixture
def reader(qt_app):
    engine, warnings = gui_engine(QQmlApplicationEngine()), []
    engine.warnings.connect(lambda group: warnings.extend(w.toString() for w in group))
    engine.loadData(HARNESS, QUrl.fromLocalFile(str(GUI / "__reader.qml")))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    QTest.qWait(200)
    yield Reader(window)
    window.close()
    delete(engine)
    assert not warnings


# -------------------------------------------------------------- how it looks


def test_a_line_is_as_large_as_the_layout_says(reader):
    assert reader.sizes() == {30}
    reader.resize(220, 700)
    assert reader.sizes() == {16}
    reader.resize(1600, 800)
    assert reader.sizes() == {42}
    widths = {line.width() for line in reader.lines}
    assert widths == {820}, "and no wider than can be read"
    left = reader.lines[0].mapToItem(reader.item, QPointF(0, 0)).x()
    assert left == pytest.approx((1600 - 820) / 2)


def test_no_line_changes_size_as_the_song_moves_on(reader):
    def shapes():
        return [(line.height(), line.property("y"), self_font(line)) for line in reader.lines]

    def self_font(line):
        font = reader.label(line).property("font")
        return font.pixelSize(), font.weight(), font.letterSpacing()

    before = shapes()
    reader.set(current=6)
    assert [line.property("isCurrent") for line in reader.lines].index(True) == 6
    assert shapes() == before


def test_synced_is_centered_and_plain_is_left_aligned(reader):
    def sides():
        return {reader.window.side(reader.label(line)) for line in reader.lines}

    assert sides() == {"center"}
    reader.set(text="One\n\nTwo\nThree", synced=False)
    assert [reader.label(line).property("text") for line in reader.lines] == ["One", "", "Two", "Three"]
    assert sides() == {"left"} and reader.sizes() == {19}
    assert reader.lines[0].mapToItem(reader.item, QPointF(0, 0)).y() < 40, "from the top"
    assert reader.lines[1].height() > 15, "a blank line is one"
    assert not reader.sync.isVisible()


def test_words_are_not_markup(reader):
    reader.set(text="<b>Bold</b> & loud", synced=False)
    assert reader.label(reader.lines[0]).property("contentWidth") > 130


# ------------------------------------------------------- following the song


@pytest.mark.parametrize("current", [0, 21, 39])
def test_the_current_line_is_in_the_middle(reader, current):
    reader.set(current=current)
    assert reader.off(current) == pytest.approx(0, abs=1)
    assert reader.lines[current].property("isCurrent")


def test_lines_that_start_together_light_up_together(reader):
    """Words and their translation. The song is at the last of them."""
    reader.window.setProperty("beats", [10.0 + i // 2 * 4 for i in range(40)])
    reader.set(current=7)
    assert [i for i, line in enumerate(reader.lines) if line.property("isCurrent")] == [6, 7]
    assert not reader.lines[6].property("isPast") and reader.lines[5].property("isPast")
    reader.window.setProperty("beats", [])
    assert [i for i, line in enumerate(reader.lines) if line.property("isCurrent")] == [7], "nor are there always times"


def test_the_first_line_waits_unlit_until_it_is_sung(reader):
    reader.set(current=-1)
    assert reader.off(0) == pytest.approx(0, abs=1)
    assert not any(line.property("isCurrent") for line in reader.lines)


@pytest.mark.parametrize("how", ["wheel", "touchpad", "bar"])
def test_scrolling_stops_following(reader, how):
    assert reader.following and not reader.sync.isVisible()
    reader.scroll(how)
    left = reader.top
    assert reader.middle() > 5
    assert not reader.following and reader.sync.isVisible()
    for current in (5, 6, 7):
        reader.set(current=current, wait=300)
    assert reader.top == left


def test_what_was_sung_can_be_read_by_someone_who_scrolled_back(reader):
    def ink(index):
        return reader.label(reader.lines[index]).property("color").alphaF()

    reader.set(current=20)
    assert ink(10) < ink(30) < ink(20) == 1
    reader.scroll()
    assert ink(10) == ink(30) < ink(20)


@pytest.mark.parametrize("how", ["notch", "touchpad"])
def test_scrolling_stops_it_while_it_moves_to_a_line(reader, how):
    """The movement writes the position too, and would have the last word over a wheel."""
    # A slow one, or a busy computer would have it there before the wheel turns.
    glide, = [i for i in reader.item.findChildren(QObject) if i.property("easing") is not None and i.property("to") is not None]
    glide.setProperty("duration", 3000)
    reader.set(current=30, wait=60)         # on its way there
    assert 0 < reader.top and reader.middle() < 30
    if how == "notch":
        wheel(reader.window, reader.scroller, angle=120)
        QTest.qWait(SETTLED)
    else:
        reader.scroll(how)
    assert not reader.following and reader.middle() < 30


@pytest.mark.parametrize("how", ["button", "function", "line", "song"])
def test_what_starts_following_again(reader, how):
    reader.scroll()
    assert not reader.following
    current = 4
    if how == "button":
        reader.click(reader.sync)
    elif how == "function":
        reader.item.sync()
        QTest.qWait(SETTLED)
    elif how == "line":
        current = reader.middle()
        assert current != 4
        reader.click(reader.lines[current])
        assert reader.window.property("sought") == 10 + current * 4
    else:
        current = 0
        reader.set(song=2, current=-1)
    assert reader.following and not reader.sync.isVisible()
    assert reader.off(current) == pytest.approx(0, abs=1)


@pytest.mark.parametrize("how", ["button", "line"])
def test_it_gets_there_without_motion_too(reader, how):
    """The way back is an animation, and one that takes no time can end before it began."""
    reader.window.setProperty("still", True)
    reader.set(current=12)
    assert reader.off(12) == pytest.approx(0, abs=1)
    reader.scroll()
    if how == "button":
        reader.click(reader.sync)
        assert reader.following and reader.off(12) == pytest.approx(0, abs=1)
    else:
        line = reader.middle()
        reader.click(reader.lines[line])
        assert reader.off(line) == pytest.approx(0, abs=1)


@pytest.mark.parametrize("current", [25, -1])       # a seek, and the song over again
def test_what_does_not_start_following_again(reader, current):
    reader.scroll()
    left = reader.top
    reader.set(current=current)
    assert not reader.following and reader.top == left


def test_following_ends_only_for_synced_lyrics(reader):
    """Somebody who scrolled plain lyrics did not ask to be left alone by the next ones."""
    reader.set(text="\n".join(f"Line {i}" for i in range(80)), synced=False)
    reader.scroll()
    assert reader.top > 0 and reader.following
    reader.set(synced=True)
    assert reader.off(4) == pytest.approx(0, abs=1)


def test_another_song_begins_at_the_top_without_timings(reader):
    reader.set(text="\n".join(f"Line {i}" for i in range(80)), synced=False)
    reader.scroll()
    reader.set(song=2, text="\n".join(f"Other {i}" for i in range(80)))
    assert reader.top == 0


# ----------------------------------------------------------------- resizing

SIZES = [(300, 700), (1300, 700), (620, 260), (230, 900), (620, 700)]


@pytest.mark.parametrize("current", [0, 17, 39])
def test_resizing_is_not_scrolling(reader, current):
    reader.set(current=current)
    for size in SIZES:
        reader.resize(*size)
        assert reader.following, size
        assert reader.off(current) == pytest.approx(0, abs=1), size


def test_resizing_keeps_the_place_of_someone_who_scrolled_away(reader):
    reader.set(current=30)
    reader.scroll()
    reader.set(current=2)
    line = reader.middle()
    assert line > 30
    for size in SIZES:
        reader.resize(*size)
        assert not reader.following, size
        assert reader.middle() == line, size


def test_resizing_leaves_plain_lyrics_where_they_were(reader):
    reader.set(text="\n".join(f"Line {i} " + "and more of it " * (i % 7) for i in range(80)), synced=False)
    reader.resize(300, 700)
    assert reader.top == 0, "nobody scrolled, so the top stays in sight"
    reader.scroll()
    line = reader.middle()
    for size in SIZES:
        reader.resize(*size)
        assert reader.middle() == pytest.approx(line, abs=1), size


def test_lyrics_that_come_back_are_where_the_song_is(reader):
    reader.set(visible=False)
    reader.set(current=33, wait=50)
    reader.set(visible=True, wait=50)       # at once, and not after a long way there
    assert reader.off(33) == pytest.approx(0, abs=1)
