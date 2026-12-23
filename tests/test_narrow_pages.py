"""Every page in a panel of the smallest width, and in one of an ordinary small one.

Any page fits any panel, so nothing on a page may be out of reach there. A control or a
piece of text has to be inside its panel, unless it is in something that scrolls to it.
"""
import os
from pathlib import Path

from PySide6.QtCore import QRectF, QUrl
from PySide6.QtQml import QQmlComponent
import pytest

from app.gui.quilt import runtime_root
from app.models.track import Album, Artist, Track
from nocturne_shell import wait
from test_import_mixed_list import _add_fetched, _row
from test_panels import live  # noqa: F401
from test_quilt_music_panels import columns, settle
from test_quilt_navigation import asked, source  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

NAMES = ["The Extraordinarily Long-Winded Orchestra of Somewhere", "Another Rather Long Name & The Others"]
SETTINGS = ["Appearance", "Playback", "Backing", "Library", "Plugins", "System", "About"]
EDITING = dict(songs="editTrack", artist="editArtist", album="editAlbum", playlist="editPlaylist")
# A page, or a page and what is done on it first.
PAGES = ["home", "home editing", "search", "search results", "search filtered", "songs", "albums", "albums list",
         "artists", "playlists", "playlist", "statistics", "history", "queue", "lyrics", "lyrics words", "lyrics timings",
         "lyrics tapping", "details", "artwork", "import", "import list", "backing", "backing jobs", "source", "source results", "artist",
         "album", "extra artist", "extra album", "extra playlist", *(f"{page} editing" for page in EDITING),
         *(f"settings {tab}" for tab in SETTINGS)]
CONTROLS = "QQuickAbstractButton", "QQuickTextInput", "QQuickTextEdit"
RECORDS = dict(artist=9, album=11)


@pytest.fixture
def library(backend):  # noqa: F811
    """One track, album and playlist by two artists with long names."""
    session = backend.get_service("db_session")
    first, second = (session.get(Artist, number) for number in (1, 2))
    first.name, second.name = NAMES
    album = session.get(Album, 1)
    album.name = "An Album Whose Title Goes On For Quite A While (Deluxe Edition)"
    album.artists = [first, second]
    track = session.get(Track, 1)
    track.title = "A Song With A Title Longer Than Anyone Would Want It"
    track.artists = [first, second]
    for number in range(12):
        session.add(Track(title=f"Song {number} With A Title Longer Than Anyone Would Want It", duration_seconds=100,
                          artists=[first, second], albums=[album]))
    session.commit()
    backend.get_service("event_bus").emit("track.added", list(range(9, 21)))
    playlists = backend.get_service("playlist_service")
    playlists.add_tracks(playlists.create_playlist("A playlist with a name that is long as well"), list(range(1, 9)))
    backend.get_service("lyrics_service").save(
        1, "[00:01.00]A line that is long enough to need more than one row in a panel this small\n[00:06.00]Two",
        "manual", write_tag=False)
    return backend


def show(live, page, width, source):  # noqa: F811
    """Puts a page in a panel of this width, with something wide beside it."""
    name, _, more = page.partition(" ")
    kind = more if name == "extra" else ""
    key = "browse-1" if kind else "playlists" if name == "playlist" else name
    routes = {name: dict(view=RECORDS[name], entityId=1)} if name in RECORDS else {}
    if name == "playlist":
        routes = dict(playlists=dict(view=3, entityId=1))
    if name == "source":
        routes = dict(source=dict(view=14, source=source.key, query="seven"))
    state = columns((key,), ("home" if key == "queue" else "queue",), routes=routes, copies=[
        dict(id="browse-1", kind=kind, entity=1, scroll=0, selected=[])] if kind else [])
    whole = live.dock.width()
    first, second = state["layout"]["main"]["row"]
    first["size"], second["size"] = width / whole, 1 - width / whole
    live.put_up(state)
    if name == "source":
        if more:
            live.vm("sourceVM").runSearch()
        asked(live, source)
    if page == "albums list":
        live.engine.singletonInstance("App", "ViewPrefs").setProperty("albumGrid", False)
    if page == "home editing":
        live.item("homeView").setProperty("editing", True)
    if name == "search" and more:
        live.vm("searchVM").query = "a"
        if more == "filtered":
            assert live.vm("searchVM").addFilter(dict(field="bpm", op="gt", value="1")) == ""
            assert live.vm("searchVM").addFilter(dict(field="duration", op="gt", value="1:00")) == ""
    if name == "lyrics" and more:
        live.item("lyricsEditor").open("words" if more == "words" else "timings")
        if more == "tapping":
            live.vm("lyricTimingVM").beginTap(0)
    if page == "import list":
        _add_fetched(live.vm("importVM"), *[_row(f"A Song With A Rather Long Title {n}", f"vid{n:08}", "") for n in range(6)])
    if page == "backing jobs":
        live.vm("backingVM").enqueue([1, 2, 3])
    if name == "settings":
        live.item("settingsView").openTab(more)
    if name in EDITING and more == "editing":
        live.link(key, EDITING[name], 1)
    wait(500)
    panel = live.dock.panel(live.ids[0])
    assert panel.property("page") == live.pages[0] and panel.width() == pytest.approx(width, abs=6)
    return panel


class Reader:
    """Finds what is drawn in a panel, and where."""

    def __init__(self, live, panel):  # noqa: F811
        self.panel = panel
        # Python cannot read an alignment, which is an enumeration of Qt Quick's own.
        component = QQmlComponent(live.engine)
        component.setData(b"import QtQuick\nQtObject { function side(t) {"
                          b" return t.horizontalAlignment === Text.AlignHCenter ? .5 : t.horizontalAlignment === Text.AlignRight ? 1 : 0 } }",
                          QUrl())
        self.script = component.create()
        self.component = component

    def words(self, item):
        """Where the words of a text are, which is not always the whole of the item."""
        wide = item.width() if item.property("truncated") else item.property("contentWidth")
        return QRectF((item.width() - wide) * self.script.side(item), 0, wide, item.height())

    def all(self, item=None, room=None, scrolls=(False, False)):
        """Every control and text there is: (item, kind, where, the room it is in, whether that scrolls).

        `scrolls` has an answer for sideways and one for up and down.
        """
        room = room or QRectF(0, 0, self.panel.width(), self.panel.height())
        for child in (item or self.panel).childItems():
            # A message that comes and goes by itself is over the page on purpose.
            if not child.isVisible() or child.opacity() < .01 or child.metaObject().className().startswith("Toast"):
                continue
            # Not its `boundingRect`, which for a text field is all of its text.
            where = child.mapRectToItem(self.panel, QRectF(0, 0, child.width(), child.height()))
            inside, moves = room, scrolls
            if child.inherits("QQuickFlickable"):
                moves = (moves[0] or child.property("contentWidth") > child.width() + 1,
                         moves[1] or child.property("contentHeight") > child.height() + 1)
            if child.clip():
                inside = room.intersected(where)
            if child.width() > 0 and child.height() > 0:
                if any(child.inherits(one) for one in CONTROLS):
                    yield child, "control", where, room, scrolls
                elif child.inherits("QQuickText") and child.property("text"):
                    yield child, "words", child.mapRectToItem(self.panel, self.words(child)), room, scrolls
            elif child.clip():
                continue        # what is in it does not show
            yield from self.all(child, inside, moves)

    def lost(self):
        """What reaches past the room it is in, where nothing scrolls to it."""
        return [(round(where.left()), round(where.right()), round(where.bottom()), kind, name_of(item))
                for item, kind, where, room, (across, down) in self.all()
                if not across and (where.left() < room.left() - 1 or where.right() > room.right() + 1)
                or not down and where.top() >= room.top() and where.bottom() > room.bottom() + 1]

    def covered(self):
        """Pairs that are drawn over each other, of which one is a control."""
        seen = [(item, kind, where.intersected(room).adjusted(1, 1, -1, -1)) for item, kind, where, room, _ in self.all()]
        seen = [one for one in seen if one[2].width() > 0 and one[2].height() > 0]
        return [(kind, name_of(item), other_kind, name_of(other))
                for number, (item, kind, where) in enumerate(seen) for other, other_kind, there in seen[:number]
                if "control" in (kind, other_kind) and where.intersects(there)
                and not item.isAncestorOf(other) and not other.isAncestorOf(item)
                # A line of lyrics is drawn as it is and as it lights up.
                and item.property("text") != other.property("text")]


def name_of(item):
    """What to look for in the QML."""
    chain = []
    while item is not None and len(chain) < 7:
        chain.append(item.objectName() or item.property("text") or item.metaObject().className().split("_QML")[0])
        item = item.parentItem()
    return " < ".join(str(one)[:40] for one in chain)


@pytest.mark.parametrize("page, width", [(page, width) for page in PAGES
                                         for width in ((220, 320, 700, 900) if page.split()[0] in EDITING and "editing" in page
                                                       else (220, 320))])
def test_every_control_can_be_reached(live, library, source, page, width):  # noqa: F811
    panel = show(live, page, width, source)
    if folder := os.getenv("KROMA_NARROW"):
        at = panel.mapToScene(panel.boundingRect().topLeft())
        live.window.grabWindow().copy(int(at.x()), int(at.y()), int(panel.width()), int(panel.height())).save(
            str(Path(folder) / f"{page.replace(' ', '-')}-{width}.png"))
    reader = Reader(live, panel)
    lost, covered = reader.lost(), reader.covered()
    assert not lost and not covered, "\n" + "\n".join(map(str, lost + covered))
