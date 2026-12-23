"""The rules that keep the GUI a Quilt application, with Nocturne as its theme.

The guards in docs/quilt/theme-migration.md: components read Quilt's roles and
nothing of Nocturne's, every name they use is declared, and the GUI still loads
when another Quilt theme stands in for Nocturne.
"""
import re
import shutil

import pytest
import shiboken6

from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickItem

from conftest import GUI, gui_engine

THEME = GUI / "Nocturne"
INDEX = THEME / "NocturneLook.qml"


def sources(*suffixes, theme=True):
    """Each file of the GUI with one of *suffixes*, and its text. Without *theme*,
    the files in the Nocturne module are left out."""
    for path in sorted(GUI.rglob("*")):
        if path.suffix in suffixes and (theme or THEME not in path.parents):
            yield path, path.read_text(encoding="utf-8")


def code(text):
    """*text* without its line comments."""
    return re.sub(r"//.*", "", text)


def declared():
    """The named kinds and text styles NocturneLook.qml declares."""
    index = INDEX.read_text(encoding="utf-8")
    parts = set(re.findall(r'(?:Parts\.\w+|S\.PartStyle)\s*\{\s*name:\s*"(\w+)"', index))
    styles = set(re.findall(r'S\.TextStyle\s*\{\s*name:\s*"(\w+)"', index))
    return parts, styles


def glyph_names():
    """The icons Nocturne's Icons.js draws."""
    return set(re.findall(r'^\s*"([\w-]+)"\s*:', (THEME / "Icons.js").read_text(encoding="utf-8"), re.M))


# ---------------------------------------------------------------- the source


def test_the_theme_holds_no_colours_of_its_own():
    """Colours are defined in the palettes and the presets, and nowhere else."""
    allowed = {THEME / name for name in (
        "NocturneDark.qml", "NocturneLight.qml", "NocturneCover.qml", "NocturneCoverLight.qml", "NocturneColors.qml",
        "Accents.qml")}
    assert all(path.is_file() for path in allowed)
    for path, text in sources(".qml", ".js", ".mjs"):
        source = code(text)
        if path not in allowed:
            assert not re.search(r"""["']#[0-9a-fA-F]{3,8}["']|Qt\.rgba\s*\(""", source), path
        assert "autoSaveKey" not in source, path


def test_nothing_mentions_the_old_theme():
    """The old `Theme` singleton is gone. `S.Theme` is Quilt's own."""
    found = [f"{path.relative_to(GUI)}: {line.strip()}"
             for path, text in sources(".qml", ".js", ".mjs", ".md")
             for line in text.splitlines() if re.search(r"(?<![\w.])Theme\.", line)]
    assert found == []


def test_only_appearance_imports_the_theme():
    """Components read Quilt's roles. Appearance hands Quilt the theme."""
    found = [path.relative_to(GUI) for path, text in sources(".qml", ".js", theme=False)
             if re.search(r"^import Nocturne\b", text, re.M)]
    assert [str(path) for path in found] == ["App/Appearance.qml"]


def test_no_component_reads_nocturnes_own_colours():
    """`tokens` holds the colours only Nocturne's Look uses. A component wants a named kind."""
    found = [path.relative_to(GUI) for path, text in sources(".qml", ".js", theme=False)
             if re.search(r"\.tokens\b", code(text))]
    assert found == []


def test_words_and_icons_do_not_take_the_accent_itself():
    """In light mode it is bright, for fills. `Ink` in the App module has the one that reads."""
    found = [f"{path.relative_to(GUI)}: {block.split()[0]}"
             for path, text in sources(".qml", theme=False) if "previews" not in path.parts
             for block in re.findall(r"(?:C\.Label|C\.IconButton|S\.Icon|MarkedLabel|EqualizerBars)\s*\{[^{}]*", code(text))
             if re.search(r"\bcolor\s*:[^;]*?(?<!alpha\()theme\.palette\.accent2?\b", block)]
    assert found == []


def test_text_is_labels_in_text_styles():
    """No plain `Text`, and no size set by hand. A label names a text style."""
    for path, text in sources(".qml"):
        source = code(text)
        assert not re.search(r"(?<![\w.])Text\s*\{", source), path
        assert not re.search(r"\bpixelSize\s*:\s*\d", source), path


# ---------------------------------------------------------------- the theme


PROBE = b"""
import QtQuick
import App
import Quilt.Style as S

Item {
    readonly property S.ThemeInstance current: S.Theme.instance
    readonly property var fonts: Appearance.page.fonts.map(url => url.toString())
    S.Part {
        id: canvas
        S.ThemeScope.spec: Appearance.shell
        kind: S.Part.Canvas
        width: 100
        height: 100
    }

    function durations(reduced: bool): string {
        Appearance.reducedMotion = reduced
        const motion = current.motion
        return [motion.durationFast, motion.duration, motion.durationSlow, canvas.children[0].fadeDuration].join(",")
    }

    S.Icon { id: glyph; visible: false; name: "play" }
    Component.onCompleted: glyph.theme = current
    readonly property var names: glyph.names
}
"""


@pytest.fixture
def theme(qml_settings):
    saved = qml_settings.store._settings
    qml_settings.store._settings = {}
    engine = gui_engine()
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
    component = QQmlComponent(engine)
    component.setData(PROBE, QUrl.fromLocalFile(str(GUI / "guards.qml")))
    probe = component.create()
    assert probe is not None, component.errorString()
    yield probe
    shiboken6.delete(probe)
    qml_settings.store._settings = saved
    assert not warnings


def test_motion_follows_quilt(theme):
    assert theme.durations(False) == "120,190,340,340"
    assert theme.durations(True) == "0,0,0,0"
    assert theme.durations(False) == "120,190,340,340"


def test_fonts(theme):
    from app.vault.vault_setup import FONT_FILES, font_dir

    fonts = {QUrl(url).toLocalFile() for url in theme.property("fonts").toVariant()}
    assert font_dir() == THEME / "fonts"
    assert fonts == {str(path) for path in font_dir().glob("*.ttf")}
    assert len(fonts) == 18
    assert all((font_dir() / name).is_file() for name in (*FONT_FILES, "OFL.txt"))


def test_quilt_draws_every_glyph(theme):
    assert glyph_names() <= set(theme.property("names").toVariant())


def results(value):
    """The quoted names a binding can give: the whole value, or a ternary's branches."""
    return re.findall(r'''(?:^|[?:])\s*["']([^"']+)["']''', value.strip())


def test_declared_names(theme):
    """Quilt silently falls back for unknown names. Check literal uses at source."""
    parts, styles = declared()
    icons = set(theme.property("names").toVariant())
    for path, text in sources(".qml"):
        source = code(text)
        for style in re.findall(r'''\btextStyle\s*:\s*["']([^"']+)''', source):
            assert style in styles, (path, style)
        # The whole value, so both names of `name: cond ? "a" : "b"` are checked.
        for kind, value in re.findall(r'''\b(S\.Part|S\.Icon|EmptyGlyph)\s*\{[^{}]*?(?<!\.)\bname\s*:\s*([^\n;]+)''', source):
            for name in results(value):
                assert name in (parts if kind == "S.Part" else icons), (path, name)
        for value in re.findall(r'''\bstyleName\s*:\s*([^\n;]+)''', source):
            for name in results(value):
                assert name in parts, (path, name)
        for value in re.findall(r'''\biconName\s*:\s*([^\n;]+)''', source):
            for name in results(value):
                assert name in icons, (path, name)
        for name in re.findall(r'''\bicon\s*:\s*["']([^"']+)''', source):
            assert name in icons, (path, name)
    shapes = re.findall(r'''\bicon\s*:\s*"([^"]+)''', (GUI / "components/docking/Panels.js").read_text(encoding="utf-8"))
    assert len(shapes) == 6 and set(shapes) <= icons, "a layout without its picture"


# ------------------------------------------------------------- other themes


# Stands in for Nocturne.qml: another Quilt theme, with the properties Appearance sets.
STAND_IN = """import QtQuick
import Quilt.Themes.{theme}

{theme} {{
    property var accent
    property url artwork
    property bool ambient
    property bool drawCanvas
    property bool sidebar
    property bool windowDividers
}}
"""

# Every page the router knows, by its view index. The pages for one artist,
# album or track need one to show, and the router stays where it is without.
PAGES = [*range(16), 21]


@pytest.mark.parametrize("theme", ["Soft", "Bauhaus"])
def test_the_gui_loads_under_another_theme(qt_app, tmp_path, theme):
    """Rule 3: a component that depends on Nocturne breaks here, not in a listener's hands.

    A copy of gui/ with Quilt's own theme in Nocturne's place, so
    Appearance hands Quilt that theme for the page, the shell and the sidebars.
    Every page and every settings tab is shown, and nothing may warn.
    """
    from PySide6.QtCore import qInstallMessageHandler

    from app.bootstrap import create_service_registry
    from app.main import _build_engine, _register_qml_types
    from nocturne_shell import load_window, wait

    package = tmp_path / "gui"
    shutil.copytree(GUI, package, ignore=shutil.ignore_patterns("fonts", "__pycache__"))
    (package / "Nocturne" / "Nocturne.qml").write_text(STAND_IN.format(theme=theme), encoding="utf-8")

    registry = create_service_registry()
    _register_qml_types(registry)
    registry.get_service("updates_view_model").checkOnLaunch = False
    registry.get_service("plugins_view_model").dismissNotice()
    engine = _build_engine(registry)
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
    messages = []
    previous = qInstallMessageHandler(lambda kind, context, text: messages.append(text))
    try:
        load_window(engine, package)
        assert engine.rootObjects(), "\n".join(warnings)
        window = engine.rootObjects()[0]
        probe = QQmlComponent(engine)
        probe.setData(b"import QtQuick\nimport Quilt.Style as S\nQtObject { readonly property string name: S.Theme.spec.name }",
                      QUrl.fromLocalFile(str(package / "probe.qml")))
        installed = probe.create()
        assert installed.property("name").lower().startswith(theme.lower())
        for page in PAGES:
            window.go(page)
            wait(60)
        window.go(5)
        settings = next(item for item in window.findChildren(QQuickItem) if item.property("tabLabels"))
        for tab in range(len(settings.property("tabLabels").toVariant())):
            settings.setProperty("currentTab", tab)
            wait(60)
        window.go(0)
        wait(60)
    finally:
        qInstallMessageHandler(previous)
    ignored = ("propagateSizeHints", "QFontDatabase: Cannot find font directory", "qt.multimedia.symbolsresolver:")
    found = [text for text in warnings + messages if not any(one in text for one in ignored)]
    assert found == []
    window.close()
    del window
    shiboken6.delete(engine)
