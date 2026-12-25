"""The commands that plugins add to the menu of a song, an artist or an album.

Two kinds only fill in a text, and are there if the row has the ids for it. The third
runs a function of the plugin's own, for anything that is in the library.
"""
from __future__ import annotations

import sys

import pytest

from app.library.list_model import TrackListModel
from app.viewmodels.import_view_model import ImportViewModel
from tests.fakes.plugin_env import write_plugin
from tests.test_plugin_inside import code, fresh, kroma, until  # noqa: F401
from tests.test_plugin_restart import launch  # noqa: F401

SHAKE = "test.shake"
MENU = {"contributes": {"actions": [
    {"id": "shake", "label": "Shake it", "icon": "disc", "on": ["track", "album"], "run": "moves:shake"}]}}
FILES = {"inside/__init__.py": "", "inside/moves.py": """
seen = []
def shake(kroma, item):
    seen.append((kroma, item))
    if item["id"] == 13:
        raise ValueError("no luck")
"""}


class Rows:
    """A list with two songs of the library, the second without an id, and one found online."""

    IDS = {7: {"p:k": "abc"}, 8: {}, 9: {"p:k": "xyz"}}
    TRACKS = {7: 42, 8: 43, 9: 0}

    def external_ids_for_uid(self, uid):
        return self.IDS.get(uid, {})

    def track_id_for_uid(self, uid):
        return self.TRACKS.get(uid, 0)


@pytest.fixture
def now(tmp_path, launch):                              # noqa: F811
    write_plugin(tmp_path, SHAKE, FILES, **MENU)
    return launch()


def moves(plugin_id=SHAKE):
    return sys.modules[f"{code(plugin_id).__name__}.moves"]


def offered(now, uid=7, context="track", rows=Rows()):
    return now.vm.actionsFor(context, rows, uid)


# -- which rows have it ------------------------------------------------------


def test_it_is_there_for_every_song_of_the_library(now):
    assert offered(now, 7) == [{"id": f"{SHAKE}/shake", "label": "Shake it", "kind": "run",
                                "value": 42, "iconName": "disc", "iconUrl": ""}]
    assert [one["value"] for one in offered(now, 8)] == [43], "one without an online id"
    assert offered(now, 9) == [] == offered(now, 10), "not in the library, and not there"


def test_and_for_an_album_by_its_own_id(now):
    assert [one["value"] for one in offered(now, 5, "album", None)] == [5]
    assert offered(now, 0, "album", None) == [] == offered(now, 5, "artist", None)


def test_the_ones_that_fill_in_a_text_are_as_they_were(tmp_path, launch):  # noqa: F811
    write_plugin(tmp_path, "test.link", {}, externalIds=[
        {"entity": "track", "provider": "p", "kind": "k", "label": "K", "url": "https://example.org/{value}"}],
        contributes={"actions": [{"id": "open", "label": "Open", "openUrl": "https://example.org/{track/p/k}"},
                                 {"id": "copy", "label": "Copy", "copy": "{track/p/k}"}]})
    write_plugin(tmp_path, SHAKE, FILES, **MENU)
    now = launch()

    assert [(one["kind"], one["value"]) for one in offered(now, 7)] == [
        ("openUrl", "https://example.org/abc"), ("copy", "abc"), ("run", 42)]
    assert [one["kind"] for one in offered(now, 8)] == ["run"]
    assert [one["kind"] for one in offered(now, 9)] == ["openUrl", "copy"]


def test_a_list_says_which_song_a_row_has():
    rows = TrackListModel.__new__(TrackListModel)
    rows._ids, rows._uids = [42, -3, 42], [7, 8, 9]

    assert [rows.track_id_for_uid(uid) for uid in (7, 8, 9, 10)] == [42, 0, 42, 0]


def test_a_row_to_import_is_a_song_once_it_is_imported():
    rows = ImportViewModel.__new__(ImportViewModel)
    rows._results = [{"uid": 1, "id": 42}, {"uid": 2, "id": None}, {"uid": 3}]

    assert [rows.track_id_for_uid(uid) for uid in (1, 2, 3, 4)] == [42, 0, 0, 0]


# -- choosing it -------------------------------------------------------------


def test_choosing_it_calls_the_function_once(now):
    now.vm.runAction(f"{SHAKE}/shake", "track", 42)

    (given, item), = moves().seen
    assert item == {"context": "track", "id": 42}
    assert given.settings is not None and given.log.name == f"plugin.{SHAKE}"


def test_it_gets_the_same_kroma_as_activate(tmp_path, launch):  # noqa: F811
    write_plugin(tmp_path, SHAKE, {**FILES, "inside/__init__.py": "def activate(kroma):\n    kroma.mine = 1\n"},
                 **MENU)
    now = launch()

    now.vm.runAction(f"{SHAKE}/shake", "album", 5)

    (given, item), = moves().seen
    assert given.mine == 1 and item == {"context": "album", "id": 5}


def test_a_command_there_is_not_does_nothing(now):
    now.vm.runAction(f"{SHAKE}/other", "track", 42)
    now.vm.runAction("test.nobody/shake", "track", 42)

    assert moves().seen == []


# -- when it goes wrong, and when the plugin is off --------------------------


def test_one_that_fails_counts_like_any_other_error(now):
    for _ in range(2):
        now.vm.runAction(f"{SHAKE}/shake", "track", 13)
    assert len(offered(now)) == 1 and now.running.crashed == []

    now.vm.runAction(f"{SHAKE}/shake", "track", 13)
    until(lambda: now.running.crashed)

    assert "no luck" in now.row(SHAKE)["error"]
    assert offered(now) == []
    now.vm.runAction(f"{SHAKE}/shake", "track", 42)
    assert len(moves().seen) == 3


def test_it_goes_and_comes_with_its_plugin_at_once(now):
    now.vm.setEnabled(SHAKE, False)
    assert offered(now) == []
    now.vm.runAction(f"{SHAKE}/shake", "track", 42)     # from a menu that was open
    assert moves().seen == []

    now.vm.setEnabled(SHAKE, True)
    assert len(offered(now)) == 1 and now.inside.pending(SHAKE) == ""
    now.vm.runAction(f"{SHAKE}/shake", "track", 42)
    assert len(moves().seen) == 1


def test_a_function_it_does_not_have_leaves_the_plugin_out(tmp_path, launch):  # noqa: F811
    write_plugin(tmp_path, SHAKE, {**FILES, "inside/moves.py": ""}, **MENU)
    now = launch(left_on=(SHAKE,))

    assert now.row(SHAKE)["error"] == "There is no function moves:shake in its own code"
    assert offered(now) == []
