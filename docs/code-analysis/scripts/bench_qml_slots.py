"""Time a QML loop that calls TrackListModel.uidAt() per row, as reportSelection() does."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtCore import QObject
app = QGuiApplication(sys.argv)
from app.library.list_model import TrackListModel
from app.library.row_cache import TrackRowCache
model = TrackListModel(TrackRowCache(repository=None))
model.set_ids(list(range(1, 20001)))
engine = QQmlApplicationEngine()
engine.rootContext().setContextProperty("listVM", model)
engine.loadData(b"""
import QtQuick
QtObject {
    Component.onCompleted: {
        var sel = new Set([5]);
        var t0 = Date.now();
        var n = listVM.rowCount(), hits = 0;
        for (var i = 0; i < n; i++) { if (sel.has(listVM.uidAt(i))) hits++ }
        console.log("reportSelection-style scan over " + n + " rows: " + (Date.now() - t0) + " ms");
        Qt.quit()
    }
}
""")
app.exec()
