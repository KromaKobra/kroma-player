"""The GUI's scripts and the ones they import, in an engine without a window."""
import json
import re

from PySide6.QtQml import QJSEngine

from conftest import GUI


def load(*names, folder="components/docking"):
    """Load scripts from *folder* in gui, in order. Returns call("Panels.kind", ...).

    ``.pragma`` and ``.import`` are QML's own and not JavaScript, so a script finds
    what it imports by being loaded after it, under the same name.
    """
    engine = QJSEngine()
    for name in names:
        source = (GUI / folder / f"{name}.js").read_text(encoding="utf-8")
        source = re.sub(r"^\.(pragma|import).*$", "", source, flags=re.M)
        public = re.findall(r"^(?:function|const)\s+(\w+)", source, flags=re.M)
        made = engine.evaluate(f"var {name} = (() => {{ {source}\nreturn {{ {', '.join(public)} }} }})()")
        assert not made.isError(), made.toString()

    def value(arg):
        """As the app has it. A list handed over by Qt is not quite an Array."""
        return engine.evaluate("text => JSON.parse(text)").call([engine.toScriptValue(json.dumps(arg))])

    def call(path, *args):
        found = engine.evaluate(path)
        if found.isCallable():
            found = found.call([value(arg) for arg in args])
        assert not found.isError(), found.toString()
        return found.toVariant()

    call.value = value
    call.engine = engine
    return call
