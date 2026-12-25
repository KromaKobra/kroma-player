"""Editing happens over the page it was chosen on, and that page is there when it closes.

Beside the page where there is room, and over all of it where there is not. What goes in the
fields and what a save does is in test_track_edit.py and the tests of the other editors.
"""
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQml import QQmlExpression
from PySide6.QtTest import QTest
import pytest

from app.artwork import LARGE_SIZE
from app.gui.quilt import runtime_root
from app.models.track import Album, Track
from nocturne_shell import active
from test_drop_guides import moving, until  # noqa: F401
from test_panels import live, remove_album  # noqa: F401
from test_quilt_music_panels import below, columns, settle, wait
from test_quilt_navigation import Albums, answer, guard, js, wall  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_quilt_windows import Windows
from test_tile_size import backend  # noqa: F401
from test_track_drop import Drops
from test_track_edit import _PNG_BYTES
from tests.fakes.providers import CHANNEL, INSTRUMENTAL, RELEASE, VIDEO, FakeAudio, FakeMetadata, FakeRegistry, use_registry

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


def sized(live, width, *pages):  # noqa: F811
    """These pages side by side, `width` pixels for all of them."""
    live.put_up(columns(*[(page,) for page in pages], rail=360 if width < 800 else 240))
    live.window.resize(round(live.window.width() + width - live.dock.width()), 900)
    settle()
    assert live.dock.width() == width


def part(live, page, name):  # noqa: F811
    return live.panel(page).property(name)


def field(live, label):  # noqa: F811
    """The text box of a row of the editor."""
    row, = [i for i in below(live.item("editSheet")) if i.property("label") == label and i.property("placeholder") is not None]
    return next(i for i in below(row) if i.inherits("QQuickTextField"))


def retype(live, text, label="Title"):  # noqa: F811
    """Types over what a field has."""
    field(live, label).forceActiveFocus()
    live.key(Qt.Key_A, Qt.ControlModifier)
    live.type(text)


def ancestors(item):
    """What an item is in, from the inside out."""
    while item := item.parentItem():
        yield item


def tip(live, way):  # noqa: F811
    return live.seen(f"navigation{way}Button").property("tip")


def toast(live, name="navigationToast"):  # noqa: F811
    """What the window says, and whether it is an error."""
    one = live.window.findChild(QObject, name)
    return (one.property("message"), one.property("isError")) if one.property("shown") else None


def steps(live, page):  # noqa: F811
    """The history of a panel, as its pages with the kind of editor over each, and where it is."""
    from test_panels import QQmlExpression, json
    panel = live.panel(page)
    read = QQmlExpression(live.engine.contextForObject(panel), panel,
                          "JSON.stringify([history.entries.map(one => [one.view, one.editing?.kind ?? '']), history.cursor])")
    entries, cursor = json.loads(read.evaluate()[0])
    return [tuple(one) if one[1] else one[0] for one in entries], cursor


# --------------------------------------------------------------- where it opens


@pytest.mark.parametrize("page", ["songs", "queue", "details", "search", "home"])
def test_edit_opens_over_the_page_it_was_chosen_on(live, page):  # noqa: F811
    live.lay("albums", page)
    before = live.tree, live.places(), live.state("homes")
    live.link(page, "editTrack", 1)
    assert live.editor == (page, "track", 1)
    assert (live.tree, live.places(), live.state("homes")) == before
    live.sound()


@pytest.mark.parametrize("page, command, kind", [
    ("artists", "editArtist", "artist"), ("artist", "editArtist", "artist"), ("album", "editTrack", "track")])
def test_every_kind_does(live, page, command, kind):  # noqa: F811
    live.lay("home", "queue")
    if page != "artists":
        live.link("home", "openArtist" if page == "artist" else "openAlbum", 1)
    else:
        live.click("nav_Artists")
    live.link(page, command, 1)
    assert live.tree == [page, "queue"] and live.editor == (page, kind, 1)
    live.sound()


def test_it_opens_over_an_extra_page(live):  # noqa: F811
    live.lay("home", "artists")
    live.link("home", "openArtist", 1)
    live.link("artists", "openArtist", 2)
    extra = live.tree[1]
    assert extra.startswith("browse-")
    live.link(extra, "editArtist", 2)
    assert live.editor == (extra, "artist", 2) and live.vm("artistVM").artistId == 1
    live.click("editorClose")
    assert live.editor is None and live.tree == ["artist", extra]
    live.sound()


def test_a_command_from_the_window_is_for_the_panel_in_use(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Queue")
    live.window.editTrack(2)
    settle()
    assert live.editor == ("queue", "track", 2)


def test_it_stands_beside_a_wide_page_and_covers_a_narrow_one(live):  # noqa: F811
    for width, left, editor in [(1200, 740, 460), (700, 340, 360), (600, 600, 600)]:
        sized(live, width, "songs")
        live.link("songs", "editTrack", 1)
        body, side = part(live, "songs", "body"), part(live, "songs", "side")
        assert (body.width(), side.width()) == (left, editor)
        assert live.item("libraryTable").width() <= left
        assert side.mapToItem(live.dock, QPointF(0, 0)).x() == width - editor
        covered = width == 600
        assert (body.opacity(), body.isEnabled(), part(live, "songs", "covered")) == ((0, False, True) if covered else (1, True, False))
        assert body.isVisible(), "or the page would let go of its selection"
        live.click("editorClose")
        assert (body.width(), body.opacity(), body.isEnabled()) == (width, 1, True)


@pytest.mark.parametrize("how", ["edit", "back"])
def test_it_opens_at_the_top(live, how):  # noqa: F811
    """With the first field in sight, however far down the last one was."""
    sized(live, 1200, "songs")
    live.link("songs", "editTrack", 1)
    title = field(live, "Title")
    page = next(i for i in ancestors(title) if i.inherits("QQuickFlickable"))
    page.setProperty("contentY", page.property("contentHeight") - page.height())
    if how == "edit":
        live.click("editorClose")
        live.link("songs", "editTrack", 2)
        assert title.hasActiveFocus()
    else:
        live.back()
        live.forward()
    assert live.editor and page.property("contentY") == 0


def test_the_keyboard_goes_to_a_field_in_sight(live):  # noqa: F811
    """Another one is chosen from a menu while the editor is scrolled down and the list has the keyboard."""
    sized(live, 1200, "songs")
    live.link("songs", "editTrack", 1)
    title = field(live, "Title")
    page = next(i for i in ancestors(title) if i.inherits("QQuickFlickable"))
    page.setProperty("contentY", page.property("contentHeight") - page.height())
    live.item("libraryTable").forceActiveFocus()
    live.link("songs", "editTrack", 2)
    assert title.hasActiveFocus() and page.property("contentY") == 0


def test_the_sidebar_lights_the_page(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Queue")
    before = js(live.dock.property("lit")), live.window.property("viewIndex"), live.item("navRail").property("currentIndex")
    live.link("queue", "editTrack", 1)
    assert (js(live.dock.property("lit")), live.window.property("viewIndex"), live.item("navRail").property("currentIndex")) == before


def test_the_panel_keeps_its_name(live):  # noqa: F811
    live.lay("songs", "queue")
    live.link("queue", "editTrack", 1)
    assert live.panel("queue").property("title") == "Queue" and live.there("heading-queue")


def test_a_chip_opens_where_the_page_opens_links(live):  # noqa: F811
    live.lay("home", "queue")
    live.link("queue", "editTrack", 1)
    live.item("trackEditView").openArtistRequested.emit(1)
    settle()
    assert live.tree == ["artist", "queue"] and live.editor == ("queue", "track", 1)
    # From a page of the library that is the page itself, and the editor goes with it.
    live.link("artist", "editTrack", 2)
    live.item("trackEditView").openAlbumRequested.emit(3)
    settle()
    assert live.tree == ["album", "queue"] and live.editor is None
    live.sound()


# --------------------------------------------------------------- closing and going back


def test_closing_it_shows_the_page_as_it_was(live, wall):  # noqa: F811
    live.lay("albums")
    albums = Albums(live)
    before = albums.browse()  # scrolls, and selects an album
    live.link("albums", "editAlbum", 1)
    assert live.editor == ("albums", "album", 1)
    live.click("editorClose")
    assert live.editor is None and live.focused() == "albums"
    assert (albums.first, albums.selected) == before


def test_a_search_keeps_its_question(live):  # noqa: F811
    live.lay("home")
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type("trac")
    live.link("search", "editTrack", 1)
    live.item("searchView").editQuery("track 2")
    settle()
    live.click("editorClose")
    assert live.tree == "search" and live.item("searchView").property("query") == "track 2"
    assert live.text("globalSearchField") == "track 2"


def test_back_closes_it_and_forward_opens_it(live):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 2)
    name = live.vm("editVM").title
    assert tip(live, "Back") == "Back to Songs (Alt+Left)"
    assert steps(live, "songs") == ([4, (4, "track")], 1)
    live.back()
    assert live.editor is None and live.tree == ["songs", "queue"]
    assert tip(live, "Forward") == f"Forward to Edit track · {name} (Alt+Right)"
    live.sound()
    live.forward()
    assert live.editor == ("songs", "track", 2) and steps(live, "songs") == ([4, (4, "track")], 1)
    live.sound()


def test_a_page_opened_from_it_goes_back_to_it(live):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 2)
    live.link("songs", "openAlbum", 1)
    assert live.editor is None and live.tree == ["album", "queue"]
    live.back()
    assert live.editor == ("songs", "track", 2) and live.tree == ["songs", "queue"]
    live.back()
    assert live.editor is None and live.tree == ["songs", "queue"]
    live.sound()


def test_another_record_in_the_same_place_is_no_step(live):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 1)
    live.link("songs", "editTrack", 2)
    assert live.editor == ("songs", "track", 2) and steps(live, "songs") == ([4, (4, "track")], 1)
    live.back()
    assert live.editor is None
    # Another kind is.
    live.link("songs", "editTrack", 1)
    live.link("songs", "editArtist", 1)
    assert live.editor == ("songs", "artist", 1) and steps(live, "songs") == ([4, (4, "track"), (4, "artist")], 2)
    live.click("editorClose")
    assert live.editor is None and steps(live, "songs") == ([4, (4, "track"), (4, "artist")], 0)


@pytest.mark.parametrize("width", [1200, 600])
def test_choosing_the_page_underneath_closes_it(live, width):  # noqa: F811
    sized(live, width, "songs")
    live.link("songs", "editTrack", 1)
    live.click("nav_Songs")
    assert live.editor is None and live.tree == "songs" and live.focused() == "songs"
    assert steps(live, "songs") == ([4, (4, "track")], 0)


def test_a_link_to_a_page_in_sight_only_points_it_out(live):  # noqa: F811
    """Unless the editor is over all of it, when it would show nothing."""
    sized(live, 1400, "albums", "home")
    live.link("home", "openAlbum", 1)
    live.link("album", "editTrack", 1)
    live.click("nav_Albums")
    live.link("albums", "openAlbum", 1)
    assert live.editor == ("album", "track", 1) and live.used == "album"
    live.dock.add({"view": 1})
    settle()
    assert part(live, "album", "covered")
    live.link("albums", "openAlbum", 1)
    assert live.editor is None and live.used == "album"


# --------------------------------------------------------------- one at a time


def test_there_is_one_editor(live):  # noqa: F811
    live.lay("songs", "albums")
    live.link("songs", "editTrack", 1)
    live.link("albums", "editAlbum", 1)
    assert live.editor == ("albums", "album", 1)
    assert steps(live, "songs") == ([4], 0) and part(live, "songs", "body").width() == live.panel("songs").width()
    live.sound()
    live.back()
    assert live.editor is None and live.tree == ["songs", "albums"]


def test_the_same_record_takes_its_edits_along(live):  # noqa: F811
    live.lay("songs", "queue")
    live.link("queue", "editTrack", 1)
    field(live, "Title").selectAll()
    live.type("Half typed")
    live.link("songs", "editTrack", 1)
    assert not guard(live) and live.editor == ("songs", "track", 1)
    assert live.vm("editVM").title == "Half typed" and field(live, "Title").property("text") == "Half typed"
    live.sound()


def test_another_one_asks_wherever_it_is(live):  # noqa: F811
    live.lay("albums", "queue")
    live.link("queue", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    before = live.state(), live.places(), steps(live, "queue"), steps(live, "albums")
    for keep in (True, False):
        live.link("albums", "editAlbum", 1)
        answer(live, not keep)
        if keep:
            assert (live.state(), live.places(), steps(live, "queue"), steps(live, "albums")) == before
            assert live.editor == ("queue", "track", 1) and live.vm("editVM").title == "Half typed"
    assert live.editor == ("albums", "album", 1) and not live.vm("editVM").isDirty
    live.sound()


# --------------------------------------------------------------- records that go


@pytest.mark.parametrize("page", ["queue", "details", "album"])
def test_a_deleted_record_closes_it(live, backend, page):  # noqa: F811
    live.lay("songs", "home" if page == "album" else page)
    if page == "album":
        live.link("home", "openAlbum", 2)
        live.link("album", "editAlbum", 2)
        remove_album(backend.get_service("album_service"), 2)
    else:
        live.link(page, "editTrack", 2)
        assert backend.get_service("track_service").delete_track(2)
    settle()
    assert live.editor is None and toast(live) == ("This item is no longer in your library", True)
    assert live.tree == ["songs", "home" if page == "album" else page]
    assert not live.can("Forward")
    live.sound()


def test_a_deleted_record_is_passed_over(live, backend):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 2)
    live.click("nav_Albums")
    assert backend.get_service("track_service").delete_track(2)
    settle()
    live.back()
    assert live.editor is None and live.tree == "songs"
    assert not toast(live)
    live.sound()


def test_names_to_split_one_artist_into_are_not_for_the_next(live):  # noqa: F811
    live.lay("home")
    live.link("home", "editArtist", 1)
    names, = [i for i in below(live.item("artistEditView")) if i.inherits("QQuickTextField")
              and i.property("placeholderText") == "Separate the artists with commas"]
    names.setProperty("text", "One half, Other half")
    live.vm("artistEditVM").load(1)
    assert names.property("text") == "One half, Other half"
    live.link("home", "editArtist", 2)
    assert live.editor[2] == 2 and names.property("text") == ""


def test_a_split_artist_closes_it(live):  # noqa: F811
    live.lay("artists", "queue")
    live.link("artists", "editArtist", 1)
    live.vm("artistEditVM").splitInto(["One half", "Other half"])
    settle()
    assert live.editor is None and toast(live) == ("Split into 2 artists", False)
    live.sound()


# --------------------------------------------------------------- the keyboard, and what stays


def test_it_takes_the_keyboard_and_gives_it_back(live):  # noqa: F811
    sized(live, 1200, "songs")
    live.link("songs", "editTrack", 1)
    assert field(live, "Title").hasActiveFocus()
    live.click("editorClose")
    assert live.focused() == "songs" and not live.item("editSheet").hasActiveFocus()


def test_resizing_keeps_what_was_typed(live):  # noqa: F811
    sized(live, 1200, "songs")
    live.link("songs", "editTrack", 1)
    title = field(live, "Title")
    title.selectAll()
    live.type("half")
    live.dock.add({"view": 1})
    settle()
    assert part(live, "songs", "covered") and live.used == "queue"
    live.close("queue")
    assert not part(live, "songs", "covered")
    assert title.property("text") == "half" == live.vm("editVM").title
    live.vm("editVM").revert()


def test_a_covered_page_has_no_keyboard(live):  # noqa: F811
    """What was typed goes on being typed as the window gets narrow."""
    sized(live, 1200, "songs")
    live.link("songs", "editTrack", 1)
    title = field(live, "Title")
    title.selectAll()
    live.type("ha")
    live.window.resize(live.window.width() - 260, 900)
    settle()
    live.item("navRail").setProperty("expandedWidth", 360)
    live.window.resize(960, 900)
    settle()
    assert live.dock.width() == 600 and part(live, "songs", "covered") and title.hasActiveFocus()
    live.type("lf")
    live.window.resize(1600, 900)
    settle()
    assert not part(live, "songs", "covered") and title.hasActiveFocus() and live.vm("editVM").title == "half"
    # Its heading, or a click on it, gives the keyboard to what can be seen.
    live.window.resize(960, 900)
    settle()
    live.seen("globalSearchField").forceActiveFocus()
    live.dock.reveal(live.ids[0], False)
    settle()
    assert live.item("editSheet").hasActiveFocus()
    live.vm("editVM").revert()


def test_it_slides_in(moving):  # noqa: F811
    live = moving  # noqa: F811
    live.lay("songs")
    table = live.item("libraryTable")
    widths, places = [], []
    table.widthChanged.connect(lambda: widths.append(table.width()))
    live.content.editTrack(1)
    side = part(live, "songs", "side")
    until(lambda: places.append(side.x()) or len(places) > 2 and places[-1] == places[-2] == live.dock.width() - side.width())
    assert places[0] > places[-1] and places == sorted(places, reverse=True), "from the right"
    assert len(widths) == 1, "the list is laid out once"


def test_reduced_motion_has_no_slide(live):  # noqa: F811
    live.lay("songs")
    live.content.editTrack(1)
    side = part(live, "songs", "side")
    assert side.x() == live.dock.width() - side.width() and part(live, "songs", "shown") == 1


def test_a_restart_opens_the_page_only(live, backend, compiled):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 1)
    saved = live.saved()
    assert sorted(saved["shows"].values()) == ["queue", "songs"] and saved["routes"] == {}
    again = live.restart(backend, compiled)
    assert again.tree == ["songs", "queue"] and again.editor is None
    again.sound()
    again.window.close()


# --------------------------------------------------------------- with its panel


@pytest.mark.parametrize("since", [False, True], ids=["at once", "after something else moved"])
def test_a_closed_panel_comes_back_with_its_editor(live, since):  # noqa: F811
    live.lay("queue", "songs", "home")
    live.link("songs", "editTrack", 2)
    live.click("close-songs")
    assert live.tree == ["queue", "home"] and live.editor is None
    if since:
        live.drag("heading-queue", live.middle("home"))
        assert live.tree == ["home", "queue"]
    live.back()
    assert "songs" in live.tree and live.editor == ("songs", "track", 2)
    live.back()
    assert "songs" in live.tree and live.editor is None
    live.sound()


@pytest.mark.parametrize("page", ["songs", "search"])
def test_typing_a_search_keeps_the_edits(live, page):  # noqa: F811
    sized(live, 600, page)
    live.link(page, "editTrack", 1)
    assert part(live, page, "covered")
    retype(live, "Half typed")
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type("trac")
    assert live.tree == "search" and live.editor is None and not guard(live)
    assert live.text("globalSearchField") == "trac" and live.item("searchView").property("query") == "trac"
    live.back()
    assert live.editor == (page, "track", 1) and live.vm("editVM").title == "Half typed"
    assert field(live, "Title").property("text") == "Half typed"
    live.sound()
    live.vm("editVM").revert()


def test_the_editor_stays_beside_the_results(live):  # noqa: F811
    sized(live, 1200, "search")
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type("tra")
    live.link("search", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type("track 2")
    assert live.item("searchView").property("query") == "track 2"
    assert live.editor == ("search", "track", 1) and not guard(live)
    assert live.vm("editVM").title == "Half typed" and live.seen("globalSearchField").hasActiveFocus()
    live.sound()
    live.vm("editVM").revert()


def test_the_editor_goes_where_its_panel_goes(backend, compiled):  # noqa: F811
    live = Windows(backend, compiled)
    live.lay("songs", "queue")
    live.link("queue", "editTrack", 1)
    retype(live, "Half typed")

    def there(window):
        assert live.editor == ("queue", "track", 1) and not guard(live)
        assert live.item("editSheet").window() == window and live.item("editSheet").isVisible()
        assert field(live, "Title").property("text") == "Half typed"
        assert part(live, "queue", "side").childItems() == [live.item("editSheet")]

    live.drag("heading-queue", live.middle("songs"))
    assert live.tree == ["queue", "songs"]
    there(live.window)
    win = live.detach("queue")
    there(win)
    # It is asked where the editor is, and what a save has to say is said there.
    live.link("songs", "editTrack", 2)
    question = dialog(live)
    assert question and question.property("parent").window() == live.window, "the editor is coming to this one"
    say(live, "Keep editing")
    there(win)
    live.press(win, "editorClose")
    question = dialog(live)
    assert question and question.property("parent").window() == win
    say(live, "Keep editing")
    there(win)
    live.vm("editVM").error_occurred.emit("Something to say")
    settle()
    said = live.item("editorToast")
    assert said.window() == win and said.property("message") == "Something to say"
    live.dock.sendBack(win.property("windowId"))
    settle()
    assert not live.apart
    there(live.window)
    live.vm("editVM").revert()
    live.window.close()
    assert not live.warnings


def test_a_workspace_leaves_the_edits(live):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    live.dock.openWorkspace("listening")
    settle()
    assert live.editor is None and not guard(live)
    page = live.pages[0]
    live.link(page, "editTrack", 1)
    assert live.editor == (page, "track", 1) and live.vm("editVM").title == "Half typed" and not guard(live)
    live.dock.openWorkspace("library")
    settle()
    page = live.pages[0]
    live.link(page, "editTrack", 2)
    assert guard(live) and live.editor is None
    answer(live, False)
    assert live.editor is None and live.vm("editVM").title == "Half typed"
    live.link(page, "editTrack", 2)
    answer(live, True)
    assert live.editor == (page, "track", 2)
    live.sound()


def test_nothing_is_dropped_on_a_covered_list(live, backend):  # noqa: F811
    live.lay("songs", "queue")
    drops = Drops(live, backend)
    drops.play()
    rows, was = drops.table("queue"), drops.uids()
    line = next(i for i in below(rows) if i.objectName() == "dropLine")
    drops.pick_up("library", 1)
    drops.over("queue", 200)
    assert line.isVisible() and drops.taken, "it takes them while it can be seen"
    drops.hand.escape()
    drops.hand.release()
    drops.rest()
    live.link("queue", "editTrack", 1)
    assert part(live, "queue", "covered")
    drops.pick_up("library", 1)
    drops.hand.move(drops.hand.list.mapFromScene(live.panel("queue").mapToScene(QPointF(200, 300))))
    outline = next(i for i in below(rows) if i.objectName() == "dropOutline")
    assert not line.isVisible() and not outline.isVisible() and not drops.taken
    drops.let_go()
    assert drops.uids() == was


def test_a_closed_panel_leaves_the_editor_where_it_is_now(live):  # noqa: F811
    live.lay("queue", "songs")
    live.link("songs", "editTrack", 2)
    live.click("close-songs")
    live.link("queue", "editTrack", 1)
    live.dock.undo()
    settle()
    assert live.tree == ["queue", "songs"] and live.editor == ("queue", "track", 1)
    live.sound()


# ------------------------------------------------------------------ unsaved edits


def dialog(live, name="unsavedDialog"):  # noqa: F811
    """A question by its name, while it is asked."""
    return next((one for one in live.window.findChildren(QObject, name) if one.property("visible")), None)


def say(live, text, name="unsavedDialog"):  # noqa: F811
    """Answers it with one of its buttons."""
    button, = [i for i in below(dialog(live, name).property("contentItem"))
               if i.inherits("QQuickAbstractButton") and i.isVisible() and i.property("text") == text]
    QTest.mouseClick(button.window(), Qt.LeftButton, Qt.NoModifier, live.at(button))
    wait(250)


def stored(backend, track=1):  # noqa: F811
    session = backend.get_service("db_session")
    session.expire_all()
    return session.get(Track, track)


LEAVE = {
    "cross": lambda live: live.click("editorClose"),
    "back": lambda live: live.back(),
    "page": lambda live: live.click("nav_Songs"),
    "panel": lambda live: live.click("close-songs"),
    "another": lambda live: live.link("songs", "editTrack", 2),
}


@pytest.mark.parametrize("said", ["Save", "Enter", "Discard", "Keep editing", "Escape"])
@pytest.mark.parametrize("way", LEAVE)
def test_the_question_can_save(live, backend, way, said):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 1)
    edit = live.vm("editVM")
    was = edit.title
    edit.title = "Half typed"
    before = live.state(), live.history("songs"), live.places(), live.editor
    LEAVE[way](live)
    assert dialog(live).property("title") == f"Save changes to “{was}”?"
    assert dialog(live).property("body") == "Your changes have not been saved."
    if said in ("Enter", "Escape"):
        live.key(dict(Enter=Qt.Key_Return, Escape=Qt.Key_Escape)[said])
        wait(250)
    else:
        say(live, said)
    assert not dialog(live)
    if said in ("Keep editing", "Escape"):
        assert (live.state(), live.history("songs"), live.places(), live.editor) == before
        assert edit.title == "Half typed" and stored(backend).title == was
        return
    assert stored(backend).title == ("Half typed" if said in ("Save", "Enter") else was)
    assert live.editor == (("songs", "track", 2) if way == "another" else None) and not edit.isDirty
    assert live.tree == ("queue" if way == "panel" else ["songs", "queue"])
    live.sound()


@pytest.mark.parametrize("first", ["Discard", "Keep editing"])
def test_enter_saves_every_time(live, backend, first):  # noqa: F811
    """It is one dialog, and what was pressed in it last is not what Enter does next."""
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    edit = live.vm("editVM")
    edit.title = "Not this"
    live.click("editorClose")
    say(live, first)
    live.link("songs", "editTrack", 1)
    edit.title = "Half typed"
    live.click("editorClose")
    live.key(Qt.Key_Return)
    wait(250)
    assert live.editor is None and stored(backend).title == "Half typed"
    # And where there is nothing to save, it is none of the other answers.
    live.link("songs", "editTrack", 1)
    edit.title = "Not this"
    live.click("editorClose")
    say(live, "Discard")
    live.link("songs", "editTrack", 1)
    edit.title = " "
    live.click("editorClose")
    live.key(Qt.Key_Return)
    wait(250)
    assert live.editor and edit.title == " "


JOBS = {
    "track": ("editVM", lambda vm, on: setattr(vm, "_refresh_thread", object() if on else None)),
    "artist": ("artistEditVM", lambda vm, on: setattr(vm, "_fetch_thread", object() if on else None)),
    "album": ("albumEditVM", lambda vm, on: setattr(vm, "_worker_thread", object() if on else None)),
}


def at_work(live, kind, on):  # noqa: F811
    """As if a refresh of the record had been started, or had ended."""
    name, setting = JOBS[kind]
    setting(live.vm(name), on)
    live.vm(name).fetching_changed.emit()
    settle()


@pytest.mark.parametrize("left", [False, True], ids=["open", "left behind"])
@pytest.mark.parametrize("kind", JOBS)
def test_the_question_saves_nothing_that_a_job_would_replace(live, kind, left):  # noqa: F811
    live.lay("home", "queue")
    edit = "edit" + kind.capitalize()
    live.link("home", edit, 1)
    vm = live.vm(JOBS[kind][0])
    vm.setProperty("title" if kind == "track" else "name", "Mine")
    if left:
        live.dock.openWorkspace("listening")
        settle()
        assert live.editor is None and vm.isDirty
    at_work(live, kind, True)
    getattr(live.content, edit)(2)
    settle()
    save, = [i for i in below(dialog(live).property("contentItem")) if i.property("text") == "Save" and i.inherits("QQuickAbstractButton")]
    assert not save.isEnabled()
    at_work(live, kind, False)
    assert save.isEnabled(), "it has ended"
    say(live, "Discard")


def test_a_refused_save_stays(live, backend):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    edit = live.vm("editVM")
    was = edit.title
    edit.title, edit.releaseDate = "Half typed", "nonsense"
    live.click("editorClose")
    say(live, "Save")
    assert live.editor == ("songs", "track", 1) and edit.title == "Half typed"
    assert toast(live, "editorToast") == ("“nonsense” is not a valid date", True)
    assert stored(backend).title == was


def test_a_warning_outlives_the_editor(live, backend, monkeypatch):  # noqa: F811
    """A save can work and still have something to say."""
    service = backend.get_service("track_service")
    update = service.update_track_metadata

    def warned(*args, **kwargs):
        return update(*args, **kwargs)._replace(warning="The file could not be tagged")

    monkeypatch.setattr(service, "update_track_metadata", warned)
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    live.click("editorSave")
    assert toast(live, "editorToast") == ("The file could not be tagged", True) and not toast(live)
    live.vm("editVM").title = "Typed again"
    live.click("editorClose")
    say(live, "Save")
    assert live.editor is None and stored(backend).title == "Typed again"
    assert toast(live) == ("The file could not be tagged", True)


def test_edits_left_behind_can_be_saved_from_the_question(live, backend):  # noqa: F811
    """The form is not on screen then, so what a refusal says is in the window."""
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    edit = live.vm("editVM")
    edit.title, edit.releaseDate = "Half typed", "nonsense"
    live.dock.openWorkspace("listening")
    settle()
    live.content.editTrack(2)
    settle()
    say(live, "Save")
    assert live.editor is None and (edit.trackId, edit.title) == (1, "Half typed")
    assert toast(live) == ("“nonsense” is not a valid date", True)
    edit.releaseDate = ""
    live.content.editTrack(2)
    settle()
    say(live, "Save")
    assert live.editor[1:] == ("track", 2) and stored(backend).title == "Half typed"


def test_nothing_without_a_name_can_be_saved(live):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = " "
    live.click("editorClose")
    save, = [i for i in below(dialog(live).property("contentItem")) if i.property("text") == "Save" and i.inherits("QQuickAbstractButton")]
    assert not save.isEnabled()
    live.key(Qt.Key_Escape)
    wait(250)
    assert live.editor and not dialog(live)


@pytest.fixture
def two_covers(backend):  # noqa: F811
    """Track 1 is on two albums, and the second has a cover of its own."""
    session = backend.get_service("db_session")
    track, other = session.get(Track, 1), session.get(Album, 2)
    other.cover_hash = "d" * 32
    backend.get_service("cover_store").put("d" * 32, LARGE_SIZE, _PNG_BYTES)
    track.albums = [session.get(Album, 1), other]
    session.commit()
    return other


def swap_albums(live):  # noqa: F811
    edit = live.vm("editVM")
    first, second = list(edit.albumIds)
    edit.setAlbums([{"id": second, "name": "Album 1"}, {"id": first, "name": "Album 0"}])
    assert edit.artworkWillChange


@pytest.mark.parametrize("how", ["question", "button", "keys"])
def test_a_save_that_changes_the_artwork_asks(live, backend, two_covers, how):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    swap_albums(live)

    def save():
        if how == "question":
            live.click("editorClose")
            say(live, "Save")
        elif how == "button":
            live.click("editorSave")
        else:
            live.key(Qt.Key_S, Qt.ControlModifier)
        assert dialog(live, "artworkDialog").property("title") == "Change this track's artwork?"

    save()
    say(live, "Cancel", "artworkDialog")
    assert live.editor and live.vm("editVM").isDirty and not dialog(live)
    save()
    live.key(Qt.Key_Return)                              # which is Save again, and not what was pressed last
    wait(250)
    assert not live.vm("editVM").isDirty and stored(backend).cover_hash == "d" * 32
    assert live.editor == (None if how == "question" else ("songs", "track", 1))


def test_no_offer_for_a_record_that_was_left(live):  # noqa: F811
    live.lay("songs")
    edit = live.vm("editVM")
    use_registry(edit, FakeRegistry(metadata=FakeMetadata(), audio=FakeAudio()))
    live.link("songs", "editTrack", 1)
    offered = []
    edit.overwrite_offered.connect(offered.append)

    def asked():
        return [one for one in live.window.findChildren(QObject) if one.inherits("QQuickPopup") and one.property("visible")
                and str(one.property("title")).startswith("Overwrite metadata from")]

    edit.setExternalId(VIDEO, "https://fake.example/watch?v=Xq7Lm2Pz9Ka")
    live.click("editorClose")
    say(live, "Save")
    assert len(offered) == 1 and not live.editor and not asked()
    live.link("songs", "editTrack", 2)
    edit.setExternalId(VIDEO, "https://fake.example/watch?v=Bc4Nd8Rf1Tu")
    live.click("editorSave")
    assert len(offered) == 2 and len(asked()) == 1
    asked()[0].close()


def popups(live, words):  # noqa: F811
    """The dialogs on screen whose title or button says this."""
    return [one for one in live.window.findChildren(QObject) if one.inherits("QQuickPopup") and one.property("visible")
            and any(i.isVisible() and str(i.property("text") or "").startswith(words) for i in below(one.property("contentItem")))]


def press(live, words):  # noqa: F811
    """Presses a button of the form, wherever that is scrolled to."""
    button, = [i for i in below(live.item("editSheet")) if i.inherits("QQuickAbstractButton") and i.property("text") == words]
    assert button.isEnabled(), words
    button.clicked.emit()
    wait(250)


@pytest.mark.parametrize("kind, opens, asks", [
    ("track", "Refresh from Fake Music", "Overwrite metadata from"), ("artist", "Refresh from Fake Music", "Update from"),
    ("artist", "Split", "Split this artist?"), ("album", "Refresh from Fake Music", "Update from"),
    ("album", "Unify artwork…", "Keep one cover"), ("album", "Split album…", "The ticked tracks")])
def test_a_dialog_is_about_the_record_it_was_opened_on(several, live, backend, kind, opens, asks):  # noqa: F811
    """It only holds the window it is in, and the editor can be moved from another."""
    live.lay("home", "queue")
    vm = live.vm(JOBS[kind][0])
    use_registry(vm, FakeRegistry(metadata=FakeMetadata()))
    live.link("home", "edit" + kind.capitalize(), 1)
    vm.setExternalId(dict(track=VIDEO, artist=CHANNEL, album=RELEASE)[kind],
                     dict(track="Xq7Lm2Pz9Ka", artist="UCabcdefgh12", album="MPREb_abcdef")[kind])
    vm.save()
    settle()
    for one in popups(live, "Overwrite metadata from") + popups(live, "Update from"):
        one.close()
    wait(250)
    if opens == "Split":
        names, = [i for i in below(live.item("artistEditView")) if i.property("placeholderText") == "Separate the artists with commas"]
        names.setProperty("text", "One half, Other half")
    press(live, opens)
    assert len(popups(live, asks)) == 1
    vm.reload() if hasattr(vm, "reload") else vm.load(1)
    wait(250)
    assert len(popups(live, asks)) == 1, "it is still the same one"
    getattr(live.content, "edit" + kind.capitalize())(2)
    wait(250)
    assert live.editor[2] == 2 and not popups(live, asks)


def test_a_file_is_chosen_for_the_track_it_was_asked_for(live):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    press(live, "Import…")
    chooser, = [one for one in live.item("trackEditView").findChildren(QObject) if one.inherits("QQuickFileDialog")]
    assert chooser.property("visible")
    live.content.editTrack(2)
    wait(250)
    assert live.editor[2] == 2 and not chooser.property("visible")


@pytest.mark.parametrize("since", ["closed", "another kind"])
@pytest.mark.parametrize("kind", JOBS)
def test_a_job_that_fails_after_the_editor_has_gone(live, kind, since):  # noqa: F811
    live.lay("songs", "queue")
    live.link("songs", "edit" + kind.capitalize(), 1)
    at_work(live, kind, True)
    live.click("editorClose")
    if since == "another kind":
        live.link("queue", "editTrack" if kind != "track" else "editArtist", 2)
    live.vm(JOBS[kind][0]).error_occurred.emit("Could not reach the source")
    settle()
    assert toast(live) == ("Could not reach the source", True)
    at_work(live, kind, False)


def test_a_job_that_ends_well_after_the_editor_has_gone(live):  # noqa: F811
    live.lay("albums")
    live.link("albums", "editAlbum", 1)
    at_work(live, "album", True)
    live.click("editorClose")
    live.vm("albumEditVM").unify_completed.emit(3)
    settle()
    assert toast(live) == ("3 tracks now share one cover", False)
    at_work(live, "album", False)


AWAY = {
    "row": lambda live: pick(live, "songs", 1),
    "arrow": lambda live: live.key(Qt.Key_Down, Qt.AltModifier),
    "cross": lambda live: live.click("editorClose"),
    "back": lambda live: live.key(Qt.Key_Left, Qt.AltModifier),
    "panel": lambda live: live.click("close-songs"),
}


@pytest.mark.parametrize("box", ["artists", "albums"])
@pytest.mark.parametrize("way", AWAY)
def test_a_name_that_was_typed_without_enter_is_an_edit(live, backend, way, box):  # noqa: F811
    sized(live, 1400, "songs", "queue")
    first = about(lines(live, "songs")[0])
    live.link("songs", "editTrack", first)
    names(live, box).forceActiveFocus()
    live.type("Somebody New")
    AWAY[way](live)
    wait(600)
    assert dialog(live) and live.editor[2] == first
    say(live, "Save")
    track = stored(backend, first)
    assert "Somebody New" in [one.name for one in getattr(track, box)]


def names(live, box):  # noqa: F811
    """The box that artists or albums are typed in."""
    one, = [i for i in below(live.item("trackEditView")) if i.inherits("QQuickTextField")
            and str(i.property("placeholderText")).startswith("Add another") and i.isVisible()
            and any(a.property("label") == box.capitalize() for a in ancestors(i))]
    return one


def test_ctrl_s_saves_a_name_that_was_typed_without_enter(live, backend):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    names(live, "artists").forceActiveFocus()
    live.type("Somebody New")
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert "Somebody New" in [one.name for one in stored(backend).artists]
    assert names(live, "artists").property("text") == "" and names(live, "artists").hasActiveFocus()


def test_quitting_asks_about_a_name_that_was_typed_without_enter(live):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    names(live, "artists").forceActiveFocus()
    live.type("Somebody New")
    live.window.close()
    settle()
    assert live.window.isVisible() and dialog(live, "quitGuard")
    dialog(live, "quitGuard").close()
    wait(250)


def test_a_suggestion_is_what_was_meant(live):  # noqa: F811
    """Pressing one takes the keyboard from the box, and what was typed is no artist then."""
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    edit = live.vm("editVM")
    before = list(edit.artistIds)
    box = names(live, "artists")
    box.forceActiveFocus()
    live.type("arti")
    row, = [i for i in below(live.item("trackEditView")) if i.property("modelData") and i.isVisible() and i.height() == 38
            and i.property("modelData")["id"] not in before][:1]
    other = row.property("modelData")["id"]
    live.click(row)
    assert list(edit.artistIds) == before + [other] and box.property("text") == ""
    # The next one is what was typed again.
    box.forceActiveFocus()
    live.type("Somebody New")
    live.key(Qt.Key_Tab)
    assert edit.artists.endswith("Somebody New") and box.property("text") == ""
    edit.revert()


def test_half_a_name_is_left_alone(live):  # noqa: F811
    """While it is typed, a refresh of the track can end."""
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    edit, box = live.vm("editVM"), names(live, "artists")
    before = list(edit.artistIds)
    box.forceActiveFocus()
    live.type("Some")
    edit._refresh_for = 1
    edit._on_refresh_fetched({"title": "From the source"}, "", None)
    settle()
    assert box.hasActiveFocus() and box.property("text") == "Some"
    assert list(edit.artistIds) == before and not edit.isDirty
    live.type("body New")
    live.key(Qt.Key_Return)
    assert edit.artists.endswith("Somebody New")
    edit.revert()


def test_a_name_that_was_left_in_the_box_is_saved(live, backend):  # noqa: F811
    """A suggestion was pressed, and let go of somewhere else."""
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    box = names(live, "artists")
    box.forceActiveFocus()
    live.type("Arti")

    def slip():
        row = next(i for i in below(live.item("trackEditView")) if i.property("modelData") and i.isVisible() and i.height() == 38)
        QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, live.at(row))
        settle()
        QTest.mouseMove(live.window, live.at(row, .5, 9))
        QTest.mouseRelease(live.window, Qt.LeftButton, Qt.NoModifier, live.at(row, .5, 9))
        settle()

    slip()
    assert not box.hasActiveFocus() and box.property("text") == "Arti"
    # It is in the way of another track by now, for Back too.
    free = QQmlExpression(live.engine.contextForObject(live.content), live.content,
                          f"routes.editing.free('{live.dock.panelOf('songs')}', {{kind: 'track', id: 2}})")
    assert free.evaluate()[0] is False
    live.vm("editVM").revert()
    box.forceActiveFocus()
    live.type("Arti")
    slip()
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert "Arti" in [one.name for one in stored(backend).artists]


def test_a_track_that_leaves_an_album_beside_the_editor(several, live, backend):  # noqa: F811
    go_to(live, "album")
    live.link("album", "editTrack", 2)
    edit = live.vm("editVM")
    assert list(edit.albumIds) == [1]
    edit.title = "Half typed"
    backend.get_service("album_service").remove_tracks(1, [2])
    settle()
    assert list(edit.albumIds) == [] and edit.title == "Half typed" and field(live, "Title").property("text") == "Half typed"
    live.click("editorSave")
    assert not stored(backend, 2).albums and stored(backend, 2).title == "Half typed"


# ------------------------------------------------------------------- the keyboard


def test_escape_undoes_typing_then_closes(live, backend):  # noqa: F811
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    edit = live.vm("editVM")
    was = edit.title
    assert field(live, "Title").hasActiveFocus()
    live.type("x")
    assert edit.title != was
    live.key(Qt.Key_Escape)
    assert edit.title == field(live, "Title").property("text") == was and live.editor and not dialog(live)
    live.key(Qt.Key_Escape)
    assert live.editor is None and not dialog(live)


def test_escape_after_saving_closes(live, backend):  # noqa: F811
    """What the field had when it got the keyboard is not what it goes back to any more."""
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    title = field(live, "Title")
    live.type("x")
    at = title.property("cursorPosition")
    live.key(Qt.Key_S, Qt.ControlModifier)
    saved = live.vm("editVM").title
    assert saved.count("x") == 1 and stored(backend).title == saved and live.editor
    assert title.hasActiveFocus() and title.property("cursorPosition") == at
    live.key(Qt.Key_Escape)
    assert live.editor is None and not dialog(live) and stored(backend).title == saved


@pytest.mark.parametrize("kind", JOBS)
def test_escape_after_a_refresh(live, kind):  # noqa: F811
    """It brings back what the field had when the refresh was done, and not from before it."""
    live.lay("home")
    live.link("home", "edit" + kind.capitalize(), 1)
    label = "Title" if kind == "track" else "Name"
    box, vm = field(live, label), live.vm(JOBS[kind][0])
    assert box.hasActiveFocus()
    if kind == "track":
        vm._refresh_for = 1
        vm._on_refresh_fetched({"title": "From the source"}, "", None)
    else:
        vm._apply_fetched(1, name="From the source")
    settle()
    assert box.property("text") == "From the source" and box.hasActiveFocus()
    live.type("x")
    live.key(Qt.Key_Escape)
    assert box.property("text") == "From the source" and not vm.isDirty


@pytest.mark.parametrize("kind", JOBS)
def test_what_is_typed_during_a_refresh_stays(live, kind):  # noqa: F811
    live.lay("home")
    live.link("home", "edit" + kind.capitalize(), 1)
    vm = live.vm(JOBS[kind][0])
    retype(live, "Mine", "Title" if kind == "track" else "Name")
    if kind == "track":
        vm._refresh_for = 1
        vm._on_refresh_fetched({"title": "From the source"}, "", None)
    else:
        vm._apply_fetched(1, name="From the source")
    settle()
    assert field(live, "Title" if kind == "track" else "Name").property("text") == "Mine" and vm.isDirty
    assert vm.storedName == "From the source"
    vm.revert()


def test_an_id_field_keeps_the_keyboard(live, backend):  # noqa: F811
    """Over a save and on to the next track, as every other field does."""
    go_to(live, "songs")
    use_registry(live.vm("editVM"), FakeRegistry(audio=FakeAudio()))
    first, second = (about(one) for one in lines(live, "songs")[:2])
    live.link("songs", "editTrack", first)
    ids = field(live, "Fake Music"), field(live, "Fake instrumental id")
    for number, (box, key) in enumerate(zip(ids, (VIDEO, INSTRUMENTAL))):
        box.forceActiveFocus()
        live.key(Qt.Key_A, Qt.ControlModifier)
        live.type(f"Xq7Lm2Pz9K{number}")
        live.key(Qt.Key_S, Qt.ControlModifier)
        assert box.hasActiveFocus() and not live.vm("editVM").isDirty
        assert next(f for f in live.vm("editVM").externalIdFields if f["key"] == key)["saved"] == f"Xq7Lm2Pz9K{number}"
        live.key(Qt.Key_Down, Qt.AltModifier)
        assert live.editor[2] == second and box.hasActiveFocus()
        assert box.property("text") == next(f for f in live.vm("editVM").externalIdFields if f["key"] == key)["value"]
        live.type("x")
        assert live.vm("editVM").isDirty
        live.key(Qt.Key_Escape)
        live.key(Qt.Key_Up, Qt.AltModifier)
        assert not dialog(live) and box.property("text") == f"Xq7Lm2Pz9K{number}"


def test_escape_in_the_list_beside_it_only_deselects(live):  # noqa: F811
    sized(live, 1200, "songs")
    songs = live.window.findChild(QObject, "libraryTracks")
    live.link("songs", "editTrack", 1)
    live.item("libraryTable").handleClick(songs.uidAt(0), False, False)
    live.item("libraryTable").forceActiveFocus()
    live.key(Qt.Key_Escape)
    assert not songs.selectedUids() and live.editor


def test_ctrl_s_saves_in_the_window_the_editor_is_in(live, backend):  # noqa: F811
    sized(live, 1400, "songs", "queue")
    live.link("songs", "editTrack", 1)
    edit, player = live.vm("editVM"), live.player
    shuffled = player.shuffle
    live.key(Qt.Key_S, Qt.ControlModifier)              # nothing to save, and still not shuffle
    assert not edit.isDirty and player.shuffle == shuffled and not toast(live, "editorToast")
    for number, keys in enumerate((field(live, "Title"), live.item("libraryTable"), live.panel("queue"))):
        edit.title = f"Title {number}"
        keys.forceActiveFocus()
        live.key(Qt.Key_S, Qt.ControlModifier)
        assert stored(backend).title == f"Title {number}" and player.shuffle == shuffled
    edit.title = "Not yet"
    win = Windows.detach(live, "queue")
    assert active(win)
    QTest.keyClick(win, Qt.Key_S, Qt.ControlModifier)
    settle()
    assert edit.isDirty and player.shuffle != shuffled
    # And the other way around, when it is the editor that has a window.
    other = Windows.detach(live, "songs")
    assert active(live.window)
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert edit.isDirty and player.shuffle == shuffled
    assert active(other)
    QTest.keyClick(other, Qt.Key_S, Qt.ControlModifier)
    settle()
    assert stored(backend).title == "Not yet" and player.shuffle == shuffled


@pytest.mark.parametrize("how", ["typing", "back on the page", "timings"])
def test_ctrl_s_is_not_for_the_editor_while_lyrics_are_edited(live, backend, how):  # noqa: F811
    live.store.save(1, "[00:01.00]One\n[00:06.00]Two", "search", write_tag=False)
    live.lay("songs", ("lyrics", "queue"))
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    lyrics = live.item("lyricsEditor")
    lyrics.open("timings" if how == "timings" else "words")
    settle()
    if how == "timings":
        live.vm("lyricTimingVM").move(0, 2)
    else:
        live.type("la ")
    if how == "back on the page":                       # which waits for a click before it is typed in
        live.show("queue")
        live.show("lyrics")
        assert not live.item("lyricsPage").hasActiveFocus()
    shuffled = live.player.shuffle
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert live.vm("editVM").isDirty and live.player.shuffle == shuffled
    assert not lyrics.property("editing") and live.store.get(1).startswith(
        "[00:02.00]One" if how == "timings" else "[00:01.00]la One")
    live.key(Qt.Key_S, Qt.ControlModifier)
    assert not live.vm("editVM").isDirty, "and once they are closed it is the editor's again"


# ------------------------------------------------------------- going through a list


@pytest.fixture
def several(backend):  # noqa: F811
    """Tracks 1 to 4 are on the first album, and in a playlist."""
    session = backend.get_service("db_session")
    for number in range(2, 5):
        session.get(Track, number).albums = [session.get(Album, 1)]
    session.commit()
    playlists = backend.get_service("playlist_service")
    playlists.add_tracks(playlists.create_playlist("A list"), [1, 2, 3, 4])


def lines(live, page):  # noqa: F811
    """The rows or tiles on screen of the list on a page, in order."""
    found = {}
    for one in below(live.panel(page).property("body")):
        for name in ("rowIndex", "index"):
            at = one.property(name)
            if isinstance(at, int) and at >= 0 and one.isVisible() and one.height() > 30 \
                    and (one.property("trackId") or one.property("entityId")):
                found.setdefault(at, one)
                break
    return [found[at] for at in sorted(found)]


def about(line):
    """The track or album a row is."""
    return int(line.property("trackId") or line.property("entityId"))


def one_row(live, pick, page, often=.8):  # noqa: F811
    """For the random tests: edits a row of the page, or clicks one beside the editor that is there."""
    if live.panel(page).property("covered"):
        return
    found = [one for one in lines(live, page) if one.width() > 60]
    kind = dict(albums="Album", artists="Artist", playlists="Playlist").get(page, "Track")
    if any(one.property("trackId") for one in found):
        kind = "Track"
    found = [one for one in found if kind != "Track" or one.property("trackId")]
    if not found:
        return
    one = pick.choice(found)
    if live.editor and live.editor[0] == page and pick.random() < often:
        QTest.mouseClick(one.window(), Qt.LeftButton, pick.choice([Qt.NoModifier] * 4 + [Qt.ControlModifier]), live.at(one, .4))
        wait(pick.choice([0, 0, 450]))      # long enough for it to ask
        settle()
    else:
        live.link(page, "edit" + kind, about(one))


def pick(live, page, at, modifiers=Qt.NoModifier, button=Qt.LeftButton):  # noqa: F811
    """Clicks a row, and says what it is."""
    line = lines(live, page)[at]
    QTest.mouseClick(live.window, button, modifiers, live.at(line, .4))
    settle()
    return about(line)


def go_to(live, what):  # noqa: F811
    """A wide panel with one of the lists. Its page, and the kind of record in it."""
    page = dict(tiles="songs", playlist="playlists").get(what, what)
    prefs = live.engine.singletonInstance("App", "ViewPrefs")
    prefs.setProperty("songGrid", what == "tiles")
    sized(live, 1200, page if what not in ("album", "playlist") else "home")
    if what == "album":
        live.link("home", "openAlbum", 1)
    if what == "playlist":
        live.link("home", "openPlaylist", 1)
    return page, "album" if what == "albums" else "track"


@pytest.mark.parametrize("what", ["songs", "tiles", "album", "playlist", "queue", "albums"])
def test_a_click_moves_the_editor(several, live, what):  # noqa: F811
    page, kind = go_to(live, what)
    live.link(page, "edit" + kind.title(), about(lines(live, page)[0]))
    before, here = steps(live, page)
    assert live.item("editSheet").hasActiveFocus()
    for at in (1, 2, 0, 1):
        number = pick(live, page, at)
        assert live.editor == (page, kind, number)
        assert not live.item("editSheet").hasActiveFocus(), "the keyboard stays in the list"
        assert steps(live, page) == (before, here), "it is no step"
    live.sound()
    live.back()
    assert live.editor is None and page in (live.tree, *live.tree)


def test_a_click_leaves_somewhere_to_go_forward_to(live):  # noqa: F811
    go_to(live, "songs")
    live.link("songs", "editTrack", 1)
    live.click("nav_Albums")
    live.back()
    assert live.editor and live.can("Forward")
    number = pick(live, "songs", 1)
    assert live.editor == ("songs", "track", number) and live.can("Forward")
    # Nor does choosing Edit on another row take that away.
    live.link("songs", "editTrack", 1)
    assert live.editor[2] == 1 and live.can("Forward") and field(live, "Title").hasActiveFocus()


def test_only_a_plain_click_moves_it(live):  # noqa: F811
    go_to(live, "songs")
    first = about(lines(live, "songs")[0])
    live.link("songs", "editTrack", first)
    table = live.item("libraryTable")

    def sweep():
        table.startSweep(1, False)
        table.sweepTo(300)
        table.finishSweep()

    def escape():
        table.forceActiveFocus()
        live.key(Qt.Key_Escape)

    def menu():
        pick(live, "songs", 3, button=Qt.RightButton)
        live.key(Qt.Key_Escape)

    for act in (lambda: pick(live, "songs", 1, Qt.ControlModifier), lambda: pick(live, "songs", 3, Qt.ShiftModifier),
                sweep, menu, escape):
        act()
        wait(300)
        assert live.editor == ("songs", "track", first)


def test_a_right_click_on_an_album_does_not_move_it(live):  # noqa: F811
    go_to(live, "albums")
    live.link("albums", "editAlbum", 1)
    pick(live, "albums", 2, button=Qt.RightButton)
    live.key(Qt.Key_Escape)
    assert live.editor == ("albums", "album", 1)


def test_the_editor_over_details_follows_the_list(live):  # noqa: F811
    live.lay("songs", "details")
    live.link("details", "editTrack", 1)
    number = pick(live, "songs", 2)
    assert number != 1 and live.editor == ("details", "track", number) and live.tree == ["songs", "details"]
    live.click("editorNext")
    after = live.editor[2]
    assert after == about(lines(live, "songs")[3])
    live.play(5 if after != 5 else 6)
    assert live.editor == ("details", "track", after)


def test_an_album_editor_ignores_its_tracks(several, live):  # noqa: F811
    go_to(live, "album")
    live.link("album", "editAlbum", 1)
    pick(live, "album", 1)
    assert live.editor == ("album", "album", 1)
    assert not live.there("editorNext") and not live.there("editorPrevious")


def test_there_is_nowhere_to_go_without_a_list(live):  # noqa: F811
    go_to(live, "home")
    live.link("home", "editTrack", 1)
    assert not live.there("editorNext")
    live.key(Qt.Key_Down, Qt.AltModifier)
    assert live.editor == ("home", "track", 1)


@pytest.mark.parametrize("what", ["songs", "tiles", "albums"])
def test_the_arrows_go_through_the_list(wall, live, what):  # noqa: F811
    page, kind = go_to(live, what)
    model = live.window.findChild(QObject, "libraryTracks") if kind == "track" else live.vm("albumsVM")
    uids = [model.uidAt(row) for row in range(model.rowCount())]
    ids = [model.trackIdAt(row) for row in range(len(uids))] if kind == "track" else uids

    def at():
        """The row the editor is at, which is selected and can be seen."""
        row = ids.index(live.editor[2])
        assert list(model.selectedUids()) == [uids[row]]
        line, = [one for one in lines(live, page) if about(one) == ids[row]]
        body = part(live, page, "body")
        top = line.mapToItem(body, QPointF(0, 0)).y()
        assert top >= 24 - 1 and top + line.height() <= body.height() + 1, "below the header of the columns"
        return row

    live.link(page, "edit" + kind.title(), ids[0])
    assert not live.seen("editorPrevious").isEnabled() and live.seen("editorNext").isEnabled()
    assert live.seen("editorNext").property("tip") == f"Next {kind} (Alt+Down)"
    assert live.seen("editorPrevious").property("tip") == f"Previous {kind} (Alt+Up)"
    live.click("editorNext")
    assert at() == 1 and live.seen("editorPrevious").isEnabled()
    live.key(Qt.Key_Down, Qt.AltModifier)
    assert at() == 2
    live.click("editorPrevious")
    assert at() == 1
    live.key(Qt.Key_Up, Qt.AltModifier)
    assert at() == 0
    live.key(Qt.Key_Up, Qt.AltModifier)
    assert at() == 0
    for row in range(1, 30):
        live.key(Qt.Key_Down, Qt.AltModifier)
        assert at() == row
    live.link(page, "edit" + kind.title(), ids[-1])
    assert not live.seen("editorNext").isEnabled()
    live.click("editorPrevious")
    assert at() == len(ids) - 2
    live.key(Qt.Key_Down, Qt.AltModifier)
    live.key(Qt.Key_Down, Qt.AltModifier)
    assert at() == len(ids) - 1


def test_the_same_field_on_the_next_track(live, backend):  # noqa: F811
    go_to(live, "songs")
    songs = live.window.findChild(QObject, "libraryTracks")
    first, second = songs.trackIdAt(0), songs.trackIdAt(1)
    live.link("songs", "editTrack", first)
    title = field(live, "Title")
    live.type("x")
    live.key(Qt.Key_S, Qt.ControlModifier)
    live.key(Qt.Key_Down, Qt.AltModifier)
    assert live.editor[2] == second and title.hasActiveFocus()
    was = stored(backend, second).title
    assert title.property("text") == was
    live.type("y")
    assert live.vm("editVM").title != was
    live.key(Qt.Key_Escape)
    assert title.property("text") == live.vm("editVM").title == was
    assert "x" in stored(backend, first).title


def test_a_save_that_sorts_the_track_away(live, backend):  # noqa: F811
    prefs = live.engine.singletonInstance("App", "ViewPrefs")
    prefs.setProperty("librarySortAsc", True)
    prefs.setProperty("librarySort", "title")
    go_to(live, "songs")
    songs = live.window.findChild(QObject, "libraryTracks")
    before = list(songs.trackIds())
    pick(live, "songs", 1)
    live.link("songs", "editTrack", before[1])
    live.vm("editVM").title = "zzz"
    live.click("editorSave")
    songs.refresh()                                      # as when a track is added
    settle()
    assert list(songs.trackIds())[-1] == before[1], "it is the last one now"
    live.click("editorNext")
    assert live.editor == ("songs", "track", before[2])
    live.click("editorPrevious")
    assert live.editor == ("songs", "track", before[0]), "from here on the list is as it is"


@pytest.mark.parametrize("how", ["click", "edit"])
def test_a_track_that_is_queued_twice(live, how):  # noqa: F811
    live.queue.appendEntries([{"id": 1}, {"id": 5}])
    go_to(live, "queue")
    assert [about(one) for one in lines(live, "queue")] == [1, 2, 3, 1, 5]
    if how == "click":
        live.link("queue", "editTrack", 2)
        pick(live, "queue", 3)
    else:
        pick(live, "queue", 3)
        live.link("queue", "editTrack", 1)
    live.click("editorNext")
    assert live.editor == ("queue", "track", 5)
    live.click("editorPrevious")
    live.click("editorPrevious")
    assert live.editor == ("queue", "track", 3)


def test_a_row_that_has_gone_is_passed_over(live):  # noqa: F811
    go_to(live, "queue")
    live.link("queue", "editTrack", 1)
    live.queue.removeAtRows([1])
    settle()
    live.click("editorNext")
    assert live.editor == ("queue", "track", 3)
    assert not live.seen("editorNext").isEnabled()
    live.queue.appendEntries([{"id": 6}])
    settle()
    live.click("editorNext")
    assert live.editor == ("queue", "track", 6)


@pytest.mark.parametrize("words", ["track", "tr", "track 1"], ids=["as many", "as many again", "fewer"])
def test_the_arrows_go_through_the_next_results(live, words):  # noqa: F811
    """Search makes all of its rows anew."""
    sized(live, 1200, "search")
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type("tra")
    wait(300)
    ids = [about(one) for one in lines(live, "search")]
    live.link("search", "editTrack", ids[0])
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.key(Qt.Key_A, Qt.ControlModifier)
    live.type(words)
    wait(300)
    ids = [about(one) for one in lines(live, "search")]
    here = ids.index(live.editor[2]) if live.editor[2] in ids else -1
    assert live.seen("editorNext").isEnabled() == (0 <= here < len(ids) - 1)
    assert live.seen("editorPrevious").isEnabled() == (here > 0)
    if 0 <= here < len(ids) - 1:
        live.click("editorNext")
        assert live.editor[2] == ids[here + 1]


def test_an_arrow_with_nowhere_left_to_go(live):  # noqa: F811
    go_to(live, "queue")
    live.queue.appendEntries([{"id": 5}])
    pick(live, "queue", 1)
    live.link("queue", "editTrack", 2)
    live.queue.removeAtRows([2, 3])
    settle()
    assert not live.seen("editorNext").isEnabled() and live.seen("editorPrevious").isEnabled()
    # The one that is edited goes too, and there is still one before it.
    live.queue.removeAtRows([1])
    settle()
    assert live.editor[2] == 2 and not live.seen("editorNext").isEnabled()
    live.click("editorPrevious")
    assert live.editor[2] == 1


def test_a_running_job_holds_the_editor(live):  # noqa: F811
    go_to(live, "albums")
    first = about(lines(live, "albums")[0])
    live.link("albums", "editAlbum", first)
    editor = live.vm("albumEditVM")
    editor._worker_thread = object()
    editor.fetching_changed.emit()
    assert editor.isBusy
    pick(live, "albums", 2)
    live.key(Qt.Key_Down, Qt.AltModifier)
    assert live.editor == ("albums", "album", first) and not live.seen("editorNext").isEnabled()
    editor._worker_thread = None
    editor.fetching_changed.emit()
    live.click("editorNext")
    assert live.editor[2] == about(lines(live, "albums")[1])


def test_double_clicking_to_play_does_not_ask(several, live, backend):  # noqa: F811
    go_to(live, "album")
    first, second = (about(one) for one in lines(live, "album")[:2])
    live.link("album", "editTrack", first)
    live.vm("editVM").title = "Half typed"
    line = lines(live, "album")[1]
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(line, .4))
    QTest.mouseDClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(line, .4))
    wait(700)
    assert live.player.current_track_id == second and not guard(live)
    assert live.editor == ("album", "track", first) and live.vm("editVM").title == "Half typed"
    # One click asks, but not before it is sure to be the only one.
    pick(live, "album", 2)
    assert not guard(live)
    wait(600)
    assert guard(live)
    say(live, "Keep editing")
    assert live.editor == ("album", "track", first) and live.vm("editVM").title == "Half typed"
    chosen, = [about(one) for one in lines(live, "album") if one.property("selected")]
    assert chosen == first
    third = pick(live, "album", 2)
    wait(600)
    say(live, "Save")
    assert live.editor == ("album", "track", third) and stored(backend, first).title == "Half typed"
    chosen, = [about(one) for one in lines(live, "album") if one.property("selected")]
    assert chosen == third


def test_the_arrows_ask_too(live, backend):  # noqa: F811
    go_to(live, "songs")
    songs = live.window.findChild(QObject, "libraryTracks")
    first, second = songs.trackIdAt(0), songs.trackIdAt(1)
    live.link("songs", "editTrack", first)
    title = field(live, "Title")
    live.type("x")
    live.key(Qt.Key_Down, Qt.AltModifier)
    say(live, "Keep editing")
    assert live.editor[2] == first and live.vm("editVM").isDirty and title.hasActiveFocus()
    live.key(Qt.Key_Down, Qt.AltModifier)
    say(live, "Save")
    assert live.editor[2] == second and "x" in stored(backend, first).title and title.hasActiveFocus()
    live.type("y")
    live.key(Qt.Key_Escape)
    assert live.vm("editVM").title == stored(backend, second).title
    live.type("y")
    live.key(Qt.Key_Up, Qt.AltModifier)
    say(live, "Discard")
    assert live.editor[2] == first and "y" not in stored(backend, second).title


def test_a_click_that_was_overtaken_does_not_ask(live):  # noqa: F811
    go_to(live, "songs")
    first = about(lines(live, "songs")[0])
    live.link("songs", "editTrack", first)
    live.vm("editVM").title = "Half typed"
    pick(live, "songs", 1)
    live.click("editorClose")
    wait(600)
    say(live, "Discard")
    assert live.editor is None and not guard(live)


def test_a_click_and_ctrl_s_ask_one_question(live, two_covers):  # noqa: F811
    sized(live, 1200, "songs")
    live.link("songs", "editTrack", 1)
    swap_albums(live)
    at = next(n for n, one in enumerate(lines(live, "songs")) if about(one) != 1)
    pick(live, "songs", at)
    live.key(Qt.Key_S, Qt.ControlModifier)
    wait(600)
    assert dialog(live, "artworkDialog") and not dialog(live)
    say(live, "Cancel", "artworkDialog")
    assert not dialog(live) and live.editor[2] == 1
    live.vm("editVM").revert()


# ------------------------------------------------------------------- playlists


@pytest.fixture
def evening(backend):  # noqa: F811
    """Two playlists, of which one is pinned. Its number, and that of the other."""
    playlists = backend.get_service("playlist_service")
    made = [playlists.create_playlist(name) for name in ("Evening", "Morning")]
    for one in made:
        playlists.add_tracks(one, [1, 2, 3])
    assert backend.get_service("pins_view_model").pin("playlist", made[0])
    return made


def choices(live):  # noqa: F811
    """What the open menu has, by its text."""
    return {i.property("text"): i for i in below(live.window.contentItem()) if i.isVisible() and i.inherits("QQuickMenuItem")}


def cells(live):  # noqa: F811
    """The playlists on screen, by their names."""
    return {i.property("displayTitle"): i for i in below(live.window.contentItem())
            if i.objectName() == "playlistCell" and i.isVisible()}


def playlist_page(live, where, number):  # noqa: F811
    """The grid, a playlist's own page, or an extra one, and opens the menu of the playlist there."""
    if where == "grid":
        live.lay("queue", "playlists")
        QTest.mouseClick(live.window, Qt.RightButton, Qt.NoModifier, live.at(cells(live)["Evening"], .5, .3))
        settle()
        return "playlists"
    live.lay("songs", "home")
    if where == "extra":
        live.link("songs", "openPlaylist", number + 1)
    live.link("home", "openPlaylist", number)
    page = live.pages[1]
    assert page.startswith("browse-" if where == "extra" else "playlists")
    hero, = [i for i in below(live.panel(page)) if i.property("kicker") == "PLAYLIST" and i.isVisible()]
    hero.menuRequested.emit()
    settle()
    return page


@pytest.mark.parametrize("where", ["grid", "page", "extra"])
def test_a_playlist_is_edited_over_its_page(evening, live, backend, where):  # noqa: F811
    page = playlist_page(live, where, evening[0])
    menu = choices(live)
    assert "Edit…" in menu and "Rename…" not in menu
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(menu["Edit…"]))
    wait(300)
    assert live.editor == (page, "playlist", evening[0]) and live.pages[1] == page
    assert field(live, "Name").hasActiveFocus() and field(live, "Name").property("text") == "Evening"
    retype(live, "Late evening", "Name")
    assert live.text("editorStatus") == "Unsaved changes"
    live.click("editorSave")
    assert backend.get_service("playlist_service").get_playlist(evening[0]).name == "Late evening"
    assert live.editor == (page, "playlist", evening[0]) and toast(live, "editorToast") == ("Saved", False)
    assert live.text("editorStatus") == "Late evening"
    if where == "grid":
        assert set(cells(live)) == {"Late evening", "Morning"}
    else:
        assert live.panel(page).property("title") == "Late evening"
    rail = live.item("navRail")
    assert "Late evening" in [i.property("text") for i in below(rail) if i.isVisible() and i.property("text")]
    live.sound()
    live.click("editorClose")
    assert live.editor is None and live.pages[1] == page


def test_the_arrows_go_through_the_playlists(evening, live):  # noqa: F811
    sized(live, 1200, "playlists")
    live.link("playlists", "editPlaylist", evening[0])
    went = [live.editor[2]]
    for name in ("editorNext", "editorPrevious"):
        for _ in range(2):
            if live.seen(name).isEnabled():
                live.click(name)
                went.append(live.editor[2])
    assert set(went) == set(evening) and live.editor[:2] == ("playlists", "playlist")
    other = next(one for one in evening if one != live.editor[2])
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier,
                     live.at(cells(live)["Evening" if other == evening[0] else "Morning"], .5, .9))
    settle()
    assert live.editor == ("playlists", "playlist", other)


@pytest.mark.parametrize("where", ["grid", "page", "extra"])
@pytest.mark.parametrize("typed", [False, True], ids=["as it was", "half typed"])
def test_a_deleted_playlist_closes_its_editor(evening, live, where, typed):  # noqa: F811
    page = playlist_page(live, where, evening[0])
    live.key(Qt.Key_Escape)
    live.link(page, "editPlaylist", evening[0])
    if typed:
        retype(live, "Half", "Name")
    page = playlist_page_again(live, where, page)
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(choices(live)["Delete playlist"]))
    wait(300)
    say(live, "Delete", "confirmDeletePlaylist")
    wait(200)
    assert live.editor is None and not guard(live), "there is nothing left to save"
    assert live.pages[1] == ("playlists" if where == "grid" else "home"), "the page before it"
    assert "Evening" not in cells(live)
    live.sound()


def playlist_page_again(live, where, page):  # noqa: F811
    """Opens the menu once more. In a narrow panel the editor is over it, so it is made wide."""
    live.window.resize(2400, 900)
    settle()
    assert not part(live, page, "covered")
    if where == "grid":
        QTest.mouseClick(live.window, Qt.RightButton, Qt.NoModifier, live.at(cells(live)["Evening"], .5, .3))
    else:
        hero, = [i for i in below(live.panel(page)) if i.property("kicker") == "PLAYLIST" and i.isVisible()]
        hero.menuRequested.emit()
    settle()
    return page


def test_a_track_half_edited_over_a_playlist_that_is_deleted(evening, live, backend):  # noqa: F811
    """The page goes and the editor with it. What was typed is about the track, and stays."""
    page = playlist_page(live, "page", evening[0])
    live.key(Qt.Key_Escape)
    live.link(page, "editTrack", 1)
    retype(live, "Half typed")
    playlist_page_again(live, "page", page)
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(choices(live)["Delete playlist"]))
    wait(300)
    say(live, "Delete", "confirmDeletePlaylist")
    wait(200)
    assert live.editor is None and not guard(live)
    assert live.pages[1] == "home" and live.vm("editVM").title == "Half typed"
    live.sound()
    live.link("home", "editTrack", 1)
    assert live.editor == ("home", "track", 1) and field(live, "Title").property("text") == "Half typed"
    live.vm("editVM").revert()
