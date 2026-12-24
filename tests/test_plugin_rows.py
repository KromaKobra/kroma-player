"""The rows and files that go between Kroma and a plugin.

A plugin sends the row Kroma uses itself, so there is nothing to translate. It is
still somebody else's data: what is not a row is dropped here, and so is every id
of a kind the plugin did not declare. Nothing after this checks again.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.plugins.providers import (
    ArtworkProvider,
    AudioSource,
    IdentityProvider,
    MetadataProvider,
    checked_entity,
    checked_row,
    sent_file,
    sent_row,
)
from tests.fakes.providers import CHANNEL, FAKE_MANIFEST, RELEASE, VIDEO, row


# -- from a plugin ---------------------------------------------------------------


def test_a_plugins_row_is_kromas_row():
    sent = {"title": "Song", "artist": "Tyler, The Creator, B", "album": "Al", "duration": "201",
            "release_date": "2019", "external_ids": {"fake:video": "abcdefghijk", "evil:x": "1"},
            "alternate_ids": {"fake:video": ["zzzzzzzzzzz"]}, "artwork_urls": ["big", "small"],
            "artist_refs": [{"name": "B", "external_ids": {"fake:channel": "UC1", "evil:x": "1"}}, {"name": ""}],
            "album_ref": {"name": "Al", "external_ids": {"fake:release": "MPRE1"}}, "isrc": "X", "bpm": ""}
    assert checked_row(sent, FAKE_MANIFEST) == {
        "title": "Song", "artist": "Tyler, The Creator, B", "album": "Al", "duration": 201,
        "release_date": 20190000, "external_ids": {"fake:video": "abcdefghijk"},
        "alternate_ids": {"fake:video": ["zzzzzzzzzzz"]}, "artwork_urls": ["big", "small"],
        "cover_url": "small", "artist_refs": [{"name": "B", "external_ids": {"fake:channel": "UC1"}}],
        "album_ref": {"name": "Al", "external_ids": {"fake:release": "MPRE1"}},
        "source_path": None, "provider": "test.fake", "isrc": "X"}


def test_an_id_belongs_to_what_it_is_declared_for():
    """A track's kind of id on an artist would be written to the artist."""
    sent = {"title": "Song", "artist_refs": [{"name": "A", "external_ids": {VIDEO: "v", CHANNEL: "UC1"}}]}
    assert checked_row(sent, FAKE_MANIFEST)["artist_refs"] == [{"name": "A", "external_ids": {CHANNEL: "UC1"}}]


@pytest.mark.parametrize("field", ["title", "artist", "duration", "release_date", "external_ids", "alternate_ids",
                                   "artist_refs", "album_ref", "artwork_urls", "genres"])
@pytest.mark.parametrize("junk", ["text", 7, ["a"], [7], {"a": 1}, None])
def test_junk_in_a_row_is_dropped_and_never_raises(field, junk):
    found = checked_row({"title": "Song", field: junk}, FAKE_MANIFEST)

    assert found["external_ids"] == found["alternate_ids"] == found["album_ref"] == {}
    assert found["artist_refs"] == []
    assert isinstance(found["title"], str) and isinstance(found["artist"], str)
    json.dumps(found)


def test_a_list_of_genres_is_one_line_of_text():
    assert checked_row({"genres": ["House", "Garage"]}, FAKE_MANIFEST)["genres"] == "House, Garage"


@pytest.mark.parametrize("bpm", [128, 127.5])
def test_a_tempo_stays_a_number(bpm):
    assert checked_row({"bpm": bpm}, FAKE_MANIFEST)["bpm"] == bpm


def test_an_album_answer():
    answer = {"name": "Al", "artwork_urls": ["u"], "external_ids": {RELEASE: "MPRE1", VIDEO: "v"}}
    assert checked_entity(answer, FAKE_MANIFEST, "album") == {
        "name": "Al", "artwork_urls": ["u"], "external_ids": {RELEASE: "MPRE1"}, "provider": "test.fake"}


# -- to a plugin -----------------------------------------------------------------


def test_a_row_sent_to_a_plugin_is_plain_json():
    ours = {**row("Song", "A", video="abcdefghijk"), "source_path": Path("/x"), "uid": 4,
            "artist_refs": [{"name": "A", "external_ids": {CHANNEL: "UC1"}, "image": b"x"}]}
    sent = sent_row(ours)

    assert json.loads(json.dumps(sent)) == sent
    assert sent["title"] == "Song" and sent["external_ids"] == {VIDEO: "abcdefghijk"}
    assert sent["artist_refs"] == [{"name": "A", "external_ids": {CHANNEL: "UC1"}}]
    assert not {"source_path", "uid", "provider"} & set(sent)


def test_a_row_comes_back_as_it_went():
    ours = row("Song", "A", video="abcdefghijk", album="Al", duration=201)
    back = checked_row(sent_row(ours), FAKE_MANIFEST)
    assert {key: back[key] for key in sent_row(ours)} == sent_row(ours)


def test_a_file_says_what_its_tags_do():
    probed = SimpleNamespace(path=Path("/music/one.flac"), title="Song", artist="A", album="", duration=201,
                             release_date=20190000, external_ids={VIDEO: "abcdefghijk"}, from_csv=False)
    assert sent_file(probed) == {
        "path": str(Path("/music/one.flac")), "name": "one", "title": "Song", "artist": "A", "album": "",
        "duration": 201, "release_date": 20190000, "external_ids": {VIDEO: "abcdefghijk"}, "from_csv": False}


def test_every_question_spells_ids_the_same_way(tmp_path):
    asked = {}

    class Host:
        def has_consent(self, plugin_id):
            return True

        def call(self, plugin_id, method, params, **kwargs):
            asked[method] = json.loads(json.dumps(params))
            (tmp_path / "a.opus").write_bytes(b"x")
            return {"external_ids": {CHANNEL: "UC1", VIDEO: "v"}, "file": "a.opus",
                    "row": {"title": "T"}, "rows": [{"title": "T"}]}

    ids, track = {RELEASE: "MPRE1"}, row("Song", "A", video="abcdefghijk")
    assert IdentityProvider(Host(), FAKE_MANIFEST).identify_entity("artist", "A", [track]) == {CHANNEL: "UC1"}
    MetadataProvider(Host(), FAKE_MANIFEST).get("album", ids)
    MetadataProvider(Host(), FAKE_MANIFEST).album_tracks(ids)
    ArtworkProvider(Host(), FAKE_MANIFEST).get("album", ids, tmp_path)
    AudioSource(Host(), FAKE_MANIFEST).get(track, tmp_path)

    assert asked["identify"] == {"entity": "artist", "name": "A", "tracks": [sent_row(track)]}
    assert asked["metadata.get"] == {"entity": "album", "external_ids": ids}
    assert asked["album.tracks"] == {"external_ids": ids}
    assert asked["artwork.get"] == {"entity": "album", "external_ids": ids, "outputDir": str(tmp_path)}
    assert asked["audio.get"] == {"row": sent_row(track), "kind": "recording", "outputDir": str(tmp_path)}
