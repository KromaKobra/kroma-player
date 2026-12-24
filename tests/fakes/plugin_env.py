"""A real plugin host over a scratch folder, for the tests that start processes.

The plugin code folder is per machine — under ``kord_dir()`` — so it is moved
into the test's own temp directory through ``XDG_CONFIG_HOME``, or ``APPDATA`` on
Windows, which every path in :mod:`app.plugins.paths` resolves through. Nothing a
test installs or starts can reach the developer's own plugins.

The fixture plugin is copied, not pointed at, so a test can edit its manifest or
its terms without touching the checked-in copy.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.config.kord_config import kord_dir
from app.plugins import signing
from app.plugins.host import PluginHost
from app.settings.store import SettingsStore
from app.versions import PLUGIN_API_VERSION

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"
FIXTURE = FIXTURES / "echo"
ECHO = "test.echo"
PUPPET = "test.puppet"


def _sdk(name: str):
    """A module of the SDK. Kroma never imports one, so its folder is not on the path."""
    path = Path(__file__).resolve().parents[2] / "sdk" / "python" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: What writes a ``.kpp``.
kroma_package = _sdk("kroma_package")
#: Comes with PySide6, as a program beside this Python.
QMLCACHEGEN = str(Path(sys.executable).with_name("pyside6-qmlcachegen"))


def compile_plugin(folder: Path, target: Path, **changes):
    """*folder* as `build-kpp` compiles it, for this Python and this Qt. Returns `built_for`."""
    return kroma_package.compile_folder(
        folder, target, **{"python": sys.executable, "qmlcachegen": QMLCACHEGEN, **changes})


needs_openssl = pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")


def sign(monkeypatch, package: Path, role: str) -> Path:
    """Sign *package* with a key made for this test, which Kroma trusts until it ends."""
    key = package.with_suffix(".pem")
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", key], check=True)
    kroma_package.sign_package(package, key, role)
    monkeypatch.setattr(signing, "KROMA_KEYS", (kroma_package.public_key(key),))
    return package


def isolate(tmp_path: Path, monkeypatch) -> Path:
    """Point the per-machine plugin folders at *tmp_path*. Returns the config root."""
    config = tmp_path / "config"
    config.mkdir(exist_ok=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("APPDATA", str(config))
    assert kord_dir().is_relative_to(config), "a test would write into the real plugin folder"
    monkeypatch.delenv("KROMA_PLUGIN_DIR", raising=False)
    monkeypatch.delenv("KROMA_SAFE_MODE", raising=False)
    return config


def copy_fixture(tmp_path: Path, name: str = "echo") -> Path:
    target = tmp_path / "checkouts" / name
    shutil.copytree(FIXTURES / name, target)
    return target


def write_plugin(tmp_path: Path, plugin_id: str, files, **manifest) -> Path:
    """A plugin made for one test, beside the copied ones."""
    root = tmp_path / "checkouts" / plugin_id
    for name, text in {**files, "plugin.json": json.dumps({
        "id": plugin_id, "name": plugin_id.title(), "version": "1.0.0",
        "api": PLUGIN_API_VERSION, **manifest,
    })}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def all_host(tmp_path: Path, monkeypatch, *, off=(), store=None, **kwargs) -> PluginHost:
    """A host with every plugin that `copy_fixture` and `write_plugin` made, all but *off* on."""
    isolate(tmp_path, monkeypatch)
    monkeypatch.setenv("KROMA_PLUGIN_DIR", str(tmp_path / "checkouts"))
    host = PluginHost(store if store is not None else SettingsStore({}, {}), **kwargs)
    for record in host.records():
        if record.id not in off:
            host.accept_consent(record.id)
            assert host.set_enabled(record.id, True) == "", record.error
    return host


def dev_host(tmp_path: Path, monkeypatch, *, store=None, enable=True, consent=True,
             settings=None, **kwargs) -> tuple[PluginHost, Path]:
    """A host with the fixture plugin loaded through ``$KROMA_PLUGIN_DIR``.

    Calls are allowed from the test's own (main) thread — the guard has its own
    test. Enabled and agreed to unless told otherwise.
    """
    isolate(tmp_path, monkeypatch)
    checkout = copy_fixture(tmp_path)
    monkeypatch.setenv("KROMA_PLUGIN_DIR", str(checkout))
    store = store if store is not None else SettingsStore({}, {})
    if settings:
        store.plugin_set(ECHO, "settings", dict(settings))
    kwargs.setdefault("guard_main_thread", False)
    host = PluginHost(store, **kwargs)
    if consent:
        host.accept_consent(ECHO)
    if enable:
        assert host.set_enabled(ECHO, True) == "", host.record(ECHO).error
    return host, checkout
