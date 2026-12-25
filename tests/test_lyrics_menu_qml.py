"""The lyrics panel's heading: its menu, and Cancel and Save while something is edited.

Driven with real input in the real shell, because half of it is where things are: a
page's own buttons are in the heading of whichever panel shows it.
"""
from pathlib import Path

import pytest
from PySide6.QtCore import QMetaObject, QObject, QPointF, Qt
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_panel_controls import pick, rows
from test_panels import live  # noqa: F401
from test_quilt_music_panels import below, columns, settle
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

SYNCED = "[ar:Someone]\n[00:01.00]One\n[00:06.00]Two\n\n[00:12.00]Three"
PLAIN = "One\n\nTwo"


@pytest.fixture
def lyrics(live):  # noqa: F811
    """Synced lyrics on track 1, plain ones on 2, none on 3, all found and not written."""
    live.store.save(1, SYNCED, "search", write_tag=False)
    live.store.save(2, PLAIN, "search", write_tag=False)
    live.lay("home", "lyrics")
    return live


def menu(live):  # noqa: F811
    live.click("lyricsMenuButton")
    wait(150)
    return rows(live)


def shut(live):  # noqa: F811
    live.key(Qt.Key_Escape)
    wait(200)


def wide(live, width, page="lyrics"):  # noqa: F811
    """Gives the lyrics a panel this wide."""
    state, whole = columns((page,), ("queue",)), live.dock.width()
    first, second = state["layout"]["main"]["row"]
    first["size"], second["size"] = width / whole, 1 - width / whole
    live.put_up(state)
    wait(100)
    assert live.panel(page).width() == pytest.approx(width, abs=6)


def change(live, words="Once"):  # noqa: F811
    """Other words in the first line of the page."""
    page = live.item("lyricsPage")
    page.setProperty("text", "\n".join([words, *page.property("text").split("\n")[1:]]))


def dialog(live, name):  # noqa: F811
    return live.window.findChild(QObject, name)


def asked(live):  # noqa: F811
    """The question that is open, by name. The lyrics ask their own, not the window's."""
    return [name for name in ("otherWordsDialog", "deleteLyricsDialog", "discardLyricsDialog")
            if dialog(live, name).property("visible")]


def answer(live, yes):  # noqa: F811
    """Throws the edits away, or keeps editing."""
    assert asked(live) == ["discardLyricsDialog"]
    question = dialog(live, "discardLyricsDialog")
    if yes:
        question.confirmed.emit()
    question.close()
    wait(250)


# ---------------------------------------------------------------------- the menu


def test_the_menu_for_synced_and_plain_lyrics(lyrics):
    assert menu(lyrics) == ["Edit words", "Edit timings", "Search again", "Export"]
    pick(lyrics, "Export")
    wait(150)
    beside = [row for row in rows(lyrics) if row not in ("Edit words", "Edit timings", "Search again", "Export")]
    assert beside == ["Synced (.lrc)", "Plain text (.txt)"]
    shut(lyrics)
    shut(lyrics)
    assert rows(lyrics) == []
    lyrics.play(2)
    assert menu(lyrics) == ["Edit words", "Add timings", "Search again", "Export as .txt"]
    shut(lyrics)
    lyrics.play(3)
    assert not lyrics.there("lyricsMenuButton"), "the page offers Search and Write itself"
    assert lyrics.item("lyricsEmptyState").isVisible()


def test_the_button_also_closes_the_menu(lyrics):
    assert menu(lyrics)
    lyrics.click("lyricsMenuButton")
    wait(250)
    assert rows(lyrics) == []
    assert menu(lyrics)


def test_the_menu_works_from_the_keyboard(lyrics):
    lyrics.seen("lyricsMenuButton").forceActiveFocus(Qt.TabFocusReason)
    lyrics.key(Qt.Key_Return)
    wait(150)
    assert len(rows(lyrics)) == 4
    lyrics.key(Qt.Key_Down)
    lyrics.key(Qt.Key_Return)
    assert lyrics.text("title-lyrics") == "Edit words"


def test_the_menu_goes_where_the_panel_goes(lyrics):
    lyrics.choose("lyrics", "Open in new window")
    wait(150)
    win = lyrics.panel("lyrics").window()
    assert win != lyrics.window
    button, = [i for i in below(win.contentItem()) if i.objectName() == "lyricsMenuButton" and i.isVisible()]
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, lyrics.at(button))
    wait(200)
    assert "Edit words" in [i.property("text") for i in below(win.contentItem())
                            if i.isVisible() and i.inherits("QQuickMenuItem")]


# ------------------------------------------------------------------------ export


@pytest.mark.parametrize("track, way, suffix, written", [
    (1, ["Export", "Synced (.lrc)"], "lrc", SYNCED),
    (1, ["Export", "Plain text (.txt)"], "txt", "One\nTwo\n\nThree"),
    (2, ["Export as .txt"], "txt", PLAIN),
])
def test_export_offers_both_only_when_synced(lyrics, tmp_path, track, way, suffix, written):
    lyrics.play(track)
    lyrics.lyrics._export_folder = tmp_path
    menu(lyrics)
    for step in way:
        pick(lyrics, step)
        wait(150)
    picker = dialog(lyrics, "lyricsExportPicker")
    assert picker.property("visible") and picker.property("defaultSuffix") == suffix
    target = Path(picker.property("selectedFile").toLocalFile())
    assert target.parent == tmp_path and target.suffix == "." + suffix
    lyrics.play(3)                      # the queue moves on while the dialog is open
    QMetaObject.invokeMethod(picker, "accept")
    settle()
    assert target.read_text(encoding="utf-8") == written + "\n"


# ----------------------------------------------------------------- searching again


@pytest.fixture
def found(monkeypatch):
    monkeypatch.setattr("app.lyrics.workers.lookup_lyrics", lambda title, artist: "[00:02.00]Found")


def test_searching_again_asks_only_about_lyrics_edited_by_hand(lyrics, found):
    menu(lyrics)
    pick(lyrics, "Search again")
    wait(300)
    assert not dialog(lyrics, "replaceLyricsDialog").property("visible")
    assert lyrics.store.get(1) == "[00:02.00]Found"

    lyrics.store.save(1, "[00:03.00]Mine", "manual", write_tag=False)
    menu(lyrics)
    pick(lyrics, "Search again")
    wait(300)
    asked = dialog(lyrics, "replaceLyricsDialog")
    assert asked.property("visible") and lyrics.store.get(1) == "[00:03.00]Mine"
    lyrics.play(2)                      # it was about the other song
    asked.confirmed.emit()
    wait(300)
    assert lyrics.store.get(1) == "[00:03.00]Mine" and lyrics.store.get(2) == PLAIN
    asked.close()
    lyrics.play(1)
    menu(lyrics)
    pick(lyrics, "Search again")
    wait(300)
    asked.confirmed.emit()
    asked.close()
    wait(400)
    assert lyrics.store.get(1) == "[00:02.00]Found"


# ------------------------------------------------------------------- the heading


def test_nothing_is_under_the_title_but_lyrics(lyrics):
    body = lyrics.panel("lyrics").property("body")
    assert lyrics.seen("lyricsScroller").mapToItem(body, QPointF(0, 0)).y() == 0
    assert not [i for i in below(body) if i.isVisible() and i.property("text") == "LYRICS"]
    assert lyrics.text("title-lyrics") == "Lyrics"


@pytest.mark.parametrize("entry", ["Edit words", "Edit timings"])
def test_the_heading_becomes_the_editors(lyrics, entry):
    menu(lyrics)
    pick(lyrics, entry)
    assert lyrics.text("title-lyrics") == entry
    assert not lyrics.there("lyricsMenuButton") and not lyrics.there("lyricsScroller")
    # What closes the panel is not next to what closes the editor.
    QTest.mouseMove(lyrics.window, lyrics.at(lyrics.seen("heading-lyrics")))
    wait(100)
    assert not lyrics.there("close-lyrics") and not lyrics.there("detach-lyrics")
    lyrics.click("heading-lyrics", Qt.NoModifier, Qt.RightButton)
    assert "Close panel" in rows(lyrics)
    shut(lyrics)

    if entry == "Edit words":
        change(lyrics)
    else:
        lyrics.vm("lyricTimingVM").move(0, 2.5)
    lyrics.click("lyricsSave")
    assert lyrics.text("title-lyrics") == "Lyrics" and lyrics.there("lyricsMenuButton")
    assert ("[00:01.00]Once" if entry == "Edit words" else "[00:02.50]One") in lyrics.store.get(1)
    assert lyrics.there("close-lyrics")


def test_adding_timings_has_the_heading_of_an_editor(lyrics):
    lyrics.play(2)
    menu(lyrics)
    pick(lyrics, "Add timings")
    assert lyrics.vm("lyricTimingVM").tapping and lyrics.text("title-lyrics") == "Add timings"
    assert not lyrics.seen("lyricsSave").isEnabled(), "no line has a time yet"
    lyrics.click("lyricsCancel")
    assert not lyrics.vm("lyricTimingVM").is_open and lyrics.store.get(2) == PLAIN
    assert lyrics.text("title-lyrics") == "Lyrics"


def test_cancel_asks_only_after_a_change(lyrics):
    before = lyrics.store.get(1)
    for first in (None, "Changed", "One"):          # nothing, a change, and that taken back
        menu(lyrics)
        pick(lyrics, "Edit words")
        for words in {"Changed": ["Changed"], "One": ["Changed", "One"]}.get(first, []):
            change(lyrics, words)
        lyrics.click("lyricsCancel")
        wait(250)
        assert asked(lyrics) == (["discardLyricsDialog"] if first == "Changed" else []), first
        if asked(lyrics):
            answer(lyrics, False)
            assert lyrics.words()[0] == "Changed" and lyrics.text("title-lyrics") == "Edit words"
            lyrics.click("lyricsCancel")
            wait(250)
            answer(lyrics, True)
        assert lyrics.text("title-lyrics") == "Lyrics"
    assert lyrics.store.get(1) == before


@pytest.mark.parametrize("width", [220, 300, 420, 620])
@pytest.mark.parametrize("entry", ["", "Edit words", "Edit timings"])
def test_the_heading_has_room_for_all_of_it(lyrics, width, entry):
    wide(lyrics, width)
    if entry:
        menu(lyrics)
        pick(lyrics, entry)
        wait(100)
    panel = lyrics.panel("lyrics")

    def edges(name):
        item = lyrics.seen(name)
        left = item.mapToItem(panel, QPointF(0, 0)).x()
        return left, left + item.width()

    title = lyrics.seen("title-lyrics")
    assert title.property("text") == (entry or "Lyrics") and not title.property("truncated")
    placed = [edges("title-lyrics"), *map(edges, ("lyricsCancel", "lyricsSave") if entry else ("lyricsMenuButton",))]
    for (_, right), (left, _) in zip(placed, placed[1:]):
        assert right <= left + 1, placed
    assert 0 <= placed[0][0] and placed[-1][1] <= panel.width()


def test_the_buttons_that_show_on_hover_are_beside_the_menu(lyrics):
    lyrics.click("title-lyrics")
    QTest.mouseMove(lyrics.window, lyrics.at(lyrics.seen("heading-lyrics")))
    wait(100)
    across = [lyrics.at(lyrics.seen(name)).x() for name in ("detach-lyrics", "close-lyrics", "lyricsMenuButton")]
    assert across == sorted(across) and len(set(across)) == 3


@pytest.mark.parametrize("entry", ["", "Edit words"])
def test_the_rest_of_the_heading_still_moves_the_panel(lyrics, entry):
    if entry:
        menu(lyrics)
        pick(lyrics, entry)
    lyrics.drag("heading-lyrics", lyrics.side("home", "left"))
    wait(200)
    assert lyrics.tree == ["lyrics", "home"]
    assert lyrics.text("title-lyrics") == (entry or "Lyrics")
