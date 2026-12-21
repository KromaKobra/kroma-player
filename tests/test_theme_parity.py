"""Check the compatibility names against the installed Quilt theme."""
import re

import pytest
import shiboken6

from PySide6.QtCore import QCoreApplication, QEvent, QUrl
from PySide6.QtQml import QQmlComponent

from conftest import GUI, gui_engine


PROBE = b"""
import QtQuick
import App
import Nocturne
import Quilt.Style as S

Item {
    readonly property Nocturne spec: Appearance.page
    readonly property S.ThemeInstance current: S.Theme.instance
    S.Part {
        id: canvas
        S.ThemeScope.spec: Appearance.shell
        kind: S.Part.Canvas
        width: 100
        height: 100
    }
    S.Part {
        id: sidebar
        S.ThemeScope.spec: Appearance.sidebar
        kind: S.Part.Panel
        width: 100
        height: 100
    }

    function select(mode: string, key: string, ambient: bool) {
        Appearance.themeMode = mode
        Appearance.ambient = ambient
        Appearance.accent = key === "cover" ? "ice" : key
        Appearance.artworkPalette = key === "cover"
            ? { a: "#deb887", b: "#fafad2", la: "#654321", lb: "#123456" } : {}
        Appearance.followArtwork = true
        Appearance.artwork = key === "cover" ? Qt.resolvedUrl("assets/icon.png") : ""
    }

    function durations(reduced: bool): string {
        Appearance.reducedMotion = reduced
        return [Theme.fast, Theme.normal, Theme.slow, canvas.children[0].fadeDuration].join(",")
    }

    function compare(): string {
        const t = current
        const p = t.palette
        const styles = t.look.textStyles
        let errors = []
        function check(key, actual, expected) {
            if (actual === undefined || actual !== expected)
                errors.push(key + " " + actual + " != " + expected)
        }
        function compareGroup(group, pairs) {
            for (const pair of pairs.split(" ")) {
                const names = pair.split(":")
                check(pair, Theme[names[0]], group[names[1] || names[0]])
            }
        }
        check("mode", p.dark, !Appearance.isLight)
        check("installed", t.spec, Appearance.page)
        check("shell painter", canvas.children[0].canvas, canvas.theme.palette.canvas)
        check("sidebar painter", sidebar.children[0].panelFill, sidebar.theme.tokens.panelFill)
        const pair = Appearance.artworkPalette.a ? Appearance.artworkPalette : Accents.presets[Appearance.accent]
        for (const scope of [t, canvas.theme, sidebar.theme]) {
            check("dark", scope.dark, !Appearance.isLight)
            check("ambient", scope.look.ambient, Appearance.ambient)
            check("cover", scope.look.artwork.toString(), Appearance.artwork.toString())
            check("accent", scope.palette.accent.toString(), (scope.dark ? pair.a : pair.la).toLowerCase())
            check("accent2", scope.palette.accent2.toString(), (scope.dark ? pair.b : pair.lb).toLowerCase())
        }
        check("page canvas", t.look.canvas.rest.fill.a, 0)
        check("tooltip", Theme.tooltipDelay, S.Theme.toolTipDelay)
        check("delay", S.Theme.toolTipDelay, 480)
        compareGroup(t.look, "radiusLg radiusXl rowHeight navWidth playerHeight")
        check("ambient", canvas.children[0].intensity, Appearance.ambient ? 1 : 0)
        check("artwork", canvas.children[0].urlString, spec.artwork.toString())
        check("grid", t.type.iconGrid, 24)
        check("stroke", t.type.iconStrokeWidth, 1.7 / 2)
        check("strong", t.type.fontWeightStrong, Font.DemiBold)
        compareGroup(p, "bg:canvas surface raised:controlHover menuBg:raised sunken:well sunken:control "
            + "text dim:textSecondary faint:textTertiary danger:error positive:success warning line:border "
            + "line:controlBorder groove:controlFill accent accentAlt:accent2 accentAlt:driven accentInk "
            + "accentSoft:selection closeHover:danger closeHoverInk:dangerInk scrim")
        compareGroup(t.tokens, "card lineSoft:borderSoft lineHard:borderStrong barBg:playerBar panelBg:panelFill "
            + "dialogBg:dialog toastBg:toast tooltipBg:toolTip warningInk dangerBed:removeBed "
            + "dangerBedInk:removeBedInk imageScrim imageInk accentGlow ambientBrightness ambientSaturation")
        check("panelLine", Theme.panelLine, Appearance.ambient ? p.border : t.tokens.borderSoft)
        check("alpha", t.alpha(p.text, 0.35), Theme.alpha(Theme.text, 0.35))
        check("textSelection", p.textSelection, Theme.alpha(Theme.accent, 0.45))
        check("rowHover", p.rowHover, Theme.alpha(Theme.text, 0.05))
        compareGroup(t.type, "fontFamily displayFamily:fontFamilyTitle fzBody:fontSize fzSmall:fontSizeSmall fzTiny:fontSizeTitle")
        compareGroup(t.metrics, "radiusSm:controlRadius radiusSm:innerRadius radius gapXs:spacingTiny gapSm:spacingSmall "
            + "gap:spacing gapLg:spacingLarge gapXl:spacingHuge titleBarHeight controlHeight focusWidth switchWidth "
            + "switchHeight checkSize thumbSize grooveHeight:trackThickness")
        compareGroup(t.motion, "fast:durationFast normal:duration normal:durationLayout slow:durationSlow easing")
        for (const [name, size, color, weight] of [
            ["body", Theme.fzBody, p.text], ["bodyStrong", Theme.fzBody, p.text, Font.DemiBold],
            ["secondary", Theme.fzBody, p.textSecondary], ["tertiary", Theme.fzBody, p.textTertiary],
            ["small", Theme.fzSmall, p.text], ["caption", Theme.fzSmall, p.textSecondary],
            ["micro", Theme.fzMicro, p.textTertiary], ["meta", Theme.fzSmall, p.textTertiary], ["fine", Theme.fzTiny, p.textTertiary],
            ["title", Theme.fzTiny, p.textTertiary, Font.DemiBold],
            ["subheading", Theme.fzMed, p.text, Font.DemiBold], ["heading", Theme.fzLarge, p.text, Font.DemiBold],
            ["pageTitle", Theme.fzTitle, p.text, Font.DemiBold], ["hero", Theme.fzHero, p.text, Font.Bold],
            ["successNote", Theme.fzSmall, p.success], ["warningNote", Theme.fzSmall, p.warning],
            ["errorNote", Theme.fzSmall, p.error]
        ]) {
            check(name + ".size", styles[name].size, size)
            check(name + ".color", styles[name].color, color)
            check(name + ".weight", styles[name].weight, weight || Font.Normal)
        }
        check("title spacing", styles.title.letterSpacing, 1.4)
        return errors.join(", ")
    }

    readonly property var icons: spec.type.icons
    readonly property var originals: Icons.shapes
    readonly property var solid: Icons.filled
    readonly property var fonts: spec.fonts.map(url => url.toString())
    S.Icon { id: glyph; visible: false; name: "play" }
    Component.onCompleted: {
        glyph.theme = current
        // Force Quilt to parse every drawing, including those the app rarely shows.
        for (const key of Object.keys(spec.type.icons))
            glyph.name = key
    }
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
    component.setData(PROBE, QUrl.fromLocalFile(str(GUI / "parity.qml")))
    probe = component.create()
    assert probe is not None, component.errorString()
    yield probe
    shiboken6.delete(probe)
    qml_settings.store._settings = saved
    assert not warnings


def test_theme_parity(theme):
    for mode in ("dark", "light"):
        for key in ("aurora", "ember", "bloom", "verdant", "ice", "gold", "cover"):
            for ambient in (False, True):
                theme.select(mode, key, ambient)
                # Quilt retires the previous mode’s painters with deleteLater().
                QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                mismatch = theme.compare()
                assert not mismatch, (mode, key, ambient, mismatch)


def test_motion_follows_quilt(theme):
    assert theme.durations(False) == "120,190,340,340"
    assert theme.durations(True) == "0,0,0,0"
    assert theme.durations(False) == "120,190,340,340"


def test_fonts(theme):
    from app.vault.vault_setup import FONT_FILES, font_dir

    fonts = {QUrl(url).toLocalFile() for url in theme.property("fonts").toVariant()}
    assert font_dir() == GUI / "Nocturne" / "fonts"
    assert fonts == {str(path) for path in font_dir().glob("*.ttf")}
    assert len(fonts) == 18
    assert all((font_dir() / name).is_file() for name in (*FONT_FILES, "OFL.txt"))


def test_glyphs(theme):
    window = {"winClose": "close", "winMin": "minimize", "winMax": "maximize", "winRestore": "restore"}
    solid = theme.property("solid").toVariant()
    expected = {}
    for key, markup in theme.property("originals").toVariant().items():
        name = window.get(key, re.sub("[A-Z]", lambda m: "-" + m[0].lower(), key))
        if key in solid:
            markup = markup.replace("/>", ' fill="currentColor" stroke="none"/>')
        expected[name] = markup
    assert expected == theme.property("icons")
    assert expected.keys() <= set(theme.property("names").toVariant())


def results(value):
    """The quoted names a binding can give: the whole value, or a ternary's branches."""
    return re.findall(r'''(?:^|[?:])\s*["']([^"']+)["']''', value.strip())


def test_declared_names(theme):
    """Quilt silently falls back for unknown names. Check literal uses at source."""
    index = (GUI / "Nocturne/NocturneLook.qml").read_text(encoding="utf-8")
    parts = set(re.findall(r'(?:Parts\.\w+|S\.PartStyle)\s*\{\s*name:\s*"(\w+)"', index))
    styles = set(re.findall(r'S\.TextStyle\s*\{\s*name:\s*"(\w+)"', index))
    icons = set(theme.property("names").toVariant())
    legacy = set(theme.property("originals").toVariant())
    for path in GUI.rglob("*.qml"):
        source = re.sub(r"//.*", "", path.read_text(encoding="utf-8"))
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
                assert name in icons or name in legacy, (path, name)
        for name in re.findall(r'''(?<!\.)\bIcon\s*\{[^{}]*?(?<!\.)\bname\s*:\s*["']([^"']+)''', source):
            assert name in legacy, (path, name)
        for name in re.findall(r'''\bicon\s*:\s*["']([^"']+)''', source):
            assert name in legacy or name in icons, (path, name)
