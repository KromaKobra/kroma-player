"""*Edit words*: the words of a song as one page of text.

Typed into with real keys in the real shell. What an edited page does to the timings is
in `tests/test_lyrics_editing.py`.
"""
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QGuiApplication

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_lyrics_menu_qml import dialog, lyrics, menu, wide  # noqa: F401
from test_panel_controls import pick
from test_panels import live  # noqa: F401
from test_quilt_music_panels import below
from test_quilt_navigation import answer, guard
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

SHEET = "One\nTwo\n\nThree"
LONG = "Carry the yellow lantern along the river and past the last stone house"


@pytest.fixture
def page(lyrics):  # noqa: F811
    """The page of track 1, which has timings, as the menu opens it."""
    menu(lyrics)
    pick(lyrics, "Edit words")
    wait(50)
    return lyrics.seen("lyricsPage")


def paste(live, text):  # noqa: F811
    QGuiApplication.clipboard().setText(text)
    live.key(Qt.Key_V, Qt.ControlModifier)


def asked(live):  # noqa: F811
    """The question that is open, by name."""
    return [name for name in ("otherWordsDialog", "deleteLyricsDialog", "discardLyricsDialog")
            if dialog(live, name).property("visible")]


def message(live):  # noqa: F811
    """What the toast over the lyrics says, and what it offers."""
    toast = dialog(live, "lyricsToast")
    return (toast.property("message"), toast.property("action")) if toast.property("shown") else ("", "")


def test_it_opens_as_one_page_ready_to_type_in(lyrics, page):
    assert page.property("text") == SHEET and page.hasActiveFocus()
    assert not lyrics.there("lyricsScroller") and not lyrics.there("lyricsTimeline")
    lyrics.type("oh ")
    assert page.property("text") == "oh " + SHEET


def test_undo_takes_back_a_paste_and_never_moves_a_panel(lyrics, page):
    undos, tree = lyrics.undos, lyrics.tree
    paste(lyrics, "a\nb\n\nc\n")
    assert page.property("text") == "a\nb\n\nc\n" + SHEET
    lyrics.key(Qt.Key_Z, Qt.ControlModifier)
    assert page.property("text") == SHEET
    for _ in range(3):                                  # with nothing left to take back
        lyrics.key(Qt.Key_Z, Qt.ControlModifier)
    assert page.property("text") == SHEET and (lyrics.undos, lyrics.tree) == (undos, tree)


def test_keys_for_the_player_stay_on_the_page(lyrics, page):
    volume, heard = lyrics.player.volume, []
    lyrics.player.is_playing_changed.connect(lambda: heard.append(1))
    lyrics.player.seeked.connect(lambda _: heard.append(1))
    for key in (Qt.Key_Up, Qt.Key_Left, Qt.Key_Down, Qt.Key_Down, Qt.Key_Down, Qt.Key_Down, Qt.Key_Down,
                Qt.Key_End, Qt.Key_Right, Qt.Key_Space):
        lyrics.key(key)
    assert lyrics.player.volume == volume and not heard
    assert page.property("text") == SHEET + " "


def test_saving_keeps_the_timings(lyrics, page):
    lyrics.type("A ")
    lyrics.key(Qt.Key_S, Qt.ControlModifier)
    assert lyrics.store.get(1) == "[ar:Someone]\n[00:01.00]A One\n[00:06.00]Two\n\n[00:12.00]Three"
    assert lyrics.text("title-lyrics") == "Lyrics" and lyrics.there("lyricsScroller")
    assert message(lyrics) == ("", ""), "nothing was estimated"
    # And the keyboard is not left on a page that is gone.
    volume = lyrics.player.volume
    lyrics.key(Qt.Key_Down)
    assert lyrics.player.volume != volume


def test_saving_what_nobody_changed_stores_nothing(lyrics, page):
    lyrics.click("lyricsSave")
    assert lyrics.text("title-lyrics") == "Lyrics" and lyrics.store.source(1) == "search"


def test_new_lines_are_estimated_and_can_be_checked(lyrics, page):
    lyrics.type("Something new\r" + "And more\r")
    lyrics.click("lyricsSave")
    assert lyrics.store.estimated(1) == [0, 1]
    assert message(lyrics) == ("2 timings estimated", "Check")
    lyrics.play(2)                                      # the queue moves on
    lyrics.click("toastAction")
    wait(50)
    assert lyrics.text("title-lyrics") == "Edit timings"
    assert lyrics.vm("lyricTimingVM").track_id == 1 and lyrics.vm("lyricTimingVM").estimated == [0, 1]
    assert "Track 0" in lyrics.seen("draftNotice").property("text")


def test_other_words_ask_before_the_timings_go(lyrics, page):
    before = lyrics.store.get(1)
    lyrics.key(Qt.Key_A, Qt.ControlModifier)
    paste(lyrics, "aaaa bbbb\ncccc\ndddd eeee")
    lyrics.click("lyricsSave")
    assert asked(lyrics) == ["otherWordsDialog"] and lyrics.store.get(1) == before
    dialog(lyrics, "otherWordsDialog").close()
    wait(250)
    assert lyrics.text("title-lyrics") == "Edit words"
    lyrics.click("lyricsSave")
    dialog(lyrics, "otherWordsDialog").confirmed.emit()
    assert lyrics.store.get(1) == "[ar:Someone]\naaaa bbbb\ncccc\ndddd eeee"
    assert lyrics.text("title-lyrics") == "Lyrics" and not lyrics.lyrics.is_synced


def test_an_empty_page_asks_before_the_lyrics_go(lyrics, page):
    lyrics.key(Qt.Key_A, Qt.ControlModifier)
    lyrics.key(Qt.Key_Backspace)
    lyrics.click("lyricsSave")
    assert asked(lyrics) == ["deleteLyricsDialog"] and lyrics.store.get(1)
    dialog(lyrics, "deleteLyricsDialog").confirmed.emit()
    assert lyrics.store.get(1) is None and lyrics.item("lyricsEmptyState").isVisible()


def test_escape_cancels_and_asks_after_a_change(lyrics, page):
    lyrics.key(Qt.Key_Escape)
    wait(250)
    assert not guard(lyrics) and lyrics.text("title-lyrics") == "Lyrics"
    menu(lyrics)
    pick(lyrics, "Edit words")
    lyrics.type("x")
    lyrics.key(Qt.Key_Escape)
    wait(250)
    answer(lyrics, True)
    assert lyrics.text("title-lyrics") == "Lyrics" and "x" not in lyrics.store.get(1)


def test_words_can_be_written_from_nothing(lyrics):
    lyrics.play(3)
    lyrics.item("lyricsEditor").open("words")
    wait(50)
    assert lyrics.seen("lyricsPage").property("text") == ""
    lyrics.type("First\rSecond")
    lyrics.key(Qt.Key_S, Qt.ControlModifier)
    assert lyrics.store.get(3) == "First\nSecond" and lyrics.lyrics.plain_text == "First\nSecond"


@pytest.mark.parametrize("width", [220, 420, 900])
def test_a_mark_shows_where_a_line_begins_while_any_of_them_wraps(lyrics, width):
    lyrics.store.save(1, "[00:01.00]One\n[00:03.00]" + " ".join([LONG] * 3) + "\n\n[00:20.00]Two", "search", write_tag=False)
    wide(lyrics, width)
    lyrics.item("lyricsEditor").open("words")
    wait(100)
    page = lyrics.seen("lyricsPage")

    def marks():
        return sorted(i.y() for i in below(page) if i.objectName() == "lyricsLineMark" and i.isVisible())

    text = page.property("text")
    starts = [page.positionToRectangle(text.index(line)) for line in ("One", LONG, "Two")]
    assert page.property("lineCount") > 4 and len(marks()) == 3, "and none for a blank line"
    for at, start in zip(marks(), starts):
        assert start.y() <= at < start.y() + start.height()
    page.setProperty("text", "One\n\nTwo")
    wait(50)
    assert marks() == []


@pytest.mark.parametrize("width", [220, 420, 900])
def test_the_page_is_as_wide_as_lyrics_to_read(lyrics, width):
    lyrics.play(2)
    wide(lyrics, width)
    line = next(i for i in below(lyrics.seen("lyricsScroller")) if i.objectName() == "lyricsLine")
    reading = lyrics.at(line, 0).x(), line.width()
    lyrics.item("lyricsEditor").open("words")
    wait(50)
    page, panel = lyrics.seen("lyricsPage"), lyrics.panel("lyrics")
    left = page.property("leftPadding")
    assert page.width() == panel.width(), "a click beside the words is on the page too"
    assert lyrics.at(page, 0).x() + left == pytest.approx(max(reading[0], lyrics.at(panel, 0).x() + 12), abs=1)
    assert left == page.property("rightPadding") and page.width() - 2 * left <= reading[1] + 1


def test_the_caret_stays_in_sight(lyrics, page):
    paste(lyrics, "\n".join(f"Line {number}" for number in range(120)))
    wait(50)
    flick = page.parentItem().parentItem()
    caret = page.property("cursorRectangle")
    assert flick.property("contentY") > 0
    assert flick.property("contentY") <= caret.y() and caret.bottom() <= flick.property("contentY") + flick.height()


def test_the_words_are_drawn_up_to_both_edges(lyrics, page):
    """Qt cuts the text of a page off where its padding begins, not where the panel ends."""
    page.setProperty("text", "\n".join(["Something to see"] * 120))
    flick = page.parentItem().parentItem()
    flick.setProperty("contentY", 600.0)
    wait(100)
    image = lyrics.window.grabWindow()
    left = lyrics.at(page, 0).x() + round(page.property("leftPadding"))
    top = flick.mapToScene(QPointF(0, 0)).toPoint().y()

    def drawn(first, rows):
        return len({image.pixel(x, y) for x in range(left, left + 80) for y in range(first, first + rows)}) > 5

    line = round(page.property("cursorRectangle").height())
    assert drawn(top, line + 2) and drawn(top + round(flick.height()) - line - 2, line + 2)


def test_only_a_long_page_scrolls(lyrics, page):
    flick = page.parentItem().parentItem()
    assert page.height() + flick.property("bottomMargin") <= flick.height()
    page.setProperty("text", "\n".join(["Something to see"] * 120))
    wait(50)
    assert flick.property("contentHeight") > flick.height() and flick.property("bottomMargin") > 0


def test_page_down_goes_a_page_down(lyrics, page):
    paste(lyrics, "\n".join(f"Line {number}" for number in range(120)))
    lyrics.key(Qt.Key_Home, Qt.ControlModifier)
    assert page.property("cursorPosition") == 0
    height, was = page.parentItem().parentItem().height(), page.property("cursorRectangle").y()
    lyrics.key(Qt.Key_PageDown)
    moved = page.property("cursorRectangle").y() - was
    assert height * 0.8 < moved <= height
    lyrics.key(Qt.Key_PageUp, Qt.ShiftModifier)
    assert page.property("cursorPosition") == 0 and page.property("selectedText")


def test_a_song_that_was_deleted_leaves_the_page_open(lyrics, page, backend):  # noqa: F811
    lyrics.type("x")
    lyrics.play(2)
    backend.get_service("track_service").delete_track(1)
    lyrics.click("lyricsSave")
    assert "library" in message(lyrics)[0] and page.property("text") == "x" + SHEET


def test_its_keys_are_still_its_own_after_another_page(lyrics, page):
    """Letters wait for a click, but Ctrl+Z would undo the arrangement of the panels."""
    lyrics.lay(["home"], ["lyrics", "queue"])
    lyrics.type("oh ")
    lyrics.item("lyricsPage").setProperty("text", "Uno\nTwo\n\nThree")
    lyrics.item("lyricsPage").forceActiveFocus()
    lyrics.key(Qt.Key_End)
    lyrics.type("!")
    lyrics.show("queue")
    lyrics.show("lyrics")
    page, undos, heard = lyrics.seen("lyricsPage"), lyrics.undos, []
    assert not page.hasActiveFocus() and page.property("text").startswith("Uno!")
    lyrics.type("x")
    assert "x" not in page.property("text")
    lyrics.player.audio_backend.play = lambda: heard.append("play")
    lyrics.key(Qt.Key_Space)
    assert heard == ["play"], "and Space is the player's"
    lyrics.key(Qt.Key_Z, Qt.ControlModifier)
    assert not page.property("text").startswith("Uno!") and lyrics.undos == undos
    lyrics.key(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
    assert page.property("text").startswith("Uno!") and lyrics.undos == undos
    lyrics.key(Qt.Key_Escape)
    assert asked(lyrics) == ["discardLyricsDialog"]
    answer(lyrics, False)
    lyrics.key(Qt.Key_S, Qt.ControlModifier)
    assert "Uno!" in lyrics.store.get(1)


def test_a_search_that_ends_now_leaves_the_page_alone(lyrics, page):
    lyrics.type("oh ")
    lyrics.lyrics._on_fetch_found(1, "Other words\nwithout any times")
    assert "kept" in message(lyrics)[0] and page.property("text") == "oh " + SHEET
    lyrics.key(Qt.Key_S, Qt.ControlModifier)
    assert "[00:01.00]oh One" in lyrics.store.get(1) and not asked(lyrics)
    lyrics.lyrics._on_fetch_found(1, "Other words")
    assert lyrics.store.get(1) == "Other words", "nothing is open any more"
