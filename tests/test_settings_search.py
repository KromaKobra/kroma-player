"""What a settings search keeps on the page, and which letters it marks.

``SettingsSearch.js`` is asked directly here, over a small page made up for the
purpose, so a wording change on a real tab cannot fail these. What the Settings
page does with the answer is in ``test_settings_tabs.py``.
"""
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtQml import QJSEngine

SOURCE = Path(__file__).resolve().parents[1] / "gui/components/settings/SettingsSearch.js"


def _setting(label, keywords="", info=""):
    return {"label": label, "keywords": keywords, "info": info, "children": []}


def _group(label, *children, keywords=""):
    return {"label": label, "keywords": keywords, "info": "", "children": list(children)}


def _page():
    return [
        _group(
            "Playback",
            _group(
                "Audio output",
                _setting("Output device", "speakers headphones",
                         "Where sound comes out. Follows the system when a device is unplugged."),
                _setting("Playback buffer", "latency crackling"),
            ),
            _group("Queue", _setting("History length", info="How many played tracks stay above the queue.")),
        ),
        _group(
            "Appearance",
            _group("Theme", _setting("Accent colour", "color highlight"), _setting("Mode", "dark light")),
            _group("Motion", _setting("Reduce motion", "animation", "Shortens every glide & fade.")),
        ),
    ]


@pytest.fixture(scope="module")
def js():
    if QCoreApplication.instance() is None:
        pytest.importorskip("PySide6.QtGui").QGuiApplication([])
    engine = QJSEngine()
    result = engine.evaluate(SOURCE.read_text(encoding="utf-8").replace(".pragma library", ""), SOURCE.name)
    assert not result.isError(), result.toString()
    return engine


def _call(js, name, *args):
    result = js.globalObject().property(name).call([js.toScriptValue(arg) for arg in args])
    assert not result.isError(), result.toString()
    return result.toVariant()


def _search(js, query):
    """The settings left on the page as {label: result}, sections left out."""
    js.globalObject().setProperty("page", js.toScriptValue(_page()))
    js.globalObject().setProperty("query", query)
    answer = js.evaluate("""(function() {
        // A plain copy: what arrives from Python is not made of JS arrays.
        var tree = JSON.parse(JSON.stringify(page)), out = [], count = match(query, tree)
        function walk(node) {
            if (!node.children.length && node.result.visible) out.push([node.label, node.result])
            node.children.forEach(walk)
        }
        tree.forEach(walk)
        return { count: count, found: out }
    })()""")
    assert not answer.isError(), answer.toString()
    answer = answer.toVariant()
    assert answer["count"] == len(answer["found"])
    return dict(answer["found"])


def _marked(label, result):
    return [label[int(at):int(at + length)] for at, length in result["label"]]


def test_a_name_is_found_whatever_its_case_and_its_letters_are_marked(js):
    found = _search(js, "OUTPUT dev")
    assert list(found) == ["Output device"]
    assert _marked("Output device", found["Output device"]) == ["Output", "dev"]
    assert found["Output device"]["reason"] is None


def test_every_word_has_to_be_found(js):
    assert _search(js, "output colour") == {}


def test_a_word_may_name_the_tab_or_the_section_a_setting_is_in(js):
    assert list(_search(js, "playback device")) == ["Output device"]
    assert list(_search(js, "queue length")) == ["History length"]


def test_a_section_named_in_full_keeps_everything_in_it(js):
    found = _search(js, "theme")
    assert list(found) == ["Accent colour", "Mode"]
    assert all(result["reason"] is None for result in found.values())


def test_a_synonym_finds_a_setting_and_says_which_one_it_was(js):
    found = _search(js, "headph")
    assert list(found) == ["Output device"]
    reason = found["Output device"]["reason"]
    assert reason["text"] == "Related to headphones"
    at, length = reason["ranges"][0]
    assert reason["text"][int(at):int(at + length)] == "headph"


def test_an_explanation_is_only_asked_when_no_name_matches(js):
    # "queue" is in the explanation of History length and is also a section.
    assert _search(js, "queue")["History length"]["reason"] is None
    reason = _search(js, "unplugged")["Output device"]["reason"]
    assert reason["text"] == "Follows the system when a device is unplugged."
    at, length = reason["ranges"][0]
    assert reason["text"][int(at):int(at + length)] == "unplugged"


@pytest.mark.parametrize("query, setting", [
    ("histroy", "History length"),      # swapped
    ("acent", "Accent colour"),         # missing
    ("bufffer", "Playback buffer"),     # extra
    ("anumation", "Reduce motion"),     # wrong, and in a synonym
    ("plbk dvc", "Output device"),      # abbreviated
])
def test_a_slip_or_an_abbreviation_still_finds_it(js, query, setting):
    assert setting in _search(js, query)


def test_near_misses_stay_out_when_the_word_exists(js):
    # "mode" is one letter from "more" and a real name, so nothing else comes in.
    assert list(_search(js, "mode")) == ["Mode"]


@pytest.mark.parametrize("query", ["zzzz", "xq", "no-setting-has-this-name"])
def test_nonsense_finds_nothing(js, query):
    assert _search(js, query) == {}


def test_letters_inside_a_word_need_three_of_them(js):
    assert _search(js, "tp") == {}
    assert _marked("Output device", _search(js, "tput")["Output device"]) == ["tput"]


def test_accents_do_not_matter_and_do_not_shift_the_marks(js):
    assert _call(js, "fold", "Café’s Größe") == "cafe's große"
    assert len(_call(js, "fold", "ÀÉ ﬁ İ")) == len("ÀÉ ﬁ İ")


def test_marked_text_cannot_become_markup(js):
    js.globalObject().setProperty("color", "red")
    marked = js.evaluate("mark('<b>Rock & roll</b>', [[3, 4]], color)").toString()
    assert marked == ('&lt;b&gt;<span style="background-color:red">Rock</span>'
                      " &amp; roll&lt;/b&gt;")
