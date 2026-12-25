"""What `build-kpp` makes of a plugin's source: the same plugin, and none of the source.

Compiled with this Python and this Qt, so that what comes out can be run here. A
release build is made with the ones Kroma's releases have.
"""
from __future__ import annotations

import sys

import pytest
from PySide6.QtCore import qVersion

from app.plugins.host import default_command
from app.plugins.manifest import load_manifest
from app.plugins.package import open_package, unpack
from app.plugins.parts import read_parts
from app.plugins.process import PluginProcess
from app.versions import PLUGIN_API_VERSION
from tests.fakes.plugin_env import (
    FIXTURE, FIXTURES, compile_plugin, isolate, kroma_package, write_plugin,
)

PYTHON = "{}.{}".format(*sys.version_info)
QT = ".".join(qVersion().split(".")[:2])


def everything(folder):
    return b"".join(path.read_bytes() for path in folder.rglob("*") if path.is_file())


@pytest.fixture
def out(tmp_path):
    return tmp_path / "compiled"


def test_a_compiled_plugin_has_the_same_parts(out):
    built_for = compile_plugin(FIXTURES / "puppet", out)

    assert built_for == {"python": PYTHON, "qt": QT}
    assert read_parts(out) == read_parts(FIXTURES / "puppet")
    assert load_manifest(out) == load_manifest(FIXTURES / "puppet")


def test_no_source_is_left(tmp_path, out):
    folder = write_plugin(tmp_path, "test.quiet", {
        "main.py": '"""Secret docstring."""\n# Secret comment\nx = 1\n',
        "inside/__init__.py": 'def activate(kroma):\n    """Secret docstring."""\n    assert x, "Secret check"\n',
        "interface/components/playback/PlayerBar.qml": "import QtQuick\n// Secret comment\nItem { width: 3 }\n",
        "pages/say.js": "// Secret comment\nfunction say() { return 1 }\n",
        "pages/also.mjs": "// Secret comment\nexport function say() { return 1 }\n",
        "agreement.md": "Read me.\n", "tests/test_it.py": "Secret", "requirements.txt": "Secret",
    })

    compile_plugin(folder, out)
    kpp = kroma_package.write_package(out, tmp_path / "secret.kpp")
    unpack(open_package(kpp), unpacked := tmp_path / "unpacked")

    assert {path.relative_to(unpacked).as_posix(): path.stat().st_size > 0
            for path in unpacked.rglob("*") if path.is_file()} == {
        "plugin.json": True, "agreement.md": True, "main.pyc": True, "inside/__init__.pyc": True,
        "interface/components/playback/PlayerBar.qml": False,
        "interface/components/playback/PlayerBar.qmlc": True,
        "pages/say.js": False, "pages/say.jsc": True, "pages/also.mjs": False, "pages/also.mjsc": True,
    }
    assert b"Secret" not in everything(unpacked)
    # Neither where it was built: that is somebody's name and folders.
    assert str(tmp_path).encode() not in everything(unpacked) + open_package(kpp).header


def test_packages_it_brings_along_keep_their_docstrings(tmp_path, out):
    """Some read their own, for a help text or a command line."""
    folder = write_plugin(tmp_path, "test.lib", {
        "main.py": "", "lib/pack/__init__.py": '"""Kept."""\nassert __name__, "Kept too"\n', "lib/pack/data.txt": "Kept", "lib/pack/page.js": "kept()"})

    compile_plugin(folder, out)

    assert (out / "lib/pack/__init__.pyc").read_bytes().count(b"Kept") == 2
    assert (out / "lib/pack/data.txt").read_text() == "Kept" and (out / "lib/pack/page.js").read_text() == "kept()"
    assert not (out / "lib/pack/__init__.py").exists()


def test_code_for_another_python_stays_as_it_is(tmp_path, out):
    """`sidecar/` is run by one the user has, and nobody knows which."""
    folder = write_plugin(tmp_path, "test.sidecar", {"main.py": "", "sidecar/tool.py": "print('hi')  # as it is\n"})

    compile_plugin(folder, out)

    assert [path.name for path in (out / "sidecar").iterdir()] == ["tool.py"]
    assert (out / "sidecar/tool.py").read_bytes() == (folder / "sidecar/tool.py").read_bytes()


@pytest.mark.parametrize("files, built_for", [
    ({"main.py": ""}, {"python": PYTHON}),
    ({"interface/A.qml": "import QtQuick\nItem {}"}, {"qt": QT}),
    ({"main.py": "", "pages/a.js": ""}, {"python": PYTHON, "qt": QT}),
])
def test_it_is_only_tied_to_what_it_has(tmp_path, out, files, built_for):
    assert compile_plugin(write_plugin(tmp_path, "test.parts", files), out) == built_for


def test_the_same_source_compiles_to_the_same_package(tmp_path):
    made = []
    for name in ("one", "two"):
        built_for = compile_plugin(FIXTURES / "puppet", tmp_path / name)
        made.append(kroma_package.write_package(tmp_path / name, tmp_path / f"{name}.kpp", built_for).read_bytes())

    assert made[0] == made[1]


@pytest.mark.parametrize("files, where", [
    ({"main.py": "def broken(:\n"}, "main.py"),
    ({"pages/Broken.qml": "import QtQuick\nItem { nonsense:: 3 }"}, "pages/Broken.qml:2"),
])
def test_a_mistake_in_the_source_is_named(tmp_path, out, files, where):
    with pytest.raises(kroma_package.CompileError, match=where):
        compile_plugin(write_plugin(tmp_path, "test.broken", files), out)


@pytest.mark.plugin_process
def test_a_compiled_background_part_answers(tmp_path, monkeypatch, out):
    isolate(tmp_path, monkeypatch)
    compile_plugin(FIXTURE, out)
    process = PluginProcess("test.echo", default_command(out), cwd=str(out), guard_main_thread=False)
    process.start()
    try:
        process.call("initialize", {"api": PLUGIN_API_VERSION, "settings": {}, "consented": True}, timeout=10)
        assert process.call("echo", {"value": "hi"}, timeout=10)["echo"] == "hi"
    finally:
        process.kill()


def test_qts_tools_are_told_to_open_no_message_box():
    """Without a console window, as on a build server, Qt on Windows shows ``--version`` in
    a box and waits for a click."""
    says = "import os; print(os.environ.get('QT_COMMAND_LINE_PARSER_NO_GUI_MESSAGE_BOXES'))"

    assert kroma_package._run([sys.executable, "-c", says]) == "1"
