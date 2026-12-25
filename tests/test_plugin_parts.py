"""What a plugin's folder says it does, read without running any of it.

The folder decides: code that runs in Kroma, files that take the place of
Kroma's, a process of its own. What it changes is worked out from here, so that
Settings can say it before anything has run, and whether a restart is needed.
"""
from __future__ import annotations

import json

import pytest

from app.plugins.manifest import PluginManifestError, load_manifest
from app.plugins.parts import PluginParts, needs_restart, parts_of, read_parts
from app.versions import PLUGIN_API_VERSION

ADVANCE = "app.queue.queue_manager:QueueManager.advance"
BAR = "interface/components/playback/PlayerBar.qml"
INSIDE = "inside/__init__.py"


@pytest.fixture
def folder(tmp_path):
    """Writes a plugin with these files, and these fields beside the required ones."""
    def write(*files, **manifest):
        root = tmp_path / "plugin"
        root.mkdir()
        for name in files:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).touch()
        (root / "plugin.json").write_text(json.dumps({
            "id": "test.parts", "name": "Parts", "version": "1.0.0",
            "api": PLUGIN_API_VERSION, **manifest,
        }), encoding="utf-8")
        return root
    return write


def refusal(root) -> str:
    with pytest.raises(PluginManifestError) as refused:
        load_manifest(root)
    return str(refused.value)


# -- what is there -----------------------------------------------------------


def test_the_folders_say_what_a_plugin_has(folder):
    root = folder(
        "main.py", INSIDE, "inside/hooks.py", BAR,
        "interface/components/playback/PlayerBar.qmlc", "interface/Nocturne/Theme.jsc",
        "interface/.DS_Store", "interface/.git/config", "interface/a.js", "pages/Page.qml",
    )

    assert read_parts(root) == PluginParts(
        background=True, inside=True,
        interface=("a.js", "components/playback/PlayerBar.qml"),
    )


def test_compiled_python_counts(folder):
    parts = read_parts(folder("main.pyc", "inside/__init__.pyc"))

    assert parts.background and parts.inside


def test_a_folder_without_its_first_file_is_no_part(folder):
    assert read_parts(folder("inside/hooks.py", "lib/main.py")) == PluginParts(False, False, ())


def test_the_names_in_a_package_say_the_same():
    assert parts_of(["lib/main.py", "main.pyc", BAR, f"{BAR}c", "inside/__init__.pyc"]) == PluginParts(
        background=True, inside=True, interface=("components/playback/PlayerBar.qml",))


def test_other_capitals_hide_nothing():
    """On Windows these are the same folders, so the install screen has to name them."""
    parts = parts_of(["Main.py", "Inside/__INIT__.py", "INTERFACE/a.js"])

    assert parts == PluginParts(background=True, inside=True, interface=("a.js",))


# -- what loads --------------------------------------------------------------


@pytest.mark.parametrize("only", ["main.py", INSIDE, BAR])
def test_each_part_is_enough_by_itself(folder, only):
    root = folder(only)

    assert load_manifest(root).id == "test.parts"
    assert read_parts(root).background == (only == "main.py")


@pytest.mark.parametrize("declared", [
    {"contributes": {"settings": {"on": {"type": "bool", "label": "On"}}}},
    {"externalIds": [{"entity": "track", "provider": "p", "kind": "k", "label": "K"}]},
    {"hides": {"pages": ["import"]}},
])
def test_a_plugin_may_be_declarations_alone(folder, declared):
    assert load_manifest(folder(**declared)).id == "test.parts"


def test_a_plugin_with_nothing_in_it_is_refused(folder):
    assert "has nothing in it" in refusal(folder("README.md", "pages/Unused.qml"))


PAGES = {"contributes": {"pages": [{"id": "p", "title": "P", "file": "pages/Page.qml"}]}}


def test_a_plugin_may_be_a_page_alone(folder):
    assert load_manifest(folder("pages/Page.qml", **PAGES)).pages


def test_a_page_needs_its_file(folder):
    assert "pages/Page.qml" in refusal(folder("pages/Other.qml", **PAGES))


@pytest.mark.parametrize("asked", [
    {"provides": {"instrumentals": {}}},
    {"provides": {"trackSources": [{"id": "s", "label": "S"}]}},
    {"contributes": {"importSources": [{"id": "s", "label": "S"}]}},
])
def test_what_is_asked_of_a_process_needs_one(folder, asked):
    assert "main.py" in refusal(folder(INSIDE, **asked))


# -- functions ---------------------------------------------------------------


def test_functions_and_restart_are_read(folder):
    manifest = load_manifest(folder(INSIDE, functions={ADVANCE: "hooks:advance"}, restart=True))

    assert manifest.functions == {ADVANCE: "hooks:advance"}
    assert manifest.restart is True


def test_functions_need_code_inside_kroma(folder):
    assert "inside" in refusal(folder("main.py", functions={ADVANCE: "hooks:advance"}))


@pytest.mark.parametrize("target", [
    "app.plugins.host:PluginHost.usable", "app.plugins:anything",
])
def test_kromas_own_plugin_code_is_left_alone(folder, target):
    assert "Kroma's own plugin code" in refusal(folder(INSIDE, functions={target: "hooks:f"}))


@pytest.mark.parametrize("target", [
    "", "app.queue", "queue_manager:advance", "os:remove", "app.queue:", "app..queue:advance",
    "app.queue:Queue.", "application.queue:advance",
])
def test_a_function_is_named_by_module_and_name(folder, target):
    assert repr(target) in refusal(folder(INSIDE, functions={target: "hooks:f"}))


@pytest.mark.parametrize("hook", ["", "advance", "hooks.advance", "../hooks:f", "hooks:", 3, None])
def test_so_is_what_goes_around_it(folder, hook):
    assert repr(hook) in refusal(folder(INSIDE, functions={ADVANCE: hook}))


def test_functions_are_an_object(folder):
    assert "'functions' must be an object" in refusal(folder(INSIDE, functions=[ADVANCE]))


# -- what stays Kroma's ------------------------------------------------------


@pytest.mark.parametrize("path", [
    "views/settings/tabs/PluginsTab.qml", "components/dialogs/ConsentDialog.qml",
])
def test_the_off_switch_stays_within_reach(folder, path):
    assert path in refusal(folder(BAR, f"interface/{path}"))


# -- when it takes effect ----------------------------------------------------


@pytest.mark.parametrize("files, fields, restart", [
    (("main.py",), {}, False),
    ((INSIDE,), {}, False),
    ((INSIDE,), {"restart": True}, True),
    ((INSIDE,), {"functions": {ADVANCE: "hooks:advance"}}, True),
    ((BAR,), {}, True),
])
def test_a_restart_is_needed_for_what_is_already_loaded(folder, files, fields, restart):
    root = folder(*files, **fields)

    assert needs_restart(load_manifest(root), read_parts(root)) is restart
