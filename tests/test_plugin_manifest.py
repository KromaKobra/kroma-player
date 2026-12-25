"""What a plugin.json may say, and what it is refused for.

The manifest is read without running anything, so everything it is checked for
is something that would otherwise go wrong *later* — in a process, on a user's
machine, against their library — where the plugin's author is no longer the one
looking. Each refusal here is one of those, moved to the moment of install.
"""
from __future__ import annotations

import copy
import json

import pytest

from app.plugins.manifest import (
    HIDEABLE_PAGES,
    MADE_FOR_ANOTHER,
    PAGE_SECTIONS,
    PluginManifestError,
    fill,
    load_manifest,
    parse,
    placeholders,
)
from app.settings.store import SettingsStore
from app.versions import PLUGIN_API_VERSION
from tests.fakes.plugin_env import isolate, write_plugin
from tests.fakes.providers import MANIFEST


def _parse(**changes):
    data = copy.deepcopy(MANIFEST)
    for key, value in changes.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return parse(json.dumps(data))


def _with_kind(**entry):
    data = copy.deepcopy(MANIFEST)
    data["externalIds"] = [{**data["externalIds"][0], **entry}]
    data["provides"].pop("audio")
    return parse(json.dumps(data))


# -- the shape ---------------------------------------------------------------


def test_the_fake_manifest_is_valid():
    manifest = _parse()

    assert manifest.id == "test.fake"
    assert manifest.api == PLUGIN_API_VERSION
    assert [k.key for k in manifest.external_ids] == [
        "fake:video", "fake:instrumental-video", "fake:channel", "fake:release",
    ]


@pytest.mark.parametrize("raw", ["not json", "[]", "3"])
def test_what_is_not_an_object_is_refused(raw):
    with pytest.raises(PluginManifestError):
        parse(raw)


@pytest.mark.parametrize("change, said", [
    ({"contributes": {"pages": True}}, "contributes.pages' must be a list"),
    ({"contributes": {"actions": 5}}, "contributes.actions' must be a list"),
    ({"contributes": {"importSources": {"id": "x"}}}, "contributes.importSources' must be a list"),
    ({"contributes": {"pages": [3]}}, r"contributes.pages\[0\] must be an object"),
    ({"provides": {"trackSources": 5}}, "provides.trackSources' must be a list"),
    ({"provides": {"audio": {"roles": 5}}}, "'roles' must be a list"),
    ({"provides": {"artwork": {"entities": 5}}}, "'entities' must be a list"),
    ({"contributes": {"settings": {"n": {"type": "int", "label": "N", "default": float("inf")}}}}, "infinity"),
    ({"provides": {}, "contributes": {}, "externalIds": [
        {"entity": "track", "provider": "p", "kind": "k", "label": "K",
         "parse": ["(a{99999999999999999999})"]}]}, "'parse' pattern"),
])
def test_whatever_is_wrong_with_it_is_a_reason_and_not_a_crash(change, said):
    """Kroma reads every manifest while it starts, so nothing in one may stop it."""
    with pytest.raises(PluginManifestError, match=said):
        _parse(**change)


def test_one_that_is_not_utf_8_is_listed_with_its_reason(tmp_path, monkeypatch):
    from app.plugins.host import PluginHost

    root = write_plugin(tmp_path, "test.zoe", {"main.py": ""}, author="Zo\u00eb")
    text = json.dumps(json.loads((root / "plugin.json").read_text("utf-8")), ensure_ascii=False)
    (root / "plugin.json").write_bytes(text.encode("latin-1"))
    write_plugin(tmp_path, "test.other", {"main.py": ""})
    isolate(tmp_path, monkeypatch)
    monkeypatch.setenv("KROMA_PLUGIN_DIR", str(tmp_path / "checkouts"))

    found = {record.id: record.error for record in PluginHost(SettingsStore({}, {})).records()}

    assert "UTF-8" in found["test.zoe"] and found["test.other"] == ""


@pytest.mark.parametrize("plugin_id", [
    "", "fake", "Test.Fake", "test.fake/", "../evil", "test..fake", "test.fake.", "test fake",
])
def test_an_id_that_could_not_name_a_folder_is_refused(plugin_id):
    with pytest.raises(PluginManifestError, match="id"):
        _parse(id=plugin_id)


@pytest.mark.parametrize("plugin_id", ["kroma.fetch-audio", "a.b", "author.plugin-2.x"])
def test_ordinary_ids_are_accepted(plugin_id):
    assert _parse(id=plugin_id).id == plugin_id


@pytest.mark.parametrize("missing", ["name", "version", "api"])
def test_required_fields_are_required(missing):
    with pytest.raises(PluginManifestError):
        _parse(**{missing: None})


@pytest.mark.parametrize("icon", ["/etc/passwd", "C:/icon.svg", "C:icon.svg", "../icon.svg", "lib\\icon.svg"])
def test_a_file_it_names_must_be_inside_the_plugin(icon):
    with pytest.raises(PluginManifestError, match="icon"):
        _parse(icon=icon)


def test_a_program_is_an_object():
    with pytest.raises(PluginManifestError, match="must be an object"):
        _parse(requires={"programs": ["ffmpeg"]})


def test_an_unknown_declaration_is_refused():
    """A typo would be shown to the user as a capability."""
    with pytest.raises(PluginManifestError, match="declaration"):
        _parse(declares=["netwrok"])


# -- the API version ------------------------------------------------------------


@pytest.mark.parametrize("api", [13, 14, 16])
def test_only_this_version_is_read(api):
    """Refused before anything else is looked at: the rest may mean something else there."""
    with pytest.raises(PluginManifestError) as refused:
        parse(json.dumps({"api": api}))
    assert str(refused.value) == MADE_FOR_ANOTHER


# -- namespacing -----------------------------------------------------------------


def test_a_bare_contributed_id_is_namespaced_by_the_plugin():
    manifest = _parse()

    assert manifest.import_sources[0].id == "test.fake/link"
    assert manifest.import_sources[0].local_id == "link"
    assert {a.id for a in manifest.actions} == {"test.fake/open", "test.fake/copy"}


@pytest.mark.parametrize("section", ["importSources", "actions"])
@pytest.mark.parametrize("ident", ["test.fake/link", "someone.else/thing"])
def test_a_contributed_id_names_no_plugin(section, ident):
    data = copy.deepcopy(MANIFEST)
    data["contributes"][section][0]["id"] = ident
    with pytest.raises(PluginManifestError, match="without the plugin's name"):
        parse(json.dumps(data))


# -- track and import sources -----------------------------------------------------


def test_a_track_source_carries_its_own_title_and_icon():
    from app.plugins.providers import TrackSourceProvider

    manifest = _parse(provides={"trackSources": [
        {"id": "search", "query": True, "label": "Fake Music", "icon": "globe"}]})
    source = TrackSourceProvider(None, manifest, manifest.track_sources[0])
    assert (source.label, source.icon) == ("Fake Music", "globe")


def test_a_track_source_needs_a_title():
    with pytest.raises(PluginManifestError, match="label"):
        _parse(provides={"trackSources": [{"id": "search", "query": True}]})


def test_import_sources_are_listed_once():
    """Under ``contributes``, where they say what they are. Saying it again is a mistake."""
    assert _parse().provides_kind("importSources")
    assert not _parse(contributes=None).provides_kind("importSources")
    with pytest.raises(PluginManifestError, match="unknown provider kind"):
        _parse(provides={"importSources": {}})


# -- external ids ---------------------------------------------------------------


def test_any_catalogue_can_be_declared():
    """The core keeps whatever kinds a plugin declares; it has no list of its own."""
    data = copy.deepcopy(MANIFEST)
    data["externalIds"] = [{**data["externalIds"][0], "provider": "acme.music", "kind": "recording-2"}]
    data["provides"].pop("audio")
    data["contributes"].pop("actions")

    assert parse(json.dumps(data)).external_ids[0].key == "acme.music:recording-2"


@pytest.mark.parametrize("field, value", [
    ("provider", "Acme"),
    ("provider", "acme:music"),
    ("kind", "rec ording"),
    ("kind", "x" * 65),
])
def test_a_kind_that_cannot_be_a_key_is_refused(field, value):
    """A colon would make ``provider:kind`` ambiguous, and a placeholder could not name it."""
    with pytest.raises(PluginManifestError, match=field):
        _with_kind(**{field: value})


def test_an_unknown_entity_is_refused():
    with pytest.raises(PluginManifestError, match="entity"):
        _with_kind(entity="playlist")


def test_an_instrumental_kind_is_the_one_that_is_not_unique():
    kinds = {k.key: k for k in _parse().external_ids}

    assert kinds["fake:video"].unique
    assert kinds["fake:channel"].unique
    assert not kinds["fake:instrumental-video"].unique
    assert _parse().recording_keys() == {"fake:video"}


def test_a_write_tag_is_read_off_the_manifest():
    assert _parse().external_ids[0].write_tag == "FAKEID"


@pytest.mark.parametrize("tag", ["TITLE", "LOCALID", "LYRICS", "METADATA_BLOCK_PICTURE"])
def test_a_write_tag_cannot_overwrite_kromas_own(tag):
    with pytest.raises(PluginManifestError, match="Kroma's own"):
        _with_kind(writeTag=tag)


@pytest.mark.parametrize("tag", ["fakeid", "FAKE=ID", "FAKE ID", ""])
def test_a_write_tag_must_be_a_plain_comment_name(tag):
    if not tag:
        assert _with_kind(writeTag=tag).external_ids[0].write_tag == ""
        return
    with pytest.raises(PluginManifestError, match="writeTag"):
        _with_kind(writeTag=tag)


def test_only_a_track_id_can_be_written_to_a_file():
    data = copy.deepcopy(MANIFEST)
    data["externalIds"][2]["writeTag"] = "CHANNELID"
    with pytest.raises(PluginManifestError, match="file"):
        parse(json.dumps(data))


def test_a_kind_declared_twice_is_refused():
    data = copy.deepcopy(MANIFEST)
    data["externalIds"].append(dict(data["externalIds"][0]))
    with pytest.raises(PluginManifestError, match="twice"):
        parse(json.dumps(data))


@pytest.mark.parametrize("pattern", ["[unclosed", "no-group", "(two)(groups)"])
def test_a_parse_rule_must_compile_with_exactly_one_group(pattern):
    with pytest.raises(PluginManifestError, match="parse"):
        _with_kind(parse=[pattern])


def test_only_track_ids_carry_a_role():
    data = copy.deepcopy(MANIFEST)
    data["externalIds"][2]["role"] = "recording"
    with pytest.raises(PluginManifestError, match="role"):
        parse(json.dumps(data))


def test_a_url_template_must_have_somewhere_to_put_the_id():
    with pytest.raises(PluginManifestError, match="value"):
        _with_kind(url="https://example.com/watch")


def test_audio_cannot_accept_a_kind_nobody_declared():
    data = copy.deepcopy(MANIFEST)
    data["provides"]["audio"]["accepts"] = ["fake:mystery"]
    with pytest.raises(PluginManifestError, match="accepts"):
        parse(json.dumps(data))


def test_a_plugin_can_say_it_makes_instrumentals():
    data = copy.deepcopy(MANIFEST)
    data["provides"]["instrumentals"] = {}

    manifest = parse(json.dumps(data))

    assert manifest.provides_kind("instrumentals")
    assert not _parse().provides_kind("instrumentals")


@pytest.mark.parametrize("value", [True, "yes", ["make"], 1])
def test_instrumentals_must_be_an_object(value):
    data = copy.deepcopy(MANIFEST)
    data["provides"]["instrumentals"] = value
    with pytest.raises(PluginManifestError, match="instrumentals"):
        parse(json.dumps(data))


def test_parse_rules_read_a_bare_id_and_a_link():
    kind = _parse().external_ids[0]

    assert kind.parse_value("Xq7Lm2Pz9Ka") == "Xq7Lm2Pz9Ka"
    assert kind.parse_value("  https://fake.example/watch?v=Xq7Lm2Pz9Ka&t=3 ") == "Xq7Lm2Pz9Ka"
    assert kind.parse_value("not an id") == ""
    assert kind.url_for("Xq7Lm2Pz9Ka") == "https://fake.example/watch?v=Xq7Lm2Pz9Ka"


# -- actions ---------------------------------------------------------------------


def test_an_action_does_exactly_one_thing():
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["actions"][0]["copy"] = "{track/fake/video}"
    with pytest.raises(PluginManifestError, match="exactly one"):
        parse(json.dumps(data))


def test_an_action_placeholder_must_name_an_id_this_plugin_declares():
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["actions"][1]["copy"] = "{track/other/track}"
    with pytest.raises(PluginManifestError, match="placeholder"):
        parse(json.dumps(data))


def test_an_open_action_must_open_the_web():
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["actions"][0]["openUrl"] = "file:///etc/passwd?{track/fake/video}"
    with pytest.raises(PluginManifestError, match="http"):
        parse(json.dumps(data))


def test_a_template_is_filled_or_the_action_is_hidden():
    template = "https://fake.example/watch?v={track/fake/video}"

    assert placeholders(template) == [("track", "fake:video")]
    assert fill(template, {"track": {"fake:video": "abc"}}) == "https://fake.example/watch?v=abc"
    assert fill(template, {"track": {}}) == ""



@pytest.mark.parametrize("change", [
    {"copy": "x"}, {"openUrl": "https://example.org/"}, {"run": "shake"}, {"run": "moves.shake"},
    {"run": ["moves:shake"]}, {"run": ""}])
def test_a_command_does_one_thing_and_names_a_function(change):
    data = copy.deepcopy(MANIFEST)
    action = {"id": "shake", "label": "Shake it", "run": "moves:shake"}
    data["contributes"]["actions"] = [action]
    assert parse(json.dumps(data)).actions[0].run == "moves:shake"

    data["contributes"]["actions"] = [{**action, **change}]
    with pytest.raises(PluginManifestError, match="exactly one of|must look like 'module:name'"):
        parse(json.dumps(data))


def test_a_command_needs_code_to_run(tmp_path):
    action = {"actions": [{"id": "shake", "label": "Shake it", "run": "moves:shake"}]}
    folder = write_plugin(tmp_path, "test.shake", {}, contributes=action)
    with pytest.raises(PluginManifestError, match="'run', but there is no inside/__init__.py"):
        load_manifest(folder)

    (folder / "inside").mkdir()
    (folder / "inside" / "__init__.py").write_text("")
    assert load_manifest(folder).actions[0].run == "moves:shake"

# -- settings ---------------------------------------------------------------------


def test_settings_are_typed_and_defaulted():
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["settings"] = {
        "quality": {"type": "enum", "label": "Quality", "values": ["best", "good"]},
        "retries": {"type": "int", "label": "Retries", "default": 9, "min": 0, "max": 5},
        "verbose": {"type": "bool", "label": "Verbose", "default": True},
    }
    settings = {s.key: s for s in parse(json.dumps(data)).settings}

    assert settings["quality"].default == "best", "an enum defaults to its first value"
    assert settings["retries"].default == 5, "clamped"
    assert settings["quality"].coerce("terrible") == "best"
    assert settings["retries"].coerce("3") == 3
    assert settings["verbose"].coerce(0) is False


def test_an_unknown_setting_type_is_refused():
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["settings"] = {"x": {"type": "colour", "label": "X"}}
    with pytest.raises(PluginManifestError, match="type"):
        parse(json.dumps(data))


def test_file_and_folder_settings_are_paths_held_as_text():
    """Drawn as pickers, kept as plain strings — what the plugin is sent."""
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["settings"] = {
        "program": {"type": "file", "label": "Program",
                    "filters": ["Programs (*.exe)", "Scripts (*.sh *.py)"]},
        "workdir": {"type": "folder", "label": "Working folder"},
    }
    settings = {s.key: s for s in parse(json.dumps(data)).settings}

    assert settings["program"].type == "file"
    assert settings["workdir"].type == "folder"
    assert settings["program"].filters == ("Programs (*.exe)", "Scripts (*.sh *.py)")
    assert settings["workdir"].filters == ()
    assert settings["program"].default == "", "no default is an empty path, not None"
    assert settings["workdir"].coerce(None) == ""
    assert settings["program"].coerce("/usr/bin/tool") == "/usr/bin/tool"


@pytest.mark.parametrize("kind", ["folder", "string", "enum"])
def test_only_a_file_setting_takes_filters(kind):
    data = copy.deepcopy(MANIFEST)
    data["contributes"]["settings"] = {
        "x": {"type": kind, "label": "X", "values": ["a"], "filters": ["Text (*.txt)"]},
    }
    with pytest.raises(PluginManifestError, match="filters"):
        parse(json.dumps(data))


# -- pages -------------------------------------------------------------------

PAGE = {"id": "dance", "title": "Dance floor", "icon": "disc", "section": "Now playing",
        "file": "pages/Dance.qml"}


def _page(**changes):
    page = {key: value for key, value in {**PAGE, **changes}.items() if value is not None}
    return _parse(contributes={"pages": [page]}).pages


def test_a_page_is_read():
    page, = _page()

    assert (page.id, page.title, page.icon, page.section, page.file) == (
        "test.fake/dance", "Dance floor", "disc", "Now playing", "pages/Dance.qml")


def test_a_page_is_a_tool_unless_it_says_otherwise():
    page, = _page(section=None, icon=None)

    assert page.section == "Tools" and page.icon


@pytest.mark.parametrize("change, says", [
    ({"section": "Playing"}, "section"),
    ({"file": "Dance.qml"}, "pages/"),
    ({"file": "interface/Dance.qml"}, "pages/"),
    ({"file": "pages/../inside/Dance.qml"}, "file"),
    ({"file": "pages/dance.js"}, "pages/"),
    ({"file": None}, "file"),
    ({"title": ""}, "title"),
    ({"icon": "icons/dance.svg"}, "icon"),
    ({"id": "test.fake/dance"}, "id"),
])
def test_a_page_that_could_not_be_shown_is_refused(change, says):
    with pytest.raises(PluginManifestError, match=says):
        _page(**change)


def test_two_pages_are_two():
    with pytest.raises(PluginManifestError, match="twice"):
        _parse(contributes={"pages": [PAGE, PAGE]})


@pytest.mark.parametrize("pages, says", [
    (["settings"], "settings"), (["backing"], "backing"), (["test.other/page"], "test.other/page"),
    ("import", "list"),
])
def test_only_kromas_own_pages_can_be_hidden_and_never_settings(pages, says):
    with pytest.raises(PluginManifestError, match=says):
        _parse(hides={"pages": pages})


def test_hidden_pages_are_read():
    assert _parse().hides == ()
    assert _parse(hides={"pages": ["import", "home"]}).hides == ("import", "home")


def test_the_pages_that_can_be_hidden_are_the_ones_in_the_sidebar():
    from js_library import load

    sections = load("Workspace")("Workspace.sections")

    assert [*HIDEABLE_PAGES, "settings"] == [page for section in sections for page in section["pages"]]
    assert list(PAGE_SECTIONS) == [section["name"] for section in sections]


# -- on disk ----------------------------------------------------------------------


def test_files_the_manifest_names_must_exist(tmp_path):
    data = copy.deepcopy(MANIFEST)
    data["consent"] = "agreement.md"
    (tmp_path / "plugin.json").write_text(json.dumps(data))
    (tmp_path / "main.py").write_text("")

    with pytest.raises(PluginManifestError, match="consent"):
        load_manifest(tmp_path)

    (tmp_path / "agreement.md").write_text("Terms.")
    assert load_manifest(tmp_path).consent == "agreement.md"


def test_a_plugin_that_answers_needs_something_to_run(tmp_path):
    (tmp_path / "plugin.json").write_text(json.dumps(MANIFEST))
    with pytest.raises(PluginManifestError, match="main.py"):
        load_manifest(tmp_path)

    (tmp_path / "main.pyc").write_bytes(b"")
    assert load_manifest(tmp_path).id == "test.fake"


def test_the_shipped_fixture_plugin_is_valid():
    from tests.fakes.plugin_env import FIXTURE

    assert load_manifest(FIXTURE).id == "test.echo"
