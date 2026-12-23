"""The controls around the panels: headings, their menus, the sidebar and the title bar.

Everything a drag does can be done from here, with the mouse or the keyboard.
"""
import re
import time

from PySide6.QtCore import QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QAccessible, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import pytest

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_panels import live  # noqa: F401
from test_quilt_music_panels import below, settle
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

PAGES = {"Library": ["Home", "Search", "Songs", "Albums", "Artists", "Playlists", "Statistics"],
         "Now playing": ["Queue", "Lyrics", "Details", "Artwork"], "Tools": ["Import", "Settings"]}
EVERY = [page for section in PAGES.values() for page in section]
LAYOUTS = ["One panel", "Two columns", "Three columns", "Four columns", "One wide, two small", "Two by two"]
MOVES = ["Move left", "Move right", "Move up", "Move down"]


def rows(live):
    """The rows of the open menus, from the top."""
    found = [i for i in below(live.window.contentItem())
             if i.isVisible() and i.inherits("QQuickMenuItem") and i.property("text")]
    return [i.property("text") for i in sorted(found, key=lambda i: (live.at(i).x() // 200, live.at(i).y()))]


def arrange(live, page):
    live.click("heading-" + page, Qt.NoModifier, Qt.RightButton)


def pick(live, *texts):
    for text in texts:
        live.click(live.row(text))
        wait(60)


def go_to(live, text):
    """Down the open menu to a row, with the keyboard."""
    for _ in range(40):
        lit = [i.property("text") for i in below(live.window.contentItem())
               if i.isVisible() and i.inherits("QQuickMenuItem") and i.property("highlighted")]
        if lit and lit[-1] == text:
            return
        QTest.keyClick(live.window, Qt.Key_Down)
    raise AssertionError(f"no way to {text}: {rows(live)}")


# ---------------------------------------------------------------------- the heading


def test_the_title_chooses_the_page(live):
    live.lay("queue", "songs")
    live.click("title-queue")
    assert rows(live) == EVERY
    headings = [i for i in below(live.window.contentItem()) if i.metaObject().className().startswith("MenuHeading") and i.isVisible()]
    top = min(live.at(live.row(page)).y() for page in EVERY)
    assert [i.property("text") for i in headings] == list(PAGES)
    assert 0 < live.at(headings[0]).y() < top and headings[0].height() > 16
    pick(live, "Lyrics")
    assert live.tree == ["lyrics", "songs"] and live.used == "lyrics"
    live.click("title-lyrics")
    assert [live.row(text).property("shortcutText") for text in ("Songs", "Albums", "Lyrics")] == ["Swap", "", ""]
    ids = live.ids
    pick(live, "Songs")
    assert live.tree == ["songs", "lyrics"] and live.ids == ids[::-1]


def test_a_chosen_page_is_remembered_there(live):
    live.lay("songs", "queue")
    chosen = live.ids[0]
    live.click("title-songs")
    pick(live, "Lyrics")
    live.click("nav_Artists")
    live.click("nav_Lyrics")
    assert live.dock.panelOf("lyrics") == chosen


def test_the_rest_of_the_heading_is_not_the_title(live):
    live.lay("songs", "queue")
    heading = live.seen("heading-queue")
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(heading, .6))
    settle()
    assert rows(live) == [] and live.used == "queue"


def test_the_arrange_menu_only_offers_what_works(live):
    live.lay("songs", "queue", "lyrics")
    arrange(live, "queue")
    assert rows(live) == ["Move left", "Move right", "Open to the right", "Open below", "Close panel"]
    live.key(Qt.Key_Escape)
    arrange(live, "songs")
    assert rows(live) == ["Move right", "Open to the right", "Open below", "Close panel"]
    live.key(Qt.Key_Escape)
    live.lay("songs")
    arrange(live, "songs")
    assert rows(live) == ["Open to the right", "Open below"]


def test_the_menu_moves_a_panel(live):
    live.lay("songs", "queue", "lyrics", "details")
    assert live.dock.shape("grid")
    settle()
    for text, tree in (("Move down", [["lyrics", "queue"], ["songs", "details"]]),
                       ("Move right", [["lyrics", "queue"], ["details", "songs"]]),
                       ("Move up", [["lyrics", "songs"], ["details", "queue"]]),
                       ("Move left", [["songs", "lyrics"], ["details", "queue"]])):
        arrange(live, "songs")
        pick(live, text)
        assert live.tree == tree and live.used == "songs", text


def test_a_new_panel_from_the_menu_has_the_chosen_page(live):
    live.lay("songs", "queue")
    arrange(live, "queue")
    pick(live, "Open below")
    assert not {"Songs", "Queue"} & set(rows(live)), "they are on screen"
    pick(live, "Artwork")
    assert live.tree == ["songs", ["queue", "artwork"]] and live.used == "artwork"
    live.sound()


def test_a_panel_is_not_opened_without_room(live):
    live.lay("songs", "queue", "lyrics", "details")
    live.window.resize(1130, 900)
    settle()
    arrange(live, "queue")
    assert not live.row("Open to the right").isEnabled() and live.row("Open below").isEnabled()


def test_the_history_of_a_panel_is_behind_its_back_button(live):
    live.lay("songs", "queue")
    for page in ("Albums", "Artists", "Home"):
        live.click("nav_" + page)
    live.click("nav_Lyrics")
    live.click("back-home", Qt.NoModifier, Qt.RightButton)
    assert rows(live) == ["Home", "Artists", "Albums", "Songs"]
    pick(live, "Albums")
    assert live.tree == ["albums", "lyrics"] and live.history("albums")[1] == 1


def test_everything_can_be_done_from_the_keyboard(live):
    live.lay("songs", "queue", "home")
    live.seen("heading-queue").forceActiveFocus(Qt.TabFocusReason)
    live.key(Qt.Key_Return)
    go_to(live, "Lyrics")
    live.key(Qt.Key_Return)
    wait(200)
    assert live.tree == ["songs", "lyrics", "home"] and live.focused() == "lyrics"

    live.key(Qt.Key_F10, Qt.ShiftModifier)
    go_to(live, "Move right")
    live.key(Qt.Key_Return)
    wait(200)
    assert live.tree == ["songs", "home", "lyrics"] and live.focused() == "lyrics"

    live.key(Qt.Key_Menu)
    go_to(live, "Open below")
    live.key(Qt.Key_Right)
    wait(200)
    go_to(live, "Artwork")
    live.key(Qt.Key_Return)
    wait(200)
    assert live.tree == ["songs", "home", ["lyrics", "artwork"]] and live.focused() == "artwork"

    live.key(Qt.Key_Menu)
    go_to(live, "Close panel")
    live.key(Qt.Key_Return)
    wait(200)
    assert live.tree == ["songs", "home", "lyrics"] and live.focused() == "lyrics"
    live.sound()


def test_a_panel_in_its_own_window_can_only_come_back(live):
    live.window.setProperty("quiltWindows", True)
    live.lay("songs", "lyrics")
    live.dock.popOut(live.dock.panelOf("lyrics"))
    settle()
    panel = live.panel("lyrics")
    apart = panel.window()
    QTest.mouseClick(apart, Qt.RightButton, Qt.NoModifier, panel.mapToScene(QPointF(200, 20)).toPoint())
    wait(100)
    texts = [i.property("text") for i in below(apart.contentItem()) if i.isVisible() and i.inherits("QQuickMenuItem")]
    assert texts == ["Return to the main window"]
    apart.close()
    settle()
    assert sorted(live.tree) == ["lyrics", "songs"]


# ----------------------------------------------------------------------- the sidebar


def test_the_sidebar_is_in_three_sections(live):
    names = ["nav_" + page for page in EVERY]
    heights = [live.at(live.seen(name)).y() for name in names]
    assert heights == sorted(set(heights))
    texts = [i.property("text") for i in below(live.item("navRail")) if i.isVisible() and i.inherits("QQuickText")]
    assert [text for text in texts if text in PAGES] == list(PAGES)


def test_the_sidebar_marks_every_page_on_screen(live):
    live.lay("songs", "queue", "home")
    live.link("home", "openAlbum", 1)

    def marked():
        return {page: live.seen("nav_" + page).property("checked") for page in EVERY}
    assert [page for page, lit in marked().items() if lit] == ["Songs", "Albums", "Queue"]
    live.click("close-queue")
    assert [page for page, lit in marked().items() if lit] == ["Songs", "Albums"]


def hint(live):
    marker = live.item("openPreview")
    if not marker.isVisible():
        return None
    return [round(n) for n in (marker.x(), marker.y(), marker.width(), marker.height())], marker.property("label")


def rest_on(live, name):
    QTest.mouseMove(live.window, QPoint(live.window.width() // 2, 20))
    wait(20)
    QTest.mouseMove(live.window, live.at(live.seen(name)))
    wait(230)


def test_resting_on_a_page_shows_where_it_opens(live):
    for page in EVERY:
        live.open("three")
        shown = [one.lower() for one in EVERY if live.panel(one.lower())]
        rest_on(live, "nav_" + page)
        rect, label = hint(live)
        assert label == page + (" is here" if page.lower() in shown else " opens here")
        live.click("nav_" + page)
        assert live.rect(page.lower()) == rect, page
        assert hint(live) is None


def test_a_hint_goes_with_the_pointer_and_is_not_for_one_panel(live):
    live.open("three")
    QTest.mouseMove(live.window, live.at(live.seen("nav_Lyrics")))
    wait(50)
    assert hint(live) is None, "too soon"
    wait(200)
    assert hint(live)
    QTest.mouseMove(live.window, live.middle("songs"))
    wait(50)
    assert hint(live) is None
    live.seen("nav_Lyrics").forceActiveFocus(Qt.TabFocusReason)
    wait(230)
    assert hint(live)[1] == "Lyrics opens here"
    live.lay("songs")
    rest_on(live, "nav_Lyrics")
    assert hint(live) is None


def test_a_page_opens_in_a_new_panel_from_its_menu(live):
    live.lay("songs", "queue")
    live.click("nav_Lyrics", Qt.NoModifier, Qt.RightButton)
    pick(live, "Open in new panel")
    assert live.tree == ["songs", "queue", "lyrics"] and live.used == "lyrics"
    live.click("nav_Lyrics", Qt.NoModifier, Qt.RightButton)
    assert not live.row("Open in new panel").isEnabled(), "it is on screen"
    live.key(Qt.Key_Escape)
    live.window.resize(1000, 610)
    live.lay("songs", "queue", "lyrics")
    live.dock.shape("grid")
    settle()
    live.dock.add({"view": 8})
    settle()
    assert not live.dock.roomToAdd()
    # The sidebar is taller than this window, so the entry has to come into view first.
    live.seen("nav_Home").forceActiveFocus(Qt.TabFocusReason)
    settle()
    live.click("nav_Home", Qt.NoModifier, Qt.RightButton)
    assert not live.row("Open in new panel").isEnabled(), "there is no room"


def test_a_sidebar_that_is_too_tall_scrolls(live):
    live.window.resize(1000, 610)
    settle()
    first, last = live.seen("nav_Home"), live.seen("nav_Import")
    over, top = live.at(first), live.at(first).y()
    foot = live.at(live.seen("nav_Settings")).y() - 28
    assert live.at(last).y() > foot, "it does not fit"
    turn(live, over, 10)
    assert live.at(last).y() < foot and live.at(first).y() < top and live.tree == "home"
    turn(live, over, -20)
    assert live.at(first).y() == top


def turn(live, at, steps):
    """Turns the mouse wheel, down for more than none."""
    at = QPointF(at)
    for _ in range(abs(steps)):
        event = QWheelEvent(at, QPointF(live.window.position()) + at, QPoint(), QPoint(0, -120 if steps > 0 else 120),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        event.setTimestamp(int(time.monotonic() * 1000))
        QApplication.sendEvent(live.window, event)
        settle()
    wait(500)       # it glides to where it goes


def test_a_pin_opens_in_a_new_panel_too(live):
    live.vm("pinsVM").pin("album", 2)
    settle()
    live.lay("songs", "queue")
    pin = live.seen("pinned_album_2")
    live.click(pin, Qt.NoModifier, Qt.RightButton)
    pick(live, "Open in new panel")
    assert live.tree == ["songs", "queue", "album"] and live.vm("albumVM").albumId == 2
    assert live.seen("pinned_album_2").property("checked")
    live.drag("pinned_album_2", live.middle("songs"))
    assert live.tree == ["album", "queue", "songs"]


@pytest.mark.parametrize("panels", [1, 2])
def test_scrolling_over_the_sidebar_is_for_a_single_panel(live, panels):
    live.lay(*["songs", "queue"][:panels])
    before = live.tree
    turn(live, live.at(live.seen("nav_Songs")), 3)
    assert (live.tree == before) == (panels > 1)


# --------------------------------------------------------------------- the title bar


def test_mouse_back_uses_the_panel_under_the_pointer(live):
    live.open("three")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    assert live.used == "albums"
    QTest.mouseClick(live.window, Qt.BackButton, Qt.NoModifier, live.middle("lyrics"))
    settle()
    assert live.tree == ["albums", "queue", "details"]
    QTest.mouseClick(live.window, Qt.ForwardButton, Qt.NoModifier, live.middle("details"))
    settle()
    assert live.tree == ["albums", "queue", "lyrics"]


def test_the_title_bar_has_no_arrows(live):
    for name in ("navigationBackButton", "navigationForwardButton", "navigationHistoryButton"):
        assert not live.window.findChildren(QObject, name)


def test_layouts_come_first_in_the_workspace_menu(live):
    live.lay("songs")
    live.click("workspacesButton")
    assert rows(live) == [*LAYOUTS, "Add panel", "Default", "Listening", "Library Management",
                          "Save as new workspace…", "Manage workspaces…", "Undo layout change", "Reset layout"]
    pick(live, "Four columns")
    assert live.tree == ["songs", "queue", "lyrics", "artwork"]
    wait(300)
    live.click("workspacesButton")
    pick(live, "One wide, two small")
    assert live.tree == ["songs", ["queue", "lyrics"]]


def test_a_layout_without_room_says_so(live):
    live.window.resize(1000, 700)
    live.lay("songs")
    live.click("workspacesButton")
    row = live.row("Four columns")
    assert not row.isEnabled() and row.property("shortcutText") == "No room"
    assert live.row("Three columns").isEnabled()


def test_a_panel_is_added_with_a_page_and_never_empty(live):
    live.lay("songs", "queue")
    live.click("workspacesButton")
    pick(live, "Add panel")
    listed = rows(live)
    assert "Artwork" in listed and not {"Songs", "Queue"} & set(listed)
    pick(live, "Artwork")
    assert live.tree == ["songs", "queue", "artwork"] and live.used == "artwork"
    live.sound()


# --------------------------------------------------------------------------- words

OLD = re.compile(r"\b(main|tabs?|tabbed|groups?|grouped|stacks?|stacked)\b", re.I)


def words(live):
    """What the shell shows and says, without what is on the pages."""
    found = []

    def visit(item):
        if not item.isVisible():
            return
        for name in ("text", "tip", "title", "label", "shortcutText"):
            value = item.property(name)
            if isinstance(value, str) and value:
                found.append(value)
        said = QAccessible.queryAccessibleInterface(item)
        if said:
            found.extend(said.text(kind) for kind in (QAccessible.Text.Name, QAccessible.Text.Description))
        bodies = [live.dock.panel(one).property("body") for one in live.ids]
        for child in item.childItems():
            if child not in bodies:
                visit(child)
    visit(live.window.contentItem())
    return found


def test_the_words_main_and_tab_are_gone(live):
    live.vm("pinsVM").pin("album", 2)
    live.lay("songs", "queue", "lyrics")
    seen = words(live)
    fewest = len(seen)

    def menu(name, button, *more):
        live.click(name, Qt.NoModifier, button)
        wait(60)
        if more:
            pick(live, *more)
        shown = words(live)
        assert len(shown) > fewest, name
        seen.extend(shown)
        for _ in range(3):
            live.key(Qt.Key_Escape)
        wait(200)
    menu("title-songs", Qt.LeftButton)
    menu("heading-queue", Qt.RightButton)
    menu("heading-queue", Qt.RightButton, "Open below")
    menu("nav_Home", Qt.RightButton)
    menu("pinned_album_2", Qt.RightButton)
    menu("workspacesButton", Qt.LeftButton)
    live.drag("nav_Home", live.middle("songs"), release=False)
    seen.extend(words(live))
    live.key(Qt.Key_Escape)
    assert "Show Home here" in seen and "Close panel" in seen
    bad = {text for text in seen if OLD.search(text)}
    assert not bad
