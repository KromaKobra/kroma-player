"""Going around one of Kroma's functions, and what is left when that fails.

A hook gets the original and decides what happens. Whatever it does wrong, the
caller must get what Kroma would have given it, and the original must never run
twice: it may have advanced a queue or written to the library.
"""
from __future__ import annotations

import sys
from types import ModuleType

import pytest
from PySide6.QtCore import Property, QObject, Signal, Slot

from app.plugins.functions import MissingFunction, wrap

HERE = "app._wrapped_here"


@pytest.fixture
def errors():
    return []


@pytest.fixture
def module(monkeypatch):
    """A module of Kroma's own, made for the test."""
    made = ModuleType(HERE)
    monkeypatch.setitem(sys.modules, HERE, made)
    return made


@pytest.fixture
def around(module, errors):
    """Puts a class or a function in the module, and wraps one name in it."""
    def go(owner, hook, name=""):
        setattr(module, owner.__name__, owner)
        return wrap(f"{HERE}:{owner.__name__}{name and '.'}{name}", hook, errors.append)
    return go


def doubled(original, *args, **kwargs):
    return original(*args, **kwargs) * 2


class Base:
    def number(self):
        return 1


# -- every kind of function --------------------------------------------------


def test_a_method(around):
    class Thing(Base):
        def number(self, by=1):
            """Says a number."""
            return by

    made_before = Thing()
    around(Thing, doubled, "number")

    assert made_before.number(3) == made_before.number(by=3) == 6
    assert (Thing.number.__name__, Thing.number.__doc__) == ("number", "Says a number.")


def test_a_method_from_a_base_class_is_wrapped_on_the_class_named(around):
    class Thing(Base):
        pass

    wrapped = around(Thing, doubled, "number")
    assert (Thing().number(), Base().number()) == (2, 1)

    wrapped.undo()
    assert Thing().number() == 1 and "number" not in vars(Thing)


def test_methods_of_the_class_and_of_none(around):
    class Thing:
        unit = 2

        @classmethod
        def of_class(cls, by):
            return cls.unit * by

        @staticmethod
        def of_none(by):
            return by

    around(Thing, doubled, "of_class")
    around(Thing, doubled, "of_none")

    assert Thing.of_class(3) == Thing().of_class(3) == 12
    assert Thing.of_none(3) == Thing().of_none(3) == 6


def test_a_property_keeps_its_setter(around):
    class Thing:
        _size = 1

        @property
        def size(self):
            return self._size

        @size.setter
        def size(self, value):
            self._size = value

    around(Thing, doubled, "size")
    thing = Thing()
    thing.size = 4

    assert thing.size == 8


class Counter(QObject):
    """What a view model looks like to QML."""

    changed = Signal()
    moved = Signal(int, str)

    def __init__(self):
        super().__init__()
        self._count = 1
        self.calls = []

    def _get(self):
        return self._count

    def _set(self, value):
        self._count = value
        self.changed.emit()

    count = Property(int, _get, _set, notify=changed)

    @Slot(int, result=int)
    def plus(self, by):
        return self._count + by

    def refresh(self):
        self.calls.append("refresh")

    def note(self, index, why="", *, loud=False):
        self.calls.append((index, why, loud))


@pytest.fixture
def counter(monkeypatch):
    """The class with every change to it undone, since the meta object is shared."""
    before = {name: vars(Counter)[name] for name in ("count", "plus", "refresh", "note")}
    yield Counter
    for name, value in before.items():
        setattr(Counter, name, value)


def test_a_qt_property_stays_writable_and_still_says_when_it_changed(around, counter):
    made_before = counter()
    heard = []
    made_before.changed.connect(lambda: heard.append(made_before.count))

    around(counter, doubled, "count")
    assert made_before.property("count") == 2
    assert made_before.setProperty("count", 5)

    assert made_before.count == 10 and heard == [10]
    meta = made_before.metaObject()
    assert meta.property(meta.indexOfProperty("count")).hasNotifySignal()


@pytest.mark.parametrize("name, heard", [("refresh", ["refresh"]), ("note", [(3, "x", False)])])
def test_a_signal_gives_it_no_more_than_the_original_takes(around, counter, errors, name, heard):
    around(counter, lambda original, *args: original(*args), name)
    around(counter, lambda original, *args: original(*args), name)      # a second plugin
    one = counter()
    one.moved.connect(getattr(one, name))

    one.moved.emit(3, "x")

    assert one.calls == heard and errors == []


def test_qml_uses_what_is_around_a_slot_and_a_property(qt_app, around, counter):
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    made_before = counter()
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("counter", made_before)
    component = QQmlComponent(engine)
    component.setData(b"""import QtQml
        QtObject { readonly property int count: counter.count; property int sum: counter.plus(3) }
    """, "")
    around(counter, doubled, "count")
    around(counter, doubled, "plus")
    made = component.create()
    assert made is not None, component.errorString()

    assert (made.property("count"), made.property("sum")) == (2, 8)
    made_before.count = 6
    assert made.property("count") == 12


def test_a_module_function_is_replaced_wherever_it_was_imported(module, errors, monkeypatch):
    def shard(by):
        return by

    importer, stranger = ModuleType("app._importer"), ModuleType("other._importer")
    monkeypatch.setitem(sys.modules, importer.__name__, importer)
    monkeypatch.setitem(sys.modules, stranger.__name__, stranger)
    module.shard = importer.renamed = stranger.shard = shard

    wrapped = wrap(f"{HERE}:shard", doubled, errors.append)
    assert (module.shard(1), importer.renamed(1), stranger.shard(1)) == (2, 2, 1)

    wrapped.undo()
    assert module.shard is shard and importer.renamed is shard


# -- off, and not there ------------------------------------------------------


def test_switched_off_only_the_original_runs(around):
    wrapped = around(type("Thing", (Base,), {}), doubled, "number")
    thing = sys.modules[HERE].Thing()

    wrapped.enabled = False
    assert thing.number() == 1
    wrapped.enabled = True
    assert thing.number() == 2


@pytest.mark.parametrize("target", [
    "app.queue.queue_manager:QueueManager.no_such",
    "app.queue.queue_manager:NoSuch.advance",
    "app.queue.queue_manager:no_such",
    "app.queue.no_such:QueueManager.advance",
])
def test_what_is_not_there_is_named(target):
    with pytest.raises(MissingFunction) as missing:
        wrap(target, doubled, pytest.fail)

    assert target in str(missing.value)


def test_what_is_no_function_is_named():
    from app.queue import queue_manager

    before = queue_manager.QueueManager
    with pytest.raises(MissingFunction, match="QueueManager"):
        wrap("app.queue.queue_manager:QueueManager", doubled, pytest.fail)

    assert queue_manager.QueueManager is before


# -- when it fails -----------------------------------------------------------


@pytest.fixture
def original(module):
    """A function that says each time it ran."""
    calls = []

    def original(value="mine"):
        calls.append("original")
        if isinstance(value, Exception):
            raise value
        return value

    original.calls = calls
    module.original = original
    return original


def test_a_hook_that_fails_first_still_gives_the_originals_result(module, original, errors):
    def fails(original, *args):
        raise KeyError("first")

    wrap(f"{HERE}:original", fails, errors.append)

    assert module.original() == "mine" and original.calls == ["original"]
    assert [repr(e) for e in errors] == ["KeyError('first')"]


def test_a_hook_that_fails_after_the_original_does_not_run_it_again(module, original, errors):
    def fails(original, *args):
        original("changed")
        raise KeyError("after")

    wrap(f"{HERE}:original", fails, errors.append)

    assert module.original() == "changed" and original.calls == ["original"]
    assert len(errors) == 1


def test_an_error_of_the_originals_own_reaches_the_caller_and_is_not_reported(
        module, original, errors):
    wrap(f"{HERE}:original", lambda original, *args: original(*args), errors.append)

    with pytest.raises(ValueError, match="its own"):
        module.original(ValueError("its own"))

    assert original.calls == ["original"] and errors == []


def test_a_hook_that_fails_over_the_originals_error_does_not_hide_it(module, original, errors):
    def fails(original, *args):
        try:
            return original(*args)
        except ValueError:
            raise KeyError("while handling") from None

    wrap(f"{HERE}:original", fails, errors.append)

    with pytest.raises(ValueError, match="its own"):
        module.original(ValueError("its own"))
    assert original.calls == ["original"] and len(errors) == 1


def test_two_plugins_on_one_function_and_the_upper_one_fails(module, original, errors):
    def lower(original, *args):
        calls.append("lower")
        return original(*args) + "+lower"

    def upper(original, *args):
        raise KeyError("upper")

    calls = original.calls
    wrap(f"{HERE}:original", lower, errors.append)
    wrap(f"{HERE}:original", upper, errors.append)

    assert module.original() == "mine+lower"
    assert calls == ["lower", "original"] and len(errors) == 1
