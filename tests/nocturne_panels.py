"""Opt-in: what the dock's music panels cost. Run explicitly, once per process.

    CAPTURE=out.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software \\
        python -m pytest -q tests/nocturne_panels.py

Without the variable, or on a revision that has no panels, it measures launch,
playback and track changes in the familiar arrangement only.
"""
import json
import os
from pathlib import Path
import statistics
import time

from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.bootstrap import create_service_registry
from app.gui.gui_paths import bundled_gui_root
from app.main import _build_engine, _register_qml_types
from nocturne_capture import prepare, rss

PANELS = ["queue", "lyrics", "artwork"]


def test_panels(qt_app, db, isolated_library_root):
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
    from nocturne_shell import load_window
    load_window(engine, bundled_gui_root() / "nocturne")
    window = engine.rootObjects()[0]
    swaps = []
    window.frameSwapped.connect(lambda: swaps.append(1))
    songs = window.findChild(QQuickItem, "libraryTable").findChild(QQuickItem, "trackList")
    while not (swaps and songs.property("count") == 1200
               and songs.property("contentItem").childItems()):
        assert time.perf_counter() - start < 8
        QTest.qWait(5)
    results = {"launch": dict(ms=round(1000 * (time.perf_counter() - start), 1), rssKiB=rss())}

    player = registry.get_service("player_view_model")
    lyrics = registry.get_service("lyrics_service")
    for track in (1, 2):
        lyrics.save(track, "\n".join(f"[00:{s:02}.00]Track {track} line {s}" for s in range(0, 60, 2)),
                    "manual", write_tag=False)
    window.resize(1440, 900)
    player.replace_queue_and_play(list(range(1, 61)))
    QTest.qWait(800)
    assert player.is_playing

    def objects():
        engine.collectGarbage()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return len(window.findChildren(QObject))

    def sample(name):
        QTest.qWait(300)
        swaps.clear()
        cpu, wall, position = time.process_time(), time.perf_counter(), player.position
        QTest.qWait(1000)
        cost = 100 * (time.process_time() - cpu) / (time.perf_counter() - wall)
        assert player.position - position > 0.5
        result = dict(cpuPct=round(cost, 2), frames=len(swaps))
        # Cost of the announcement itself: everything that reacts does so here.
        player.pause()
        times = []
        for i in range(10):
            began = time.perf_counter()
            player.load_track(2 - i % 2)
            times.append(1000 * (time.perf_counter() - began))
            QTest.qWait(15)
        result.update(changeMs=round(statistics.median(times), 2), objects=objects())
        player.play()
        QTest.qWait(100)
        results[name] = result

    sample("familiar")
    dock = window.findChild(QQuickItem, "nocturneDock")
    if dock and any(i.property("panelId") == "queue" for i in window.findChildren(QQuickItem)):
        def lay(*groups):
            shown = [name for tabs in groups for name in tabs]
            dock.customize()
            assert dock.restoreLayout(json.dumps(dict(
                version=1, windows=[],
                closed=[n for n in ("nav", "details", *PANELS) if n not in shown],
                main={"row": [dict(tabs=tabs, current=tabs[0], size=1 / len(groups))
                              for tabs in groups]})))
            dock.done()

        lay(["nav"], ["main"])
        sample("closed")
        lay(["nav"], ["main"], ["queue"], ["lyrics"], ["artwork"])
        sample("visible")
        # Behind Main, not Details, which would do work of its own in front.
        lay(["nav"], ["main", *PANELS])
        sample("hidden")
        lay(["nav"], ["main"])
        sample("closedAgain")
        memory = []
        for _ in range(10):
            for name in PANELS:
                dock.openPanel(name)
                QTest.qWait(15)
            for name in PANELS:
                dock.closePanel(name)
            QTest.qWait(15)
            memory.append([rss(), objects()])
        results["cycles"] = memory
    Path(os.environ["CAPTURE"]).write_text(json.dumps(results, indent=1) + "\n")
    window.close()
    import shiboken6
    shiboken6.delete(engine)
