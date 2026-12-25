"""What a launch loads, with the real ``main()`` in a process of its own.

Kroma ships one interface and loads it from its own files. Older versions let a
vault or an environment variable pick another, and kept compiled copies in the
vault. All of that may still be on a user's disk, so these tests start with it
there and hold two things: it changes nothing, and nothing changes it.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from conftest import GUI, REPO_ROOT

# Runs main() until its window has settled, then quits as a user would. With a
# folder in KROMA_TEST_ROOT, the application believes that is where it is.
LAUNCH = """
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from app import main
from app.gui import nocturne
if root := os.environ.get("KROMA_TEST_ROOT"):
    nocturne.application_root = lambda: Path(root)
load = main._load_nocturne
def and_quit(engine, inside):
    loaded = load(engine, inside)
    if loaded:
        def leave():
            window, = engine.rootObjects()
            source = engine.contextForObject(window).baseUrl().toLocalFile()
            print("LOADED", json.dumps([source, window.objectName(), window.isVisible()]), flush=True)
            try:
                exec(os.environ.get("KROMA_TEST_STEPS", ""), {"engine": engine, "window": window})
            finally:
                QGuiApplication.instance().quit()
        QTimer.singleShot(700, leave)
    return loaded
main._load_nocturne = and_quit
sys.exit(main.main())
"""

# Further steps for a launch: change what KROMA_TEST_CHANGE names, as the
# interface itself does, then say how everything stands.
STATE = """
import os
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickItem
component = QQmlComponent(engine)
component.setData(b'''
import QtQml
import App
QtObject {
    function run(window, dock, content, text) {
        const change = JSON.parse(text), columns = content.columnLayouts.library
        if (change.accent) Appearance.accent = change.accent
        if (change.themeMode) Appearance.setMode(change.themeMode)
        if (change.workspace) dock.openWorkspace(change.workspace)
        if (change.column) columns.toggle(change.column)
        return JSON.stringify({
            accent: Appearance.accent, themeMode: Appearance.themeMode, workspace: dock.workspaceId,
            width: window.width, columns: columns.order })
    }
}''', QUrl())
steps = component.create()
assert steps, component.errorString()
dock, content = (window.findChild(QQuickItem, name) for name in ("nocturneDock", "contentArea"))
print("STATE", steps.run(window, dock, content, os.environ["KROMA_TEST_CHANGE"]), flush=True)
"""


class Machine:
    """A user's home, vault and environment, all in a temporary folder."""

    def __init__(self, folder):
        self.home = folder / "home"
        self.vault = folder / "venomvault"
        self.data = self.vault / ".data"
        self.elsewhere = folder / "elsewhere"
        for path in (self.home, self.data, self.elsewhere):
            path.mkdir(parents=True)
        self.use(self.vault)
        # No update check: a test does not go online.
        self.write("settings.json", {"version": 1, "app": {"updates_check_on_launch": False}})

    def use(self, vault):
        """Make *vault* the one Kroma opens, as the vault picker does."""
        for config in (self.home / "config", self.home / "Library" / "Application Support"):
            (config / "kord").mkdir(parents=True, exist_ok=True)
            (config / "kord" / "kord-config.json").write_text(
                json.dumps({"version": 1, "vault_path": str(vault)}), encoding="utf-8")

    def write(self, name, document):
        (self.data / name).write_text(json.dumps(document), encoding="utf-8")

    def read(self, name):
        return json.loads((self.data / name).read_text(encoding="utf-8"))

    def launch(self, **env):
        """Start Kroma from an unrelated folder, and return the finished process."""
        home = str(self.home)
        return subprocess.run(
            [sys.executable, "-c", LAUNCH, str(REPO_ROOT)], cwd=self.elsewhere,
            capture_output=True, encoding="utf-8", errors="replace", timeout=90,
            env={**os.environ, "HOME": home, "USERPROFILE": home, "APPDATA": str(self.home / "config"),
                 "XDG_CONFIG_HOME": str(self.home / "config"), "XDG_CACHE_HOME": str(self.home / "cache"),
                 "XDG_DATA_HOME": str(self.home / "data"),
                 # Not the desktop's media keys, which would show this copy as a player.
                 "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent",
                 "QT_QPA_PLATFORM": "offscreen", **env})


@pytest.fixture
def machine(tmp_path, qt_app):       # qt_app only marks these as GUI tests, see conftest.py
    return Machine(tmp_path)


def loaded(process):
    """The file the window came from, its name and whether it was showing."""
    assert process.returncode == 0, process.stderr
    line, = (line for line in process.stdout.splitlines() if line.startswith("LOADED "))
    return json.loads(line.removeprefix("LOADED "))


def state(machine, **change):
    """How Nocturne stands after a launch that makes *change* and quits."""
    process = machine.launch(KROMA_TEST_STEPS=STATE, KROMA_TEST_CHANGE=json.dumps(change))
    loaded(process)
    _, found, answer = process.stdout.partition("STATE ")
    assert found, process.stderr
    return json.loads(answer.splitlines()[0])


def digests(folder):
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in folder.rglob("*") if path.is_file()}


def test_a_fresh_vault_opens_nocturne_and_gets_no_copy_of_it(machine):
    source, _, visible = loaded(machine.launch())
    assert Path(source) == GUI / "main.qml" and visible
    assert (machine.data / "tracks.db").is_file(), "the launch really used this vault"
    assert not (machine.data / "gui").exists()
    assert list(machine.elsewhere.iterdir()) == []


def test_what_older_versions_left_changes_nothing_and_is_left_alone(machine):
    legacy = machine.data / "gui"
    for name, content in {
        "nocturne.kpi": b"an old bundle", "someone-elses.kpi": b"\x00not a bundle", "index.json": b"{ corrupt",
        "nocturne.bak/main.qml": b"import QtQuick\nWindow {}", ".cache/abc123/main.qmlc": b"bytecode",
    }.items():
        (legacy / name).parent.mkdir(parents=True, exist_ok=True)
        (legacy / name).write_bytes(content)
    before = digests(legacy)

    machine.write("session.json", {
        "version": 2, "selected_gui": "someone-elses",
        "gui": {"someone-elses": {"navIndex": 5}, "nocturne": {"navIndex": 1, "window.workspace": ""}}})
    machine.write("settings.json", {
        "version": 1, "app": {"updates_check_on_launch": False, "backup_guis": True},
        "gui": {"someone-elses": {"accent": "bloom"}, "nocturne": {"accent": "ember"}}})

    # A GUI in a checkout, as KROMA_GUI_DIR used to name one, and one in the
    # folder Kroma is started from.
    for folder in (machine.home / "mygui", machine.elsewhere / "gui"):
        folder.mkdir()
        (folder / "main.qml").write_text("import QtQuick\nWindow { visible: true }", encoding="utf-8")
        (folder / "gui.json").write_text("{}", encoding="utf-8")
    process = machine.launch(KROMA_GUI="someone-elses", KROMA_GUI_DIR=str(machine.home / "mygui"),
                             KROMA_NO_GUI_BUILD="1")
    source, _, visible = loaded(process)
    assert Path(source) == GUI / "main.qml" and visible

    assert digests(legacy) == before
    session, settings = machine.read("session.json"), machine.read("settings.json")
    assert session["selected_gui"] == "someone-elses" and session["gui"]["someone-elses"] == {"navIndex": 5}
    assert settings["app"]["backup_guis"] is True and settings["gui"]["someone-elses"] == {"accent": "bloom"}
    assert settings["gui"]["nocturne"]["accent"] == "ember"


# Another interface's own state, under the names Nocturne uses for the same things.
OTHER_SETTINGS = {"accent": "gold", "themeMode": "dark", "columns.library": '{"v": 1, "order": ["isrc"], "widths": {}}'}
OTHER_SESSION = {"window.width": 999, "window.workspace": "not Nocturne's", "navIndex": 5}


def test_what_the_user_changes_is_there_after_a_restart(machine):
    machine.write("settings.json", {
        "version": 1, "app": {"updates_check_on_launch": False, "from_elsewhere": "kept"},
        "gui": {"someone-elses": OTHER_SETTINGS, "nocturne": {
            "accent": "ember", "themeMode": "light", "from_elsewhere": "kept",
            "columns.library": json.dumps({"v": 1, "order": ["album", "duration"], "widths": {"album": 200}})}}})
    machine.write("session.json", {
        "version": 2, "app": {"from_elsewhere": "kept"},
        "gui": {"someone-elses": OTHER_SESSION, "nocturne": {"window.width": 1111, "from_elsewhere": "kept"}}})
    seeded = {"accent": "ember", "themeMode": "light", "workspace": "default", "width": 1111,
              "columns": ["album", "duration"]}
    assert state(machine) == seeded

    changed = {**seeded, "accent": "bloom", "themeMode": "dark", "workspace": "listening",
               "columns": ["album", "duration", "bpm"]}
    assert state(machine, accent="bloom", themeMode="dark", workspace="listening", column="bpm") == changed
    assert state(machine) == changed

    settings, session = machine.read("settings.json"), machine.read("session.json")
    assert settings["gui"]["someone-elses"] == OTHER_SETTINGS and session["gui"]["someone-elses"] == OTHER_SESSION
    for scope in (settings["app"], settings["gui"]["nocturne"], session["app"], session["gui"]["nocturne"]):
        assert scope["from_elsewhere"] == "kept"


def test_another_interfaces_state_is_not_taken_for_nocturnes(machine):
    machine.write("settings.json", {"version": 1, "app": {"updates_check_on_launch": False},
                                    "gui": {"someone-elses": OTHER_SETTINGS}})
    machine.write("session.json", {"version": 2, "gui": {"someone-elses": OTHER_SESSION}})
    assert state(machine) == {"accent": "aurora", "themeMode": "system", "workspace": "default", "width": 1280,
                              "columns": ["album", "stashedDate", "duration"]}
    assert machine.read("settings.json")["gui"]["someone-elses"] == OTHER_SETTINGS
    assert machine.read("session.json")["gui"]["someone-elses"] == OTHER_SESSION


def test_old_interfaces_survive_a_backup_and_restoring_it(machine, tmp_path):
    """The rest of an upgrade: sync an old backup, deletions on, then open it as the vault."""
    from app.backup.apply import apply_plan
    from app.backup.manifest import Manifest
    from app.backup.plan import BackupOptions
    from app.backup.scan import build_plan
    from app.utils.library_paths import set_library_root

    def leave_interfaces(root):
        (root / ".data" / "gui").mkdir()
        (root / ".data" / "gui" / "nocturne.kpi").write_bytes(f"a bundle in {root.name}".encode())
        (root / ".data" / "gui" / "index.json").write_text('{"version": 1, "guis": {}}', encoding="utf-8")
        return digests(root / ".data" / "gui")

    in_vault = leave_interfaces(machine.vault)
    loaded(machine.launch())

    set_library_root(machine.vault)
    backup = tmp_path / "venombackup_old"
    apply_plan(build_plan(machine.vault, backup, BackupOptions()))
    in_backup = leave_interfaces(backup)
    index = Manifest.load(backup)
    index.options["guis"] = True
    index.save(backup)
    track = backup / "mix" / "0001-0100" / "0001.opus"
    track.parent.mkdir(parents=True)
    track.write_bytes(b"deleted from the vault since")
    result = apply_plan(build_plan(machine.vault, backup, BackupOptions(delete_extras=True)))
    assert result.deleted == 1 and not track.exists()

    machine.use(backup)
    source, _, visible = loaded(machine.launch())
    assert Path(source) == GUI / "main.qml" and visible
    assert digests(backup / ".data" / "gui") == in_backup and digests(machine.data / "gui") == in_vault


@pytest.fixture
def installation(tmp_path):
    """A copy of the application's files, for a test to damage."""
    root = tmp_path / "installation"
    shutil.copytree(GUI, root / "gui", ignore=shutil.ignore_patterns("*.kpi*", "__*"))
    return root


def test_a_missing_interface_stops_startup_and_says_which_file(machine, installation):
    entry = installation / "gui" / "main.qml"
    entry.unlink()
    # An old bundle is no way out.
    (machine.data / "gui").mkdir()
    (machine.data / "gui" / "nocturne.kpi").write_bytes(b"an old bundle")
    process = machine.launch(KROMA_TEST_ROOT=str(installation))
    assert process.returncode == 1 and "LOADED" not in process.stdout
    assert str(entry) in process.stderr


def test_a_broken_quilt_import_stops_startup_and_says_what_to_do(machine, installation):
    dock = installation / "gui" / "components" / "docking" / "DockShell.qml"
    text = dock.read_text(encoding="utf-8")
    assert "import Quilt as Q" in text
    dock.write_text(text.replace("import Quilt as Q", "import Quilt.Missing as Q"), encoding="utf-8")
    process = machine.launch(KROMA_TEST_ROOT=str(installation))
    assert process.returncode == 1 and "LOADED" not in process.stdout
    assert "Quilt.Missing" in process.stderr and "scripts/fetch-quilt" in process.stderr
    assert str(installation / "gui" / "main.qml") in process.stderr


def test_an_edit_shows_on_the_next_launch(machine, installation):
    """Qt caches compiled QML by itself. A changed file must not be served from there."""
    entry = installation / "gui" / "main.qml"
    root = str(installation)
    text = entry.read_text(encoding="utf-8")
    source, name, _ = loaded(machine.launch(KROMA_TEST_ROOT=root))
    assert Path(source) == entry
    warm = loaded(machine.launch(KROMA_TEST_ROOT=root))
    assert warm[1] == name
    head, brace, rest = text.partition("ApplicationWindow {")
    assert brace
    entry.write_text(f'{head}{brace}\n    objectName: "edited"{rest}', encoding="utf-8")
    assert loaded(machine.launch(KROMA_TEST_ROOT=root))[1] == "edited"


# Opens Settings, away from the pages that list programs, then searches it.
SEARCH_SETTINGS = """
import os, time
from pathlib import Path
from PySide6.QtCore import QMetaObject, QObject, Q_ARG
from PySide6.QtGui import QGuiApplication
runs = Path(os.environ["KROMA_TEST_RUNS"])
def settle(seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        QGuiApplication.processEvents()
        time.sleep(0.01)
print("LAUNCHED", runs.exists(), flush=True)
QMetaObject.invokeMethod(window, "go", Q_ARG("QVariant", 5))
settle(0.5)
print("OPENED", runs.exists(), flush=True)
window.findChild(QObject, "settingsSearch").setProperty("text", "ffmpeg")
settle(1)
print("SEARCHED", runs.exists(), flush=True)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the ffmpeg here is a shell script")
def test_no_program_is_asked_for_its_version_until_settings_shows_it(machine, tmp_path):
    """The window waited for each of them once, and the yt-dlp of Windows takes seconds."""
    programs, runs = tmp_path / "bin", tmp_path / "runs"
    programs.mkdir()
    ffmpeg = programs / "ffmpeg"
    ffmpeg.write_text(f"#!/bin/sh\necho x >> '{runs}'\necho 'ffmpeg version 8.0'\n", encoding="utf-8")
    ffmpeg.chmod(0o755)

    process = machine.launch(PATH=f"{programs}{os.pathsep}{os.environ['PATH']}",
                             KROMA_TEST_STEPS=SEARCH_SETTINGS, KROMA_TEST_RUNS=str(runs))

    loaded(process)
    said = [line for line in process.stdout.splitlines() if not line.startswith("LOADED ")]
    assert said == ["LAUNCHED False", "OPENED False", "SEARCHED True"], process.stderr
