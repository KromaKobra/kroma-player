"""Opt-in Linux baseline. Run explicitly via pytest, once per process."""
import io
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import time

from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.artwork import THUMB_SIZE, LARGE_SIZE
from app.artwork.cover_provider import CoverImageProvider
from app.artwork.cover_store import CoverStore
from app.bootstrap import create_service_registry, persist_app_state
from app.gui.gui_paths import bundled_gui_root
from app.main import _build_engine, _register_qml_types
from app.models.track import Album, Track
from app.utils.library_paths import covers_db_path, track_path, tracks_db_path
from test_sidebar import _point
from test_tab_navigation import _call


def prepare(db):
    store = CoverStore(covers_db_path())
    for album in db.session.query(Album):
        key = f"{album.id:032x}"
        album.cover_hash = key
        hue = (album.id * 137) % 360
        art = Image.new("RGB", (512, 512), f"hsl({hue},70%,35%)")
        draw = ImageDraw.Draw(art)
        draw.ellipse((50, 50, 462, 462), fill=f"hsl({(hue+35)%360},85%,65%)")
        draw.polygon([(0, 320), (300, 200), (512, 420), (512, 512), (0, 512)], "#22233f")
        for size in (THUMB_SIZE, LARGE_SIZE):
            data = io.BytesIO()
            art.resize((size, size)).save(data, "PNG")
            store.put(key, size, data.getvalue(), "png")
    for track in db.session.query(Track):
        track.cover_hash = track.albums[0].cover_hash
        track.created_at = 20260101
    db.session.commit()
    # Include any WAL pages.
    import sqlite3
    with sqlite3.connect(tracks_db_path()) as target:
        db.session.connection().connection.driver_connection.backup(target)
    audio = track_path(1)
    audio.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-t", "100", "-c:a", "libopus",
                    str(audio)], check=True)


def rss():
    return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1024


def test_capture(qt_app, db, isolated_library_root, monkeypatch):
    out = Path(os.environ["CAPTURE"])
    out.mkdir(parents=True, exist_ok=True)
    assert tracks_db_path().is_relative_to(isolated_library_root)
    prepare(db)
    requests = []
    original = CoverImageProvider.requestImage

    def count(provider, key, size, requested):
        requests.append(key)
        return original(provider, key, size, requested)

    monkeypatch.setattr(CoverImageProvider, "requestImage", count)
    results = {}
    start = time.perf_counter()
    registry = create_service_registry()
    _register_qml_types(registry)
    registry.get_service("updates_view_model").checkOnLaunch = False
    registry.get_service("plugins_view_model").dismissNotice()
    settings = registry.get_service("settings_view_model")
    settings.setSessionValue("navIndex", 4)
    settings.setValue("themeMode", "dark")
    engine = _build_engine(registry)
    directory = bundled_gui_root() / "nocturne"
    from nocturne_shell import load_window
    load_window(engine, directory)
    window = engine.rootObjects()[0]
    window.goLibrary(0)  # the live shell starts on Home

    def item(name, parent=window):
        found = parent.findChild(QQuickItem, name)
        assert found is not None, name
        return found

    swaps = []
    window.frameSwapped.connect(lambda: swaps.append(time.perf_counter()))
    songs = item("trackList", item("libraryTable"))
    while not (songs.isVisible() and songs.property("count") == 1200 and swaps
               and songs.property("contentItem").childItems()):
        assert time.perf_counter() - start < 8, (window.property("viewIndex"), songs.property("count"))
        QTest.qWait(5)
    results["launch"] = dict(ms=round(1000*(time.perf_counter()-start), 1), rssKiB=rss())
    modules = sorted({Path(line.split()[-1]).name for line in Path("/proc/self/maps").read_text().splitlines()
                      if "libQt6" in line or "/qml/" in line})
    (out / "modules.txt").write_text("\n".join(modules) + "\n")
    probe = QQmlComponent(engine)
    probe.setData(b'''import QtQuick
import App
import Quilt.Style as S
QtObject {
    property QtObject prefs: Appearance
    property color accent: S.Theme.palette.accent
    property bool moving: LiveResize.active
}''', QUrl())
    state = probe.create()
    prefs = state.property("prefs")
    nav = item("navRail")
    panel = item("infoPanel")
    player = registry.get_service("player_view_model")

    def capture(name):
        QTest.qWait(700)
        assert window.grabWindow().save(str(out / (name + ".png")))
        results[name] = {key: [obj.width(), obj.height()] for key, obj in
                         zip(("window", "title", "nav", "content", "details"),
                             (window, item("titleBar"), nav, item("contentArea"), panel))}
        results[name]["accent"] = state.property("accent").name()

    def interval(name):
        swaps.clear()
        cpu = time.process_time()
        wall = time.perf_counter()
        position = player.position
        QTest.qWait(2000)
        results[name] = dict(cpuPct=round(100*(time.process_time()-cpu)/(time.perf_counter()-wall), 2),
                             rssKiB=rss(), frames=len(swaps), advance=round(player.position-position, 3))

    capture("dark")
    interval("idle")
    changes = []
    player.is_playing_changed.connect(lambda: changes.append(player.is_playing))
    player.replace_queue_and_play([1])
    QTest.qWait(800)
    assert player.is_playing
    changes.clear()
    interval("playing")
    assert results["playing"]["advance"] > 1

    def motion(name, view, action):
        content = view.property("contentItem")
        created = [len(content.childItems())]
        content.childrenChanged.connect(lambda: created.append(len(content.childItems())))
        requests.clear()
        swaps.clear()
        for i in range(1, 61):
            action(i)
            QTest.qWait(16)
        gaps = sorted(1000*(b-a) for a, b in zip(swaps, swaps[1:]))
        results[name] = dict(frames=len(swaps), median=round(statistics.median(gaps), 2),
                             p95=round(gaps[math.ceil(.95*len(gaps))-1], 2),
                             over25=sum(g > 25 for g in gaps), requests=len(requests),
                             additions=sum(b > a for a, b in zip(created, created[1:])))

    motion("tracks", songs, lambda i: songs.setProperty("contentY", 85*i))
    _call(window, qt_app, "goLibrary", 2)
    grid = item("albumCollectionView")
    assert grid.isVisible() and grid.property("count") == 60
    motion("albums", grid, lambda i: grid.setProperty("contentY", 20*i))
    grid.setProperty("contentY", 0)
    QTest.qWait(300)
    handle = item("sidebarResizeHandle")
    point = _point(handle)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, point)
    assert handle.property("pressed"), window.mouseGrabberItem().metaObject().className()
    columns = []
    grid.columnsChanged.connect(lambda: columns.append(grid.property("columns")))
    motion("drag", grid, lambda i: QTest.mouseMove(window, point + QPoint(i*2, 0), 0))
    assert state.property("moving") and nav.width() > 300
    results["drag"]["during"] = len(columns)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, point + QPoint(120, 0))
    QTest.qWait(700)
    assert not state.property("moving")
    results["drag"]["after"] = len(columns)-results["drag"]["during"]
    nav.setProperty("expandedWidth", 240)
    window.resize(1440, 900)
    capture("artwork")
    assert results["artwork"]["accent"] != results["dark"]["accent"]
    assert player.current_track_id == 1 and player.is_playing and not changes
    # The same frame in the other mode, and without the artwork backdrop. Both
    # put back what they change, so the frames and samples after them are as
    # they were before these two existed.
    prefs.setProperty("themeMode", "light")
    capture("artwork-light")
    prefs.setProperty("themeMode", "dark")
    prefs.setProperty("ambient", False)
    capture("solid")
    prefs.setProperty("ambient", True)
    prefs.setProperty("followArtwork", False)
    prefs.setProperty("themeMode", "light")
    prefs.setProperty("reducedMotion", True)
    nav.setProperty("collapsed", True)
    window.resize(940, 600)
    capture("light")
    player.pause()
    memory = []
    from PySide6.QtCore import QObject

    def panel_counts():
        children = panel.findChildren(QObject)
        return dict(instances=len(window.findChildren(QQuickItem, "infoPanel")),
                    objects=len(children), running=sum(obj.property("running") is True
                        for obj in children if "Timer" in obj.metaObject().className()),
                    connections=sum("Connections" in obj.metaObject().className() for obj in children))

    results["before"] = panel_counts()
    for i in range(10):
        for visible in (False, True):
            QTest.keyClick(window, Qt.Key_I if visible else Qt.Key_1, Qt.ControlModifier)
            QTest.qWait(100)
            assert panel.isVisible() == visible
            assert item("infoPanel") is panel
        memory.append(rss())
    results["cycles"] = memory
    results["after"] = panel_counts()
    (out / "metrics.json").write_text(json.dumps(results, indent=2) + "\n")
    window.close()
    # As the application quits: its worker threads stop, or the process aborts
    # on the way out and the runs after this one never start.
    persist_app_state(registry)
    import shiboken6
    shiboken6.delete(engine)
