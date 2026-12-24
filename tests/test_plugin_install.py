"""Installing a plugin from a .kpp: safely, atomically, and reversibly.

What is refused, and that a refusal leaves nothing behind: a package that is damaged,
signed and changed, made for another Kroma, or calling itself Kroma's. What a package
may look like at all is in ``test_plugin_package.py``. Then the two promises an install
makes: an upgrade that fails leaves the previous version installed and working, and an
uninstall takes the code and nothing else.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from app.plugins import installer
from app.plugins.installer import InstallError, inspect, install, uninstall
from app.plugins.host import PluginHost
from app.plugins.manifest import MADE_FOR_ANOTHER
from app.plugins.paths import plugin_dir, plugins_root
from app.settings.store import SettingsStore
from app.viewmodels.plugins_view_model import PluginsViewModel
from tests.fakes.plugin_env import (
    ECHO, FIXTURE, FIXTURES, PUPPET, all_host, compile_plugin, isolate, kroma_package,
    needs_openssl, sign, write_plugin,
)


@pytest.fixture(autouse=True)
def scratch_config(tmp_path, monkeypatch):
    return isolate(tmp_path, monkeypatch)


def _kpp(path: Path, *, files=None, manifest=None, version="1.0.0") -> Path:
    """A package of the fixture plugin, with whatever the test wants changed."""
    folder = path.with_suffix("")
    shutil.copytree(FIXTURE, folder, dirs_exist_ok=True)
    data = json.loads((FIXTURE / "plugin.json").read_text())
    for name, text in {
        **(files or {}), "plugin.json": json.dumps({**data, "version": version, **(manifest or {})}),
    }.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return kroma_package.write_package(folder, path)


def _nothing_written():
    root = plugins_root()
    return not root.exists() or not any(
        child for child in root.iterdir() if not child.name.startswith(".")
    )


# -- a good package ------------------------------------------------------------


def test_inspect_reads_without_writing(tmp_path):
    found = inspect(_kpp(tmp_path / "echo.kpp"))

    assert found.manifest.id == ECHO
    assert found.installed_version == "" and found.trust == ""
    assert _nothing_written()


def test_install_puts_the_plugin_where_the_host_looks(tmp_path):
    manifest = install(_kpp(tmp_path / "echo.kpp"))

    assert manifest.id == ECHO
    assert (plugin_dir(ECHO) / "plugin.json").is_file()
    assert [c.name for c in plugins_root().iterdir()] == [ECHO], "no staging left behind"


def test_inspect_says_which_version_it_would_replace(tmp_path):
    install(_kpp(tmp_path / "one.kpp", version="1.0.0"))

    assert inspect(_kpp(tmp_path / "two.kpp", version="2.0.0")).installed_version == "1.0.0"


# -- what is refused -------------------------------------------------------------


def _refusal(package) -> str:
    """Why it is not installed, which the install screen says as well."""
    with pytest.raises(InstallError) as refused:
        install(package)
    root = plugins_root()
    assert not root.exists() or list(root.iterdir()) == [], "something was left behind"
    return str(refused.value)


def test_a_package_that_turns_out_damaged_leaves_nothing_behind(tmp_path):
    package = _kpp(tmp_path / "bad.kpp")
    data = bytearray(package.read_bytes())
    data[-20] ^= 1                                      # in the contents, read last
    package.write_bytes(data)

    assert inspect(package).manifest.id == ECHO         # nothing to see from outside
    assert "damaged" in _refusal(package)


def test_what_is_not_a_package_is_refused(tmp_path):
    package = tmp_path / "bad.kpp"
    package.write_bytes(b"this is not one")

    assert _refusal(package) == "Not a Kroma plugin package"


@pytest.mark.parametrize("api", [13, 14, 16])
def test_a_package_for_another_kroma_is_refused_in_plain_words(tmp_path, api):
    assert _refusal(_kpp(tmp_path / "old.kpp", manifest={"api": api})) == MADE_FOR_ANOTHER


def test_an_invalid_manifest_is_refused(tmp_path):
    assert "id" in _refusal(_kpp(tmp_path / "bad.kpp", manifest={"id": "../escape"}))


def test_what_only_shows_once_it_is_unpacked_is_refused_too(tmp_path):
    package = _kpp(tmp_path / "bad.kpp", manifest={"consent": "missing.md"})

    assert "missing.md" in _refusal(package)


# -- who vouches for it ----------------------------------------------------------


ONLY_KROMA = 'Only Kroma can sign plugins whose id starts with "kroma."'


@needs_openssl
@pytest.mark.parametrize("role", ["made", "endorsed"])
def test_a_signature_is_shown_before_and_after(tmp_path, monkeypatch, role):
    package = sign(monkeypatch, _kpp(tmp_path / "echo.kpp"), role)

    assert inspect(package).trust == role
    install(package)
    assert PluginHost(SettingsStore({}, {})).record(ECHO).trust == role


def test_a_package_cannot_vouch_for_itself(tmp_path):
    claim = json.dumps({"trust": "made", "built_for": {}})
    install(_kpp(tmp_path / "echo.kpp", files={"kpp.json": claim}))

    assert PluginHost(SettingsStore({}, {})).record(ECHO).trust == ""


@needs_openssl
def test_one_that_was_changed_after_it_was_signed_is_refused(tmp_path, monkeypatch):
    package = sign(monkeypatch, _kpp(tmp_path / "echo.kpp"), "made")
    package.write_bytes(package.read_bytes().replace(b'"1.0.0"', b'"1.0.1"', 1))

    assert _refusal(package) == "This plugin was changed after it was signed."


@needs_openssl
def test_only_kroma_makes_plugins_in_its_own_name(tmp_path, monkeypatch):
    package = _kpp(tmp_path / "a.kpp", manifest={"id": "kroma.echo"})
    assert _refusal(package) == ONLY_KROMA
    sign(monkeypatch, package, "endorsed")
    assert _refusal(package) == ONLY_KROMA

    sign(monkeypatch, _kpp(package, manifest={"id": "kroma.echo"}), "made")

    assert install(package).id == "kroma.echo"


def test_whoever_works_on_one_needs_no_signature(tmp_path, monkeypatch):
    write_plugin(tmp_path, "kroma.own", {"main.py": "", "kpp.json": '{"trust": "made"}'})
    record = all_host(tmp_path, monkeypatch).record("kroma.own")

    assert record.error == "" and record.trust == ""


# -- what it was built for -------------------------------------------------------


NEEDS_A_BUILD = "Needs a build for this version of Kroma."


def _built_for(package: Path, **built_for) -> Path:
    return kroma_package.write_package(package.with_suffix(""), package, built_for)


def test_a_compiled_plugin_is_installed_and_runs(tmp_path):
    folder = tmp_path / "compiled"
    built_for = compile_plugin(FIXTURES / "puppet", folder)
    assert set(built_for) == {"python", "qt"}

    install(kroma_package.write_package(folder, tmp_path / "puppet.kpp", built_for))

    assert PluginHost(SettingsStore({}, {})).record(PUPPET).error == ""


@pytest.mark.parametrize("built_for", [
    {"python": "3.9"}, {"qt": "6.5"}, {"python": "{}.{}".format(*sys.version_info), "qt": "6.5"},
])
def test_one_built_for_another_python_or_qt_is_refused(tmp_path, built_for):
    package = _built_for(_kpp(tmp_path / "echo.kpp"), **built_for)

    assert _refusal(package) == NEEDS_A_BUILD


def test_an_installed_one_stays_off_until_it_is_built_again(tmp_path):
    """Kroma was updated, and has another Python now than the plugin was compiled for."""
    install(_kpp(tmp_path / "echo.kpp"))
    note = plugin_dir(ECHO) / "kpp.json"
    note.write_text(json.dumps({**json.loads(note.read_text()), "built_for": {"python": "3.9"}}))
    store = SettingsStore({}, {})
    store.plugin_set(ECHO, "enabled", True)
    host = PluginHost(store)
    host.accept_consent(ECHO)

    assert host.record(ECHO).error == NEEDS_A_BUILD and not host.usable(ECHO)
    assert host.set_enabled(ECHO, True) == NEEDS_A_BUILD
    assert host.record(ECHO).name                       # it still says which one it is

    install(_kpp(tmp_path / "new.kpp", version="2.0.0"))
    host.discover()
    assert host.record(ECHO).error == "" and host.usable(ECHO)


@pytest.mark.parametrize("note", [None, "", "[]", '{"trust": 5, "built_for": 5}', '{"trust": "me"}'])
def test_a_note_that_says_nothing_vouches_for_nothing(tmp_path, note):
    install(_kpp(tmp_path / "echo.kpp"))
    path = plugin_dir(ECHO) / "kpp.json"
    path.unlink()
    if note is not None:
        path.write_text(note)

    record = PluginHost(SettingsStore({}, {})).record(ECHO)
    assert record.trust == "" and record.error == ""


# -- the install screen ----------------------------------------------------------


def _puppet(tmp_path) -> Path:
    return kroma_package.write_package(FIXTURES / "puppet", tmp_path / "puppet.kpp")


def test_the_screen_says_what_a_plugin_changes(tmp_path):
    found = PluginsViewModel(None, None, None).inspect(str(_puppet(tmp_path)))

    assert found["error"] == "" and found["id"] == PUPPET and found["trust"] == ""
    assert found["parts"] == ["PlayerBar"]
    assert found["functions"] == ["QueueManager.advance"]
    assert found["restart"] is True


def test_and_that_most_change_nothing(tmp_path):
    found = PluginsViewModel(None, None, None).inspect(str(_kpp(tmp_path / "echo.kpp")))

    assert (found["parts"], found["functions"], found["restart"]) == ([], [], False)
    assert found["files"] == 3 and found["size"] > 0


def test_a_compiled_one_says_the_same(tmp_path):
    built_for = compile_plugin(FIXTURES / "puppet", tmp_path / "compiled")
    package = kroma_package.write_package(tmp_path / "compiled", tmp_path / "puppet.kpp", built_for)

    assert PluginsViewModel(None, None, None).inspect(str(package))["parts"] == ["PlayerBar"]


@needs_openssl
def test_settings_says_who_vouches_for_an_installed_one(tmp_path, monkeypatch):
    install(sign(monkeypatch, _puppet(tmp_path), "endorsed"))
    install(_kpp(tmp_path / "echo.kpp"))

    rows = PluginsViewModel(PluginHost(SettingsStore({}, {})), None, None).plugins

    assert {row["id"]: row["trust"] for row in rows} == {ECHO: "", PUPPET: "endorsed"}


# -- upgrades --------------------------------------------------------------------


def test_an_upgrade_replaces_the_installed_copy_and_stops_it_first(tmp_path):
    install(_kpp(tmp_path / "one.kpp", version="1.0.0"))
    stopped: list[str] = []

    install(_kpp(tmp_path / "two.kpp", version="2.0.0"), stop=stopped.append)

    assert stopped == [ECHO]
    assert json.loads((plugin_dir(ECHO) / "plugin.json").read_text())["version"] == "2.0.0"


def test_a_failed_upgrade_leaves_the_old_version_working(tmp_path, monkeypatch):
    install(_kpp(tmp_path / "one.kpp", version="1.0.0"))
    real_rename = Path.rename

    def failing_rename(self, target):
        # The staging folder moving into place is the step that fails.
        if self.name.startswith(installer.STAGING_PREFIX):
            raise OSError("disk full")
        return real_rename(self, target)

    # Scoped, not undone: `monkeypatch.undo()` would also undo the isolation
    # above and point every path back at the real configuration folder.
    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", failing_rename)
        with pytest.raises(InstallError, match="disk full"):
            install(_kpp(tmp_path / "two.kpp", version="2.0.0"))

    assert json.loads((plugin_dir(ECHO) / "plugin.json").read_text())["version"] == "1.0.0"
    assert [c.name for c in plugins_root().iterdir()] == [ECHO], "no debris"


def test_leftovers_of_a_crashed_install_are_swept(tmp_path):
    root = plugins_root()
    (root / f"{installer.STAGING_PREFIX}{ECHO}-dead").mkdir(parents=True)
    (root / f"{installer.BACKUP_PREFIX}{ECHO}-dead").mkdir()

    installer.sweep_leftovers()

    assert list(root.iterdir()) == []


# -- uninstall -------------------------------------------------------------------


def test_uninstall_removes_code_and_keeps_the_vaults_record(tmp_path):
    install(_kpp(tmp_path / "echo.kpp"))
    store = SettingsStore({}, {})
    host = PluginHost(store, guard_main_thread=False)
    host.accept_consent(ECHO)
    host.set_enabled(ECHO, True)
    host.set_setting(ECHO, "mode", "normal")
    consent = store.plugin_get(ECHO, "consent")

    assert uninstall(ECHO, stop=host.stop) is True
    host.discover()

    assert not plugin_dir(ECHO).exists()
    assert store.plugin_get(ECHO, "enabled") is True
    assert store.plugin_get(ECHO, "consent") == consent
    assert store.plugin_get(ECHO, "settings") == {"mode": "normal"}
    assert host.record(ECHO).source == "missing"


def test_uninstalling_a_running_plugin_stops_it_first(tmp_path):
    install(_kpp(tmp_path / "echo.kpp"))
    store = SettingsStore({}, {})
    host = PluginHost(store, guard_main_thread=False)
    host.accept_consent(ECHO)
    host.set_enabled(ECHO, True)
    process = None
    try:
        host.call(ECHO, "ping")
        process = host.record(ECHO).process
        assert process.running

        uninstall(ECHO, stop=host.stop)

        assert not process.running
        assert not plugin_dir(ECHO).exists()
    finally:
        host.shutdown()


def test_uninstalling_what_is_not_there_says_so(tmp_path):
    assert uninstall("nothing.here") is False


# -- reinstalling ------------------------------------------------------------------


def test_reinstalling_brings_back_what_it_was(tmp_path):
    """The other half of "uninstall keeps your data": the same consent applies."""
    install(_kpp(tmp_path / "echo.kpp"))
    store = SettingsStore({}, {})
    host = PluginHost(store, guard_main_thread=False)
    host.accept_consent(ECHO)
    host.set_enabled(ECHO, True)
    uninstall(ECHO, stop=host.stop)
    host.discover()
    assert not host.usable(ECHO)

    install(_kpp(tmp_path / "echo.kpp"))
    host.discover()

    assert host.usable(ECHO), "enabled and agreed to, as it was"


# -- later, for a plugin whose code is running inside Kroma ------------------


def _version() -> str:
    return json.loads((plugin_dir(ECHO) / "plugin.json").read_text())["version"]


def test_an_update_can_wait_for_the_next_launch(tmp_path):
    install(_kpp(tmp_path / "a.kpp", files={"only-old.txt": "old"}))

    for version in ("2.0.0", "3.0.0"):
        assert install(_kpp(tmp_path / "b.kpp", version=version), later=True).version == version
        installer.sweep_leftovers()
        # What is loaded late still finds its files: a page, a picture, a module.
        assert _version() == "1.0.0" and (plugin_dir(ECHO) / "only-old.txt").read_text() == "old"
        assert installer.pending(ECHO) == "update"

    installer.finish_pending()

    assert _version() == "3.0.0" and not (plugin_dir(ECHO) / "only-old.txt").exists()
    assert installer.pending(ECHO) == ""
    assert [child.name for child in plugins_root().iterdir()] == [ECHO]


def test_a_removal_can_wait_too(tmp_path):
    install(_kpp(tmp_path / "a.kpp"))

    assert uninstall(ECHO, later=True)
    assert _version() == "1.0.0" and installer.pending(ECHO) == "remove"
    installer.finish_pending()

    assert installer.pending(ECHO) == "" and list(plugins_root().iterdir()) == []


def test_the_last_of_the_two_counts(tmp_path):
    install(_kpp(tmp_path / "a.kpp"))
    newer = _kpp(tmp_path / "b.kpp", version="2.0.0")

    uninstall(ECHO, later=True)
    install(newer, later=True)
    assert installer.pending(ECHO) == "update"
    uninstall(ECHO, later=True)
    assert installer.pending(ECHO) == "remove"
    install(newer, later=True)
    installer.finish_pending()

    assert _version() == "2.0.0"


def test_removing_later_what_is_not_there_says_so(tmp_path):
    assert not uninstall(ECHO, later=True)
    assert installer.pending(ECHO) == ""


def test_an_update_that_cannot_be_finished_keeps_the_old_one(tmp_path, monkeypatch):
    install(_kpp(tmp_path / "a.kpp"))
    install(_kpp(tmp_path / "b.kpp", version="2.0.0"), later=True)
    real = Path.rename

    def failing(self, target):
        if self.name.startswith(".next-"):
            raise PermissionError("in use")
        return real(self, target)

    with monkeypatch.context() as patched:
        patched.setattr(Path, "rename", failing)
        installer.finish_pending()
    assert _version() == "1.0.0" and installer.pending(ECHO) == "update"

    installer.finish_pending()
    assert _version() == "2.0.0"


def test_there_may_be_nothing_to_finish(tmp_path):
    installer.finish_pending()

    assert not plugins_root().exists()
