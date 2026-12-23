"""The player at the bottom of every window, which is a choice under Settings, Appearance."""
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from test_panels import js
from test_quilt_music_panels import below, settle
from test_quilt_shell import compiled  # noqa: F401
from test_quilt_windows import live, restart, together  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

KEY = "playerInWindows"


def bar(win):
    """The player of a window, or None."""
    found = [i for i in below(win.contentItem())
             if i.isVisible() and i.property("name") == "playerBar"]
    assert len(found) < 2
    return found[0] if found else None


def area(win):
    """Where the panels of a window are."""
    found, = (i for i in below(win.contentItem()) if i.metaObject().className().startswith("DockArea_"))
    return found


def ends(item, down=True):
    """How far down in its window an item begins, or ends."""
    return item.mapToScene(QPointF(0, item.height() if down else 0)).y()


def part(win, kind):
    """The one thing of a QML type in a window's player, or with an objectName."""
    found, = (i for i in below(bar(win)) if i.isVisible() and (
        i.objectName() == kind or i.metaObject().className().startswith(kind + "_")))
    return found


def turn(live, on):  # noqa: F811
    live.engine.singletonInstance("App", "Appearance").setProperty(KEY, on)
    settle()


def test_off_by_default(live):  # noqa: F811
    win = together(live, "queue", "home")
    assert bar(live.window) and not bar(win)
    assert ends(area(win)) == win.height()


def test_the_setting_changes_open_windows_at_once(live, backend, compiled):  # noqa: F811
    live.lay("settings", "queue", "home")
    win = live.detach("queue")
    switch, = (i for i in below(live.panel("settings")) if i.property("label") == "Player in every window")
    control, = (i for i in below(switch) if i.metaObject().indexOfSignal("edited(bool)") >= 0)
    if not live.window.contentItem().boundingRect().contains(control.mapToScene(control.boundingRect().center())):
        page = switch
        while page and page.property("contentY") is None:
            page = page.parentItem()
        page.setProperty("contentY", page.property("contentHeight") - page.height())
        settle()
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(control))
    settle()
    assert switch.property("checked") and bar(win).height() == bar(live.window).height()
    # It is under the panels and not over them.
    assert ends(area(win)) == ends(bar(win), False) and ends(bar(win)) == win.height()
    assert bar(live.detach("home"))
    again = restart(live, backend, compiled)
    assert len(again.apart) == 2 and all(bar(one) for one in again.apart)
    turn(again, False)
    assert bar(again.window) and not any(bar(one) for one in again.apart)
    again.window.close()
    settle()
    assert not again.warnings


def test_there_is_room_for_it(live):  # noqa: F811
    """A window as small as it can be gets larger, and its panel keeps its minimum."""
    live.lay("songs", "queue")
    win = live.detach("queue")
    win.resize(win.minimumWidth(), win.minimumHeight())
    settle()
    turn(live, True)
    assert win.height() >= win.minimumHeight() and area(win).height() >= area(win).property("minimumHeight")
    # A new one is as much taller, so a panel is as large in it as without.
    turn(live, False)
    live.lay("songs", "home")
    live.window.resize(1440, 700)
    settle()
    without = live.detach("home").height()
    live.dock.undo()
    turn(live, True)
    assert live.detach("home").height() == min(760, without) + bar(live.window).height()


def test_all_players_show_the_same(live):  # noqa: F811
    turn(live, True)
    live.lay("songs", "queue")
    win = live.detach("queue")
    seek = part(win, "SeekBar")
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, live.at(part(win, "shuffleButton")))
    assert live.player.shuffle and part(live.window, "shuffleButton").property("checked")
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, live.at(seek, .5))
    settle()
    here, there = seek.property("position"), part(live.window, "SeekBar").property("position")
    assert here == there == pytest.approx(live.player.position, abs=1) and here > 0
    live.player.set_volume(.35)
    settle()
    assert part(win, "VolumeControl").property("volume") == part(live.window, "VolumeControl").property("volume") \
        == pytest.approx(.35)


def test_the_cover_opens_lyrics_by_the_rules_of_its_window(live):  # noqa: F811
    turn(live, True)
    live.lay("songs", "queue")
    win = live.detach("queue")
    cover = part(win, "CoverArt")
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, live.at(cover))
    settle()
    # Lyrics is of Queue's kind, so it goes where Queue is.
    assert live.inside(win) == ["lyrics"] and live.tree == "songs"
    live.lay("home", "queue")
    live.press(live.window, part(live.window, "CoverArt"))
    assert live.tree == ["home", "lyrics"]


def test_a_backing_track_is_made_by_the_rules_of_its_window(live):  # noqa: F811
    turn(live, True)
    live.lay("songs", "queue", "home")
    win = live.detach("songs")
    bar(win).backingGenerateRequested.emit()
    settle()
    assert live.inside(win) == ["backing"] and live.tree == ["queue", "home"]
