"""Host import order and failure recovery, independent of a native SDK."""
import sys

import pytest
from PySide6.QtQml import QQmlApplicationEngine

from app.gui import quilt
from app.gui.compiler import build_bundle
from app.gui.resolver import ResolvedGui, inspect_bundle
from app.main import _load_gui
from test_gui_bundle import make_source, rcc  # noqa: F401


def compile_gui(source, rcc):
    path = source.with_suffix(".kpi")
    build_bundle(source, path, rcc=rcc)
    candidate = inspect_bundle(path)
    assert candidate.manifest, candidate.error
    return ResolvedGui(candidate.manifest, path, candidate.build_id, source.name)


def module(root, label):
    directory = root / "Quilt" / "HostTest"
    directory.mkdir(parents=True)
    (directory / "qmldir").write_text("module Quilt.HostTest\nMarker 1.0 Marker.qml\n")
    (directory / "Marker.qml").write_text(
        f'import QtQuick\nQtObject {{ property string label: "{label}" }}'
    )


def test_host_module_precedes_bundle_and_environment(qt_app, tmp_path, monkeypatch, rcc):
    host = tmp_path / "host"
    other = tmp_path / "other"
    source = make_source(tmp_path, api_version=18)
    for path, name in ((host, "host"), (other, "other"), (source, "bundle")):
        module(path, name)
    (source / "main.qml").write_text(
        "import QtQuick\nimport Quilt.HostTest\nWindow { property Marker marker: Marker {}\n"
        "property string origin: marker.label }"
    )
    monkeypatch.setattr(quilt, "runtime_root", lambda: host)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(other))
    assert _load_gui(engine, compile_gui(source, rcc))
    assert engine.rootObjects()[0].property("origin") == "host"


@pytest.mark.parametrize("fault", ["absent", "missing-plugin", "invalid-plugin"])
def test_failed_import_allows_existing_gui(qt_app, tmp_path, monkeypatch, caplog, rcc, fault):
    host = tmp_path / "host"
    monkeypatch.setattr(quilt, "runtime_root", lambda: host)
    if fault != "absent":
        module_dir = host / "Quilt" / "Unavailable"
        module_dir.mkdir(parents=True)
        (module_dir / "qmldir").write_text("module Quilt.Unavailable\nplugin invalidquilt\n")
        if fault == "invalid-plugin":
            filename = "invalidquilt.dll" if sys.platform == "win32" else "libinvalidquilt.so"
            (module_dir / filename).write_bytes(b"invalid library")
    source = make_source(tmp_path, api_version=18)
    (source / "main.qml").write_text("import QtQuick\nimport Quilt.Unavailable\nWindow {}")
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda messages: warnings.extend(m.toString() for m in messages))
    assert not _load_gui(engine, compile_gui(source, rcc))
    assert any("Quilt.Unavailable" in msg or "invalidquilt" in msg for msg in warnings)
    assert "scripts/fetch-quilt" in caplog.text and str(host) in caplog.text
    engine.clearComponentCache()
    existing = make_source(tmp_path, "existing", api_version=18)
    assert _load_gui(engine, compile_gui(existing, rcc))
    assert len(engine.rootObjects()) == 1


def test_previous_window_cannot_mask_probe_failure(qt_app, tmp_path, monkeypatch, rcc):
    monkeypatch.setattr(quilt, "runtime_root", lambda: tmp_path / "absent")
    engine = QQmlApplicationEngine()
    existing = make_source(tmp_path, "existing", api_version=18)
    assert _load_gui(engine, compile_gui(existing, rcc))
    previous = engine.rootObjects()
    source = make_source(tmp_path, api_version=18)
    (source / "main.qml").write_text("import QtQuick\nimport Quilt.Unavailable\nWindow {}")
    assert not _load_gui(engine, compile_gui(source, rcc))
    assert engine.rootObjects() == previous
