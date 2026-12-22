"""Two documents, two lifetimes.

Everything a user could change used to sit in one flat bag inside
``session.json``: the queue and the download agreement, the window size and the
backup destination. One file, one blast radius — and ``load_session()`` returns
``{}`` on *any* error, so a torn write to the queue also revoked the download
permission and forgot which drive backups went to. That permission is a
plugin's consent now, kept in ``settings.json``'s ``plugins`` scope, and the
same split protects it.

The split is the point of these tests. ``settings.json`` is how you like it,
``session.json`` is where you were, and neither can take the other down. The
lifetime tests below are the ones that pin that; nothing else in the suite does.

The other half is the boundary. It used to be a string prefix — a GUI's key was
run through ``gui_key()`` and could not be made to *match* ``app.*``. It is
structural now: the GUI hands over a leaf key and the store places it inside
Nocturne's subtree, so there is no path that would put it anywhere else — not
``app``, and not ``plugins``, where a plugin's consent lives. The tests here try
to escape it rather than asserting the prefix is applied.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.session import SESSION_VERSION, load_session, session_path  # noqa: E402
from app.settings import document  # noqa: E402
from app.settings.file import (  # noqa: E402
    SETTINGS_VERSION,
    load_settings,
    settings_path,
)
from app.settings.store import SettingsStore  # noqa: E402
from conftest import GUI  # noqa: E402

PACKAGE = "nocturne"
PLUGIN = "kroma.fetch-audio"
CONSENT = {"sha256": "0" * 64, "at": "2026-10-08T00:00:00+00:00"}


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def store():
    """A store over two empty documents, as a first launch has."""
    return SettingsStore({}, {})


# -- where things land ---------------------------------------------------


def test_the_two_documents_sit_beside_each_other():
    assert settings_path().parent == session_path().parent
    assert settings_path().name == "settings.json"


def test_the_documents_do_not_share_a_version():
    """Two shapes, two constants — or bumping one would discard the other."""
    assert SESSION_VERSION == 2
    assert SETTINGS_VERSION == 1


def test_a_preference_goes_to_settings_and_session_state_to_the_session(store):
    store.app_set("volume", 0.4)
    store.session_app_set("queue_track_ids", [7, 8])
    store.gui_set(PACKAGE, "accent", "ember")
    store.session_gui_set(PACKAGE, "window.width", 1280)
    store.flush()

    settings = _read(settings_path())
    session = _read(session_path())

    assert settings["app"]["volume"] == 0.4
    assert settings["gui"][PACKAGE]["accent"] == "ember"
    assert "queue_track_ids" not in settings.get("app", {})

    assert session["app"]["queue_track_ids"] == [7, 8]
    assert session["gui"][PACKAGE]["window.width"] == 1280
    assert "volume" not in session.get("app", {})


def test_a_leaf_key_with_a_dot_in_it_stays_one_key(store):
    """`columns.queue` holds JSON. Nesting on the dot would make it ambiguous."""
    store.gui_set(PACKAGE, "columns.queue", '{"v":1}')
    store.flush()

    assert _read(settings_path())["gui"][PACKAGE]["columns.queue"] == '{"v":1}'


@pytest.mark.parametrize("selected", ["someone-elses", "", 7, None, ["nocturne"], {"name": "x"}])
def test_what_interchangeable_guis_left_behind_is_ignored_and_kept(qt_app, selected):
    """Vaults hold a chosen GUI, and the state of GUIs that no longer load.

    None of it reaches Nocturne, and none of it is lost when a file is rewritten.
    """
    from app.viewmodels.settings_view_model import SettingsViewModel

    session = {"version": SESSION_VERSION, "selected_gui": selected, "later": [1],
               "gui": {"someone-elses": {"navIndex": 5}}}
    settings = {"version": SETTINGS_VERSION, "later": {"a": 1}, "app": {"backup_guis": selected, "volume": 0.3},
                "gui": {"someone-elses": {"accent": "bloom"}, PACKAGE: {"themeMode": "light"}}}
    session_path().parent.mkdir(parents=True, exist_ok=True)
    session_path().write_text(json.dumps(session), encoding="utf-8")
    settings_path().write_text(json.dumps(settings), encoding="utf-8")

    vm = SettingsViewModel(SettingsStore())
    assert vm.value("accent", "aurora") == "aurora" and vm.sessionValue("navIndex", 0) == 0
    assert vm.value("themeMode") == "light"
    vm.setValue("accent", "ember")
    vm.setSessionValue("navIndex", 2)
    vm.sync()

    settings["gui"][PACKAGE]["accent"] = "ember"
    session["gui"][PACKAGE] = {"navIndex": 2}
    assert _read(settings_path()) == settings
    assert _read(session_path()) == session


def test_a_clean_store_writes_nothing(store):
    store.flush()

    assert not settings_path().exists()
    assert not session_path().exists()


def test_writing_the_value_that_is_already_there_is_not_a_change(store):
    """What stops a volume drag dirtying the store on every frame."""
    store.app_set("volume", 0.4)
    store.flush()
    assert store.dirty is False

    store.app_set("volume", 0.4)
    assert store.dirty is False

    store.app_set("volume", 0.5)
    assert store.dirty is True


# -- independent lifetimes -----------------------------------------------


def test_a_corrupt_session_leaves_every_preference_intact(store):
    """The whole point of the split, and nothing else pins it."""
    store.plugin_set(PLUGIN, "consent", CONSENT)
    store.app_set("backup_directory", "/mnt/backup")
    store.session_app_set("queue_track_ids", [1, 2, 3])
    store.flush()

    session_path().write_text("{ this is not json", encoding="utf-8")

    reopened = SettingsStore(None)
    assert reopened.plugin_get(PLUGIN, "consent") == CONSENT
    assert reopened.app_get("backup_directory") == "/mnt/backup"
    assert reopened.session_app_get("queue_track_ids", []) == []


def test_a_corrupt_settings_file_leaves_the_session_intact(store):
    store.plugin_set(PLUGIN, "consent", CONSENT)
    store.session_app_set("queue_track_ids", [1, 2, 3])
    store.session_gui_set(PACKAGE, "window.width", 1280)
    store.flush()

    settings_path().write_text("{ this is not json", encoding="utf-8")

    reopened = SettingsStore(None)
    assert reopened.session_app_get("queue_track_ids") == [1, 2, 3]
    assert reopened.session_gui_get(PACKAGE, "window.width") == 1280
    # Fails closed, which is what a permission has to do.
    assert reopened.plugin_get(PLUGIN, "consent") is None


@pytest.mark.parametrize("path_of, version", [
    (settings_path, SETTINGS_VERSION),
    (session_path, SESSION_VERSION),
])
def test_a_version_it_does_not_know_reads_as_empty(path_of, version):
    """How the old flat shape is discarded: no migration code at all."""
    path = path_of()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"version": version + 1, "app": {"volume": 0.9}}), encoding="utf-8"
    )

    assert document.load(path, version) == {}


def test_only_the_durable_document_pays_for_an_atomic_write(store, monkeypatch):
    """A torn settings.json costs real state; a torn session.json costs a queue.

    Asserted rather than assumed because the two files are written by the same
    helper, and the flag that separates them is a keyword argument nothing else
    would notice going missing.
    """
    written: list[str] = []
    real = document.write_json_atomic

    def spy(path, doc):
        written.append(path.name)
        return real(path, doc)

    monkeypatch.setattr(document, "write_json_atomic", spy)

    store.app_set("volume", 0.4)
    store.session_app_set("queue_track_ids", [1])
    store.flush()

    assert written == ["settings.json"]
    assert _read(session_path())["app"]["queue_track_ids"] == [1]


def test_a_long_queue_does_not_become_a_long_file(store):
    """Five hundred ids are a list, not five hundred lines to scroll past."""
    store.session_app_set("queue_track_ids", list(range(500)))
    store.flush()

    text = session_path().read_text(encoding="utf-8")
    assert "499]" in text, "the whole queue is there"
    assert len(text.splitlines()) < 10


# -- the boundary --------------------------------------------------------


def test_a_gui_write_lands_in_nocturnes_scope(qt_app, store):
    from app.viewmodels.settings_view_model import SettingsViewModel

    vm = SettingsViewModel(store)
    vm.setValue("accent", "ember")
    vm.setSessionValue("navIndex", 3)
    store.flush()

    assert _read(settings_path())["gui"][PACKAGE]["accent"] == "ember"
    assert _read(session_path())["gui"][PACKAGE]["navIndex"] == 3


@pytest.mark.parametrize("key", [
    "downloads_allowed",
    "app.downloads_allowed",
    "../app/downloads_allowed",
    "plugins",
    f"plugins.{'kroma.fetch-audio'}.consent",
    "../plugins/kroma.fetch-audio/consent",
    "..",
    "gui.nocturne.x",
])
def test_no_key_a_gui_supplies_reaches_the_app_scope(qt_app, store, key):
    """There is no string that lands outside `gui.<package>`, by construction.

    Not because a prefix makes it fail to match — because the store descends
    into the package's subtree and writes the key there, and the package is a
    constant in the backend rather than something QML names.
    """
    from app.viewmodels.settings_view_model import SettingsViewModel

    vm = SettingsViewModel(store)
    vm.setValue(key, True)
    vm.setSessionValue(key, True)
    store.flush()

    settings = _read(settings_path())
    session = _read(session_path())

    assert settings.get("app", {}) == {}
    assert settings.get("plugins", {}) == {}
    assert session.get("app", {}) == {}
    assert key in settings["gui"][PACKAGE]
    assert store.plugin_get(PLUGIN, "consent") is None


def test_two_guis_do_not_tread_on_each_other(store):
    store.gui_set(PACKAGE, "accent", "ember")
    store.gui_set("someone-elses", "accent", "bloom")

    assert store.gui_get(PACKAGE, "accent") == "ember"
    assert store.gui_get("someone-elses", "accent") == "bloom"


@pytest.mark.parametrize("key", ["", None, 3, b"accent"])
def test_a_key_that_is_not_a_key_is_refused(store, key):
    store.gui_set(PACKAGE, key, "x")
    store.app_set(key, "x")

    assert store.dirty is False


def test_a_gui_scope_needs_a_package(store):
    store.gui_set("", "accent", "ember")

    assert store.dirty is False
    assert store.gui_get("", "accent", "none") == "none"


# -- the retired file ----------------------------------------------------

# A QML `Settings` file Nocturne used to write inside its own folder, holding the
# accent, the theme and which tab was open. Those keys live in settings.json and
# session.json now, where a read-only install can still write them and a backup
# carries them.
RETIRED_PACKAGE_FILE = "nocturne.ini"


def test_the_source_tree_ships_no_ini_of_its_own():
    """A build cut from a dirty tree must not carry a developer's theme.

    A build ships what is in `gui/`, so a stray ini in a working copy would go
    out with the release.
    """
    assert not (GUI / RETIRED_PACKAGE_FILE).exists()
