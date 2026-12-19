"""Opt-in: what workspaces cost. Run explicitly, once per process.

    CAPTURE=out.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software \\
        python -m pytest -q tests/nocturne_workspaces.py

Without the variable, or on a revision that has no workspaces, it measures the
launch and the familiar arrangement only.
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

ROUND = ("listening", "library", "own-1", "default")


def test_workspaces(qt_app, db, isolated_library_root):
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
    window.goLibrary(0)  # the live shell starts on Home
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

    def sample():
        wait(300)
        swaps.clear()
        cpu, wall = time.process_time(), time.perf_counter()
        wait(1000)
        return dict(cpuPct=round(100 * (time.process_time() - cpu) / (time.perf_counter() - wall), 2),
                    frames=len(swaps), rssKiB=rss(), objects=objects(),
                    handlers=sum(len(v) for v in bus._subscribers.values()))

    results["default"] = sample()
    dock = window.findChild(QQuickItem, "nocturneDock")
    if dock and dock.property("workspaceId") is not None:
        for artist in (1, 2):
            dock.browse("artist", artist)
        assert dock.saveWorkspace("Two artists") == "own-1"
        dock.openWorkspace("default")
        wait(200)
        windows = len(qt_app.topLevelWindows())
        track, moved, breaks = player.current_track_id, [], []
        last = [player.position, time.perf_counter()]

        def follow():
            """The longest the playhead stood still or jumped, against the clock."""
            now = time.perf_counter()
            breaks.append(abs((player.position - last[0]) - (now - last[1])))
            last[:] = player.position, now

        player.position_changed.connect(follow)
        for signal in (player.current_track_changed, player.is_playing_changed, player.seeked):
            signal.connect(lambda *_: moved.append(1))
        began, position = time.perf_counter(), player.position
        calls, frames, memory = {n: [] for n in ROUND}, {n: [] for n in ROUND}, []
        for _ in range(int(os.environ.get("CYCLES", 20))):
            for name in ROUND:
                swaps.clear()
                at = time.perf_counter()
                assert dock.openWorkspace(name)
                calls[name].append(1000 * (time.perf_counter() - at))
                while not swaps:
                    wait(1)
                frames[name].append(1000 * (time.perf_counter() - at))
                wait(60)
            memory.append([rss(), objects()])
        elapsed = time.perf_counter() - began
        results["switch"] = {name: dict(
            callMs=round(statistics.median(calls[name]), 1), firstMs=round(calls[name][0], 1),
            frameMs=round(statistics.median(frames[name]), 1), worstFrameMs=round(max(frames[name]), 1))
            for name in ROUND}
        results["cycles"] = memory
        results["playback"] = dict(
            lostMs=round(1000 * (elapsed - (player.position - position)), 1),
            longestBreakMs=round(1000 * max(breaks), 1), signals=len(moved),
            sameTrack=player.current_track_id == track, playing=player.is_playing)
        results["extraWindows"] = len(qt_app.topLevelWindows()) - windows
        for name in ("listening", "library"):
            dock.openWorkspace(name)
            results[name] = sample()
        dock.openWorkspace("default")
        results["defaultAgain"] = sample()
        stored = json.loads(settings.value("workspaces", ""))["items"]
        results["storedBytes"] = len(json.dumps(stored))
    Path(os.environ["CAPTURE"]).write_text(json.dumps(results, indent=1) + "\n")
