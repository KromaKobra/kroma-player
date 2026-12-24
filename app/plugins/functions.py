"""Going around one of Kroma's functions.

A plugin names a function and gives a hook, which gets the original and decides what
happens: before it, after it, or instead of it. The original always stays underneath,
and whatever the hook does wrong the caller gets what Kroma would have given it.

A function has to be wrapped before Kroma builds its services. A signal that was
connected earlier keeps calling the old one.
"""
from __future__ import annotations

import functools
import importlib
import inspect
import sys
from types import FunctionType
from typing import Any, Callable, List, Optional, Tuple

from PySide6.QtCore import Property


class MissingFunction(Exception):
    """This Kroma has no such function. Its text names the function."""


class Wrapped:
    """One function a plugin goes around. Off, only the original runs."""

    def __init__(self) -> None:
        self.enabled = True
        self._undo: List[Tuple[Any, str, Any]] = []

    def undo(self) -> None:
        """Put the original back. For tests: the application only switches off."""
        for owner, name, before in self._undo:
            if before is None:
                delattr(owner, name)
            else:
                setattr(owner, name, before)


def wrap(target: str, hook: Callable, report: Callable[[Exception], None]) -> Wrapped:
    """Put *hook* around ``app.module:Class.name``, or around a function of a module.

    A method that comes from a base class is wrapped on the class named, and the base
    keeps its own. What goes wrong in *hook* is given to *report*.
    """
    module_name, _, path = target.partition(":")
    *outer, name = path.split(".")
    try:
        owner = module = importlib.import_module(module_name)
        for part in outer:
            owner = getattr(owner, part)
        found = inspect.getattr_static(owner, name)
    except (ImportError, AttributeError) as exc:
        raise MissingFunction(f"There is no {target} in this version of Kroma") from exc

    wrapped = Wrapped()
    around = _replace(found, lambda original: _around(original, hook, report, wrapped))
    if around is None:
        raise MissingFunction(f"{target} is not a function that can be changed")

    if owner is module:
        # Everyone who imported it by name holds the original too.
        places = [
            (other, key) for other in _modules()
            for key, value in list(vars(other).items()) if value is found
        ]
        wrapped._undo = [(other, key, found) for other, key in places]
    else:
        places = [(owner, name)]
        wrapped._undo = [(owner, name, vars(owner).get(name))]
    for place, key in places:
        setattr(place, key, around)
    return wrapped


def _modules() -> List[Any]:
    return [m for name, m in list(sys.modules.items()) if name.partition(".")[0] == "app" and m]


def _replace(found: Any, make: Callable[[Callable], Callable]) -> Any:
    """*found* with its function replaced by what *make* gives, or None if it has none."""
    if isinstance(found, (classmethod, staticmethod)):
        inner = found.__func__
        return type(found)(make(inner)) if isinstance(inner, FunctionType) else None
    if isinstance(found, (property, Property)):
        # `getter` keeps everything else: the setter, and what says that it changed.
        return found.getter(make(found.fget)) if isinstance(found.fget, FunctionType) else None
    return make(found) if isinstance(found, FunctionType) else None


def _takes(function: Callable) -> Optional[int]:
    """How many arguments it takes by position, or None for any number."""
    code = function.__code__
    return None if code.co_flags & inspect.CO_VARARGS else code.co_argcount


def _around(
    original: Callable, hook: Callable, report: Callable[[Exception], None], wrapped: Wrapped,
) -> Callable:
    # Qt gives a connected function as many of a signal's arguments as it takes, and
    # this one takes any number. The original must not get more than it would have.
    takes = original._takes if hasattr(original, "_takes") else _takes(original)

    @functools.wraps(original)
    def call(*args, **kwargs):
        args = args[:takes]
        if not wrapped.enabled:
            return original(*args, **kwargs)
        ran: List[Tuple[Any, Optional[Exception]]] = []     # for each run of the original

        def once(*a, **k):
            try:
                result = original(*a, **k)
            except Exception as error:
                ran.append((None, error))
                raise
            ran.append((result, None))
            return result

        try:
            return hook(once, *args, **kwargs)
        except Exception as error:  # noqa: BLE001 - a plugin's mistake must not become Kroma's
            if ran and ran[-1][1] is error:
                raise                                       # the original's own, passed on
            report(error)
            if not ran:
                return original(*args, **kwargs)
            result, failed = ran[-1]
            if failed is not None:
                raise failed
            return result

    call._takes = takes
    return call
