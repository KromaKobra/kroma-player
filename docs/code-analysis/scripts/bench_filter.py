"""Measure the per-event cost of the app-wide Python filter added in scroll_gesture.py."""
import os, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtGui import QGuiApplication
app = QGuiApplication(sys.argv)
target = QObject()
N = 200_000
def run():
    ev = QEvent(QEvent.User)
    t0 = time.perf_counter()
    for _ in range(N):
        QCoreApplication.sendEvent(target, ev)
    return (time.perf_counter() - t0) / N * 1e6
base = run()
from app.gui.scroll_gesture import _ScrollInterrupts
f = _ScrollInterrupts(app)
withf = run()
print(f"sendEvent without filter: {base:.2f} us/event; with _ScrollInterrupts: {withf:.2f} us/event; overhead {withf-base:.2f} us/event")
