"""Picking a custom accent on the Appearance page, in the real window.

The page, Quilt's picker, the colours Python works out and the theme only meet
there: `main.qml` carries the picked colour to Python and the result back.
"""
import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.artwork.palette import accent_palette
from nocturne_shell import load_window, wait

SETTINGS = 5


@pytest.fixture(scope="module")
def window(qt_app, tmp_path_factory):
    from PySide6.QtQml import QQmlApplicationEngine

    from app.artwork.cover_provider import CoverImageProvider
    from app.artwork.local_art_provider import LocalArtImageProvider
    from app.bootstrap import create_service_registry
    from app.main import CONTEXT_PROPERTIES, _register_qml_types
    from app.utils.library_paths import set_library_root

    vault = tmp_path_factory.mktemp("vault") / "venomvault"
    (vault / ".data").mkdir(parents=True)
    set_library_root(vault)
    registry = create_service_registry()
    _register_qml_types(registry)
    engine = QQmlApplicationEngine()
    engine.addImageProvider("cover", CoverImageProvider(registry.get_service("cover_store")))
    engine.addImageProvider("localart", LocalArtImageProvider())
    for name, service in CONTEXT_PROPERTIES.items():
        engine.rootContext().setContextProperty(name, registry.get_service(service))
    warnings = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    load_window(engine)
    window, = engine.rootObjects()
    window.findChild(QQuickItem, "navRail").navigated.emit(SETTINGS)
    window.findChild(QQuickItem, "settingsTabBar").selected.emit(0)
    wait(500)
    yield window
    assert [w for w in warnings if "ppearance" in w or "Color" in w] == []
    del engine


@pytest.fixture
def page(window):
    """The Appearance page in dark mode on Aurora, with no custom colour yet."""
    page = window.findChild(QQuickItem, "appearanceTab")
    run(page, "Appearance.themeMode = 'dark'; Appearance.followArtwork = false;"
              "Appearance.accent = 'aurora'; Appearance.customAccent = ''")
    wait(50)
    yield page
    field = page.findChild(QQuickItem, "customAccentField")
    if field is not None and field.property("pickerOpen"):
        QTest.keyClick(window, Qt.Key_Escape)
        wait(300)
    run(page, "Appearance.artworkPalette = ({})")


def run(item, code):
    # The page's own scope: a name it imports means there what it means to it.
    inside = item.findChild(QObject, "accentSwatches") or item
    expression = QQmlExpression(qmlContext(inside), inside, code)
    result = expression.evaluate()
    assert not expression.hasError(), expression.error().toString()
    return result[0] if isinstance(result, tuple) else result


def swatch(page, key):
    found = [i for i in walk(page) if i.objectName() == f"accent-{key}"]
    assert len(found) == 1, key
    return found[0]


def walk(item):
    yield item
    for child in item.childItems():
        yield from walk(child)


def click(window, item):
    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(point))
    wait(250)


def field(page):
    return page.findChild(QQuickItem, "customAccentField")


def pick(page, colour):
    """As a colour in the picker does when it is clicked. PySide cannot wrap a picker."""
    run(field(page), f"_picker._take(Qt.color('{colour}'))")


def accent(page):
    """The window's accent, once it has faded to the new one."""
    for _ in range(100):
        if not run(page, "Appearance.fading"):
            break
        wait(20)
    else:
        pytest.fail("the fade never ends")
    return QColor(run(page, "theme.palette.accent.toString()"))


def test_the_presets_need_no_field(window, page):
    assert not field(page).isVisible()
    click(window, swatch(page, "ember"))
    assert accent(page) == QColor("#FF7A45")
    assert not field(page).isVisible() and not field(page).property("pickerOpen")


def test_custom_opens_the_picker_on_the_colour_it_replaces(window, page):
    click(window, swatch(page, "ember"))
    click(window, swatch(page, "custom"))
    assert field(page).isVisible() and field(page).property("pickerOpen")
    assert field(page).property("value") == QColor("#FF7A45") == accent(page)
    assert swatch(page, "custom").property("checked") and not swatch(page, "ember").property("checked")


def test_the_window_follows_the_picker_and_escape_takes_it_back(window, page):
    click(window, swatch(page, "custom"))
    pick(page, "#F97316")
    wait(50)
    assert accent(page) == QColor("#F97316")
    pick(page, "#1B2A6B")
    wait(50)
    assert accent(page) == QColor(accent_palette("#1b2a6b")["a"]), "too dark, so lighter"
    assert field(page).property("value") == QColor("#1B2A6B"), "the field has what was picked"

    QTest.keyClick(window, Qt.Key_Escape)
    wait(300)
    assert not field(page).property("pickerOpen")
    assert field(page).property("value") == QColor("#7C6CFF") == accent(page)


def test_a_custom_colour_outlives_a_visit_to_a_preset(window, page):
    click(window, swatch(page, "custom"))
    pick(page, "#F97316")
    QTest.keyClick(window, Qt.Key_Return)
    wait(300)
    click(window, swatch(page, "gold"))
    assert accent(page) == QColor("#E0B252")
    click(window, swatch(page, "custom"))
    assert accent(page) == QColor("#F97316")


def test_a_cover_keeps_the_window_while_a_fallback_is_picked(window, page):
    run(page, "Appearance.artworkPalette = { a: '#abcdef', b: '#abcdef', la: '#abcdef', lb: '#abcdef' };"
              "Appearance.followArtwork = true")
    click(window, swatch(page, "custom"))
    pick(page, "#F97316")
    wait(50)
    assert accent(page) == QColor("#abcdef")
    assert run(page, "Appearance.accentOf('custom')") == "#f97316", "the swatch shows it"


def test_the_swatches_are_one_row_and_the_field_is_tidy(window, page):
    click(window, swatch(page, "custom"))
    rows = {swatch(page, key).mapToScene(QPointF(0, 0)).y() for key in ("aurora", "gold", "custom")}
    assert len(rows) == 1
    # Quilt puts the colour 3 from the top of an 18 high chip, whatever the height.
    chip = field(page).property("contentItem").childItems()[0]
    middle = chip.mapToItem(field(page), QPointF(0, chip.height() / 2)).y()
    assert abs(middle - field(page).height() / 2) <= 1


def test_a_plus_marks_the_custom_colour_except_while_it_is_picked(window, page):
    plus = next(i for i in walk(swatch(page, "custom")) if i.objectName() == "customAccentPlus")
    assert plus.isVisible(), "before there is a colour"
    click(window, swatch(page, "custom"))
    assert field(page).property("pickerOpen") and not plus.isVisible()
    pick(page, "#F97316")
    QTest.keyClick(window, Qt.Key_Return)
    wait(300)
    assert plus.isVisible()
    click(window, swatch(page, "gold"))
    assert plus.isVisible(), "chosen or not"
