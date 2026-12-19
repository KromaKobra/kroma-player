"""Opt-in: what independent browse panels cost. Run explicitly, once per process.

    CAPTURE=out.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software \\
        python -m pytest -q tests/nocturne_browse.py

Without the variable, or on a revision that has no browse panels, it measures the
familiar arrangement and one artist page in Main only.
"""
import json
import os
from pathlib import Path
import statistics
import time

from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtQuick import QQuickItem

from app.bootstrap import create_service_registry
from app.gui.gui_paths import bundled_gui_root
from app.main import _build_engine, _register_qml_types
from nocturne_capture import prepare, rss
from nocturne_shell import load_window, wait


def below(item):
    for child in item.childItems():
        yield child
        yield from below(child)


def test_browse(qt_app, db, isolated_library_root):
    prepare(db)
    start = time.perf_counter()
    registry = create_service_registry()
    _register_qml_types(registry)
    registry.get_service("updates_view_model").checkOnLaunch = False
    registry.get_service("plugins_view_model").dismissNotice()
    settings = registry.get_service("settings_view_model")
    settings.setSessionValue("navIndex", 4)
    settings.setValue("reducedMotion", True)
    engine = _build_engine(registry)
    load_window(engine, bundled_gui_root() / "nocturne")
    window = engine.rootObjects()[0]
    swaps = []
    window.frameSwapped.connect(lambda: swaps.append(1))
    songs = window.findChild(QQuickItem, "libraryTable").findChild(QQuickItem, "trackList")
    while not (swaps and songs.property("count") == 1200
               and songs.property("contentItem").childItems()):
        assert time.perf_counter() - start < 8
        wait(5)
    results = {"launch": dict(ms=round(1000 * (time.perf_counter() - start), 1), rssKiB=rss())}

    player = registry.get_service("player_view_model")
    bus = registry.get_service("event_bus")
    window.resize(1440, 900)
    player.replace_queue_and_play(list(range(1, 61)))
    wait(800)
    assert player.is_playing

    def objects():
        engine.collectGarbage()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return len(window.findChildren(QObject))

    def handlers():
        return sum(len(v) for v in bus._subscribers.values())

    def sample(name):
        wait(300)
        swaps.clear()
        cpu, wall, position = time.process_time(), time.perf_counter(), player.position
        wait(1000)
        cost = 100 * (time.process_time() - cpu) / (time.perf_counter() - wall)
        assert player.position - position > 0.5
        player.pause()
        times = []
        for i in range(10):
            began = time.perf_counter()
            player.load_track(2 - i % 2)
            times.append(1000 * (time.perf_counter() - began))
            wait(15)
        player.play()
        wait(100)
        results[name] = dict(cpuPct=round(cost, 2), frames=len(swaps), rssKiB=rss(),
                             changeMs=round(statistics.median(times), 2),
                             objects=objects(), handlers=handlers())

    def shown(root, count):
        """Until the list in `root` has its rows on screen."""
        for item in below(root):
            if item.objectName() == "trackList" and item.isVisible():
                return item.property("count") == count and bool(
                    [r for r in item.property("contentItem").childItems() if r.height() > 20])
        return False

    def timed(act, root, count):
        began = time.perf_counter()
        act()
        while not shown(root(), count):
            assert time.perf_counter() - began < 4
            wait(1)
        return round(1000 * (time.perf_counter() - began), 1)

    sample("familiar")
    from app.models.track import Artist
    session = registry.get_service("db_session")
    (one, count), (two, other) = [(a.id, len(a.tracks)) for a in session.query(Artist).limit(2)]
    page = window.findChild(QQuickItem, "artistView")
    if page:
        results["mainArtistMs"] = timed(lambda: window.openArtist(one), lambda: page, count)
        window.setProperty("viewIndex", 4)
        wait(100)
        # That page keeps its rows, so this is what the panels are compared with.
        sample("afterMainArtist")

    dock = window.findChild(QQuickItem, "nocturneDock")
    if dock and dock.property("browsers") is not None:
        made = []

        def open_(artist):
            made.append(dock.browse("artist", artist))

        results["openMs"] = [timed(lambda: open_(one), lambda: made[-1], count),
                             timed(lambda: open_(two), lambda: made[-1], other)]
        sample("visible")
        names = [p.property("panelId") for p in made]
        dock.customize()
        assert dock.restoreLayout(json.dumps(dict(
            version=1, windows=[], closed=["details", "queue", "lyrics", "artwork"],
            main={"row": [dict(tabs=["nav"], current="nav", size=.2),
                          dict(tabs=["main", *names], current="main", size=.8)]})))
        dock.done()
        sample("hidden")
        for name in names:
            dock.closePanel(name)
        wait(50)
        sample("closedAgain")
        cycles, opens = [], []
        for _ in range(int(os.environ.get("CYCLES", 20))):
            made.clear()
            opens.append(timed(lambda: open_(one), lambda: made[-1], count))
            opens.append(timed(lambda: open_(two), lambda: made[-1], other))
            names = [p.property("panelId") for p in made]
            for name in names:
                dock.closePanel(name)
            made.clear()
            wait(15)
            cycles.append([rss(), objects(), handlers()])
        results["cycles"], results["cycleOpenMs"] = cycles, opens
    Path(os.environ["CAPTURE"]).write_text(json.dumps(results, indent=1) + "\n")
