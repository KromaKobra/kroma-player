"""The pages that plugins add and hide, as the window is told of them.

The window rebuilds its sidebar from these, so they only say that something changed when
it did, and a page is gone as soon as its plugin is off.
"""
from __future__ import annotations

import threading

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

from app.plugins.interface import InterfaceStack
from tests.fakes.plugin_env import ECHO, copy_fixture, write_plugin
from tests.test_plugin_inside import BAR, fresh, kroma, until  # noqa: F401
from tests.test_plugin_restart import launch  # noqa: F401

DANCE = {"pages/Dance.qml": "import QtQuick\nItem { }"}
PAGES = {"contributes": {"pages": [
    {"id": "dance", "title": "Dance floor", "icon": "disc", "section": "Now playing", "file": "pages/Dance.qml"}]}}


@pytest.fixture
def now(tmp_path, launch):                              # noqa: F811
    """Kroma with a plugin that has a page and one that hides two of Kroma's."""
    write_plugin(tmp_path, "test.dance", DANCE, **PAGES)
    write_plugin(tmp_path, "test.plain", {}, hides={"pages": ["import", "statistics"]})
    copy_fixture(tmp_path)
    started = launch()
    started.told = []
    started.vm.pages_changed.connect(lambda: started.told.append(1))
    return started


def test_the_window_is_told_what_there_is(tmp_path, now):
    file = tmp_path / "checkouts" / "test.dance" / "pages" / "Dance.qml"

    assert now.vm.pages == [{"id": "test.dance/dance", "title": "Dance floor", "icon": "disc",
                             "section": "Now playing", "url": QUrl.fromLocalFile(str(file)).toString()}]
    assert now.vm.hiddenPages == ["statistics", "import"]     # as in the sidebar


def test_a_page_goes_and_comes_with_its_plugin(now):
    now.vm.setEnabled("test.dance", False)
    assert now.vm.pages == [] and len(now.told) == 1

    now.vm.setEnabled("test.dance", True)
    assert len(now.vm.pages) == 1 and len(now.told) == 2 and now.inside.pending("test.dance") == ""

    now.vm.setEnabled("test.plain", False)
    assert now.vm.hiddenPages == [] and len(now.told) == 3


def test_nothing_else_about_plugins_is_said_to_change_the_pages(now):
    asking = threading.Thread(target=now.host.call, args=(ECHO, "echo", {}))
    asking.start()
    until(lambda: not asking.is_alive() and now.host.running(ECHO))
    now.host.stop(ECHO)
    now.host.set_setting(ECHO, "greeting", "hi")
    now.vm.setEnabled(ECHO, False)
    now.vm.refresh()

    assert now.told == []


def test_a_page_goes_when_its_plugin_is_stopped(tmp_path, launch):  # noqa: F811
    """After three errors the plugin is off, and its page would have nothing behind it."""
    write_plugin(tmp_path, "test.dance", {**DANCE, "inside/__init__.py": """
def fail(kroma, item):
    raise ValueError("no luck")
"""}, contributes={**PAGES["contributes"], "actions": [{"id": "x", "label": "X", "run": "steps:fail"}]})
    (tmp_path / "checkouts" / "test.dance" / "inside" / "steps.py").write_text("from . import fail\n")
    now = launch()
    assert len(now.vm.pages) == 1

    for _ in range(3):
        now.vm.runAction("test.dance/x", "track", 1)
    until(lambda: now.running.crashed)

    assert now.vm.pages == []


def test_two_plugins_may_hide_the_same_page(tmp_path, launch):  # noqa: F811
    for name in ("one", "two"):
        write_plugin(tmp_path, f"test.{name}", {}, hides={"pages": ["import"]})
    now = launch()

    assert now.vm.hiddenPages == ["import"]
    now.vm.setEnabled("test.one", False)
    assert now.vm.hiddenPages == ["import"]


def test_a_page_waits_for_the_restart_with_the_rest_of_its_plugin(tmp_path, launch):  # noqa: F811
    write_plugin(tmp_path, "test.both", {**DANCE, BAR: "import QtQuick\nItem { }"}, **PAGES)
    now = launch(off=("test.both",))

    now.vm.setEnabled("test.both", True)

    assert now.vm.pages == [] and now.inside.pending("test.both") == "on"


# -- what a page is built with -----------------------------------------------


def stacks(engine):
    return sum(isinstance(one, InterfaceStack) for one in engine.urlInterceptors())


def test_kromas_parts_are_there_for_the_first_page(tmp_path, launch):  # noqa: F811
    """`@kroma/` works in a page, also one that is turned on while Kroma runs."""
    write_plugin(tmp_path, "test.dance", DANCE, **PAGES)
    now = launch(off=("test.dance",))
    engine = QQmlEngine()
    now.inside.attach(engine)
    assert stacks(engine) == 0                          # nothing needs it yet

    seen = []
    now.vm.pages_changed.connect(lambda: seen.append(stacks(engine)))
    now.vm.setEnabled("test.dance", True)
    assert seen == [1]

    now.vm.setEnabled("test.dance", False)
    now.vm.setEnabled("test.dance", True)
    assert stacks(engine) == 1


def test_and_at_a_launch(now):
    engine = QQmlEngine()
    now.inside.attach(engine)

    assert stacks(engine) == 1 and now.inside.layers == []


def test_a_page_is_loaded_before_it_is_drawn(now, monkeypatch):
    """Qt's thread asks Python where a file is. If the window asked for one while Python
    waits for the window, as it does when it inserts a row, neither would ever go on."""
    asked, ask = [], InterfaceStack.intercept

    def intercept(self, url, kind):
        if threading.current_thread() is not threading.main_thread():
            asked.append(url.fileName())
        return ask(self, url, kind)

    monkeypatch.setattr(InterfaceStack, "intercept", intercept)
    engine = QQmlEngine()
    now.inside.attach(engine)
    page = next(one for one in now.vm.pages if one["id"] == "test.dance/dance")

    now.vm.pageOpened("test.dance/dance")
    assert asked
    asked.clear()
    drawn = QQmlComponent(engine, QUrl(page["url"]))

    assert drawn.isReady() and not asked


# -- updating one whose page was open ----------------------------------------


def test_once_a_page_was_open_a_new_one_waits_for_the_restart(now):
    assert not now.inside.loaded("test.dance")

    now.vm.pageOpened("test.dance/dance")

    assert now.inside.loaded("test.dance") and not now.inside.loaded("test.plain")
    now.vm.setEnabled("test.dance", False)              # Qt has it for as long as Kroma runs
    assert now.inside.loaded("test.dance") and now.vm.pages == []
