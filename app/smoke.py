"""``--smoke-test``: start the real application against a throwaway vault, and say
whether it worked.

    kroma-player.exe --smoke-test=C:\\path\\to\\report.json [--smoke-linger=15] [--smoke-plugin=puppet.kpp]

For CI, and for the frozen build above all. A PyInstaller bundle fails in ways a
source checkout cannot: a module static analysis did not see, a Qt plugin the
spec pruned, a QML import that is only resolved when a file is first compiled.
Each of those surfaces as a user's first launch going wrong, so this goes
through every step a launch takes and writes down how each one went:

``imports``
    The modules a frozen build is known to lose: QtMultimedia, the AVIF codec,
    the SQLite dialect, certifi's CA bundle.
``quilt``
    Quilt's native modules without Nocturne, in an engine of their own: the
    probe in ``packaging/quilt/probe`` draws, closes a panel and restores it.
``vault``
    :func:`app.vault.startup.open_problem` on a vault whose database is one
    version behind, so the snapshot and the migration both run for real.
``plugin_install``
    Only with ``--smoke-plugin``, which ``scripts/smoke-plugin`` gives it: the package it
    names is installed, and turned on in the throwaway vault.
``registry``
    :func:`app.bootstrap.create_service_registry`.
``qml_types``
    The types and the settings singleton the GUI imports.
``gui``
    Nocturne, loaded into the same engine a launch builds. Any warning
    that a module "is not installed" or a name "is not a type" fails it — those
    are how a missing QML plugin shows itself, and the window may still appear.
``quilt_theme``
    A preview of Quilt's controls, drawn in Nocturne's theme.
``plugin``
    Only with ``--smoke-plugin``: the test puppet stands in the window, and a function of
    Kroma's that it goes around reaches it. So compiled code and QML both work.
``updates``
    What :mod:`app.update.install_kind` makes of this copy: the CI install test
    reads ``install_kind`` and ``installer_scope`` out of the report.
``shutdown``
    :func:`app.bootstrap.persist_app_state`, as quitting runs it.

The report is JSON, with ``ok`` true only if every stage passed, and the exit
code says the same. **The user's vault is never touched**: the vault is made in
the temp directory and ``remember_vault`` is never called, so the kord config
still points wherever it did.

``--smoke-linger`` keeps the process alive for that many seconds once the report
is written, holding the installer mutex the whole time. That is how the CI
update test stands in for a running copy the installer has to wait out.

**Pass an absolute path for the report.** A frozen build changes into its own
bundle folder before any of this runs (``hooks/rthook_set_cwd.py``), so a
relative one would land inside the installation.
"""
from __future__ import annotations

import json
import logging
import shutil
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

logger = logging.getLogger(__name__)

SMOKE_FLAG = "--smoke-test"
LINGER_FLAG = "--smoke-linger"
PLUGIN_FLAG = "--smoke-plugin"
DEFAULT_REPORT = "kroma-player-smoke.json"

# Fragments of a QML warning that mean a module or a type did not resolve. The
# frozen build's characteristic failure, and one that can leave a window on
# screen, so a loaded root object is not enough to pass.
FATAL_QML_WARNINGS = ("is not installed", "is not a type")

# How long the GUI is given to settle after loading, so a Loader or a deferred
# component that fails a moment later is still caught.
SETTLE_SECONDS = 1.5


@dataclass(frozen=True)
class SmokeArgs:
    report: Path
    linger: float
    plugin: Path | None = None


def smoke_args(argv: list[str]) -> SmokeArgs | None:
    """The smoke-test request on *argv*, or ``None`` if there is none.

    ``--smoke-test=<path>`` names the report; a bare ``--smoke-test`` writes it
    to the temp directory. ``--smoke-linger=<seconds>`` and
    ``--smoke-plugin=<file.kpp>`` are ignored without it.
    """
    report: Path | None = None
    plugin: Path | None = None
    linger = 0.0
    for arg in argv[1:]:
        if arg == SMOKE_FLAG:
            report = Path(tempfile.gettempdir()) / DEFAULT_REPORT
        elif arg.startswith(SMOKE_FLAG + "="):
            value = arg.split("=", 1)[1].strip().strip('"')
            report = Path(value) if value else Path(tempfile.gettempdir()) / DEFAULT_REPORT
        elif arg.startswith(PLUGIN_FLAG + "="):
            plugin = Path(arg.split("=", 1)[1].strip().strip('"'))
        elif arg.startswith(LINGER_FLAG + "="):
            try:
                linger = max(0.0, float(arg.split("=", 1)[1]))
            except ValueError:
                linger = 0.0
    if report is None:
        return None
    return SmokeArgs(report=report, linger=linger, plugin=plugin)


class _Run:
    """The stages so far, and the report they add up to."""

    def __init__(self) -> None:
        self.stages: list[dict] = []
        self.facts: dict = {}

    def stage(self, name: str, step: Callable[[], object]) -> bool:
        started = time.monotonic()
        try:
            detail = step()
        except Exception as exc:  # noqa: BLE001 — every failure is a result here
            logger.exception("Smoke stage %s failed", name)
            self.stages.append({
                "name": name,
                "ok": False,
                "seconds": round(time.monotonic() - started, 3),
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            })
            return False
        self.stages.append({
            "name": name,
            "ok": True,
            "seconds": round(time.monotonic() - started, 3),
            "detail": detail if isinstance(detail, (str, int, float, bool, list, dict)) else None,
        })
        return True

    @property
    def ok(self) -> bool:
        return bool(self.stages) and all(stage["ok"] for stage in self.stages)


def _check_imports() -> list[str]:
    import certifi
    import sqlalchemy.dialects.sqlite  # noqa: F401
    from PIL import AvifImagePlugin  # noqa: F401
    from PySide6 import QtMultimedia  # noqa: F401

    bundle = Path(certifi.where())
    if not bundle.is_file():
        raise FileNotFoundError(f"certifi's CA bundle is missing: {bundle}")
    return ["PySide6.QtMultimedia", "PIL.AvifImagePlugin", "sqlalchemy.dialects.sqlite", "certifi"]


def _open_vault(vault: Path) -> dict:
    """Open *vault* through the real startup path, with an upgrade pending.

    A brand-new vault would migrate nothing and snapshot nothing, which tests
    neither. So the database is built first and stamped one version behind:
    every migration is idempotent, so the rerun is a no-op that restamps, and
    the snapshot before it is a real one.
    """
    import sqlite3

    from app.database import schema
    from app.database.connection import migrate_database
    from app.utils.library_paths import set_library_root, tracks_db_path
    from app.vault.startup import open_problem, snapshot_root

    set_library_root(vault)
    database = tracks_db_path(vault)
    migrate_database(database)
    conn = sqlite3.connect(str(database))
    try:
        conn.execute(f"PRAGMA user_version = {int(schema.SCHEMA_VERSION) - 1}")
        conn.commit()
    finally:
        conn.close()

    problem = open_problem(vault)
    if problem:
        raise RuntimeError(problem)
    snapshots = [p.name for p in snapshot_root(vault).iterdir()]
    if not snapshots:
        raise RuntimeError("no upgrade snapshot was taken")
    version = schema.read_schema_version(database)
    if version != schema.SCHEMA_VERSION:
        raise RuntimeError(f"the database ended on {version}, not {schema.SCHEMA_VERSION}")
    return {"snapshots": snapshots, "schema": version}


def run_smoke_test(app, report: Path, linger: float = 0.0, plugin: Path | None = None) -> int:
    """Run every stage, write the report, and return the exit code.

    *app* is the ``QGuiApplication`` ``main`` built. Never raises: a stage that
    fails is a line in the report and a non-zero exit, which is what CI needs.
    """
    from PySide6.QtCore import QTimer

    run = _Run()
    vault = Path(tempfile.mkdtemp(prefix="kroma-smoke-")) / "venomvault"
    (vault / ".data").mkdir(parents=True)
    warnings: list[str] = []
    registry = None
    engine = None

    # A stage hands back only JSON-able detail, so the objects a later stage
    # needs come out through these.
    registry_box: list = []
    engine_box: list = []

    run.stage("imports", _check_imports)
    # Before there is a window: Quilt has one current theme in a process, so a
    # second engine takes it from Nocturne's and leaves none when it goes.
    run.stage("quilt", lambda: _check_quilt(app))
    if run.stage("vault", lambda: _open_vault(vault)):
        if plugin is not None:
            run.stage("plugin_install", lambda: _install_plugin(plugin))
        if run.stage("registry", lambda: _build_registry(registry_box)):
            registry = registry_box[0]
            run.stage("qml_types", lambda: _register_types(registry))
            run.stage("gui", lambda: _load(app, registry, warnings, engine_box))
            engine = engine_box[0] if engine_box else None
            run.stage("quilt_theme", lambda: _check_quilt_theme(app, engine))
            if plugin is not None:
                run.stage("plugin", lambda: _check_plugin(registry, engine))
    run.stage("updates", lambda: _update_facts(run))

    if engine is not None:
        try:
            for window in engine.rootObjects():
                window.close()
        except Exception:  # noqa: BLE001
            pass
    if registry is not None:
        from app.bootstrap import persist_app_state

        run.stage("shutdown", lambda: persist_app_state(registry))
    # Every reference, so the engine and its windows are really gone before the
    # linger: the process should hold the mutex and nothing else.
    engine_box.clear()
    engine = None
    app.processEvents()
    if registry is not None:
        _release_vault(registry)

    document = {
        "ok": run.ok,
        "version": _app_version(),
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": sys.executable,
        "vault": str(vault),
        "stages": run.stages,
        "qml_warnings": warnings,
        **run.facts,
    }
    try:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.error("Could not write the smoke report to %s: %s", report, exc)
        return 2
    logger.info("Smoke test %s — report at %s", "passed" if run.ok else "FAILED", report)

    if linger > 0:
        # In the event loop rather than asleep, so the process answers the
        # window messages the Restart Manager may send it while it waits.
        QTimer.singleShot(int(linger * 1000), app.quit)
        app.exec()

    shutil.rmtree(vault.parent, ignore_errors=True)
    return 0 if run.ok else 1


def _release_vault(registry) -> None:
    """Close the throwaway vault's databases so it can be deleted.

    A launch never needs this: the process exits. The smoke run deletes the
    vault from inside the process, and on Windows an open file can't be removed,
    so tracks.db and covers.db were left behind in the temp folder.
    """
    session = registry.get_service("db_session")
    if session is not None:
        session.close()
    db_manager = registry.get_service("db_manager")
    if db_manager is not None:
        db_manager.engine.dispose()
    cover_store = registry.get_service("cover_store")
    if cover_store is not None:
        cover_store.close()


def _install_plugin(package: Path) -> str:
    """Install *package*, and turn it on in the vault that is open."""
    from app.plugins.host import KEY_ENABLED
    from app.plugins.installer import install
    from app.plugins.paths import plugins_root
    from app.settings.store import SettingsStore

    if plugins_root().exists():
        raise RuntimeError(f"This is for an empty config folder, and there are plugins in {plugins_root()}")
    manifest = install(package)
    store = SettingsStore()
    store.plugin_set(manifest.id, KEY_ENABLED, True)
    store.flush()
    return manifest.id


def _check_plugin(registry, engine) -> str:
    """Whether the puppet of ``tests/fixtures/plugins`` does what it is there for."""
    from PySide6.QtCore import QObject
    from app.queue.queue_manager import QueueManager

    for record in registry.get_service("plugin_host").records():
        if record.error:
            raise RuntimeError(f"{record.id} was left out: {record.error}")
    if engine is None:
        raise RuntimeError("There is no window")
    window = engine.rootObjects()[0]        # held on to: PySide lets go of its children with it
    puppet = window.findChild(QObject, "testPuppet")
    if puppet is None:
        raise RuntimeError("The puppet is not in the window")
    QueueManager().advance()
    if puppet.property("beats") != 1:
        raise RuntimeError("The queue moved on, and the puppet did not hear of it")
    return "drawn, and called"


def _build_registry(registry_box: list) -> str:
    from app.bootstrap import create_service_registry

    registry_box.append(create_service_registry())
    return "built"


def _register_types(registry) -> str:
    from app.main import _register_qml_types

    _register_qml_types(registry)
    return "registered"


def _load(app, registry, warnings: list[str], engine_box: list) -> dict:
    from app.main import _build_engine, _load_nocturne

    engine = _build_engine(registry)
    engine_box.append(engine)
    engine.warnings.connect(
        lambda errors: warnings.extend(error.toString() for error in errors)
    )
    if not _load_nocturne(engine, registry.get_service("inside_plugins")):
        raise RuntimeError(f"Nocturne did not load: {warnings}")

    deadline = time.monotonic() + SETTLE_SECONDS
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)

    fatal = [w for w in warnings if any(marker in w for marker in FATAL_QML_WARNINGS)]
    if fatal:
        raise RuntimeError("; ".join(fatal[:5]))
    detail = {"gui": "nocturne", "warnings": len(warnings)}
    if "--quilt-shell" in app.arguments():
        from PySide6.QtQuick import QQuickItem

        window = engine.rootObjects()[0]
        dock = window.findChild(QQuickItem, "nocturneDock")
        if dock is None or not dock.isVisible():
            raise RuntimeError("Nocturne did not load the requested Quilt shell")
        detail["quilt_shell"] = True
    return detail


def _update_facts(run: _Run) -> dict:
    from app.update.install_kind import install_kind, installer_scope, update_eligibility

    facts = {
        "install_kind": install_kind().value,
        "installer_scope": installer_scope(),
        "update_eligibility": update_eligibility(),
    }
    run.facts.update(facts)
    return facts


def _app_version() -> str:
    from app.versions import APP_VERSION

    return APP_VERSION


@contextmanager
def _warnings_from(engine) -> Iterator[list[str]]:
    """Collect the QML warnings *engine* gives during the block."""
    found: list[str] = []

    def collect(messages):
        found.extend(message.toString() for message in messages)

    engine.warnings.connect(collect)
    try:
        yield found
    finally:
        engine.warnings.disconnect(collect)


def _check_quilt(app):
    """Load the probe the way the GUI is loaded, but without the GUI."""
    from PySide6.QtCore import QFile
    from PySide6.QtQml import QQmlApplicationEngine
    from app.gui.nocturne import application_root
    from app.main import _load_qml

    path = application_root() / "packaging" / "quilt" / "probe" / "main.qml"
    engine = QQmlApplicationEngine()
    with _warnings_from(engine) as errors:
        if not _load_qml(engine, path.parent, path):
            raise RuntimeError(f"Quilt import failed at {path}: {errors}")
        window = engine.rootObjects()[0]
        try:
            _draw(app, window)
            if not QFile.exists(":/qt/qml/Quilt/Style/native/shaders/box.frag.qsb"):
                raise RuntimeError("Missing Quilt.Style shader resource")
            window.check()
            app.processEvents()
            saved = window.property("result")
            if errors or not saved:
                raise RuntimeError(f"Quilt theme, close or restore failed: {errors}")
            layout = json.loads(saved)
            if [stack["tabs"] for stack in layout["main"]["row"]] != [["nav"], ["main"], ["details"]]:
                raise RuntimeError(f"Unexpected Quilt layout: {layout}")
            return layout
        finally:
            window.close()


def _check_quilt_theme(app, engine):
    """Draw Nocturne's Quilt theme from the same files the GUI came from."""
    from app.gui.nocturne import gui_root
    from app.gui.quilt import PREVIEW_ENTRY
    from app.main import _load_qml

    if engine is None:
        raise RuntimeError("Application engine unavailable")
    with _warnings_from(engine) as errors:
        if not _load_qml(engine, gui_root(), gui_root() / PREVIEW_ENTRY):
            raise RuntimeError(f"The Quilt preview failed to load: {errors}")
        window = engine.rootObjects()[-1]
        try:
            _draw(app, window)
            if errors or not window.property("themed"):
                raise RuntimeError(f"Quilt is not drawing in Nocturne's theme: {errors}")
            return {"entry": PREVIEW_ENTRY}
        finally:
            window.close()


def _draw(app, window):
    """Wait for *window* to be shown and render one frame of it."""
    deadline = time.monotonic() + 5
    while not window.isExposed() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    if window.grabWindow().isNull():
        raise RuntimeError(f"{window.title()!r} failed to render")
