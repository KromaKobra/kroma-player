"""One offscreen sample of Quilt's minimal example, using its SDK build."""
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_SCALE_FACTOR"] = "1"

from PySide6.QtCore import QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

quilt = Path(sys.argv[1]).resolve()
example = quilt / "examples/minimal.qml"
source = example.read_text().replace("id: dock", 'id: dock; objectName: "dock"')
if "--hide" in sys.argv:
    source = source.replace("id: dock;", "style.hideSingleTabs: true; id: dock;")
app = QGuiApplication([])
engine = QQmlApplicationEngine()
engine.addImportPath(str(quilt / "build/quilt/qml"))
start = time.perf_counter()
engine.loadData(source.encode(), QUrl.fromLocalFile(str(example)))
window = engine.rootObjects()[0]
assert QTest.qWaitForWindowExposed(window)
window.grabWindow()
launch = time.perf_counter() - start
dock = window.findChild(QQuickItem, "dock")
left = next(p for p in dock.findChildren(QQuickItem) if p.property("panelId") == "outliner")
QTest.qWait(350)
if "--image" in sys.argv:
    assert window.grabWindow().save(sys.argv[sys.argv.index("--image") + 1])
frames = []
window.frameSwapped.connect(lambda: frames.append(time.perf_counter()))
cpu = time.process_time()
QTest.qWait(500)
idle = time.process_time() - cpu
idle_swaps = len(frames)
frames.clear()
width = left.width()
point = left.mapToScene(QPointF(width + 2, left.height() / 2)).toPoint()
QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, point)
cpu = time.process_time()
for i in range(1, 61):
    QTest.mouseMove(window, point + QPoint(i * 2, 0), 0)
    QTest.qWait(16)
drag = time.process_time() - cpu
assert dock.property("resizing") and left.width() > width + 100
QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, point + QPoint(120, 0))
assert not dock.property("resizing")
gaps = sorted(b - a for a, b in zip(frames, frames[1:]))
print(json.dumps(dict(launch=launch, idle=idle, idle_swaps=idle_swaps,
                      drag=drag, median=statistics.median(gaps),
                      p95=gaps[math.ceil(.95 * len(gaps)) - 1], frames=len(frames),
                      rssKiB=int(Path("/proc/self/statm").read_text().split()[1]) * 4)))
window.close()
