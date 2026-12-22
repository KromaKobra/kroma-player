"""Which songs Autoplay comes up with, over the real library and activity schemas."""
from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import contextmanager
from random import Random
from time import perf_counter, time

import pytest

from app.activity import similar
from app.activity.home import ActivityPaths
from app.activity.similar import LIMIT, PER_ARTIST, find_similar
from app.activity.store import ActivityStore
from app.database.connection import DatabaseManager
from app.models.playlist import Playlist, PlaylistTrack
from app.models.track import Artist, Genre, Track
from app.models.track_feedback import TrackFeedback
from tests.speed import SLOWER_MACHINE

HOUR = 60 * 60
NOW = 1_800_000_000.0


class Vault:
    """A small library, described by what each song is tagged with."""

    def __init__(self, folder):
        self.paths = ActivityPaths(folder / "activity.db", folder / "tracks.db")
        self.manager = DatabaseManager.from_path(self.paths.library)
        self.session = self.manager.create_session()
        self.store = ActivityStore(self.paths.activity)
        self.known, self.serial = {}, 0

    def _named(self, model, name):
        if (model, name) not in self.known:
            self.known[model, name] = model(name=name)
        return self.known[model, name]

    def add(self, count=1, artist="", genre="", title=None, seconds=200):
        """*count* songs. Several artists or genres are separated by commas."""
        made = []
        for _ in range(count):
            self.serial += 1
            made.append(Track(
                title=title or f"Song {self.serial}", duration_seconds=seconds,
                artists=[self._named(Artist, a) for a in artist.split(",") if a],
                genres=[self._named(Genre, g) for g in genre.split(",") if g]))
        self.session.add_all(made)
        self.session.commit()
        return [t.id for t in made]

    def playlist(self, ids):
        self.serial += 1
        playlist = Playlist(name=f"Playlist {self.serial}")
        self.session.add(playlist)
        self.session.flush()
        self.session.add_all(PlaylistTrack(playlist_id=playlist.id, track_id=i, position=n)
                             for n, i in enumerate(ids))
        self.session.commit()

    def played(self, track, hours_ago, listened=40.0):
        self.serial += 1
        start = int((NOW - hours_ago * HOUR) * 1000)
        with self.store.conn:
            self.store.finalize_play(dict(
                play_key=str(self.serial), context_kind=None, context_id=None, started_at=start,
                item_id=self.store.resolve_item("track", track, "", duration_s=200),
                ended_at=start + int(listened * 1000), local_day=20270101, utc_offset_min=0,
                listened_ms=int(listened * 1000), duration_ms=200_000,
                furthest_ms=int(listened * 1000), start_reason="selected", end_reason="next",
                intent="direct", finalized=1))

    def say(self, songs, opinion):
        self.session.execute(TrackFeedback.__table__.insert(), [
            dict(track_id=song, opinion=opinion, changed_at=1) for song in songs])
        self.session.commit()

    def find(self, like, without=(), use_history=True, adapt=True, seed=0, **more):
        return find_similar(self.paths, frozenset(like), frozenset({*like, *without}),
                            use_history=use_history, adapt=adapt, rng=Random(seed), now=NOW, **more)


@pytest.fixture
def vault(tmp_path):
    made = Vault(tmp_path)
    yield made
    made.store.conn.close()
    made.session.close()
    made.manager.engine.dispose()


# ---------------------------------------------------------- what is similar


def test_a_song_is_similar_for_its_artist_its_genre_or_a_playlist(vault):
    album = vault.add(3, artist="Daft Punk", genre="House")
    same_artist = vault.add(artist="Daft Punk,Pharrell", genre="Funk")
    same_genre = vault.add(artist="Justice", genre="House,Rock")
    same_playlist = vault.add(artist="Air")
    vault.add(5, artist="Slayer", genre="Metal")
    vault.add(5)
    vault.playlist([album[0], *same_playlist])
    found = vault.find(album)

    assert sorted(found.ids) == sorted(same_artist + same_genre + same_playlist)
    assert not found.more


def test_with_nothing_similar_there_is_nothing(vault):
    album = vault.add(3, artist="Daft Punk", genre="House")
    vault.add(30, artist="Slayer", genre="Metal")
    assert vault.find(album) == ([], False)


def test_songs_without_any_tags_are_like_nothing(vault):
    untagged = vault.add(2)
    vault.add(30, artist="Slayer", genre="Metal")
    vault.add(3)
    assert vault.find(untagged) == ([], False)


def test_songs_that_share_more_come_first(vault):
    album = vault.add(3, artist="Daft Punk", genre="House,Disco")
    both = [vault.add(artist=f"Both {i}", genre="House,Disco")[0] for i in range(LIMIT)]
    for i in range(60):
        vault.add(artist=f"One {i}", genre="House,Metal")
    for seed in range(10):
        assert set(vault.find(album, seed=seed).ids) == set(both)


def test_what_most_of_the_playlist_is_like_counts_for_more(vault):
    """Nine house songs and a metal one do not make it half a metal playlist."""
    playlist = vault.add(9, genre="House") + vault.add(1, genre="Metal")
    house = {vault.add(artist=f"House {i}", genre="House")[0] for i in range(LIMIT)}
    for i in range(60):
        vault.add(artist=f"Metal {i}", genre="Metal")
    assert set(vault.find(playlist).ids) == house


def test_a_playlist_of_everything_says_little(vault):
    album = vault.add(5, artist="Daft Punk")
    close = vault.add(LIMIT)
    vault.playlist(album[:3] + close)
    vault.playlist(album + vault.add(400))
    assert set(vault.find(album).ids) == set(close)


def test_one_artist_does_not_take_over(vault):
    album = vault.add(3, artist="Daft Punk", genre="House")
    theirs = set(vault.add(40, artist="Daft Punk", genre="House"))
    for i in range(30):
        vault.add(artist=f"Other {i}", genre="House")
    found = vault.find(album)

    assert len(found.ids) == LIMIT
    assert len(theirs & set(found.ids)) == PER_ARTIST


def test_one_artist_may_if_there_is_nobody_else(vault):
    album = vault.add(3, artist="Daft Punk")
    vault.add(40, artist="Daft Punk")
    others = vault.add(2, artist="Daft Punk,Romanthony")
    found = vault.find(album)
    assert len(found.ids) == LIMIT and found.more
    assert len(vault.find(album, without=found.ids).ids) == LIMIT
    assert len(others) == 2


def test_it_is_not_the_same_songs_every_time(vault):
    album = vault.add(3, genre="House")
    for i in range(200):
        vault.add(artist=f"Other {i}", genre="House")
    assert len({tuple(sorted(vault.find(album, seed=seed).ids)) for seed in range(10)}) == 10


# ------------------------------------------------------- what is left out


def test_what_is_already_in_the_queue_is_left_out(vault):
    album = vault.add(3, genre="House")
    queued, free = vault.add(2, genre="House"), vault.add(2, genre="House")
    assert sorted(vault.find(album, without=queued).ids) == free


def test_other_releases_of_songs_in_the_queue_are_left_out(vault):
    """The single of an album track is that track, straight after hearing it."""
    album = vault.add(artist="Daft Punk", title="One More Time", seconds=320)
    vault.add(artist="Daft Punk,Romanthony", title="One More Time (feat. Romanthony)", seconds=321)
    edit = vault.add(artist="Daft Punk", title="One More Time", seconds=235)
    twice = vault.add(2, artist="Daft Punk", title="Aerodynamic", seconds=212)
    found = vault.find(album).ids

    assert set(found) & set(edit) and len(found) == 2
    assert len(set(found) & set(twice)) == 1


def test_songs_played_in_the_last_day_are_left_out(vault):
    album = vault.add(3, genre="House")
    today, skipped, before = vault.add(3, genre="House")
    vault.played(today, hours_ago=23)
    vault.played(skipped, hours_ago=1, listened=2)
    vault.played(before, hours_ago=25)
    assert vault.find(album).ids == [before]


def test_a_song_whose_file_cannot_be_played_is_left_out(vault):
    album = vault.add(3, genre="House")
    broken, fine = vault.add(2, genre="House")
    with vault.store.conn:
        vault.store.conn.execute("INSERT INTO playback_failures VALUES(?, 1)", (broken,))
    assert vault.find(album).ids == [fine]


def test_only_some_songs_can_be_asked_for(vault):
    album = vault.add(3, genre="House")
    some = vault.add(5, genre="House")
    assert set(vault.find(album, only=frozenset(some[:2])).ids) == set(some[:2])


# --------------------------------------------------- what history is used for


@pytest.fixture
def close_calls(vault):
    """An album, five songs like it, and thirty pairs a little less so that differ in who they are by."""
    vault.album = vault.add(3, artist="Daft Punk", genre="House,Disco")
    vault.closer = {vault.add(artist=f"Closer {i}", genre="House,Disco")[0] for i in range(5)}
    vault.ones = [vault.add(artist=f"One {i}", genre="House")[0] for i in range(30)]
    vault.others = [vault.add(artist=f"Other {i}", genre="House")[0] for i in range(30)]

    def heard(how, times, artists="One"):
        """Something else by those artists, days ago."""
        for n in range(30):
            for song in vault.add(3, artist=f"{artists} {n}"):
                for again in range(times):
                    vault.played(song, hours_ago=48 + 24 * again + n / 10, listened=how)

    def found(**options):
        """How often one of each kind came up, over many searches."""
        came = Counter()
        for seed in range(40):
            ids = set(vault.find(vault.album, seed=seed, **options).ids)
            assert vault.closer <= ids, "no liking makes up for being less alike"
            came["ones"] += len(ids & set(vault.ones))
            came["others"] += len(ids & set(vault.others))
        return came
    vault.heard, vault.found = heard, found
    return vault


def test_liking_the_artist_settles_close_calls_and_no_others(close_calls):
    close_calls.heard(200, times=3)
    came = close_calls.found()

    assert came["ones"] > 1.5 * came["others"] > 0


def test_so_does_not_liking_the_artist(close_calls):
    """Skipping three of their songs, on two days. One day is not enough, see test_taste.py."""
    close_calls.heard(3, times=3)
    with close_calls.store.conn:
        close_calls.store.conn.execute("UPDATE plays SET local_day=20270102 WHERE CAST(play_key AS INT)%2")
    came = close_calls.found()

    assert came["others"] > 1.1 * came["ones"] > 0


def test_a_favorite_settles_them_too(close_calls):
    close_calls.say(close_calls.ones, "favorite")
    came = close_calls.found()

    assert came["ones"] > 2 * came["others"] > 0


def test_songs_to_suggest_less_are_left_out(vault):
    album = vault.add(3, genre="House")
    less, more = vault.add(2, genre="House"), vault.add(2, genre="House")
    vault.say(less, "less")

    assert sorted(vault.find(album).ids) == more
    assert sorted(vault.find(album, adapt=False).ids) == less + more


def test_when_it_does_not_adapt_only_tags_and_the_last_day_count(close_calls):
    close_calls.heard(200, times=3)
    close_calls.say(close_calls.ones[:10], "favorite")
    today = close_calls.others[0]
    close_calls.played(today, hours_ago=2)
    came = close_calls.found(adapt=False)

    assert 0.8 < came["ones"] / came["others"] < 1.25
    assert all(today not in close_calls.find(close_calls.album, seed=seed, adapt=False).ids for seed in range(40))


def test_a_private_session_does_not_so_much_as_open_the_history(vault, monkeypatch):
    album = vault.add(3, genre="House")
    today, less = vault.add(2, genre="House")
    vault.played(today, hours_ago=1)
    vault.say([less], "less")
    opened, original = [], similar.open_reader

    @contextmanager
    def watched(*args, **kwargs):
        with original(*args, **kwargs) as (conn, reason):
            opened.append({row[1] for row in conn.execute("PRAGMA database_list")})
            yield conn, reason
    monkeypatch.setattr(similar, "open_reader", watched)

    assert sorted(vault.find(album, use_history=False).ids) == [today, less], "nor does it go by what was said"
    assert vault.find(album).ids == []
    assert opened == [{"main", "library"}, {"main", "library", "history"}]


def test_without_a_history_to_read_it_still_finds_songs(vault, tmp_path):
    album, more = vault.add(3, genre="House"), vault.add(2, genre="House")
    vault.paths = ActivityPaths(tmp_path / "nowhere.db", vault.paths.library)
    assert sorted(vault.find(album).ids) == more


# --------------------------------------------------------- at the size of it


def test_it_stops_when_asked_to(vault):
    album = vault.add(3, genre="House")
    vault.add(1000, genre="House")      # fewer are read before it next looks up
    with pytest.raises(sqlite3.OperationalError):
        vault.find(album, cancel=lambda: True)


@pytest.mark.speed
def test_ten_thousand_songs_do_not_take_long(vault):
    """It runs beside the interface, which has to share the interpreter with it."""
    tracks, links = [], {"track_artists": [], "track_genres": [], "playlist_tracks": []}
    for i in range(1, 10_001):
        tracks.append((i, f"Song {i}", 200))
        links["track_artists"].append((i, 1 + i % 500))
        links["track_genres"] += [(i, 1 + i % 20), (i, 21 + i % 7)]
        links["playlist_tracks"].append((1 + i % 40, i, i))
    conn = vault.session.connection().connection
    conn.executemany("INSERT INTO tracks(id,title,duration_seconds) VALUES(?,?,?)", tracks)
    conn.executemany("INSERT INTO artists(id,name) VALUES(?,?)", [(i, f"A{i}") for i in range(1, 501)])
    conn.executemany("INSERT INTO genres(id,name) VALUES(?,?)", [(i, f"G{i}") for i in range(1, 28)])
    conn.executemany("INSERT INTO playlists(id,name) VALUES(?,?)", [(i, f"P{i}") for i in range(1, 41)])
    conn.executemany("INSERT INTO track_artists(track_id,artist_id) VALUES(?,?)", links["track_artists"])
    conn.executemany("INSERT INTO track_genres(track_id,genre_id) VALUES(?,?)", links["track_genres"])
    conn.executemany("INSERT INTO playlist_tracks(playlist_id,track_id,position) VALUES(?,?,?)",
                     links["playlist_tracks"])
    vault.session.commit()

    took = {}
    for size in (12, 5000):
        began = perf_counter()
        found = vault.find(range(1, size + 1))
        took[size] = perf_counter() - began
        assert len(found.ids) == LIMIT and found.more
    assert max(took.values()) < 0.4 * SLOWER_MACHINE, took
