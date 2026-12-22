"""The loader's import order and failure reports, independent of a native SDK."""
import sys

import pytest
from PySide6.QtQml import QQmlApplicationEngine

from app.gui import quilt
from app.main import _load_qml


def make_source(root, name="gui", body="Window {}"):
    """A folder with a window in its main.qml."""
    directory = root / name
    directory.mkdir()
    (directory / "main.qml").write_text("import QtQuick\n" + body)
    return directory


def load(engine, source):
    return _load_qml(engine, source, source / "main.qml")


def module(root, label):
    directory = root / "Quilt" / "HostTest"
    directory.mkdir(parents=True)
    (directory / "qmldir").write_text("module Quilt.HostTest\nMarker 1.0 Marker.qml\n")
    (directory / "Marker.qml").write_text(
        f'import QtQuick\nQtObject {{ property string label: "{label}" }}'
    )


def test_shipped_module_precedes_the_gui_and_environment(qt_app, tmp_path, monkeypatch):
    host = tmp_path / "host"
    other = tmp_path / "other"
    source = make_source(tmp_path, body="import Quilt.HostTest\nWindow { property Marker marker: Marker {}\n"
                                        "property string origin: marker.label }")
    for path, name in ((host, "host"), (other, "other"), (source, "gui")):
        module(path, name)
    monkeypatch.setattr(quilt, "runtime_root", lambda: host)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(other))
    assert load(engine, source)
    assert engine.rootObjects()[0].property("origin") == "host"


@pytest.mark.parametrize("fault", ["absent", "missing-plugin", "invalid-plugin"])
def test_failed_import_says_what_and_where(qt_app, tmp_path, monkeypatch, caplog, fault):
    host = tmp_path / "host"
    monkeypatch.setattr(quilt, "runtime_root", lambda: host)
    if fault != "absent":
        module_dir = host / "Quilt" / "Unavailable"
        module_dir.mkdir(parents=True)
        (module_dir / "qmldir").write_text("module Quilt.Unavailable\nplugin invalidquilt\n")
        if fault == "invalid-plugin":
            filename = "invalidquilt.dll" if sys.platform == "win32" else "libinvalidquilt.so"
            (module_dir / filename).write_bytes(b"invalid library")
    source = make_source(tmp_path, body="import Quilt.Unavailable\nWindow {}")
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda messages: warnings.extend(m.toString() for m in messages))
    assert not load(engine, source)
    assert any("Quilt.Unavailable" in msg or "invalidquilt" in msg for msg in warnings)
    assert "scripts/fetch-quilt" in caplog.text and str(host) in caplog.text
    assert str(source / "main.qml") in caplog.text
    assert not engine.rootObjects()


def test_a_missing_entry_file_is_named(qt_app, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(quilt, "runtime_root", lambda: tmp_path / "absent")
    engine = QQmlApplicationEngine()
    assert not _load_qml(engine, tmp_path, tmp_path / "main.qml")
    assert str(tmp_path / "main.qml") in caplog.text


def test_previous_window_cannot_mask_probe_failure(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(quilt, "runtime_root", lambda: tmp_path / "absent")
    engine = QQmlApplicationEngine()
    assert load(engine, make_source(tmp_path, "existing"))
    previous = engine.rootObjects()
    source = make_source(tmp_path, body="import Quilt.Unavailable\nWindow {}")
    assert not load(engine, source)
    assert engine.rootObjects() == previous
