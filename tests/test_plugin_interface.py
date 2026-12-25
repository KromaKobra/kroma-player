"""Taking the place of a file in ``gui/``, over a small interface made for the test.

Plugins are layers over Kroma's files, the last one on top, and ``@kroma/`` in a
plugin's file means "what would be here without me". The original is never gone:
a layer that does not work is taken out and the interface is whole again.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

from app.plugins.interface import InterfaceStack, Layer, missing_files
from app.plugins.parts import read_parts

pytestmark = pytest.mark.usefixtures("qt_app")

GUI = {
    "Main.qml": """import "parts"
        Bar { }""",
    "parts/Bar.qml": """import QtQuick
        import Look
        import "Say.js" as Say
        Item { property string says: "kroma" + Say.mark() + Look.mark }""",
    "parts/Say.js": 'function mark() { return "" }',
    "parts/Other.qml": """import QtQuick
        Item { property string says: "other" }""",
    "Look/qmldir": "module Look\nsingleton Look 1.0 Look.qml\n",
    "Look/Look.qml": """pragma Singleton
        import QtQml
        QtObject { property string mark: "" }""",
}
# Puts itself around what would be there, beside a part of its own and one of Kroma's.
AROUND = """import QtQuick
    import "@kroma/parts" as Kroma
    import "../../pages"
    Item {
        property string says: "NAME(" + below.says + part.text + other.says + ")"
        Kroma.Bar { id: below }
        Kroma.Other { id: other }
        Part { id: part }
    }"""
PART = """import QtQuick
    Item { property string text: "+" }"""
PAGE = """import QtQuick
    import "@kroma/parts" as Kroma
    Item { property string says: "page:" + bar.says; Kroma.Bar { id: bar } }"""


def write(root: Path, files) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def layer(root: Path) -> Layer:
    return Layer(root.name, root, frozenset(read_parts(root).interface))


class Interface:
    """A small gui/, plugins beside it, and what its engine draws."""

    def __init__(self, base: Path):
        self.base = base
        self.gui = write(base / "gui", GUI)
        self.warnings = []

    def plugin(self, name: str, files) -> Layer:
        return layer(write(self.base / name, files))

    def around(self, name: str) -> Layer:
        return self.plugin(name, {
            "interface/parts/Bar.qml": AROUND.replace("NAME", name), "pages/Part.qml": PART,
        })

    def engine(self, stack=None, gui=None) -> QQmlEngine:
        engine = QQmlEngine()
        engine.warnings.connect(lambda found: self.warnings.extend(w.toString() for w in found))
        engine.addImportPath(str(gui or self.gui))
        if stack is not None:
            engine.addUrlInterceptor(stack)
            engine.stack = stack                # the engine does not keep it
        return engine

    def says(self, engine, path=None) -> str:
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(path or self.gui / "Main.qml")))
        made = component.create()
        assert made is not None, component.errorString()
        text = made.property("says")
        made.deleteLater()
        assert self.warnings == []
        return text


@pytest.fixture
def interface(tmp_path):
    return Interface(tmp_path)


# -- layers ------------------------------------------------------------------


@pytest.mark.parametrize("start", ["", "elsewhere/../"])
def test_a_folder_may_be_named_the_long_way_round(interface, monkeypatch, start):
    """From the current folder, or by way of another. Qt makes both short and whole."""
    monkeypatch.chdir(interface.base)
    (interface.base / "elsewhere").mkdir()
    whole = interface.around("one")
    named = Layer("one", Path(f"{interface.base}/{start}one") if start else Path("one"), whole.files)

    assert interface.says(interface.engine(InterfaceStack(interface.gui, [named]))) == "one(kroma+other)"


# The last three are what a Windows user name and a careless folder can hold.
@pytest.mark.parametrize("folder", ["plain", "Plug ins – Zoë #1", "50% off", "a+b?c&d"])
def test_plugins_stack_around_kromas_file(tmp_path, folder):
    if os.name == "nt" and "?" in folder:
        folder = folder.replace("?", "")
    interface = Interface(tmp_path / folder)
    stack = InterfaceStack(interface.gui, [interface.around("a.one"), interface.around("b.two")])

    # b around a around Kroma's. `Other` is Kroma's own for both.
    assert interface.says(interface.engine(stack)) == "b.two(a.one(kroma+other)+other)"


def test_without_a_plugin_everything_is_kromas(interface):
    assert interface.says(interface.engine(InterfaceStack(interface.gui, []))) == "kroma"


def test_a_script_and_the_theme_can_be_replaced(interface):
    stack = InterfaceStack(interface.gui, [
        interface.plugin("a.script", {
            "interface/parts/Say.js": 'function mark() { return "+script" }'}),
        interface.plugin("b.theme", {
            "interface/Look/Look.qml": GUI["Look/Look.qml"].replace('""', '"+theme"')}),
    ])
    engine = interface.engine(stack)

    assert stack.check(engine) == {}
    assert interface.says(engine) == "kroma+script+theme"


@pytest.mark.skipif(os.name == "nt", reason="a symlink needs rights there")
def test_the_interface_may_be_reached_through_a_link(interface):
    # Qt follows the link for an import path, and not for a file it is given.
    linked = interface.base / "linked"
    linked.symlink_to(interface.gui, target_is_directory=True)
    stack = InterfaceStack(linked, [
        interface.around("a.one"),
        interface.plugin("b.theme", {
            "interface/Look/Look.qml": GUI["Look/Look.qml"].replace('""', '"+theme"')}),
    ])

    assert interface.says(interface.engine(stack, linked), linked / "Main.qml") == \
        "a.one(kroma+theme+other)"


def test_a_file_that_kroma_does_not_have_is_named(interface):
    typo = interface.plugin("a.typo", {
        "interface/parts/Bar.qml": AROUND, "interface/parts/Barr.qml": AROUND})

    assert missing_files(interface.gui, typo) == ["parts/Barr.qml"]


# -- what does not work ------------------------------------------------------


def test_one_that_does_not_compile_is_left_out_whole(interface):
    broken = interface.plugin("b.broken", {
        "interface/parts/Bar.qml": "import QtQuick\nItem {\n  nonsense:: 3\n}",
        "interface/parts/Say.js": 'function mark() { return "+left behind" }',
    })
    stack = InterfaceStack(
        interface.gui, [interface.around("a.one"), broken, interface.around("c.three")])
    engine = interface.engine(stack)

    reasons = stack.check(engine)

    assert list(reasons) == ["b.broken"] and reasons["b.broken"].startswith("Bar.qml:3: ")
    assert interface.says(engine) == "c.three(a.one(kroma+other)+other)"


def test_the_reason_is_where_it_is_wrong_and_not_who_used_it(interface):
    broken = interface.plugin("a.one", {
        "interface/parts/Bar.qml": AROUND, "pages/Part.qml": "import QtQuick\nNoSuchThing { }"})
    stack = InterfaceStack(interface.gui, [broken])

    reason = stack.check(interface.engine(stack))["a.one"]

    assert reason.startswith("Part.qml:2: ") and "NoSuchThing" in reason


def test_one_that_does_not_compile_costs_no_other_its_place(interface):
    """Kroma's own files were compiled with the broken one, and Qt remembers that they failed."""
    broken = interface.plugin("a.broken", {
        "interface/parts/Bar.qml": "import QtQuick\nItem {\n  nonsense:: 3\n}",
        "interface/Main.qml": 'import "@kroma" as Kroma\nKroma.Main { }'})
    innocent = interface.plugin("b.innocent", {
        "interface/Main.qml": 'import "@kroma" as Kroma\nKroma.Main { objectName: "mine" }'})
    stack = InterfaceStack(interface.gui, [broken, innocent])
    engine = interface.engine(stack)

    assert list(stack.check(engine)) == ["a.broken"]
    assert interface.says(engine) == "kroma"


def test_dropping_a_plugin_gives_back_what_was_below(interface):
    stack = InterfaceStack(interface.gui, [interface.around("a.one"), interface.around("b.two")])
    engine = interface.engine(stack)
    assert interface.says(engine).startswith("b.two(")

    stack.drop("b.two")
    engine.clearComponentCache()

    assert interface.says(engine) == "a.one(kroma+other)"


# -- a plugin's own pages ----------------------------------------------------


def test_a_page_builds_with_what_is_below_its_plugin(interface):
    lower, upper = interface.around("a.one"), interface.around("b.two")
    write(lower.folder, {"pages/Page.qml": PAGE})
    write(upper.folder, {"pages/Page.qml": PAGE})
    engine = interface.engine(InterfaceStack(interface.gui, [lower, upper]))

    assert interface.says(engine, lower.folder / "pages/Page.qml") == "page:kroma"
    assert interface.says(engine, upper.folder / "pages/Page.qml") == "page:a.one(kroma+other)"


def test_a_page_of_one_that_replaces_nothing_builds_with_what_is_on_screen(interface):
    page = interface.plugin("c.page", {"pages/Page.qml": PAGE}).folder / "pages/Page.qml"
    engine = interface.engine(InterfaceStack(interface.gui, [interface.around("a.one")]))

    assert interface.says(engine, page) == "page:a.one(kroma+other)"


def test_a_page_can_come_while_kroma_runs(interface):
    page = interface.plugin("c.page", {"pages/Page.qml": PAGE}).folder / "pages/Page.qml"
    engine = interface.engine()
    assert interface.says(engine) == "kroma"

    engine.stack = InterfaceStack(interface.gui, [])
    engine.addUrlInterceptor(engine.stack)

    assert interface.says(engine, page) == "page:kroma"
