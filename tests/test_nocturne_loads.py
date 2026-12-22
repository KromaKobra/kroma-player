"""Load Nocturne against the real backend.

QML binding errors are runtime-only — a renamed property fails silently at
load, not at import. So the only way to know the GUI still works with the
backend is to build the real registry and load it, offscreen, the way a launch
does. It will not catch a visual regression. It does catch every "the GUI
referenced something the backend no longer has", which is the class of break a
backend refactor actually causes.
"""
from __future__ import annotations

import pytest
import shiboken6
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent

from app.main import _build_engine, _load_nocturne, _register_qml_types
from app.models.track import Artist
from conftest import GUI, gui_engine, make_track


@pytest.fixture(scope="module")
def backend(qt_app, tmp_path_factory):
    """The real registry over a throwaway vault with a few tracks in it."""
    from app.utils.library_paths import set_library_root

    vault = tmp_path_factory.mktemp("guivault") / "venomvault"
    (vault / ".data").mkdir(parents=True)
    set_library_root(vault)

    from app.bootstrap import create_service_registry

    registry = create_service_registry()
    session = registry.get_service("db_session")
    artist = Artist(name="Someone")
    session.add(artist)
    session.flush()
    for i in range(30):
        session.add(make_track(session, title=f"Track {i}", album="An Album",
                               duration_seconds=200, bpm=100, artists=[artist]))
    session.commit()

    _register_qml_types(registry)
    return registry


def test_every_qml_file_resolves_dependencies(qt_app, backend):
    """Compile even the files behind inactive loaders, which loading the window does not."""
    engine = gui_engine()
    # Other tests can write temporary __*Harness.qml files here while they run.
    paths = sorted(path for path in GUI.rglob("*.qml") if not path.name.startswith("__"))
    assert len(paths) > 200
    for path in paths:
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
        assert component.status() == QQmlComponent.Status.Ready, component.errorString()
        del component
    shiboken6.delete(engine)


def test_nocturne_loads_against_the_backend(qt_app, backend):
    engine = _build_engine(backend)
    warnings = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))

    assert _load_nocturne(engine), "\n".join(warnings)

    # Let bindings settle and queries resolve, then check nothing complained.
    qt_app.processEvents()
    assert warnings == []
    engine.rootObjects()[0].close()
    shiboken6.delete(engine)
