"""What a plugin can import in a release, where its host shares a folder with Kroma.

``scripts/smoke-plugin-host`` asks a frozen build. This lays out the folder such a
build has and starts the real ``host_entry`` on it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ENTRY = Path(__file__).resolve().parents[1] / "app" / "plugins" / "host_entry.py"

pytestmark = pytest.mark.plugin_process

# As the bootloader leaves things: the bundle is on the path, and sys says where it is.
FROZEN = """
import runpy, sys
entry, plugin, bundle = sys.argv[1:]
sys._MEIPASS = bundle
sys.path.append(bundle)
sys.argv = [entry, plugin]
runpy.run_path(entry, run_name="__main__")
"""

MAIN = """
import importlib, importlib.util, json
found = {}
for name in %r:
    try:
        module = importlib.import_module(name)
        found[name] = getattr(module, "WHOSE", "empty")
    except ImportError:
        found[name] = None
found["spec"] = importlib.util.find_spec("PIL") is not None
print(json.dumps(found))
"""


def _write(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def imports(tmp_path):
    """Asks a plugin what it gets for each name. ``lib`` is its files there."""
    bundle, plugin = tmp_path / "Kroma Player" / "_internal", tmp_path / "plugin"
    # Kroma's: compiled parts and data, their Python code being elsewhere.
    _write(bundle / "PIL" / "_imaging.pyd")
    _write(bundle / "backports" / "zstd" / "_zstd.pyd")
    # The host's own, which it does find there.
    _write(bundle / "hosts_own.py", "WHOSE = 'host'")

    def ask(*names, lib=None):
        for name, text in (lib or {}).items():
            _write(plugin / "lib" / name, text)
        _write(plugin / "main.py", MAIN % (names,))
        done = subprocess.run([sys.executable, "-I", "-S", "-c", FROZEN, str(ENTRY), str(plugin), str(bundle)],
                              capture_output=True, text=True, timeout=30)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    return ask


def test_kromas_packages_are_not_there(imports):
    assert imports("PIL", "backports", "backports.zstd", "hosts_own", "sqlite3", "email.parser") == {
        "PIL": None, "backports": None, "backports.zstd": None,
        "hosts_own": "host", "sqlite3": "empty", "email.parser": "empty", "spec": False,
    }


def test_a_plugin_has_its_own_copy(imports):
    found = imports("PIL", "backports.zstd", lib={
        "PIL/__init__.py": "WHOSE = 'plugin'", "backports/zstd/__init__.py": "WHOSE = 'plugin'"})
    assert found == {"PIL": "plugin", "backports.zstd": "plugin", "spec": True}


def test_a_namespace_shared_with_kroma_has_only_the_plugins_half(imports):
    """The plugin has a package in ``backports`` too, but not the one Kroma has."""
    assert imports("backports.other", "backports.zstd", lib={"backports/other.py": "WHOSE = 'plugin'"}) == {
        "backports.other": "plugin", "backports.zstd": None, "spec": False}


def test_a_compiled_plugin_runs(tmp_path):
    """A package may hold bytecode and no source. See docs/PLUGIN_API.md."""
    import py_compile

    _write(tmp_path / "main.py", "import helper; print(helper.WORD, __name__)")
    _write(tmp_path / "helper.py", "WORD = 'compiled'")
    for name in ("main", "helper"):
        py_compile.compile(str(tmp_path / f"{name}.py"), str(tmp_path / f"{name}.pyc"), doraise=True)
        (tmp_path / f"{name}.py").unlink()

    done = subprocess.run([sys.executable, "-I", "-S", str(ENTRY), str(tmp_path)],
                          capture_output=True, text=True, timeout=30)

    assert done.stdout.split() == ["compiled", "__main__"], done.stderr
