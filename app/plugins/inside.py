"""The plugins that run inside Kroma.

A plugin with an ``inside/`` folder has code that Kroma imports, and one with an
``interface/`` folder has files that take the place of Kroma's. Both happen once, at
launch, in three steps. :meth:`InsidePlugins.prepare` comes before the services are
built, because a signal that is connected earlier keeps calling the function a plugin
wanted to go around. :meth:`InsidePlugins.activate` comes after, when there is
something to give a plugin, and :meth:`InsidePlugins.attach` before the window loads.

**A plugin that fails is left out whole**, with the reason as its problem in the host.
Half of one would be worse than none: buttons without the code behind them. And one
that keeps failing while Kroma runs is switched off, however little each error did.
What cannot be caught, a crash or a hang, is what :class:`LaunchGuard` is for.

**After the launch, a change waits for the next one if it has to.** What was loaded is
known here, so nobody has to say so: see :meth:`InsidePlugins.pending`. A plugin with
nothing but code in ``inside/`` never waits to go on or off.

Plugins go in order of id, so the last one is around the others.
"""
from __future__ import annotations

import importlib
import importlib.util
import logging
import sys
import threading
import weakref
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List, Mapping, Optional

from PySide6.QtCore import QCoreApplication, QObject, Qt, QThreadPool, QTimer, QUrl, Signal, Slot
from PySide6.QtQml import QQmlComponent, QQmlEngine

from app.plugins import installer
from app.plugins.functions import MissingFunction, Wrapped, wrap
from app.plugins.host import PluginHost, PluginRecord
from app.plugins.interface import InterfaceStack, Layer, missing_files
from app.plugins.kroma_object import Kroma
from app.plugins.launch_guard import LaunchGuard
from app.plugins.manifest import PluginManifest
from app.plugins.parts import INSIDE_DIRNAME, needs_restart

logger = logging.getLogger(__name__)

#: Errors in one session that switch a plugin off.
ERROR_LIMIT = 3

#: How long the window has to be up for the launch to count as a good one.
GOOD_AFTER_MS = 5000

# What a plugin's code may do wrong. `sys.exit()` in one must not end Kroma.
_FAILURES = (Exception, SystemExit)


class _DoesNotFit(Exception):
    """This plugin was not made for this Kroma. The text is for the user."""


@dataclass(eq=False)
class Running:
    """One plugin inside Kroma, and what it was given."""

    manifest: PluginManifest
    layer: Optional[Layer] = None
    code: Optional[ModuleType] = None
    wrapped: List[Wrapped] = field(default_factory=list)
    #: What takes back the rest: listeners, and the like.
    undo: List[Callable[[], None]] = field(default_factory=list)
    exposed: Optional[QObject] = None
    #: What its code is given, and the functions behind its menu commands, by action id.
    kroma: Optional[Kroma] = None
    actions: Dict[str, Callable] = field(default_factory=dict)
    #: Waiting for the window.
    for_window: List[Callable[[QObject], None]] = field(default_factory=list)
    errors: int = 0
    on: bool = True


class InsidePlugins(QObject):
    """Loads them, gives them what they ask for, and switches them off. Main thread."""

    #: One was switched off, or they are no longer held back.
    changed = Signal()
    # Something to do on the main thread, from whichever one it came up on.
    _soon = Signal(object)

    def __init__(self, host: PluginHost, gui: Path, guard: LaunchGuard) -> None:
        super().__init__()
        self.host = host
        #: The plugins left out because the last launch with them never finished.
        self.held_back: List[str] = []
        self._gui = Path(gui)
        self._guard = guard
        # Not held, or it would outlive the window when Kroma quits.
        self._engine: Callable[[], Optional[QQmlEngine]] = lambda: None
        self._stack: Optional[InterfaceStack] = None
        self._window: Optional[QObject] = None
        self._running: Dict[str, Running] = {}
        # Every plugin whose files were loaded, or tried, since Kroma started, with its
        # code. Its folder must not change before the next launch.
        self._loaded: Dict[str, Optional[ModuleType]] = {}
        self._registry: Any = None
        self._lock = threading.Lock()
        self._pool = QThreadPool(self)
        self._soon.connect(self._now, Qt.ConnectionType.QueuedConnection)

    # ==================================================================
    # At launch
    # ==================================================================

    def prepare(self) -> None:
        """Import their code and go around the functions they name. Before the services."""
        if self.host.safe_mode:
            return
        records = [self.host.record(manifest.id) for manifest in self.host.active()]
        # Pages too: one that was open is in the saved panels, and so in every launch.
        ids = [r.id for r in records if r.parts.inside or r.parts.interface or r.manifest.pages]
        failed = self._guard.failed()
        if failed:
            self.held_back = [plugin_id for plugin_id in failed if plugin_id in ids]
            if self.held_back:
                logger.warning("The last launch never finished. Left out: %s", ", ".join(ids))
                return
            self._guard.forget()                # they have been turned off since
        if ids:
            self._guard.begin(ids)
        for record in records:
            if record.parts.inside or record.parts.interface:
                self._try(self._prepare, Running(record.manifest), record)

    def _try(self, step: Callable, running: Running, *args) -> None:
        """Take one plugin a step further, or leave it out whole."""
        self._running[running.manifest.id] = running
        try:
            step(running, *args)
        except _FAILURES as error:
            plugin_id = running.manifest.id
            logging.getLogger(f"plugin.{plugin_id}").error("Not loaded", exc_info=error)
            self.switch_off(plugin_id, _why(error))

    def _prepare(self, running: Running, record: PluginRecord) -> None:
        manifest = running.manifest
        self._loaded[manifest.id] = None
        if record.parts.interface:
            layer = Layer(manifest.id, Path(record.path), frozenset(record.parts.interface))
            gone = missing_files(self._gui, layer)
            if gone:
                raise _DoesNotFit(
                    f"It changes {', '.join(gone)}, which is not in this version of Kroma")
            running.layer = layer
        if record.parts.inside:
            running.code = _import(manifest.id, Path(record.path) / INSIDE_DIRNAME)
            self._loaded[manifest.id] = running.code
        for target, hook in manifest.functions.items():
            running.wrapped.append(wrap(
                target, _hook(running.code, hook),
                lambda error, plugin_id=manifest.id: self.report(plugin_id, error),
            ))

    def activate(self, registry: Any) -> None:
        """Call each plugin's ``activate``. After the services, before the window."""
        self._registry = registry
        for running in list(self._running.values()):
            self._try(self._activate, running)
        self.host.plugins_changed.connect(self._follow)
        self._follow()

    def _activate(self, running: Running) -> None:
        if running.code is None:
            return
        plugin_id = running.manifest.id
        kroma = running.kroma = Kroma(self, running, self._registry)

        def changed(changed_id: str) -> None:
            if changed_id == plugin_id:
                kroma.settings.changed.emit()

        self.host.settings_changed.connect(changed)
        running.undo.append(lambda: self.host.settings_changed.disconnect(changed))
        running.actions = {action.id: _hook(running.code, action.run)
                           for action in running.manifest.actions if action.run}
        activate = getattr(running.code, "activate", None)
        if activate is not None:
            activate(kroma)

    # ==================================================================
    # On and off while Kroma runs
    # ==================================================================

    def loaded(self, plugin_id: str) -> bool:
        """Whether its files are in use, so that they can only change at the next launch."""
        return plugin_id in self._loaded

    def page_opened(self, plugin_id: str, url: str) -> None:
        """One of its pages is about to be shown. Qt keeps that file, also once it is gone.

        It is loaded here first, because Qt loads on a thread of its own, and that asks the
        stack below, which is Python. The window may be drawing this page while Python waits
        for it, as it does when a row is inserted. Then each would wait for the other for
        good, where a load that starts from here lets the thread in.
        """
        self._loaded.setdefault(plugin_id, None)
        engine = self._engine()
        if engine is not None:
            QQmlComponent(engine, QUrl(url))            # and it is in the engine's cache

    def _waits(self, record: PluginRecord) -> bool:
        """Whether it goes on and off at a launch only.

        After a launch that never finished that is every plugin inside Kroma, or one
        of those that were left out would be back before the user has said so.
        """
        return needs_restart(record.manifest, record.parts) or (
            bool(self.held_back) and bool(record.parts.inside or record.manifest.pages))

    def pending(self, plugin_id: str) -> str:
        """What the next launch does to it: "on", "off", "update", "remove" or ""."""
        change = installer.pending(plugin_id)
        record = self.host.record(plugin_id)
        if (change or plugin_id in self.held_back or record is None
                or record.manifest is None or not self._waits(record)):
            return change
        if plugin_id in self._running:
            return "" if self.host.is_enabled(plugin_id) else "off"
        return "on" if self.host.wanted(plugin_id) else ""

    @Slot()
    def _follow(self) -> None:
        """Do what the switches say, or hold a plugin as it is until the next launch."""
        for record in self.host.records():
            if record.manifest is None:
                continue
            running, wanted = record.id in self._running, self.host.wanted(record.id)
            if self._waits(record):
                self.host.hold(record.id, running if running != wanted else None)
                continue
            self.host.hold(record.id, None)
            if running and not wanted and not record.error:
                self.switch_off(record.id, "")
            elif wanted and not running and record.parts.inside:
                self._start(record)

    def _start(self, record: PluginRecord) -> None:
        """Turn on one that has nothing but code. Python only loads that once."""
        running = Running(record.manifest, code=self._loaded.get(record.id))
        if running.code is None:
            self._try(self._prepare, running, record)
        if running.on:
            self._try(self._activate, running)

    def try_again(self) -> None:
        """Have the next launch run the plugins that this one left out."""
        self._guard.forget()

    def turn_off_held_back(self) -> None:
        """Turn off the plugins that this launch left out."""
        for plugin_id in self.held_back:
            self.host.set_enabled(plugin_id, False)
        self.held_back = []
        self._guard.forget()
        self._follow()
        self.changed.emit()

    # ==================================================================
    # The window
    # ==================================================================

    def attach(self, engine: QQmlEngine) -> None:
        """Put the plugins' interface files in place. After the engine's import paths are set."""
        self._engine = weakref.ref(engine)
        if self.layers:
            self._stack = InterfaceStack(self._gui, self.layers)
            engine.addUrlInterceptor(self._stack)
            for plugin_id, reason in self._stack.check(engine).items():
                self.switch_off(plugin_id, reason)
            if not self.layers:
                self._detach(engine)
        self.serve_pages()

    def _detach(self, engine: QQmlEngine) -> None:
        engine.removeUrlInterceptor(self._stack)
        engine.clearComponentCache()
        self._stack = None

    def serve_pages(self) -> None:
        """Have ``@kroma/`` answered, if there is a page that may ask for it.

        Before such a page is loaded, and as good on an engine that runs already.
        """
        engine = self._engine()
        if self._stack is None and engine is not None and any(m.pages for m in self.host.active()):
            self._stack = InterfaceStack(self._gui, ())
            engine.addUrlInterceptor(self._stack)

    def window_failed(self, engine: QQmlEngine) -> bool:
        """The window did not load. True if it may without the files of plugins.

        With the same engine, since a second one would find the image providers gone.
        """
        if not self.layers:
            return False
        for layer in self.layers:
            self.switch_off(layer.plugin_id, "Kroma's window did not open with it")
        self._detach(engine)
        self.serve_pages()
        return True

    def window_ready(self, window: QObject) -> None:
        """The window is up: hand it out, and count the launch as good a little later."""
        self._window = window
        for running in list(self._running.values()):
            for function in running.for_window:
                self._run(running, function, window)
            running.for_window.clear()
        QTimer.singleShot(GOOD_AFTER_MS, self, self._guard.good)
        QCoreApplication.instance().aboutToQuit.connect(self._guard.good)

    def shutdown(self) -> None:
        """Kroma is closing: nothing more reaches a plugin. After the host's own shutdown,
        which fails every call that is still waiting for an answer."""
        for running in self._running.values():
            self._take_back(running)
        self._pool.waitForDone(2000)

    @property
    def layers(self) -> List[Layer]:
        """The files that take the place of Kroma's, lowest first."""
        return [r.layer for r in self._running.values() if r.layer is not None]

    # ==================================================================
    # What a plugin asks for
    # ==================================================================

    def part(self, plugin_id: str) -> Optional[QObject]:
        """What the plugin made reachable from its QML."""
        running = self._running.get(plugin_id)
        return running.exposed if running else None

    def on_off(self, running: Running, function: Callable[[], None]) -> None:
        def off() -> None:
            try:
                function()
            except _FAILURES as error:          # it is going already, so this is for the log
                logging.getLogger(f"plugin.{running.manifest.id}").error(
                    "Failed while it was turned off", exc_info=error)

        running.undo.append(off)

    def expose(self, running: Running, obj: QObject) -> None:
        # Otherwise QML takes an object without a parent for its own, and deletes it.
        QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
        running.exposed = obj

    def listen(self, running: Running, bus: Any, event: str, function: Callable) -> None:
        def heard(*args, **kwargs) -> None:
            self._on_main_thread(lambda: self._run(running, function, *args, **kwargs))

        bus.subscribe(event, heard)
        running.undo.append(lambda: bus.unsubscribe(event, heard))

    def ask(self, running: Running, method: str, params: Optional[Mapping[str, Any]],
            done: Optional[Callable[[Any, str], None]]) -> None:
        plugin_id = running.manifest.id

        def work() -> None:
            result, error = None, ""
            try:
                # For as long as it takes: it is the plugin's own work, and it knows.
                result = self.host.call(plugin_id, method, params, timeout=None)
            except Exception as exc:  # noqa: BLE001 - every failure is the answer
                error = str(exc) or type(exc).__name__
                logging.getLogger(f"plugin.{plugin_id}").warning("%s: %s", method, error)
            if done is not None:
                self._soon.emit(lambda: self._run(running, done, result, error))

        self._pool.start(work)

    def run_action(self, action_id: str, item: Mapping[str, Any]) -> None:
        """The user chose this command for *item*."""
        for running in list(self._running.values()):
            if action_id in running.actions:
                self._run(running, running.actions[action_id], running.kroma, dict(item))

    def on_window(self, running: Running, function: Callable[[QObject], None]) -> None:
        if self._window is not None:
            self._run(running, function, self._window)
        else:
            running.for_window.append(function)

    # ==================================================================
    # When something goes wrong
    # ==================================================================

    def _run(self, running: Running, function: Callable, *args, **kwargs) -> None:
        """Call something of a plugin's, unless it is off by now."""
        if not running.on:
            return
        try:
            function(*args, **kwargs)
        except _FAILURES as error:
            self.report(running.manifest.id, error)

    def report(self, plugin_id: str, error: BaseException) -> None:
        """Something of this plugin's went wrong. From any thread."""
        logging.getLogger(f"plugin.{plugin_id}").error("Failed", exc_info=error)
        running = self._running.get(plugin_id)
        if running is None:
            return
        with self._lock:
            running.errors += 1
            enough = running.errors == ERROR_LIMIT
        if enough:
            self._soon.emit(lambda: self._stop(running, _why(error)))

    def _stop(self, running: Running, why: str) -> None:
        """Stop a plugin that keeps failing. What it draws stays, and so does its object."""
        reason = f"It failed {ERROR_LIMIT} times. {why}"
        self._take_back(running)
        self.host.set_problem(running.manifest.id, reason)
        self.host.plugin_crashed.emit(running.manifest.id, reason)
        self.changed.emit()

    def switch_off(self, plugin_id: str, reason: str) -> None:
        """Take back everything a plugin was given. *reason*, if something is wrong with it."""
        running = self._running.pop(plugin_id, None)
        if running is not None:
            self._take_back(running)
            running.exposed = None
        if reason:
            self.host.set_problem(plugin_id, reason)
        self.changed.emit()

    @staticmethod
    def _take_back(running: Running) -> None:
        running.on = False
        for wrapped in running.wrapped:
            wrapped.enabled = False
        for undo in running.undo:
            undo()
        running.undo.clear()
        running.for_window.clear()

    # ==================================================================
    # Threads
    # ==================================================================

    def _on_main_thread(self, work: Callable[[], None]) -> None:
        if threading.current_thread() is threading.main_thread():
            work()
        else:
            self._soon.emit(work)

    def _now(self, work: Callable[[], None]) -> None:
        work()


def _import(plugin_id: str, folder: Path) -> ModuleType:
    """The package in *folder*, under a name no other plugin has.

    Two plugins may both have an ``inside/hooks.py``. A dot in the name would make a
    package of the part before it.
    """
    name = f"inside:{plugin_id.replace('.', '/')}"
    first = next(f for f in (folder / "__init__.py", folder / "__init__.pyc") if f.is_file())
    spec = importlib.util.spec_from_file_location(
        name, first, submodule_search_locations=[str(folder)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _hook(code: ModuleType, hook: str) -> Callable:
    """The function that ``hooks:advance`` names, in the plugin's own code."""
    module, _, name = hook.partition(":")
    found = getattr(importlib.import_module(f"{code.__name__}.{module}"), name, None)
    if not callable(found):
        raise _DoesNotFit(f"There is no function {hook} in its own code")
    return found


def _why(error: BaseException) -> str:
    """*error* for the user: what Kroma found, or what Python said."""
    if isinstance(error, (_DoesNotFit, MissingFunction)):
        return str(error)
    return f"{type(error).__name__}: {error}"
