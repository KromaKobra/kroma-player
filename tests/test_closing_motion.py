"""A panel closed with its × is covered by the ones beside it, which can be seen.

Only that: what closing does to the layout, to Back and to undo is done at once, and is in
test_closed_panels.py. The window is opened with less motion, as in the other tests, and
`moving` turns the app's own back on.
"""
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest

from app.gui.quilt import runtime_root
from test_closed_panels import shape
from test_drop_guides import moving, until  # noqa: F401
from test_panels import RAIL, live  # noqa: F401
from test_pull_to_close import SHUT, ask, pull
from test_quilt_music_panels import settle, wait
from test_quilt_navigation import Albums, answer, guard, wall  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


def leaving(live):
    """What is being covered, or None."""
    found = [one for one in live.window.findChildren(QQuickItem, "closingPanel") if one.isVisible()]
    assert len(found) < 2
    return found[0] if found else None


def box(live, item):
    at = item.mapToItem(live.dock, QPointF(0, 0))
    return at.x(), at.y(), item.width(), item.height()


def press(live, page):
    """The ×, without waiting for anything."""
    close = live.seen("close-" + page)
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(close))


def frames(live, *pages):
    """Where each of these pages' panels is, and what is left of the closing one, until it is gone."""
    seen = []
    until(lambda: not leaving(live) or seen.append(
        [box(live, leaving(live))] + [box(live, live.panel(page)) for page in pages]))
    return seen


def test_both_sides_close_over_a_panel(moving):  # noqa: F811
    live = moving  # noqa: F811
    shape(live, "columns-3")
    was, page = live.rect("queue"), live.item("queueView")
    where, size = page.mapToScene(QPointF(0, 0)), (page.width(), page.height())
    kept = []
    page.widthChanged.connect(lambda: kept.append(page.width()))
    press(live, "queue")
    assert live.tree == ["songs", "lyrics"], "it has closed already"
    assert page.isVisible() and page.mapToScene(QPointF(0, 0)) == where and (page.width(), page.height()) == size
    seen = frames(live, "songs", "lyrics")
    assert len(seen) > 2
    for gone, songs, lyrics in seen:
        assert songs[0] + songs[2] == pytest.approx(gone[0], abs=.01), "nothing between them"
        assert gone[0] + gone[2] == pytest.approx(lyrics[0], abs=.01)
        assert gone[1] == was[1] and gone[3] == was[3]
    widths = [gone[2] for gone, *_ in seen]
    assert widths == sorted(widths, reverse=True) and was[2] > widths[0] > widths[-1]
    middle = was[0] + was[2] / 2
    assert all(gone[0] <= middle + 1 and gone[0] + gone[2] >= middle - 1 for gone, *_ in seen)
    assert not kept, "it is covered and not squeezed"
    assert not page.isVisible()
    settle()
    assert live.rect("songs")[2] == pytest.approx(middle, abs=1) and live.rect("lyrics")[0] == pytest.approx(middle, abs=1)
    live.sound()


@pytest.mark.parametrize("layout, page, stays", [
    ("columns-3", "songs", "right"), ("columns-3", "lyrics", "left"),
    ("wide-stack", "songs", "right"), ("wide-stack", "queue", "bottom"), ("wide-stack", "lyrics", "top")])
def test_one_at_the_end_is_covered_from_one_side(moving, layout, page, stays):  # noqa: F811
    """`stays` is the side of it that the only neighbor is on."""
    live = moving  # noqa: F811
    shape(live, layout)
    x, y, width, height = live.rect(page)
    press(live, page)
    seen = [gone for gone, in frames(live)]
    assert len(seen) > 2
    for one in seen:
        fixed = {"right": (one[0], x), "left": (one[0] + one[2], x + width),
                 "bottom": (one[1], y), "top": (one[1] + one[3], y + height)}[stays]
        assert fixed[0] == pytest.approx(fixed[1], abs=.01)
    along = 2 if stays in ("left", "right") else 3
    assert seen[0][along] > seen[-1][along] and seen[0][5 - along] == seen[-1][5 - along]
    settle()
    live.sound()


def test_a_column_closes_over_it_together(moving):  # noqa: F811
    live = moving  # noqa: F811
    shape(live, "wide-stack")
    press(live, "songs")
    for gone, queue, lyrics in frames(live, "queue", "lyrics"):
        assert queue[0] == lyrics[0] == pytest.approx(gone[0] + gone[2], abs=.01)


@pytest.mark.parametrize("name", RAIL)
def test_every_page_can_be_covered(moving, name):  # noqa: F811
    live, page = moving, name.lower()  # noqa: F811
    others = [one for one in ("queue", "songs", "lyrics") if one != page][:2]
    live.lay(others[0], page, others[1])
    live.click("heading-" + page)
    press(live, page)
    assert leaving(live).property("body").childItems(), "its page is still in it"
    frames(live)
    settle()
    assert live.tree == others and live.focused() == others[0]
    live.click("nav_" + name)
    assert live.panel(page)
    live.sound()


def test_the_menu_does_the_same(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue")
    assert live.choose("queue", "Close panel")
    assert leaving(live)
    frames(live)


def test_an_extra_page_is_covered_with_its_name(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "home")
    live.link("home", "openAlbum", 1)
    live.link("songs", "openAlbum", 2)
    page = live.tree[0]
    name = live.panel(page).property("title")
    press(live, page)
    assert live.text("title-" + page) == name
    frames(live)
    live.back()
    assert live.tree == [page, "album"]


@pytest.mark.parametrize("width", [900, 1900], ids=["over it", "beside it"])
def test_the_editor_is_covered_with_its_page(moving, width):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue")
    live.window.resize(width, 900)
    settle()
    live.link("songs", "editTrack", 2)
    wait(400)
    sheet, was = live.item("editSheet"), live.panel("songs")
    assert was.property("covered") == (width == 900)
    where, size = sheet.mapToScene(QPointF(0, 0)), (sheet.width(), sheet.height())
    page = live.item("libraryTable").width()
    press(live, "songs")
    assert live.tree == "queue" and live.editor is None, "it has closed already"
    seen = []
    until(lambda: not leaving(live) or seen.append(
        (sheet.isVisible() and live.there("editorNext"), sheet.mapToScene(QPointF(0, 0)), (sheet.width(), sheet.height()),
         live.item("libraryTable").width())))
    assert seen and all(one == (True, where, size, page) for one in seen), seen[:1]
    settle()
    assert not sheet.isVisible()
    live.link("queue", "editTrack", 1)
    assert sheet.isVisible() and live.editor == ("queue", "track", 1)
    live.sound()


def test_less_motion_closes_it_at_once(live):  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    press(live, "queue")
    assert not leaving(live)
    assert live.rect("songs")[2] == live.rect("lyrics")[2] == round(live.dock.width() / 2)


def test_pulling_and_forward_have_none_of_it(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    pull(live, "songs", "right", SHUT)
    assert live.tree == ["queue", "lyrics"] and not leaving(live)
    live.back()
    QTest.keyClick(live.window, Qt.Key_Right, Qt.AltModifier)
    assert live.tree == ["queue", "lyrics"] and not leaving(live)


def test_unsaved_edits_are_asked_about_first(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("queue", "songs")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    press(live, "songs")
    wait(100)
    assert guard(live) and not leaving(live) and live.tree == ["queue", "songs"]
    answer(live, True)
    assert live.tree == "queue"
    frames(live)
    live.sound()


# ----------------------------------------------------- something else in the meantime


def test_back_in_the_meantime(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    before = live.places()
    press(live, "queue")
    wait(60)
    QTest.keyClick(live.window, Qt.Key_Left, Qt.AltModifier)
    assert not leaving(live) and live.tree == ["songs", "queue", "lyrics"]
    wait(400)
    assert live.places() == before
    live.sound()


def test_another_one_closes_in_the_meantime(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics", "artwork")
    press(live, "queue")
    wait(40)
    live.dock.dismiss(live.dock.panelOf("songs"), False)
    assert leaving(live).property("page") == "songs"
    for gone, lyrics in frames(live, "lyrics"):
        assert gone[0] == 0 and gone[2] == pytest.approx(lyrics[0], abs=.01)
    wait(100)
    assert live.tree == ["lyrics", "artwork"]
    live.sound()


def test_its_page_opens_elsewhere_in_the_meantime(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    press(live, "queue")
    wait(40)
    live.click("nav_Queue")
    assert live.tree == ["songs", "queue"]
    wait(400)
    live.sound()


def test_the_window_changes_in_the_meantime(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    press(live, "queue")
    wait(60)
    live.window.resize(1200, 700)
    wait(20)
    assert not leaving(live)
    wait(400)
    live.sound()


def test_what_is_being_covered_cannot_be_used(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    rows = live.at(live.panel("queue"), .5, .2)
    press(live, "queue")
    assert leaving(live)
    for button in (Qt.LeftButton, Qt.RightButton):
        QTest.mouseClick(live.window, button, Qt.NoModifier, rows)
    assert live.tree == ["songs", "lyrics"] and live.used == "songs"
    wait(400)
    assert not [i for i in live.window.findChildren(QObject) if i.inherits("QQuickPopup") and i.property("opened")]


def test_nothing_is_left_of_it(moving):  # noqa: F811
    live = moving  # noqa: F811
    for _ in range(3):
        live.lay("songs", "queue", "lyrics")
        press(live, "queue")
        frames(live)
        settle()
    assert not live.window.findChildren(QQuickItem, "closingPanel")
    assert ask(live, "workspace.leaving === null") and ask(live, "workspace.style.animationDuration") == 0


@pytest.mark.parametrize("page", ["songs", "queue"])
def test_nothing_of_it_stays_on_screen(moving, page):  # noqa: F811
    """Without a graphics card Qt draws icons that are clipped off altogether."""
    live = moving  # noqa: F811

    def close():
        shape(live, "columns-3")
        wait(100)
        press(live, page)
        frames(live)
        wait(500)
        return live.window.grabWindow()
    seen = close()
    ask(live, "Appearance.reducedMotion = true")
    assert seen == close()


def test_artwork_waits_for_its_last_size(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("artwork", "queue")
    press(live, "queue")
    assert ask(live, "LiveResize.active")
    frames(live)
    assert not ask(live, "LiveResize.active")


def test_the_albums_stay_at_the_row_they_were_at(moving, wall):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("albums", "queue")
    albums = Albums(live)
    top, chosen = albums.browse()
    few = albums.grid.property("columns")

    def there():
        return albums.first <= top < albums.first + albums.grid.property("columns")
    press(live, "queue")
    on_the_way = []
    until(lambda: not leaving(live) or on_the_way.append(there()))
    assert len(on_the_way) > 2 and all(on_the_way)
    wait(300)
    assert albums.grid.property("columns") > few and there() and albums.selected == chosen
    # Nothing holds it any longer.
    albums.grid.setProperty("contentY", albums.grid.property("originY"))
    wait(50)
    assert albums.first == 0


def test_it_is_saved_as_closed(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    press(live, "queue")
    assert len(live.saved()["shows"]) == 2
