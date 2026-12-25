"""A plugin's own code, running inside Kroma.

Whatever is wrong with one plugin is that plugin's: it is left out whole, with the
reason where Settings can show it, and the plugins beside it and Kroma itself carry
on. What it was given while it ran is taken back when it is switched off.
"""
from __future__ import annotations

import sys
import threading
import time
from types import ModuleType

import pytest
from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtWidgets import QApplication

from app.bootstrap import ServiceRegistry
from app.events.event_bus import EventBus
from app.plugins.inside import InsidePlugins
from app.plugins.launch_guard import LaunchGuard
from app.queue.queue_manager import QueueManager
from tests.conftest import GUI
from tests.fakes.plugin_env import ECHO, PUPPET, all_host, copy_fixture, write_plugin

HERE = "app._tested_here"
BAR = "interface/components/playback/PlayerBar.qml"

GOOD = {
    "inside/__init__.py": """
from PySide6.QtCore import QObject
seen = []
def activate(kroma):
    kroma.on("track.added", seen.append)
    kroma.expose(QObject())
""",
    "inside/hooks.py": """
def around(original, *args):
    return original(*args) + "+good"
""",
}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    """Something of Kroma's to go around, and every plugin's code forgotten after."""
    module = ModuleType(HERE)
    exec("class Thing:\n    def name(self):\n        return 'kroma'\n", vars(module))
    monkeypatch.setitem(sys.modules, HERE, module)
    before = vars(QueueManager)["advance"]
    yield module
    QueueManager.advance = before
    for name in [name for name in sys.modules if name.startswith("inside:")]:
        del sys.modules[name]


NAME = {f"{HERE}:Thing.name": "hooks:around"}


class Kroma:
    """The host, the bus and the plugins inside, as a launch puts them together."""

    def __init__(self, host, player=None):
        self.host = host
        self.bus = EventBus()
        self.registry = ServiceRegistry()
        self.registry.register("event_bus", self.bus)
        self.registry.register("player", player)
        self.crashed = []
        host.plugin_crashed.connect(lambda *what: self.crashed.append(what))
        self.inside = InsidePlugins(host, GUI, LaunchGuard())
        self.inside.prepare()
        self.inside.activate(self.registry)

    def thing(self) -> str:
        return sys.modules[HERE].Thing().name()

    def problem(self, plugin_id: str) -> str:
        return self.host.record(plugin_id).error


@pytest.fixture
def kroma(tmp_path, monkeypatch):
    return lambda player=None, **options: Kroma(all_host(tmp_path, monkeypatch, **options), player)


def code(plugin_id: str) -> ModuleType:
    return sys.modules[f"inside:{plugin_id.replace('.', '/')}"]


def until(done, seconds=10.0):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)
    assert done()


# -- what works --------------------------------------------------------------


def test_the_puppet_wraps_listens_and_is_exposed(tmp_path, kroma):
    copy_fixture(tmp_path, "puppet")
    running = kroma()
    puppet = running.inside.part(PUPPET)

    QueueManager().advance()
    running.bus.emit("track.added", object())

    assert puppet.property("beats") == 2 and running.problem(PUPPET) == ""


def test_two_plugins_each_run_their_own_hooks(tmp_path, kroma):
    for name in ("one", "two"):
        write_plugin(tmp_path, f"test.{name}", {
            "inside/__init__.py": "from . import hooks\n",
            "inside/hooks.py": f"def around(original, *a):\n    return original(*a) + '+{name}'\n",
        }, functions=NAME)

    assert kroma().thing() == "kroma+one+two"           # by id: the last is around the first
    assert code("test.one").hooks is not code("test.two").hooks


def test_a_plugin_reads_its_settings_and_hears_of_a_change(tmp_path, kroma):
    copy_fixture(tmp_path, "puppet")
    write_plugin(tmp_path, "test.other", {"inside/__init__.py": """
heard = []
def activate(kroma):
    global settings
    settings = kroma.settings
    settings.changed.connect(lambda: heard.append(settings.get("size")))
"""}, contributes={"settings": {"size": {"type": "int", "label": "Size", "default": 3}}})
    running = kroma()
    other = code("test.other")

    assert other.settings.get("size") == 3 and other.settings.get("none", "x") == "x"
    running.host.set_setting(PUPPET, "size", 40)
    running.host.set_setting("test.other", "size", 5)
    assert other.heard == [5]


def test_it_reaches_kromas_services_and_its_own_folder(tmp_path, kroma):
    write_plugin(tmp_path, "test.one", {"inside/__init__.py": "def activate(k):\n    global kroma\n    kroma = k\n"})
    running = kroma()
    mine = code("test.one").kroma

    assert mine.service("event_bus") is running.bus
    with pytest.raises(LookupError, match="no_such"):
        mine.service("no_such")
    assert mine.data_dir.is_dir() and mine.data_dir.name == "test.one"
    assert mine.log.name == "plugin.test.one"


# -- what does not -----------------------------------------------------------


@pytest.mark.parametrize("files, functions, reason", [
    ({"inside/__init__.py": "import no_such_module\n"}, {}, "no_such_module"),
    ({"inside/__init__.py": "def activate(:\n"}, {}, "SyntaxError"),
    ({"inside/__init__.py": "import sys\nsys.exit(1)\n"}, {}, "SystemExit"),
    ({"inside/__init__.py": """
def activate(kroma):
    from PySide6.QtCore import QObject
    from . import seen
    kroma.on("track.added", seen.append)
    kroma.expose(QObject())
    raise KeyError("half way")
seen = []
"""}, {}, "half way"),
    ({}, {f"{HERE}:Thing.gone": "hooks:around"}, "Thing.gone"),
    ({}, {f"{HERE}:Thing.name": "hooks:gone"}, "hooks:gone"),
    ({BAR.replace("PlayerBar", "Renamed"): "import QtQuick\nItem { }"}, {}, "Renamed.qml"),
])
def test_one_that_does_not_fit_is_left_out_whole(tmp_path, kroma, files, functions, reason):
    # Around the same function as the good one, before whatever is wrong with it.
    write_plugin(tmp_path, "test.bad", {
        "inside/__init__.py": "",
        "inside/hooks.py": "def around(original, *a):\n    return original(*a) + '+bad'\n",
        BAR: "import QtQuick\nItem { }", **files,
    }, functions={**NAME, **functions})
    write_plugin(tmp_path, "test.good", GOOD, functions=NAME)

    running = kroma()
    running.bus.emit("track.added", "a track")

    assert reason in running.problem("test.bad")
    assert not running.host.usable("test.bad") and running.inside.part("test.bad") is None
    assert running.thing() == "kroma+good" and code("test.good").seen == ["a track"]
    bad = sys.modules.get("inside:test/bad")
    assert not getattr(bad, "seen", None)
    assert [layer.plugin_id for layer in running.inside.layers] == []
    assert running.problem("test.good") == "" and running.inside.part("test.good") is not None


def test_the_reason_stays_for_the_session(tmp_path, kroma):
    write_plugin(tmp_path, "test.bad", {"inside/__init__.py": "raise OSError('no luck')\n"})
    running = kroma()

    running.host.discover()

    assert "no luck" in running.problem("test.bad")
    assert "no luck" in running.host.set_enabled("test.bad", True)


@pytest.mark.parametrize("why", ["off", "terms", "safe mode"])
def test_one_that_is_not_on_is_never_run(tmp_path, monkeypatch, kroma, why):
    root = write_plugin(tmp_path, "test.one", {
        "inside/__init__.py": "", "terms.md": "Agree", BAR: "import QtQuick\nItem { }",
    }, consent="terms.md")
    if why == "terms":
        from app.settings.store import SettingsStore
        store = SettingsStore({}, {})
        all_host(tmp_path, monkeypatch, store=store)
        (root / "terms.md").write_text("Agree to more", encoding="utf-8")
        running = kroma(store=store, off=("test.one",))
        assert running.host.is_enabled("test.one")
    else:
        running = kroma(**({"safe_mode": True} if why == "safe mode" else {"off": ("test.one",)}))

    assert "inside:test/one" not in sys.modules and running.inside.layers == []


# -- while it runs -----------------------------------------------------------


FAILS = {
    "inside/__init__.py": """
heard = []
def activate(kroma):
    def listen(track):
        heard.append(track)
        raise KeyError("in a listener")
    kroma.on("track.added", listen)
""",
    "inside/hooks.py": "def around(original, *a):\n    raise KeyError('in a hook')\n",
}


def test_after_three_errors_it_is_switched_off(qt_app, tmp_path, kroma):
    write_plugin(tmp_path, "test.fails", FAILS, functions=NAME)
    running = kroma()

    running.bus.emit("track.added", 1)
    assert running.thing() == running.thing() == "kroma"
    assert running.thing() == "kroma"                   # one more than it takes
    until(lambda: running.crashed)
    running.bus.emit("track.added", 2)
    QApplication.processEvents()

    assert [plugin_id for plugin_id, _ in running.crashed] == ["test.fails"]
    assert "in a hook" in running.crashed[0][1] and "in a hook" in running.problem("test.fails")
    assert code("test.fails").heard == [1]


def test_errors_on_another_thread_count_too(qt_app, tmp_path, kroma):
    write_plugin(tmp_path, "test.fails", FAILS, functions=NAME)
    running = kroma()
    said_on = []
    running.inside.changed.connect(lambda: said_on.append(threading.current_thread()))

    worker = threading.Thread(target=lambda: [running.thing() for _ in range(5)])
    worker.start()
    worker.join()
    until(lambda: running.crashed)

    assert len(running.crashed) == 1
    assert set(said_on) == {threading.main_thread()}


def test_an_event_from_another_thread_is_heard_on_the_main_one(qt_app, tmp_path, kroma):
    write_plugin(tmp_path, "test.one", {"inside/__init__.py": """
import threading
heard = []
def activate(kroma):
    kroma.on("track.added", lambda track: heard.append((track, threading.current_thread())))
"""})
    running = kroma()

    worker = threading.Thread(target=lambda: running.bus.emit("track.added", 7))
    worker.start()
    worker.join()
    until(lambda: code("test.one").heard)

    assert code("test.one").heard == [(7, threading.main_thread())]


def test_switched_off_nothing_of_it_is_left(tmp_path, kroma):
    write_plugin(tmp_path, "test.good", GOOD, functions=NAME)
    running = kroma()
    assert running.thing() == "kroma+good"

    running.inside.switch_off("test.good", "")
    running.bus.emit("track.added", "a track")

    assert running.thing() == "kroma" and code("test.good").seen == []
    assert running.inside.part("test.good") is None
    assert running.bus._subscribers["track.added"] == []
    assert running.problem("test.good") == ""           # nothing is wrong with it


def test_what_it_did_itself_is_its_own_to_undo(tmp_path, kroma):
    """Going off and on again must not leave it listening, or have it listen twice."""
    write_plugin(tmp_path, "test.ear", {"inside/__init__.py": """
heard = []
def hear(value):
    heard.append(value)
def activate(kroma):
    def broken():
        raise ValueError("no")
    kroma.on_off(broken)
    signal = kroma.service("player").moved
    signal.connect(hear)
    kroma.on_off(lambda: signal.disconnect(hear))
"""})

    class Player(QObject):
        moved = Signal(int)

    player = Player()
    running = kroma(player=player)
    player.moved.emit(1)
    running.host.set_enabled("test.ear", False)
    player.moved.emit(2)
    running.host.set_enabled("test.ear", True)
    player.moved.emit(3)
    running.inside.shutdown()
    player.moved.emit(4)

    assert code("test.ear").heard == [1, 3] and running.problem("test.ear") == ""


# -- its background part -----------------------------------------------------


@pytest.fixture
def asking(qt_app, tmp_path, kroma):
    """The echo plugin with a part inside that asks its own process."""
    root = copy_fixture(tmp_path, "echo")
    (root / "inside").mkdir()
    (root / "inside" / "__init__.py").write_text("""
import threading
answers = []
def activate(kroma):
    global ask
    def ask(method, params=None):
        kroma.call(method, params, lambda result, error: answers.append(
            (result, error, threading.current_thread())))
""", encoding="utf-8")
    running = kroma()
    yield running
    running.host.shutdown()


def test_asking_it_does_not_hold_up_the_window(asking):
    echo = code(ECHO)
    started = time.monotonic()
    echo.ask("sleep", {"seconds": 0.5})
    assert time.monotonic() - started < 0.2 and echo.answers == []

    until(lambda: echo.answers)

    assert echo.answers == [({"slept": True}, "", threading.main_thread())]


def test_what_went_wrong_there_is_said(asking):
    echo = code(ECHO)
    echo.ask("no_such_method")
    until(lambda: echo.answers)
    result, error, _thread = echo.answers[0]

    assert result is None and "no_such_method" in error


def test_an_answer_after_it_is_off_goes_nowhere(asking):
    echo = code(ECHO)
    echo.ask("sleep", {"seconds": 0.3})
    asking.inside.switch_off(ECHO, "")
    end = time.monotonic() + 0.8
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)

    assert echo.answers == []


# -- what QML gets -----------------------------------------------------------


def test_qml_gets_the_object_and_keeps_its_hands_off_it(qt_app, tmp_path, kroma):
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    from app.plugins.providers import ProviderRegistry
    from app.settings.store import SettingsStore
    from app.viewmodels.plugins_view_model import PluginsViewModel

    copy_fixture(tmp_path, "puppet")
    running = kroma()
    vm = PluginsViewModel(running.host, ProviderRegistry(running.host), SettingsStore({}, {}),
                          inside=running.inside)
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("pluginsVM", vm)
    component = QQmlComponent(engine)
    component.setData(b"""import QtQml
        QtObject {
            readonly property QtObject part: pluginsVM.part("test.puppet")
            readonly property int beats: part.beats
            readonly property bool other: pluginsVM.part("test.none") === null
        }""", "")
    made = component.create()
    assert made is not None, component.errorString()

    running.inside.part(PUPPET).jump()
    assert (made.property("beats"), made.property("other")) == (1, True)
    for gone in (made, engine):
        gone.deleteLater()
        QApplication.sendPostedEvents(gone, QEvent.Type.DeferredDelete)

    assert running.inside.part(PUPPET).property("beats") == 1


def test_a_crash_says_whether_it_starts_again(tmp_path, kroma):
    from app.settings.store import SettingsStore
    from app.viewmodels.plugins_view_model import PluginsViewModel

    write_plugin(tmp_path, "test.good", GOOD, functions=NAME)
    running = kroma()
    vm = PluginsViewModel(running.host, None, SettingsStore({}, {}), inside=running.inside)
    said = []
    vm.plugin_crashed.connect(lambda *what: said.append(what))

    running.host.plugin_crashed.emit("test.good", "its process stopped")
    running.host.set_problem("test.good", "three errors")
    running.host.plugin_crashed.emit("test.good", "three errors")

    assert said == [("Test.Good", "its process stopped", True), ("Test.Good", "three errors", False)]


def test_closing_kroma_ends_what_a_plugin_waits_for(asking):
    code(ECHO).ask("sleep", {"seconds": 60})
    until(lambda: asking.host.running(ECHO))

    asking.host.shutdown()
    asking.inside.shutdown()

    assert asking.inside._pool.activeThreadCount() == 0
